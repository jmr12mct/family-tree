from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from familytree.observability.telemetry import (
        LlmCallTelemetry,
        PromptVersionOutcomeSummary,
        ProposalOutcome,
        ProposalOutcomeEvent,
        TelemetryLogger,
        TelemetryOutcomeSummary,
        summarize_proposal_outcomes,
    )

__all__ = [
    "LlmCallTelemetry",
    "PromptVersionOutcomeSummary",
    "ProposalOutcome",
    "ProposalOutcomeEvent",
    "TelemetryLogger",
    "TelemetryOutcomeSummary",
    "summarize_proposal_outcomes",
]


def __getattr__(name: str) -> Any:
    if name in __all__:
        from familytree.observability import telemetry

        return getattr(telemetry, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
