from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, Field

from familytree.errors import AppError, ErrorCode, ErrorDetail
from familytree.models import WarningItem

LlmErrorType = Literal[
    "none",
    "loopback_violation",
    "ollama_unavailable",
    "timeout",
    "schema_validation",
    "busy",
    "unexpected_error",
]

TModel = TypeVar("TModel", bound=BaseModel)


class OllamaStatusInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ollamaReachable: bool
    modelConfigured: str
    modelAvailable: bool
    modelLoaded: bool
    warmingUp: bool = False
    vramFullyResident: bool | None = None
    sizeBytes: int | None = None
    sizeVramBytes: int | None = None
    warnings: list[WarningItem] = Field(default_factory=list)
    guidance: str


class ExtractionCallMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requestId: str
    promptVersion: str = "unknown"
    model: str
    latencyMs: float
    promptTokens: int | None = None
    completionTokens: int | None = None
    schemaValid: bool
    retryTriggered: bool
    errorType: LlmErrorType


@dataclass(frozen=True)
class ExtractionResult[TModel: BaseModel]:
    parsed: TModel
    metrics: ExtractionCallMetrics


class AdapterCallFailedError(AppError):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        status_code: int,
        *,
        metrics: ExtractionCallMetrics,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        super().__init__(code=code, message=message, status_code=status_code, details=details)
        self.metrics: ExtractionCallMetrics = metrics


class ExtractionModelAdapter(Protocol):
    async def check_status(self) -> OllamaStatusInfo: ...

    async def extract_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        prompt_version: str = "unknown",
        request_id: str | None = None,
    ) -> ExtractionResult[TModel]: ...
