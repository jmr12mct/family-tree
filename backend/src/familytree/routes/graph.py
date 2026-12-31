from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Response

from familytree.errors import ErrorResponse
from familytree.graph_engine import import_graph
from familytree.models import (
    FamilyGraph,
    GraphMutationResponse,
    GraphStateResponse,
    UndoRequest,
)
from familytree.observability import ProposalOutcomeEvent
from familytree.routes import StoreDep, TelemetryDep
from familytree.storage import PoppedSnapshotMetadata

router = APIRouter(prefix="/api/graph", tags=["graph"])


@router.get("", response_model=GraphStateResponse)
def get_graph(store: StoreDep) -> GraphStateResponse:
    return store.get_head_state()


@router.post(
    "/undo",
    response_model=GraphMutationResponse,
    responses={
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
    },
)
def undo_graph(
    store: StoreDep,
    telemetry: TelemetryDep,
    _payload: Annotated[UndoRequest | None, Body()] = None,
) -> GraphMutationResponse:
    def _record_if_ingestion_apply(meta: PoppedSnapshotMetadata) -> None:
        if meta.action_type == "ingestion_apply":
            telemetry.record_proposal_outcome(
                ProposalOutcomeEvent(
                    outcome="undone_after_apply",
                    requestId=meta.request_id,
                    promptVersion=meta.prompt_version,
                )
            )

    return store.undo(on_before_delete=_record_if_ingestion_apply)


@router.get("/export", response_model=FamilyGraph)
def export_graph(store: StoreDep) -> Response:
    graph = store.get_head_graph()
    return Response(
        content=graph.model_dump_json(indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="family-tree-export.json"',
        },
    )


@router.post(
    "/import",
    response_model=GraphMutationResponse,
    responses={
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def import_graph_endpoint(
    payload: FamilyGraph,
    store: StoreDep,
) -> GraphMutationResponse:
    return store.run_mutation("graph_import", lambda _head: import_graph(payload))
