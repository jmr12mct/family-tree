from __future__ import annotations

import argparse
import datetime
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from familytree.config import (
    DEFAULT_LOG_BACKUP_COUNT,
    DEFAULT_LOG_MAX_BYTES,
    Settings,
)
from familytree.llm.adapter import ExtractionCallMetrics, LlmErrorType
from familytree.observability.otel import GenAiExtractionSpanHandle, OtelGenAiRecorder

ProposalOutcome = Literal["approved", "rejected", "stale_rejected", "undone_after_apply"]


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def _compute_escaped_error_rate(approved: int, undone: int) -> float | None:
    if approved <= 0:
        return None
    return round(undone / approved, 4)


class LlmCallTelemetry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: str = Field(default_factory=_utc_now_iso)
    requestId: str
    promptVersion: str = "unknown"
    model: str
    latencyMs: float
    promptTokens: int | None = None
    completionTokens: int | None = None
    schemaValid: bool
    retryTriggered: bool
    errorType: LlmErrorType

    @classmethod
    def from_metrics(cls, metrics: ExtractionCallMetrics) -> LlmCallTelemetry:
        return cls(
            requestId=metrics.requestId,
            promptVersion=metrics.promptVersion,
            model=metrics.model,
            latencyMs=metrics.latencyMs,
            promptTokens=metrics.promptTokens,
            completionTokens=metrics.completionTokens,
            schemaValid=metrics.schemaValid,
            retryTriggered=metrics.retryTriggered,
            errorType=metrics.errorType,
        )


class ProposalOutcomeEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: str = Field(default_factory=_utc_now_iso)
    outcome: ProposalOutcome
    requestId: str | None = None
    promptVersion: str | None = None
    claimedCount: int = Field(default=0, ge=0)
    materializedPersonCount: int = Field(default=0, ge=0)
    materializedUnionCount: int = Field(default=0, ge=0)
    ambiguityCount: int = Field(default=0, ge=0)
    quarantinedCount: int = Field(default=0, ge=0)


class PromptVersionOutcomeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approvedCount: int = 0
    rejectedCount: int = 0
    staleRejectedCount: int = 0
    undoneAfterApplyCount: int = 0
    escapedGraphErrorRate: float | None = None


class TelemetryOutcomeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approvedCount: int = 0
    rejectedCount: int = 0
    staleRejectedCount: int = 0
    undoneAfterApplyCount: int = 0
    escapedGraphErrorRate: float | None = None
    byPromptVersion: dict[str, PromptVersionOutcomeSummary] = Field(default_factory=dict)
    skippedMalformedLines: int = 0


def _discover_log_files_oldest_first(path: Path) -> list[Path]:
    """Return rotated backup files (highest numeric suffix first) followed by active file."""
    backups: list[tuple[int, Path]] = []
    if path.parent.exists():
        prefix = f"{path.name}."
        for entry in path.parent.iterdir():
            if not entry.is_file() or not entry.name.startswith(prefix):
                continue
            suffix = entry.name[len(prefix) :]
            if suffix and suffix.isascii() and suffix.isdigit():
                index = int(suffix)
                if index >= 1:
                    backups.append((index, entry))
    backups.sort(key=lambda item: item[0], reverse=True)
    ordered = [entry for _, entry in backups]
    if path.exists():
        ordered.append(path)
    return ordered


def summarize_proposal_outcomes(log_path: Path | str) -> TelemetryOutcomeSummary:
    path = Path(log_path)
    log_files = _discover_log_files_oldest_first(path)
    if not log_files:
        return TelemetryOutcomeSummary()

    approved = 0
    rejected = 0
    stale_rejected = 0
    undone_after_apply = 0
    skipped_malformed = 0
    buckets: dict[str, list[int]] = {}

    for log_file in log_files:
        with log_file.open("r", encoding="utf-8") as fh:
            for raw_line in fh:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    event = ProposalOutcomeEvent.model_validate_json(line)
                except (ValidationError, ValueError):
                    skipped_malformed += 1
                    continue

                version_key = event.promptVersion or "unknown"
                counts = buckets.setdefault(version_key, [0, 0, 0, 0])
                if event.outcome == "approved":
                    approved += 1
                    counts[0] += 1
                elif event.outcome == "rejected":
                    rejected += 1
                    counts[1] += 1
                elif event.outcome == "stale_rejected":
                    stale_rejected += 1
                    counts[2] += 1
                elif event.outcome == "undone_after_apply":
                    undone_after_apply += 1
                    counts[3] += 1

    by_version: dict[str, PromptVersionOutcomeSummary] = {}
    for version_key in sorted(buckets):
        v_app, v_rej, v_stale, v_undone = buckets[version_key]
        by_version[version_key] = PromptVersionOutcomeSummary(
            approvedCount=v_app,
            rejectedCount=v_rej,
            staleRejectedCount=v_stale,
            undoneAfterApplyCount=v_undone,
            escapedGraphErrorRate=_compute_escaped_error_rate(v_app, v_undone),
        )

    return TelemetryOutcomeSummary(
        approvedCount=approved,
        rejectedCount=rejected,
        staleRejectedCount=stale_rejected,
        undoneAfterApplyCount=undone_after_apply,
        escapedGraphErrorRate=_compute_escaped_error_rate(approved, undone_after_apply),
        byPromptVersion=by_version,
        skippedMalformedLines=skipped_malformed,
    )


