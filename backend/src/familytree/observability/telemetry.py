from __future__ import annotations

import datetime
import threading
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from familytree.llm.adapter import ExtractionCallMetrics, LlmErrorType

ProposalOutcome = Literal["approved", "rejected", "stale_rejected"]


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


class LlmCallTelemetry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: str = Field(default_factory=_utc_now_iso)
    requestId: str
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
    claimedCount: int = Field(ge=0)
    materializedPersonCount: int = Field(ge=0)
    materializedUnionCount: int = Field(ge=0)
    ambiguityCount: int = Field(ge=0)
    quarantinedCount: int = Field(ge=0)


class TelemetryLogger:
    def __init__(self, log_dir: Path | str) -> None:
        self.log_dir: Path = Path(log_dir)
        self._lock: threading.Lock = threading.Lock()

    @property
    def llm_log_path(self) -> Path:
        return self.log_dir / "llm_telemetry.jsonl"

    @property
    def outcome_log_path(self) -> Path:
        return self.log_dir / "proposal_outcomes.jsonl"

    def _append_line(self, path: Path, line: str) -> None:
        with self._lock:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(line)
                fh.write("\n")

    def record_llm_call(self, event: LlmCallTelemetry) -> None:
        self._append_line(self.llm_log_path, event.model_dump_json())

    def record_llm_metrics(self, metrics: ExtractionCallMetrics) -> LlmCallTelemetry:
        event = LlmCallTelemetry.from_metrics(metrics)
        self.record_llm_call(event)
        return event

    def record_proposal_outcome(self, event: ProposalOutcomeEvent) -> None:
        self._append_line(self.outcome_log_path, event.model_dump_json())
