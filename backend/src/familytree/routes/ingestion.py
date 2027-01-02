from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from familytree.errors import AppError, ErrorResponse
from familytree.graph_engine import MutationResult
from familytree.ingestion import (
    STAGE1_PROMPT_VERSION,
    AnchorContext,
    AnchorSummary,
    ExtractionMetricsSummary,
    IngestionApplyRequest,
    IngestionExtractRequest,
    IngestionRecompileRequest,
    IngestionRejectRequest,
    IngestionRejectResponse,
    IngestionStatusResponse,
    ProposalResponse,
    Stage1Extraction,
    UserResolutions,
    build_anchor_context,
    build_stage1_prompts,
    compile_for_apply,
    compile_ingestion_proposal,
)
from familytree.llm import AdapterCallFailedError, ExtractionModelAdapter
from familytree.middleware import get_scope_request_id
from familytree.models import FamilyGraph, GraphMutationResponse
from familytree.observability import ProposalOutcomeEvent
from familytree.routes import StoreDep, TelemetryDep

router = APIRouter(prefix="/api/ingestion", tags=["ingestion"])


def get_llm_adapter(request: Request) -> ExtractionModelAdapter:
    adapter = getattr(request.app.state, "llm_adapter", None)
    if adapter is None:
        raise AppError("ERR_INTERNAL_ERROR", "LLM adapter is not initialized.", 500)
    return adapter


AdapterDep = Annotated[ExtractionModelAdapter, Depends(get_llm_adapter)]


def _has_material_changes(proposal: ProposalResponse) -> bool:
    diff = proposal.diff
    return (
        diff.newPeopleCount
        + diff.updatedPeopleCount
        + diff.reusedPlaceholderCount
        + diff.newUnionsCount
        + diff.updatedUnionsCount
    ) > 0


@router.get(
    "/status",
    response_model=IngestionStatusResponse,
    responses={
        500: {"model": ErrorResponse},
    },
)
async def get_ingestion_status(adapter: AdapterDep) -> IngestionStatusResponse:
    status_info = await adapter.check_status()
    return IngestionStatusResponse.model_validate(status_info.model_dump())


@router.post(
    "/extract",
    response_model=ProposalResponse,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def extract_from_notes(
    request: Request,
    payload: IngestionExtractRequest,
    store: StoreDep,
    adapter: AdapterDep,
    telemetry: TelemetryDep,
) -> ProposalResponse:
    head_state = store.get_head_state()
    anchor_summary: AnchorSummary | None = None
    anchor_context: AnchorContext | None = None
    if payload.anchorPersonId is not None:
        anchor_person = next(
            (p for p in head_state.graph.people if p.id == payload.anchorPersonId),
            None,
        )
        if anchor_person is None:
            raise AppError("ERR_NOT_FOUND", "Anchor person not found.", 404)
        anchor_summary = AnchorSummary(
            displayName=anchor_person.displayName,
            gender=anchor_person.gender,
        )
        anchor_context = build_anchor_context(head_state.graph, payload.anchorPersonId)

    system_prompt, user_prompt = build_stage1_prompts(
        payload.noteText,
        anchor_summary,
        anchor_context,
    )
    request_id = get_scope_request_id(request.scope)
    settings = getattr(request.app.state, "settings", None)
    configured_model = (
        settings.ollama_model
        if settings is not None and isinstance(getattr(settings, "ollama_model", None), str)
        else "unknown"
    )

    try:
        with telemetry.trace_genai_extraction(
            request_id=request_id,
            model=configured_model,
            prompt_version=STAGE1_PROMPT_VERSION,
        ) as span_handle:
            extraction_result = await adapter.extract_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=Stage1Extraction,
                prompt_version=STAGE1_PROMPT_VERSION,
                request_id=request_id,
            )
            span_handle.set_metrics(extraction_result.metrics)
    except AdapterCallFailedError as exc:
        telemetry.record_llm_metrics(exc.metrics)
        raise

    telemetry.record_llm_metrics(extraction_result.metrics)
    proposal = compile_ingestion_proposal(
        head_state.graph,
        extraction_result.parsed,
        UserResolutions(anchorPersonId=payload.anchorPersonId),
        base_snapshot_id=head_state.snapshotId,
    )
    metrics_summary = ExtractionMetricsSummary(
        requestId=extraction_result.metrics.requestId,
        promptVersion=extraction_result.metrics.promptVersion,
        model=extraction_result.metrics.model,
        latencyMs=extraction_result.metrics.latencyMs,
        promptTokens=extraction_result.metrics.promptTokens,
        completionTokens=extraction_result.metrics.completionTokens,
        retryTriggered=extraction_result.metrics.retryTriggered,
    )
    return proposal.model_copy(update={"metrics": metrics_summary})


