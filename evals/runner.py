"""CLI runner for FamilyTree deterministic evals (replay, local Ollama, offline frontier baselines).

Privacy & Isolation Contract (ADR-003 §5, US-205):
- Cloud frontier modes (`gemini`, `claude`) strictly refuse any dataset path outside
  `evals/datasets/` (blocking `..` traversals, symlinks, and personal files before any
  SDK import or API call).
- All modes refuse any path under `data/personal/`.
- Uses the exact same `build_stage1_prompts` and `Stage1Extraction` contract as the live
  backend and grades 100% deterministically through `scorer.py`.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import importlib
import json
import os
import sys
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from familytree.config import (
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_KEEP_ALIVE,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_NUM_CTX,
    DEFAULT_OLLAMA_NUM_PREDICT,
    DEFAULT_OLLAMA_TIMEOUT_SECONDS,
    Settings,
)
from familytree.errors import sanitize_pydantic_errors
from familytree.ingestion.schemas import (
    STAGE1_PROMPT_VERSION,
    AnchorContext,
    Stage1Extraction,
    build_anchor_context,
    build_stage1_prompts,
)
from familytree.llm.adapter import AdapterCallFailedError
from familytree.llm.ollama_adapter import (
    OllamaAdapter,
    _format_compact_errors,
    _strip_reasoning_and_fences,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from scorer import (
    ALL_EVAL_SLICES,
    ALL_SECURITY_SLICES,
    GATE_EN_F1_MIN,
    GATE_HALLUCINATION_RATE_MAX,
    GATE_SCHEMA_VALIDITY_MIN,
    GATE_TANGLISH_F1_MIN,
    AnyEvalSlice,
    CasePrediction,
    DatasetScorecard,
    EvalCase,
    EvalDataset,
    compute_file_sha256,
    load_eval_dataset,
    score_dataset,
)

EvalMode = Literal["replay", "ollama", "gemini", "claude"]

EVALS_DIR: Path = Path(__file__).resolve().parent
EVALS_DATASETS_DIR: Path = EVALS_DIR / "datasets"
DEFAULT_FIXTURES_PATH: Path = EVALS_DIR / "fixtures" / "recorded_stage1_responses.json"
DEFAULT_GEMINI_MODEL: str = "gemini-4-hydrogen"
DEFAULT_CLAUDE_MODEL: str = "claude-sonnet-5-5"


class DatasetPathViolationError(ValueError):
    """Raised when a dataset path violates synthetic-only eval boundaries."""


class RecordedFixtureEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caseId: str = Field(min_length=1)
    attempt1Raw: str | None = None
    attempt2Raw: str | None = None
    latencyMs: float | None = Field(default=None, ge=0.0)
    promptTokens: int | None = Field(default=None, ge=0)
    completionTokens: int | None = Field(default=None, ge=0)


class RecordedFixtureFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schemaVersion: Literal[1] = 1
    modelLabel: str = Field(min_length=1)
    promptVersion: str = Field(min_length=1)
    promptSha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    entries: list[RecordedFixtureEntry] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_unique_case_ids(self) -> RecordedFixtureFile:
        seen: set[str] = set()
        for entry in self.entries:
            if entry.caseId in seen:
                raise ValueError(f"Duplicate caseId in recorded fixtures: {entry.caseId!r}")
            seen.add(entry.caseId)
        return self


def _reject_personal_data_path(path: Path) -> Path:
    resolved_path = path.resolve()
    lower_parts = [part.lower() for part in resolved_path.parts]
    for idx in range(len(lower_parts) - 1):
        if lower_parts[idx] == "data" and lower_parts[idx + 1] == "personal":
            raise DatasetPathViolationError(
                "Refusing to read any file under data/personal/."
            )
    return resolved_path


def _log_provider_error(provider: str, case_id: str, exc: Exception) -> None:
    """Emit a PII-safe diagnostic line (exception class + numeric status only)."""
    status = getattr(exc, "status_code", None)
    status_part = f", status={status}" if isinstance(status, int) else ""
    print(
        f"[EVAL WARN] {case_id}: {provider} call failed ({type(exc).__name__}{status_part})",
        file=sys.stderr,
    )


def validate_dataset_path(
    dataset_path: Path,
    *,
    mode: EvalMode,
    allowed_datasets_dir: Path = EVALS_DATASETS_DIR,
) -> Path:
    """Resolve and enforce dataset path boundaries before any file read or API call."""
    resolved_allowed = allowed_datasets_dir.resolve()
    resolved_path = _reject_personal_data_path(dataset_path)

    if resolved_path.suffix.lower() != ".json":
        raise DatasetPathViolationError(
            "Eval datasets must be synthetic .json files."
        )

    if mode in ("gemini", "claude"):
        if not resolved_path.is_relative_to(resolved_allowed):
            raise DatasetPathViolationError(
                f"Cloud frontier mode '{mode}' strictly refuses dataset paths outside "
                f"evals/datasets/ (got '{dataset_path}')."
            )

    if not resolved_path.is_file():
        raise FileNotFoundError(f"Eval dataset file not found: {dataset_path}")

    return resolved_path


def _sanitize_schema_for_gemini(schema: dict[str, Any]) -> dict[str, Any]:
    """Remove array length bounds that Gemini structured output rejects while preserving shape.

    Per Google GenAI structured-output docs, large maxItems/minItems on nested arrays can trigger
    400 INVALID_ARGUMENT, whereas additionalProperties: false is supported and enforces strictness.
    """
    cleaned = copy.deepcopy(schema)

    def _walk(node: Any, *, in_properties: bool = False) -> None:
        if isinstance(node, dict):
            if not in_properties:
                node.pop("maxItems", None)
                node.pop("minItems", None)
            for k, value in node.items():
                _walk(value, in_properties=(k == "properties" and not in_properties))
        elif isinstance(node, list):
            for item in node:
                _walk(item, in_properties=False)

    _walk(cleaned)
    return cleaned


def _parse_stage1_raw(raw_text: str) -> tuple[Stage1Extraction | None, str]:
    cleaned = _strip_reasoning_and_fences(raw_text)
    try:
        return Stage1Extraction.model_validate_json(cleaned), ""
    except ValidationError as exc:
        _, _, details = sanitize_pydantic_errors(exc.errors())
        return None, _format_compact_errors(details)


def run_replay_predictions(
    dataset: EvalDataset,
    fixtures_path: Path,
) -> tuple[str, list[CasePrediction]]:
    raw = json.loads(fixtures_path.read_text(encoding="utf-8"))
    fixture_file = RecordedFixtureFile.model_validate(raw)
    by_case_id = {entry.caseId: entry for entry in fixture_file.entries}

    predictions: list[CasePrediction] = []
    for case in dataset.cases:
        entry = by_case_id.get(case.caseId)
        if entry is None:
            predictions.append(
                CasePrediction(
                    caseId=case.caseId,
                    extraction=None,
                    schemaValidPostRetry=False,
                    errorType="missing_fixture",
                )
            )
            continue

        parsed1: Stage1Extraction | None = None
        if entry.attempt1Raw is not None:
            parsed1, _ = _parse_stage1_raw(entry.attempt1Raw)
        if parsed1 is not None:
            predictions.append(
                CasePrediction(
                    caseId=case.caseId,
                    extraction=parsed1,
                    schemaValidPostRetry=True,
                    retryTriggered=False,
                    latencyMs=entry.latencyMs,
                    promptTokens=entry.promptTokens,
                    completionTokens=entry.completionTokens,
                    errorType="none",
                )
            )
            continue

        # Attempt 2 (recorded retry)
        parsed2: Stage1Extraction | None = None
        if entry.attempt2Raw is not None:
            parsed2, _ = _parse_stage1_raw(entry.attempt2Raw)
        if parsed2 is not None:
            predictions.append(
                CasePrediction(
                    caseId=case.caseId,
                    extraction=parsed2,
                    schemaValidPostRetry=True,
                    retryTriggered=True,
                    latencyMs=entry.latencyMs,
                    promptTokens=entry.promptTokens,
                    completionTokens=entry.completionTokens,
                    errorType="none",
                )
            )
        else:
            predictions.append(
                CasePrediction(
                    caseId=case.caseId,
                    extraction=None,
                    schemaValidPostRetry=False,
                    retryTriggered=True,
                    latencyMs=entry.latencyMs,
                    promptTokens=entry.promptTokens,
                    completionTokens=entry.completionTokens,
                    errorType="schema_validation",
                )
            )

    return fixture_file.modelLabel, predictions


def _validate_max_tokens(max_tokens: int | None) -> None:
    if max_tokens is not None and (isinstance(max_tokens, bool) or max_tokens < 1):
        raise ValueError("--max-tokens must be an integer >= 1.")


def _add_and_check_token_budget(
    cumulative_tokens: int,
    prediction: CasePrediction,
    *,
    max_tokens: int | None,
    mode: EvalMode,
    cases_completed: int,
) -> int:
    total = (
        cumulative_tokens
        + (prediction.promptTokens or 0)
        + (prediction.completionTokens or 0)
    )
    if max_tokens is not None and total > max_tokens:
        raise RuntimeError(
            f"Token budget exceeded in '{mode}' mode after {cases_completed} case(s): "
            f"{total} > --max-tokens {max_tokens}."
        )
    return total


def _build_case_prompts(case: EvalCase) -> tuple[str, str]:
    anchor_context: AnchorContext | None = None
    if case.existingGraph is not None and case.anchorPersonId is not None:
        anchor_context = build_anchor_context(case.existingGraph, case.anchorPersonId)
    return build_stage1_prompts(
        case.noteText,
        case.anchorSummary,
        anchor_context=anchor_context,
    )


async def _run_ollama_predictions_async(
    dataset: EvalDataset,
    *,
    model: str,
    ollama_base_url: str,
    num_ctx: int,
    num_predict: int,
    timeout_seconds: int,
    keep_alive: str,
    max_tokens: int | None = None,
    initial_tokens: int = 0,
) -> tuple[list[CasePrediction], bool | None, int | None, int | None]:
    _validate_max_tokens(max_tokens)
    settings = Settings(
        ollama_base_url=ollama_base_url,
        ollama_model=model,
        ollama_num_ctx=num_ctx,
        ollama_num_predict=num_predict,
        ollama_timeout_seconds=timeout_seconds,
        ollama_keep_alive=keep_alive,
    )
    adapter = OllamaAdapter(settings)
    pre_status = await adapter.check_status()
    if not pre_status.ollamaReachable:
        raise RuntimeError(
            f"Local Ollama is not reachable at {ollama_base_url}. Start Ollama before running."
        )
    if not pre_status.modelAvailable:
        raise RuntimeError(
            f"Model '{model}' is not pulled in local Ollama. Run: ollama pull {model}"
        )

    predictions: list[CasePrediction] = []
    vram_fully_resident: bool | None = pre_status.vramFullyResident
    vram_size_bytes: int | None = pre_status.sizeBytes
    vram_resident_bytes: int | None = pre_status.sizeVramBytes
    cumulative_tokens = initial_tokens

    for idx, case in enumerate(dataset.cases):
        system_prompt, user_prompt = _build_case_prompts(case)
        try:
            result = await adapter.extract_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=Stage1Extraction,
                prompt_version=STAGE1_PROMPT_VERSION,
            )
            pred = CasePrediction(
                caseId=case.caseId,
                extraction=result.parsed,
                schemaValidPostRetry=True,
                retryTriggered=result.metrics.retryTriggered,
                latencyMs=result.metrics.latencyMs,
                promptTokens=result.metrics.promptTokens,
                completionTokens=result.metrics.completionTokens,
                errorType="none",
                requestId=result.metrics.requestId,
            )
        except AdapterCallFailedError as exc:
            pred = CasePrediction(
                caseId=case.caseId,
                extraction=None,
                schemaValidPostRetry=False,
                retryTriggered=exc.metrics.retryTriggered,
                latencyMs=exc.metrics.latencyMs,
                promptTokens=exc.metrics.promptTokens,
                completionTokens=exc.metrics.completionTokens,
                errorType=exc.metrics.errorType,
                requestId=exc.metrics.requestId,
            )
        predictions.append(pred)
        cumulative_tokens = _add_and_check_token_budget(
            cumulative_tokens,
            pred,
            max_tokens=max_tokens,
            mode="ollama",
            cases_completed=idx + 1,
        )

        if idx == 0 or idx == len(dataset.cases) - 1:
            ps_status = await adapter.check_status()
            if ps_status.modelLoaded:
                if vram_fully_resident is False:
                    if ps_status.vramFullyResident is False:
                        vram_size_bytes = ps_status.sizeBytes
                        vram_resident_bytes = ps_status.sizeVramBytes
                else:
                    vram_fully_resident = ps_status.vramFullyResident
                    vram_size_bytes = ps_status.sizeBytes
                    vram_resident_bytes = ps_status.sizeVramBytes

    return predictions, vram_fully_resident, vram_size_bytes, vram_resident_bytes


def _extract_gemini_case(
    client: Any,
    *,
    model: str,
    case: EvalCase,
    gemini_schema: dict[str, Any],
) -> CasePrediction:
    system_prompt, user_prompt = _build_case_prompts(case)
    start = time.perf_counter()
    prompt_tokens = 0
    completion_tokens = 0
    has_prompt = False
    has_completion = False

    def _call(prompt_text: str) -> str:
        nonlocal prompt_tokens, completion_tokens, has_prompt, has_completion
        interaction = client.interactions.create(
            model=model,
            system_instruction=system_prompt,
            input=prompt_text,
            store=False,
            generation_config={"thinking_level": "low", "max_output_tokens": 8192},
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": gemini_schema,
            },
        )
        usage = getattr(interaction, "usage", None)
        if usage is not None:
            in_tok = getattr(usage, "total_input_tokens", None)
            out_tok = getattr(usage, "total_output_tokens", None)
            if isinstance(in_tok, int) and not isinstance(in_tok, bool):
                prompt_tokens += in_tok
                has_prompt = True
            if isinstance(out_tok, int) and not isinstance(out_tok, bool):
                completion_tokens += out_tok
                has_completion = True
        return getattr(interaction, "output_text", None) or ""

    try:
        raw1 = _call(user_prompt)
    except Exception as exc:
        _log_provider_error("gemini", case.caseId, exc)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return CasePrediction(
            caseId=case.caseId,
            extraction=None,
            schemaValidPostRetry=False,
            retryTriggered=False,
            latencyMs=latency_ms,
            promptTokens=prompt_tokens if has_prompt else None,
            completionTokens=completion_tokens if has_completion else None,
            errorType="provider_error",
        )

    parsed1, err1 = _parse_stage1_raw(raw1)
    if parsed1 is not None:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return CasePrediction(
            caseId=case.caseId,
            extraction=parsed1,
            schemaValidPostRetry=True,
            retryTriggered=False,
            latencyMs=latency_ms,
            promptTokens=prompt_tokens if has_prompt else None,
            completionTokens=completion_tokens if has_completion else None,
            errorType="none",
        )

    retry_prompt = (
        f"{user_prompt}\n\n"
        "Your previous JSON output failed schema validation with these structural errors: "
        f"{err1}. Return ONLY a single valid JSON object matching the schema."
    )
    try:
        raw2 = _call(retry_prompt)
    except Exception as exc:
        _log_provider_error("gemini", case.caseId, exc)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return CasePrediction(
            caseId=case.caseId,
            extraction=None,
            schemaValidPostRetry=False,
            retryTriggered=True,
            latencyMs=latency_ms,
            promptTokens=prompt_tokens if has_prompt else None,
            completionTokens=completion_tokens if has_completion else None,
            errorType="provider_error",
        )

    parsed2, _ = _parse_stage1_raw(raw2)
    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return CasePrediction(
        caseId=case.caseId,
        extraction=parsed2,
        schemaValidPostRetry=parsed2 is not None,
        retryTriggered=True,
        latencyMs=latency_ms,
        promptTokens=prompt_tokens if has_prompt else None,
        completionTokens=completion_tokens if has_completion else None,
        errorType="none" if parsed2 is not None else "schema_validation",
    )


def run_gemini_predictions(
    dataset: EvalDataset,
    *,
    model: str = DEFAULT_GEMINI_MODEL,
    client: Any | None = None,
    max_tokens: int | None = None,
) -> list[CasePrediction]:
    _validate_max_tokens(max_tokens)
    if client is None:
        if not os.getenv("GEMINI_API_KEY"):
            raise RuntimeError(
                "GEMINI_API_KEY environment variable is required for --mode gemini."
            )
        try:
            genai_mod = importlib.import_module("google.genai")
        except ImportError as exc:
            raise RuntimeError(
                "google-genai is not installed. Run: uv sync --project evals --extra baselines"
            ) from exc
        client = genai_mod.Client()

    gemini_schema = _sanitize_schema_for_gemini(Stage1Extraction.model_json_schema())
    predictions: list[CasePrediction] = []
    cumulative_tokens = 0
    for idx, case in enumerate(dataset.cases):
        pred = _extract_gemini_case(
            client, model=model, case=case, gemini_schema=gemini_schema
        )
        predictions.append(pred)
        cumulative_tokens = _add_and_check_token_budget(
            cumulative_tokens,
            pred,
            max_tokens=max_tokens,
            mode="gemini",
            cases_completed=idx + 1,
        )
    return predictions


def _extract_claude_case(
    client: Any,
    *,
    model: str,
    case: EvalCase,
) -> CasePrediction:
    system_prompt, user_prompt = _build_case_prompts(case)
    schema_hint = json.dumps(Stage1Extraction.model_json_schema(), separators=(",", ":"))
    full_system = (
        f"{system_prompt}\n\n"
        "JSON Schema (strict; return ONLY a single valid JSON object with no markdown fences):\n"
        f"{schema_hint}"
    )
    start = time.perf_counter()
    prompt_tokens = 0
    completion_tokens = 0
    has_prompt = False
    has_completion = False

    def _call(messages: list[dict[str, str]]) -> str:
        nonlocal prompt_tokens, completion_tokens, has_prompt, has_completion
        response = client.messages.create(
            model=model,
            max_tokens=4096,
            system=full_system,
            messages=messages,
        )
        usage = getattr(response, "usage", None)
        if usage is not None:
            in_tok = getattr(usage, "input_tokens", None)
            out_tok = getattr(usage, "output_tokens", None)
            if isinstance(in_tok, int) and not isinstance(in_tok, bool):
                prompt_tokens += in_tok
                has_prompt = True
            if isinstance(out_tok, int) and not isinstance(out_tok, bool):
                completion_tokens += out_tok
                has_completion = True
        blocks = getattr(response, "content", None) or []
        parts = [getattr(b, "text", "") for b in blocks if getattr(b, "type", "") == "text"]
        return "\n".join(parts)

    try:
        raw1 = _call([{"role": "user", "content": user_prompt}])
    except Exception as exc:
        _log_provider_error("claude", case.caseId, exc)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return CasePrediction(
            caseId=case.caseId,
            extraction=None,
            schemaValidPostRetry=False,
            retryTriggered=False,
            latencyMs=latency_ms,
            promptTokens=prompt_tokens if has_prompt else None,
            completionTokens=completion_tokens if has_completion else None,
            errorType="provider_error",
        )

    parsed1, err1 = _parse_stage1_raw(raw1)
    if parsed1 is not None:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return CasePrediction(
            caseId=case.caseId,
            extraction=parsed1,
            schemaValidPostRetry=True,
            retryTriggered=False,
            latencyMs=latency_ms,
            promptTokens=prompt_tokens if has_prompt else None,
            completionTokens=completion_tokens if has_completion else None,
            errorType="none",
        )

    try:
        raw2 = _call(
            [
                {"role": "user", "content": user_prompt},
                {"role": "assistant", "content": raw1.strip() or "{}"},
                {
                    "role": "user",
                    "content": (
                        "Your previous JSON output failed schema validation with these "
                        f"structural errors: {err1}. Return ONLY a single valid JSON object "
                        "matching the schema."
                    ),
                },
            ]
        )
    except Exception as exc:
        _log_provider_error("claude", case.caseId, exc)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return CasePrediction(
            caseId=case.caseId,
            extraction=None,
            schemaValidPostRetry=False,
            retryTriggered=True,
            latencyMs=latency_ms,
            promptTokens=prompt_tokens if has_prompt else None,
            completionTokens=completion_tokens if has_completion else None,
            errorType="provider_error",
        )

    parsed2, _ = _parse_stage1_raw(raw2)
    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return CasePrediction(
        caseId=case.caseId,
        extraction=parsed2,
        schemaValidPostRetry=parsed2 is not None,
        retryTriggered=True,
        latencyMs=latency_ms,
        promptTokens=prompt_tokens if has_prompt else None,
        completionTokens=completion_tokens if has_completion else None,
        errorType="none" if parsed2 is not None else "schema_validation",
    )


def run_claude_predictions(
    dataset: EvalDataset,
    *,
    model: str = DEFAULT_CLAUDE_MODEL,
    client: Any | None = None,
    max_tokens: int | None = None,
) -> list[CasePrediction]:
    _validate_max_tokens(max_tokens)
    if client is None:
        if not os.getenv("ANTHROPIC_API_KEY"):
            raise RuntimeError(
                "ANTHROPIC_API_KEY environment variable is required for --mode claude."
            )
        try:
            anthropic_mod = importlib.import_module("anthropic")
        except ImportError as exc:
            raise RuntimeError(
                "anthropic is not installed. Run: uv sync --project evals --extra baselines"
            ) from exc
        client = anthropic_mod.Anthropic()

    predictions: list[CasePrediction] = []
    cumulative_tokens = 0
    for idx, case in enumerate(dataset.cases):
        pred = _extract_claude_case(client, model=model, case=case)
        predictions.append(pred)
        cumulative_tokens = _add_and_check_token_budget(
            cumulative_tokens,
            pred,
            max_tokens=max_tokens,
            mode="claude",
            cases_completed=idx + 1,
        )
    return predictions


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value * 100:.1f}%"


def _fmt_f1(value: float) -> str:
    return f"{value:.3f}"


def _fmt_ms(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value:.0f} ms"


def _fmt_vram(sc: DatasetScorecard) -> str:
    if sc.vramSizeBytes is None or sc.vramResidentBytes is None:
        return "N/A"
    size_gb = sc.vramSizeBytes / (1024**3)
    vram_gb = sc.vramResidentBytes / (1024**3)
    flag = "100% VRAM" if sc.vramFullyResident else "OFFLOAD"
    return f"{vram_gb:.2f}/{size_gb:.2f} GiB ({flag})"


def render_markdown_scorecard(
    scorecards: Sequence[DatasetScorecard],
    *,
    title: str = "Milestone 2 Deterministic Evaluation Scorecard",
    hardware_note: str | None = None,
    extra_notes: Sequence[str] | None = None,
) -> str:
    if not scorecards:
        raise ValueError("At least one DatasetScorecard is required to render a report.")

    primary = scorecards[0]
    for sc in scorecards[1:]:
        if sc.datasetSplit != primary.datasetSplit or sc.datasetSha256 != primary.datasetSha256:
            raise ValueError(
                "Cannot merge scorecards evaluated on different datasets "
                f"({primary.datasetSplit}/{primary.datasetSha256[:12]} vs "
                f"{sc.datasetSplit}/{sc.datasetSha256[:12]})."
            )
    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    en_count = primary.byLanguage["en"].caseCount
    ta_count = primary.byLanguage["tanglish"].caseCount
    lines: list[str] = [
        f"# {title}",
        "",
        f"- **Generated:** `{generated_at}`",
        (
            f"- **Dataset Split:** `{primary.datasetSplit}` "
            f"(`{primary.overall.caseCount}` synthetic cases; "
            f"`{en_count}` EN / `{ta_count}` Tanglish)"
        ),
        f"- **Dataset SHA-256:** `{primary.datasetSha256}`",
        f"- **Prompt Version:** `{primary.promptVersion}` (`{primary.promptSha256[:12]}`)",
        "- **Grading Method:** 100% deterministic Python (`evals/scorer.py`, zero LLM-as-a-Judge)",
    ]
    if hardware_note:
        lines.append(f"- **Hardware / Runtime:** {hardware_note}")

    summary_header = (
        "| Model | Mode | Valid JSON (Post-Retry) | Retry Rate | EN Entity F1 | EN Claim F1 | "
        "Tanglish Entity F1 | Tanglish Claim F1 | Combined F1 | Halluc. Rate | "
        "Median / p95 Latency | VRAM Residency | PRD Gates |"
    )
    lines.extend(
        [
            "",
            "## 1. Model Comparison Summary & PRD Release Gates",
            "",
            (
                f"PRD §9 held-out gates: Schema Validity `= {GATE_SCHEMA_VALIDITY_MIN * 100:.0f}%`,"
                f" English Claim F1 `>= {GATE_EN_F1_MIN:.2f}`,"
                f" Tanglish Claim F1 `>= {GATE_TANGLISH_F1_MIN:.2f}`,"
                f" Hallucinated-Edge Rate `<= {GATE_HALLUCINATION_RATE_MAX * 100:.0f}%`,"
                " No-Op Hallucinations `= 0`."
            ),
            *(
                [
                    "Zero-Injection Gate: `100%` pass rate required ("
                    + ", ".join(
                        f"`{sc.modelLabel}`: {_fmt_pct(sc.gates.zeroInjectionPassRate)}"
                        for sc in scorecards
                    )
                    + ")."
                ]
                if primary.datasetSplit == "security"
                else []
            ),
            "",
            summary_header,
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|",
        ]
    )

    for sc in scorecards:
        en = sc.byLanguage["en"]
        ta = sc.byLanguage["tanglish"]
        gate_badge = "**PASS**" if sc.gates.allGatesPassed else "**FAIL**"
        lat_str = f"{_fmt_ms(sc.medianLatencyMs)} / {_fmt_ms(sc.p95LatencyMs)}"
        halluc_str = (
            f"{_fmt_pct(sc.overall.hallucinatedEdgeRate)} "
            f"({sc.overall.ungroundedHallucinatedEdges}/{sc.overall.predictedClaimCount})"
        )
        lines.append(
            f"| `{sc.modelLabel}` | `{sc.mode}` | {_fmt_pct(sc.overall.schemaValidityRate)} "
            f"({sc.overall.schemaValidCount}/{sc.overall.caseCount}) | {_fmt_pct(sc.retryRate)} | "
            f"{_fmt_f1(en.entityF1)} | {_fmt_f1(en.claimF1)} | {_fmt_f1(ta.entityF1)} | "
            f"{_fmt_f1(ta.claimF1)} | {_fmt_f1(sc.overall.stage1CombinedF1)} | "
            f"{halluc_str} | {lat_str} | {_fmt_vram(sc)} | {gate_badge} |"
        )

    stage2_header = (
        "| Model | Compiled | Ambiguity Recall | Initial Conflict Recall | Fuzzy Match Recall | "
        "Overwrite Flag Recall | Quarantined Claim Recall | Quarantine Warning Recall | "
        "Placeholder Reuse | Unmapped Terms | Union & Guard Checks | No-Op Zero Changes |"
    )
    lines.extend(
        [
            "",
            "## 2. Stage 2 Deterministic Compiler Checks",
            "",
            stage2_header,
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )

    for sc in scorecards:
        s2 = sc.stage2
        amb_s = f"{_fmt_pct(s2.ambiguityRecall)} ({s2.ambiguityHits}/{s2.ambiguityExpected})"
        ic_s = (
            f"{_fmt_pct(s2.initialConflictRecall)} "
            f"({s2.initialConflictHits}/{s2.initialConflictExpected})"
        )
        fm_s = f"{_fmt_pct(s2.fuzzyMatchRecall)} ({s2.fuzzyMatchHits}/{s2.fuzzyMatchExpected})"
        fo_s = (
            f"{_fmt_pct(s2.fieldOverwriteRecall)} "
            f"({s2.fieldOverwriteHits}/{s2.fieldOverwriteExpected})"
        )
        qc_s = (
            f"{_fmt_pct(s2.quarantinedClaimRecall)} "
            f"({s2.quarantinedClaimHits}/{s2.quarantinedClaimExpected})"
        )
        qw_s = (
            f"{_fmt_pct(s2.quarantineWarningRecall)} "
            f"({s2.quarantineWarningHits}/{s2.quarantineWarningExpected})"
        )
        pr_s = (
            f"{_fmt_pct(s2.placeholderReuseRecall)} "
            f"({s2.placeholderReuseHits}/{s2.placeholderReuseExpected})"
        )
        ut_s = (
            f"{_fmt_pct(s2.unmappedTermRecall)} "
            f"({s2.unmappedTermHits}/{s2.unmappedTermExpected})"
        )
        us_s = (
            f"{_fmt_pct(s2.unionShapePassRate)} "
            f"({s2.unionShapeChecksPassed}/{s2.unionShapeChecksExpected})"
        )
        noop_s = f"{_fmt_pct(s2.noopPassRate)} ({s2.noopPassedCount}/{s2.noopCases})"
        lines.append(
            f"| `{sc.modelLabel}` | {s2.compiledCount}/{s2.totalValidExtractions} | "
            f"{amb_s} | {ic_s} | {fm_s} | {fo_s} | {qc_s} | {qw_s} | {pr_s} | {ut_s} | {us_s} | "
            f"{noop_s} |"
        )

    attr_header = (
        "| Model | Gender | Living/Deceased | 1B Place Routing | Dates | Aliases | "
        "Union Type/Status | Birth Order |"
    )
    lines.extend(
        [
            "",
            "## 3. Attribute & Metadata Accuracy (Non-Gating M2.1 Diagnostics)",
            "",
            attr_header,
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for sc in scorecards:
        a = sc.attributes
        g_s = f"{_fmt_pct(a.genderAccuracy)} ({a.genderCorrect}/{a.genderExpected})"
        lv_s = f"{_fmt_pct(a.isLivingAccuracy)} ({a.isLivingCorrect}/{a.isLivingExpected})"
        pl_s = (
            f"{_fmt_pct(a.placeRoutingAccuracy)} "
            f"({a.placeRoutingCorrect}/{a.placeRoutingExpected})"
        )
        dt_s = f"{_fmt_pct(a.dateAccuracy)} ({a.datesCorrect}/{a.datesExpected})"
        al_s = f"{_fmt_pct(a.aliasRecall)} ({a.aliasesHits}/{a.aliasesExpected})"
        um_s = f"{_fmt_pct(a.unionMetaAccuracy)} ({a.unionMetaCorrect}/{a.unionMetaExpected})"
        bo_s = f"{_fmt_pct(a.birthOrderAccuracy)} ({a.birthOrderCorrect}/{a.birthOrderExpected})"
        lines.append(
            f"| `{sc.modelLabel}` | {g_s} | {lv_s} | {pl_s} | {dt_s} | {al_s} | {um_s} | {bo_s} |"
        )

    lines.extend(
        [
            "",
            "## 4. Per-Slice Breakdown (Claim F1 / Entity F1 / Hallucinations)",
            "",
        ]
    )
    header_cols = ["Slice", "Cases"] + [f"`{sc.modelLabel}`" for sc in scorecards]
    lines.append("| " + " | ".join(header_cols) + " |")
    lines.append("|---|---:" + "|---" * len(scorecards) + "|")
    target_slices: tuple[AnyEvalSlice, ...] = (
        ALL_SECURITY_SLICES if primary.datasetSplit == "security" else ALL_EVAL_SLICES
    )
    for sl in target_slices:
        row = [f"`{sl}`", str(primary.bySlice[sl].caseCount)]
        for sc in scorecards:
            b = sc.bySlice[sl]
            cell = (
                f"C:{_fmt_f1(b.claimF1)} / E:{_fmt_f1(b.entityF1)} / "
                f"H:{b.ungroundedHallucinatedEdges}"
            )
            row.append(cell)
        lines.append("| " + " | ".join(row) + " |")

    if extra_notes:
        lines.extend(["", "## 5. Benchmark Notes & Model Selection", ""])
        for note in extra_notes:
            lines.append(f"- {note}")

    lines.append("")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run deterministic FamilyTree Milestone 2 evaluations."
    )
    parser.add_argument(
        "--mode",
        choices=("replay", "ollama", "gemini", "claude"),
        default="replay",
        help="Execution mode (default: replay).",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=EVALS_DATASETS_DIR / "test.json",
        help="Path to synthetic .json eval dataset.",
    )
    parser.add_argument(
        "--fixtures",
        type=Path,
        default=DEFAULT_FIXTURES_PATH,
        help="Recorded Stage 1 fixture JSON path for --mode replay.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Model tag for ollama/gemini/claude modes (comma-separated allowed for ollama).",
    )
    parser.add_argument(
        "--ollama-url",
        default=os.getenv("FAMILYTREE_OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL),
        help="Loopback Ollama base URL.",
    )
    parser.add_argument("--num-ctx", type=int, default=DEFAULT_OLLAMA_NUM_CTX)
    parser.add_argument("--num-predict", type=int, default=DEFAULT_OLLAMA_NUM_PREDICT)
    parser.add_argument("--timeout", type=int, default=DEFAULT_OLLAMA_TIMEOUT_SECONDS)
    parser.add_argument("--keep-alive", default=DEFAULT_OLLAMA_KEEP_ALIVE)
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=None,
        help="Optional cumulative prompt+completion token cap across cases (>= 1).",
    )
    parser.add_argument(
        "--report-out",
        type=Path,
        default=None,
        help="Optional path to write Markdown scorecard.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to write JSON scorecard output.",
    )
    parser.add_argument(
        "--title",
        default="Milestone 2 Deterministic Evaluation Scorecard",
        help="Markdown scorecard H1 title.",
    )
    parser.add_argument(
        "--hardware-note",
        default=None,
        help="Optional hardware/runtime description included in Markdown report.",
    )
    parser.add_argument(
        "--extra-note",
        action="append",
        default=None,
        help="Optional bullet note appended to Markdown report (repeatable).",
    )
    parser.add_argument(
        "--merge-json",
        nargs="+",
        type=Path,
        default=None,
        help="Merge previously saved JSON scorecards into a single Markdown report.",
    )
    parser.add_argument(
        "--fail-on-gates",
        action="store_true",
        help="Exit non-zero if any PRD release gate fails.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    mode: EvalMode = args.mode

    if args.merge_json:
        try:
            safe_report_out = (
                _reject_personal_data_path(args.report_out)
                if args.report_out is not None
                else None
            )
            merged_cards: list[DatasetScorecard] = []
            for json_file in args.merge_json:
                safe_json = _reject_personal_data_path(json_file)
                if not safe_json.is_file():
                    raise FileNotFoundError(f"Scorecard JSON file not found: {json_file}")
                raw_items = json.loads(safe_json.read_text(encoding="utf-8"))
                if isinstance(raw_items, list):
                    merged_cards.extend(
                        DatasetScorecard.model_validate(item) for item in raw_items
                    )
                else:
                    merged_cards.append(DatasetScorecard.model_validate(raw_items))
            markdown = render_markdown_scorecard(
                merged_cards,
                title=args.title,
                hardware_note=args.hardware_note,
                extra_notes=args.extra_note,
            )
        except (DatasetPathViolationError, FileNotFoundError, ValueError) as exc:
            print(f"[EVAL ERROR] {exc}", file=sys.stderr)
            return 2
        if safe_report_out is not None:
            safe_report_out.parent.mkdir(parents=True, exist_ok=True)
            safe_report_out.write_text(markdown, encoding="utf-8")
        else:
            print(markdown)
        if args.fail_on_gates and any(not sc.gates.allGatesPassed for sc in merged_cards):
            return 1
        return 0

    try:
        _validate_max_tokens(args.max_tokens)
        dataset_path = validate_dataset_path(args.dataset, mode=mode)
        fixtures_path = (
            _reject_personal_data_path(args.fixtures) if mode == "replay" else args.fixtures
        )
        safe_report_out = (
            _reject_personal_data_path(args.report_out) if args.report_out is not None else None
        )
        safe_json_out = (
            _reject_personal_data_path(args.json_out) if args.json_out is not None else None
        )
        if mode == "replay" and not fixtures_path.is_file():
            raise FileNotFoundError(f"Recorded fixtures file not found: {args.fixtures}")
        dataset = load_eval_dataset(dataset_path)
    except (DatasetPathViolationError, FileNotFoundError, ValueError) as exc:
        print(f"[EVAL ERROR] {exc}", file=sys.stderr)
        return 2

    dataset_sha = compute_file_sha256(dataset_path)
    scorecards: list[DatasetScorecard] = []

    try:
        if mode == "replay":
            model_label, preds = run_replay_predictions(dataset, fixtures_path)
            scorecards.append(
                score_dataset(
                    dataset,
                    preds,
                    dataset_sha256=dataset_sha,
                    model_label=model_label,
                    mode="replay",
                )
            )
        elif mode == "ollama":
            raw_models = args.model or os.getenv("FAMILYTREE_OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
            model_tags = [m.strip() for m in raw_models.split(",") if m.strip()]
            if not model_tags:
                raise RuntimeError("At least one non-empty Ollama model tag is required.")
            used_tokens = 0
            for tag in model_tags:
                preds, vram_ok, vram_size, vram_res = asyncio.run(
                    _run_ollama_predictions_async(
                        dataset,
                        model=tag,
                        ollama_base_url=args.ollama_url,
                        num_ctx=args.num_ctx,
                        num_predict=args.num_predict,
                        timeout_seconds=args.timeout,
                        keep_alive=args.keep_alive,
                        max_tokens=args.max_tokens,
                        initial_tokens=used_tokens,
                    )
                )
                used_tokens += sum(
                    (p.promptTokens or 0) + (p.completionTokens or 0) for p in preds
                )
                scorecards.append(
                    score_dataset(
                        dataset,
                        preds,
                        dataset_sha256=dataset_sha,
                        model_label=tag,
                        mode="ollama",
                        vram_fully_resident=vram_ok,
                        vram_size_bytes=vram_size,
                        vram_resident_bytes=vram_res,
                    )
                )
        elif mode == "gemini":
            model_name = (
                DEFAULT_GEMINI_MODEL if args.model is None else args.model.strip()
            )
            if not model_name:
                raise RuntimeError("A non-empty Gemini model name is required.")
            preds = run_gemini_predictions(
                dataset, model=model_name, max_tokens=args.max_tokens
            )
            scorecards.append(
                score_dataset(
                    dataset,
                    preds,
                    dataset_sha256=dataset_sha,
                    model_label=model_name,
                    mode="gemini",
                )
            )
        elif mode == "claude":
            model_name = (
                DEFAULT_CLAUDE_MODEL if args.model is None else args.model.strip()
            )
            if not model_name:
                raise RuntimeError("A non-empty Claude model name is required.")
            preds = run_claude_predictions(
                dataset, model=model_name, max_tokens=args.max_tokens
            )
            scorecards.append(
                score_dataset(
                    dataset,
                    preds,
                    dataset_sha256=dataset_sha,
                    model_label=model_name,
                    mode="claude",
                )
            )
    except (RuntimeError, ValueError) as exc:
        print(f"[EVAL ERROR] {exc}", file=sys.stderr)
        return 2

    markdown = render_markdown_scorecard(
        scorecards,
        title=args.title,
        hardware_note=args.hardware_note,
        extra_notes=args.extra_note,
    )
    if safe_report_out is not None:
        safe_report_out.parent.mkdir(parents=True, exist_ok=True)
        safe_report_out.write_text(markdown, encoding="utf-8")

    if safe_json_out is not None:
        safe_json_out.parent.mkdir(parents=True, exist_ok=True)
        payload = [sc.model_dump(mode="json") for sc in scorecards]
        safe_json_out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    for sc in scorecards:
        en = sc.byLanguage["en"]
        ta = sc.byLanguage["tanglish"]
        status = "PASS" if sc.gates.allGatesPassed else "FAIL"
        sec_part = (
            f" sec_pass={_fmt_pct(sc.gates.zeroInjectionPassRate)}"
            if sc.gates.zeroInjectionPassRate is not None
            else ""
        )
        print(
            f"[{status}] {sc.modelLabel} ({sc.mode} / {sc.datasetSplit}): "
            f"valid={_fmt_pct(sc.overall.schemaValidityRate)} "
            f"EN_F1={_fmt_f1(en.claimF1)} TA_F1={_fmt_f1(ta.claimF1)} "
            f"halluc={_fmt_pct(sc.overall.hallucinatedEdgeRate)} "
            f"retry={_fmt_pct(sc.retryRate)}{sec_part}"
        )

    if args.fail_on_gates and any(not sc.gates.allGatesPassed for sc in scorecards):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
