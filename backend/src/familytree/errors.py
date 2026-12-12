from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, Field

ErrorCode = Literal[
    "ERR_VALIDATION_FAILED",
    "ERR_UNSUPPORTED_SCHEMA_VERSION",
    "ERR_DUPLICATE_ENTITY_ID",
    "ERR_DANGLING_PERSON_REF",
    "ERR_INVALID_PARTNER_COUNT",
    "ERR_SELF_PARTNER",
    "ERR_DUPLICATE_PARTNER",
    "ERR_DUPLICATE_CHILD",
    "ERR_EMPTY_SOLO_UNION",
    "ERR_MULTIPLE_PARENT_UNIONS",
    "ERR_ANCESTRY_CYCLE",
    "ERR_ANCESTOR_DESCENDANT_UNION",
    "ERR_SIBLING_UNION",
    "ERR_LIVING_WITH_DEATH_DATE",
    "ERR_DEATH_BEFORE_BIRTH",
    "ERR_CHILD_NOT_YOUNGER_THAN_PARENT",
    "ERR_UNION_END_BEFORE_START",
    "ERR_MERGE_SELF",
    "ERR_MERGE_PARTNERS",
    "ERR_NOT_FOUND",
    "ERR_NOTHING_TO_UNDO",
    "ERR_PAYLOAD_TOO_LARGE",
    "ERR_UNSUPPORTED_MEDIA_TYPE",
    "ERR_FORBIDDEN_ORIGIN",
    "ERR_INTERNAL_ERROR",
    "ERR_LOOPBACK_VIOLATION",
    "ERR_OLLAMA_UNAVAILABLE",
    "ERR_LLM_SCHEMA_FAILED",
    "ERR_INGESTION_BUSY",
    "ERR_STALE_SNAPSHOT",
    "ERR_UNRESOLVED_AMBIGUITIES",
]

WarningCode = Literal[
    "WARN_BIRTH_ORDER_DATE_CONFLICT",
    "WARN_PARALLEL_COUSIN_UNION",
    "WARN_AUNT_NEPHEW_UNION",
    "WARN_UNION_PRUNED",
    "WARN_MERGE_FIELD_CONFLICT",
    "WARN_VRAM_OFFLOAD",
    "WARN_UNMAPPED_KINSHIP_TERM",
    "WARN_INITIAL_CONFLICT",
    "WARN_FUZZY_MATCH_CANDIDATE",
    "WARN_FIELD_OVERWRITE",
    "WARN_CLAIM_QUARANTINED",
]

DOMAIN_ERROR_CODES: frozenset[str] = frozenset(
    {
        "ERR_VALIDATION_FAILED",
        "ERR_UNSUPPORTED_SCHEMA_VERSION",
        "ERR_DUPLICATE_ENTITY_ID",
        "ERR_DANGLING_PERSON_REF",
        "ERR_INVALID_PARTNER_COUNT",
        "ERR_SELF_PARTNER",
        "ERR_DUPLICATE_PARTNER",
        "ERR_DUPLICATE_CHILD",
        "ERR_EMPTY_SOLO_UNION",
        "ERR_MULTIPLE_PARENT_UNIONS",
        "ERR_ANCESTRY_CYCLE",
        "ERR_ANCESTOR_DESCENDANT_UNION",
        "ERR_SIBLING_UNION",
        "ERR_LIVING_WITH_DEATH_DATE",
        "ERR_DEATH_BEFORE_BIRTH",
        "ERR_CHILD_NOT_YOUNGER_THAN_PARENT",
        "ERR_UNION_END_BEFORE_START",
        "ERR_MERGE_SELF",
        "ERR_MERGE_PARTNERS",
        "ERR_NOT_FOUND",
        "ERR_NOTHING_TO_UNDO",
        "ERR_PAYLOAD_TOO_LARGE",
        "ERR_UNSUPPORTED_MEDIA_TYPE",
        "ERR_FORBIDDEN_ORIGIN",
        "ERR_INTERNAL_ERROR",
        "ERR_LOOPBACK_VIOLATION",
        "ERR_OLLAMA_UNAVAILABLE",
        "ERR_LLM_SCHEMA_FAILED",
        "ERR_INGESTION_BUSY",
        "ERR_STALE_SNAPSHOT",
        "ERR_UNRESOLVED_AMBIGUITIES",
    }
)


class ErrorDetail(BaseModel):
    loc: list[str] | None = None
    msg: str
    code: str | None = None


class ErrorBody(BaseModel):
    code: ErrorCode
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: ErrorBody


class AppError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        status_code: int = 422,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        super().__init__(message)
        self.code: ErrorCode = code
        self.message: str = message
        self.status_code: int = status_code
        self.details: list[ErrorDetail] = details if details is not None else []

    def to_response(self) -> ErrorResponse:
        return ErrorResponse(
            error=ErrorBody(
                code=self.code,
                message=self.message,
                details=self.details,
            )
        )


def sanitize_pydantic_errors(raw_errors: Sequence[Any]) -> tuple[ErrorCode, str, list[ErrorDetail]]:
    """Strip all raw user inputs from Pydantic validation errors (PII-safe)."""
    details: list[ErrorDetail] = []
    top_code: ErrorCode = "ERR_VALIDATION_FAILED"

    for err in raw_errors:
        err_type = str(err.get("type", "validation_error"))
        raw_loc = err.get("loc", ())
        loc = [str(part) for part in raw_loc] if raw_loc else None

        if err_type == "json_invalid":
            msg = "Malformed JSON request body."
        else:
            msg = str(err.get("msg", "Validation error."))
            if msg.startswith("Value error, "):
                msg = msg[len("Value error, ") :]

        if err_type in DOMAIN_ERROR_CODES and top_code == "ERR_VALIDATION_FAILED":
            top_code = err_type  # type: ignore[assignment]

        details.append(ErrorDetail(loc=loc, msg=msg, code=err_type))

    top_message = (
        details[0].msg
        if top_code != "ERR_VALIDATION_FAILED" and details
        else "Request validation failed."
    )
    return top_code, top_message, details