@router.post(
    "/recompile",
    response_model=ProposalResponse,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def recompile_ingestion(
    payload: IngestionRecompileRequest,
    store: StoreDep,
) -> ProposalResponse:
    head_state = store.get_head_state()
    if payload.baseSnapshotId != head_state.snapshotId:
        raise AppError(
            "ERR_STALE_SNAPSHOT",
            "Tree changed while reviewing proposal; please re-extract.",
            409,
        )
    return compile_ingestion_proposal(
        head_state.graph,
        payload.extraction,
        payload.resolutions,
        base_snapshot_id=head_state.snapshotId,
    )


@router.post(
    "/apply",
    response_model=GraphMutationResponse,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def apply_ingestion(
    payload: IngestionApplyRequest,
    store: StoreDep,
    telemetry: TelemetryDep,
) -> GraphMutationResponse:
    head_state = store.get_head_state()
    if payload.baseSnapshotId != head_state.snapshotId:
        telemetry.record_proposal_outcome(
            ProposalOutcomeEvent(
                outcome="stale_rejected",
                requestId=payload.requestId,
                promptVersion=payload.promptVersion,
                claimedCount=len(payload.extraction.claims),
                materializedPersonCount=0,
                materializedUnionCount=0,
                ambiguityCount=0,
                quarantinedCount=0,
            )
        )
        raise AppError(
            "ERR_STALE_SNAPSHOT",
            "Tree changed while reviewing proposal; please re-extract.",
            409,
        )

    preflight_proposal, _ = compile_for_apply(
        head_state.graph,
        payload.extraction,
        payload.resolutions,
        base_snapshot_id=head_state.snapshotId,
    )
    if preflight_proposal.unresolvedAmbiguityCount > 0:
        raise AppError(
            "ERR_UNRESOLVED_AMBIGUITIES",
            "Resolve or skip all ambiguous kinship terms before applying.",
            422,
        )
    if not _has_material_changes(preflight_proposal):
        raise AppError(
            "ERR_VALIDATION_FAILED",
            "Select at least one person or relationship to apply, or reject the proposal.",
            422,
        )

    committed_proposal: ProposalResponse | None = None

    def _mutator(current_graph: FamilyGraph) -> MutationResult:
        nonlocal committed_proposal
        proposal, mutation_result = compile_for_apply(
            current_graph,
            payload.extraction,
            payload.resolutions,
            base_snapshot_id=payload.baseSnapshotId,
        )
        if proposal.unresolvedAmbiguityCount > 0:
            raise AppError(
                "ERR_UNRESOLVED_AMBIGUITIES",
                "Resolve or skip all ambiguous kinship terms before applying.",
                422,
            )
        if not _has_material_changes(proposal):
            raise AppError(
                "ERR_VALIDATION_FAILED",
                "Select at least one person or relationship to apply, or reject the proposal.",
                422,
            )
        committed_proposal = proposal
        return mutation_result

    try:
        response = store.run_mutation(
            "ingestion_apply",
            _mutator,
            expected_snapshot_id=payload.baseSnapshotId,
            request_id=payload.requestId,
            prompt_version=payload.promptVersion,
        )
    except AppError as exc:
        if exc.code == "ERR_STALE_SNAPSHOT":
            telemetry.record_proposal_outcome(
                ProposalOutcomeEvent(
                    outcome="stale_rejected",
                    requestId=payload.requestId,
                    promptVersion=payload.promptVersion,
                    claimedCount=len(payload.extraction.claims),
                    materializedPersonCount=0,
                    materializedUnionCount=0,
                    ambiguityCount=len(preflight_proposal.ambiguities),
                    quarantinedCount=len(preflight_proposal.quarantinedClaims),
                )
            )
        raise

    assert committed_proposal is not None
    diff = committed_proposal.diff
    telemetry.record_proposal_outcome(
        ProposalOutcomeEvent(
            outcome="approved",
            requestId=payload.requestId,
            promptVersion=payload.promptVersion,
            claimedCount=len(payload.extraction.claims),
            materializedPersonCount=(
                diff.newPeopleCount + diff.updatedPeopleCount + diff.reusedPlaceholderCount
            ),
            materializedUnionCount=diff.newUnionsCount + diff.updatedUnionsCount,
            ambiguityCount=len(committed_proposal.ambiguities),
            quarantinedCount=len(committed_proposal.quarantinedClaims),
        )
    )
    return response


@router.post(
    "/reject",
    response_model=IngestionRejectResponse,
    responses={
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def reject_ingestion(
    payload: IngestionRejectRequest,
    telemetry: TelemetryDep,
) -> IngestionRejectResponse:
    telemetry.record_proposal_outcome(
        ProposalOutcomeEvent(
            outcome="rejected",
            requestId=payload.requestId,
            promptVersion=payload.promptVersion,
            claimedCount=payload.claimedCount,
            materializedPersonCount=0,
            materializedUnionCount=0,
            ambiguityCount=payload.ambiguityCount,
            quarantinedCount=payload.quarantinedCount,
        )
    )
    return IngestionRejectResponse(recorded=True)