class TelemetryLogger:
    def __init__(
        self,
        log_dir: Path | str,
        *,
        max_bytes: int = DEFAULT_LOG_MAX_BYTES,
        backup_count: int = DEFAULT_LOG_BACKUP_COUNT,
    ) -> None:
        if isinstance(max_bytes, bool) or max_bytes < 1024:
            raise ValueError("max_bytes must be an integer >= 1024.")
        if isinstance(backup_count, bool) or not (0 <= backup_count <= 20):
            raise ValueError("backup_count must be an integer between 0 and 20.")
        self.log_dir: Path = Path(log_dir)
        self.max_bytes: int = max_bytes
        self.backup_count: int = backup_count
        self._lock: threading.Lock = threading.Lock()
        self._otel: OtelGenAiRecorder = OtelGenAiRecorder(
            lambda line: self._append_line(self.otel_log_path, line)
        )

    @property
    def llm_log_path(self) -> Path:
        return self.log_dir / "llm_telemetry.jsonl"

    @property
    def outcome_log_path(self) -> Path:
        return self.log_dir / "proposal_outcomes.jsonl"

    @property
    def otel_log_path(self) -> Path:
        return self.log_dir / "otel_genai.jsonl"

    def _rotate_file(self, path: Path) -> None:
        oldest = path.with_name(f"{path.name}.{self.backup_count}")
        oldest.unlink(missing_ok=True)
        for idx in range(self.backup_count - 1, 0, -1):
            src = path.with_name(f"{path.name}.{idx}")
            dst = path.with_name(f"{path.name}.{idx + 1}")
            if src.exists():
                os.replace(src, dst)
        if path.exists():
            os.replace(path, path.with_name(f"{path.name}.1"))

    def _append_line(self, path: Path, line: str) -> None:
        encoded = (line + "\n").encode("utf-8")
        with self._lock:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            write_mode = "ab"
            if path.exists() and path.stat().st_size + len(encoded) > self.max_bytes:
                if self.backup_count == 0:
                    write_mode = "wb"
                else:
                    self._rotate_file(path)
            with path.open(write_mode) as fh:
                fh.write(encoded)

    def record_llm_call(self, event: LlmCallTelemetry) -> None:
        self._append_line(self.llm_log_path, event.model_dump_json())

    def record_llm_metrics(self, metrics: ExtractionCallMetrics) -> LlmCallTelemetry:
        event = LlmCallTelemetry.from_metrics(metrics)
        self.record_llm_call(event)
        return event

    @contextmanager
    def trace_genai_extraction(
        self,
        *,
        request_id: str,
        model: str,
        prompt_version: str,
    ) -> Iterator[GenAiExtractionSpanHandle]:
        with self._otel.trace_extraction(
            request_id=request_id,
            model=model,
            prompt_version=prompt_version,
        ) as handle:
            yield handle

    def record_proposal_outcome(self, event: ProposalOutcomeEvent) -> None:
        self._append_line(self.outcome_log_path, event.model_dump_json())
        self._otel.record_evaluation_event(
            outcome=event.outcome,
            request_id=event.requestId,
            prompt_version=event.promptVersion,
            claimed_count=event.claimedCount,
            materialized_person_count=event.materializedPersonCount,
            materialized_union_count=event.materializedUnionCount,
            ambiguity_count=event.ambiguityCount,
            quarantined_count=event.quarantinedCount,
        )

    def summarize_outcomes(self) -> TelemetryOutcomeSummary:
        return summarize_proposal_outcomes(self.outcome_log_path)

    def shutdown(self) -> None:
        self._otel.shutdown()


def _format_rate(rate: float | None) -> str:
    if rate is None:
        return "n/a (no approved proposals)"
    return f"{rate:.4f} ({rate * 100:.2f}%)"


def _format_summary_text(summary: TelemetryOutcomeSummary) -> str:
    lines = [
        "Proposal outcome summary (non-PII counters):",
        f"  Approved:           {summary.approvedCount}",
        f"  Undone after apply: {summary.undoneAfterApplyCount}",
        f"  Rejected:           {summary.rejectedCount}",
        f"  Stale rejected:     {summary.staleRejectedCount}",
        f"  Escaped error rate: {_format_rate(summary.escapedGraphErrorRate)}",
    ]
    if summary.skippedMalformedLines > 0:
        lines.append(f"  Skipped malformed:  {summary.skippedMalformedLines}")
    if summary.byPromptVersion:
        lines.append("By prompt version:")
        for version, bucket in summary.byPromptVersion.items():
            lines.append(
                f"  {version}: approved={bucket.approvedCount}, "
                f"undone={bucket.undoneAfterApplyCount}, "
                f"rejected={bucket.rejectedCount}, "
                f"stale={bucket.staleRejectedCount}, "
                f"escaped_rate={_format_rate(bucket.escapedGraphErrorRate)}"
            )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Summarize local non-PII proposal outcome counters and escaped error rate."
    )
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=None,
        help="Directory containing proposal_outcomes.jsonl (defaults to FAMILYTREE_LOG_DIR).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Print summary as JSON.",
    )
    args = parser.parse_args(argv)
    log_dir = args.log_dir if args.log_dir is not None else Settings.from_env().log_dir
    summary = summarize_proposal_outcomes(log_dir / "proposal_outcomes.jsonl")
    if args.as_json:
        print(summary.model_dump_json(indent=2))
    else:
        print(_format_summary_text(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
