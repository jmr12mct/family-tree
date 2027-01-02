from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any, Never

from opentelemetry.logs import LogRecord
from opentelemetry.sdk.logs import LoggerProvider, ReadableLogRecord
from opentelemetry.sdk.logs.export import (
    LogRecordExporter,
    LogRecordExportResult,
    SimpleLogRecordProcessor,
)
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.trace import Status, StatusCode, format_span_id, format_trace_id

from familytree.llm.adapter import AdapterCallFailedError, ExtractionCallMetrics

ALLOWED_SPAN_ATTRIBUTES: frozenset[str] = frozenset(
    {
        "gen_ai.operation.name",
        "gen_ai.provider.name",
        "gen_ai.request.model",
        "gen_ai.response.id",
        "gen_ai.usage.input_tokens",
        "gen_ai.usage.output_tokens",
        "error.type",
        "familytree.request_id",
        "familytree.prompt_version",
        "familytree.schema_valid",
        "familytree.retry_triggered",
        "familytree.latency_ms",
    }
)

ALLOWED_EVAL_EVENT_ATTRIBUTES: frozenset[str] = frozenset(
    {
        "gen_ai.evaluation.name",
        "gen_ai.evaluation.score.label",
        "gen_ai.evaluation.score.value",
        "gen_ai.response.id",
        "familytree.prompt_version",
        "familytree.claimed_count",
        "familytree.materialized_person_count",
        "familytree.materialized_union_count",
        "familytree.ambiguity_count",
        "familytree.quarantined_count",
    }
)

_ALLOWED_ERROR_TYPES: frozenset[str] = frozenset(
    {
        "loopback_violation",
        "ollama_unavailable",
        "timeout",
        "schema_validation",
        "busy",
        "unexpected_error",
    }
)


def _filter_attributes(
    raw: Mapping[str, Any] | None,
    allowed_keys: frozenset[str],
) -> dict[str, str | int | float | bool]:
    if not raw:
        return {}
    filtered: dict[str, str | int | float | bool] = {}
    for key, value in raw.items():
        if key not in allowed_keys:
            continue
        if value is None:
            continue
        if key == "error.type":
            if isinstance(value, str) and value in _ALLOWED_ERROR_TYPES:
                filtered[key] = value
            continue
        if isinstance(value, (str, int, float, bool)):
            filtered[key] = value
    return filtered


def _outcome_score_value(outcome: str) -> float | None:
    if outcome == "approved":
        return 1.0
    if outcome in {"rejected", "undone_after_apply"}:
        return 0.0
    return None


class LocalJsonlSpanExporter(SpanExporter):
    """Exports allowlisted span metadata as compact JSONL lines to local storage only."""

    def __init__(self, append_line: Callable[[str], None]) -> None:
        self._append_line = append_line
        self._stopped = False

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        if self._stopped:
            return SpanExportResult.SUCCESS
        try:
            for span in spans:
                span_ctx = span.get_span_context()
                trace_id = (
                    format_trace_id(span_ctx.trace_id)
                    if span_ctx is not None and span_ctx.trace_id
                    else None
                )
                span_id = (
                    format_span_id(span_ctx.span_id)
                    if span_ctx is not None and span_ctx.span_id
                    else None
                )
                record: dict[str, Any] = {
                    "recordType": "span",
                    "name": span.name,
                    "traceId": trace_id,
                    "spanId": span_id,
                    "startTimeUnixNano": span.start_time,
                    "endTimeUnixNano": span.end_time,
                    "statusCode": span.status.status_code.name,
                    "attributes": _filter_attributes(
                        span.attributes, ALLOWED_SPAN_ATTRIBUTES
                    ),
                }
                self._append_line(json.dumps(record, separators=(",", ":")))
            return SpanExportResult.SUCCESS
        except Exception:
            return SpanExportResult.FAILURE

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True

    def shutdown(self) -> None:
        self._stopped = True


class LocalJsonlLogRecordExporter(LogRecordExporter):
    """Exports allowlisted evaluation events as compact JSONL lines to local storage only."""

    def __init__(self, append_line: Callable[[str], None]) -> None:
        self._append_line = append_line
        self._stopped = False

    def export(self, batch: Sequence[ReadableLogRecord]) -> LogRecordExportResult:
        if self._stopped:
            return LogRecordExportResult.SUCCESS
        try:
            for item in batch:
                lr = item.log_record
                timestamp = (
                    lr.timestamp if lr.timestamp is not None else lr.observed_timestamp
                )
                trace_id = (
                    format_trace_id(lr.trace_id) if lr.trace_id else None
                )
                record: dict[str, Any] = {
                    "recordType": "event",
                    "eventName": lr.event_name,
                    "timestampUnixNano": timestamp,
                    "traceId": trace_id,
                    "attributes": _filter_attributes(
                        lr.attributes, ALLOWED_EVAL_EVENT_ATTRIBUTES
                    ),
                }
                self._append_line(json.dumps(record, separators=(",", ":")))
            return LogRecordExportResult.SUCCESS
        except Exception:
            return LogRecordExportResult.FAILURE

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True

    def shutdown(self, timeout_millis: float = 30000, **_kwargs: Never) -> None:
        self._stopped = True


class GenAiExtractionSpanHandle:
    """Mutable handle allowing routes to attach structured metrics before span completion."""

    def __init__(self) -> None:
        self.metrics: ExtractionCallMetrics | None = None

    def set_metrics(self, metrics: ExtractionCallMetrics) -> None:
        self.metrics = metrics


class OtelGenAiRecorder:
    """Per-instance OpenTelemetry GenAI recorder writing strictly to local JSONL.

    Never mutates global OpenTelemetry providers and never opens network connections.
    """

    def __init__(self, append_line: Callable[[str], None]) -> None:
        resource = Resource.create({"service.name": "familytree-backend"})
        self._tracer_provider = TracerProvider(
            resource=resource,
            shutdown_on_exit=False,
        )
        self._tracer_provider.add_span_processor(
            SimpleSpanProcessor(LocalJsonlSpanExporter(append_line))
        )
        self._tracer = self._tracer_provider.get_tracer("familytree.genai")

        self._logger_provider = LoggerProvider(
            resource=resource,
            shutdown_on_exit=False,
        )
        self._logger_provider.add_log_record_processor(
            SimpleLogRecordProcessor(LocalJsonlLogRecordExporter(append_line))
        )
        self._logger = self._logger_provider.get_logger("familytree.genai")
        self._is_shutdown = False

    @contextmanager
    def trace_extraction(
        self,
        *,
        request_id: str,
        model: str,
        prompt_version: str,
    ) -> Iterator[GenAiExtractionSpanHandle]:
        handle = GenAiExtractionSpanHandle()
        started = time.perf_counter()
        span = self._tracer.start_span(f"chat {model}")
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.provider.name", "ollama")
        span.set_attribute("gen_ai.request.model", model)
        span.set_attribute("gen_ai.response.id", request_id)
        span.set_attribute("familytree.request_id", request_id)
        span.set_attribute("familytree.prompt_version", prompt_version)

        try:
            yield handle
        except AdapterCallFailedError as exc:
            metrics = exc.metrics
            self._apply_metrics(span, metrics)
            if metrics.errorType != "none" and metrics.errorType in _ALLOWED_ERROR_TYPES:
                span.set_attribute("error.type", metrics.errorType)
            span.set_status(Status(StatusCode.ERROR))
            raise
        except Exception:
            latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
            span.set_attribute("familytree.schema_valid", False)
            span.set_attribute("familytree.retry_triggered", False)
            span.set_attribute("familytree.latency_ms", latency_ms)
            span.set_attribute("error.type", "unexpected_error")
            span.set_status(Status(StatusCode.ERROR))
            raise
        else:
            if handle.metrics is not None:
                self._apply_metrics(span, handle.metrics)
                if (
                    handle.metrics.errorType != "none"
                    and handle.metrics.errorType in _ALLOWED_ERROR_TYPES
                ):
                    span.set_attribute("error.type", handle.metrics.errorType)
                    span.set_status(Status(StatusCode.ERROR))
                else:
                    span.set_status(Status(StatusCode.OK))
            else:
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                span.set_attribute("familytree.latency_ms", latency_ms)
                span.set_status(Status(StatusCode.OK))
        finally:
            span.end()

    @staticmethod
    def _apply_metrics(span: Any, metrics: ExtractionCallMetrics) -> None:
        span.update_name(f"chat {metrics.model}")
        span.set_attribute("gen_ai.request.model", metrics.model)
        span.set_attribute("gen_ai.response.id", metrics.requestId)
        span.set_attribute("familytree.request_id", metrics.requestId)
        span.set_attribute("familytree.prompt_version", metrics.promptVersion)
        span.set_attribute("familytree.schema_valid", metrics.schemaValid)
        span.set_attribute("familytree.retry_triggered", metrics.retryTriggered)
        span.set_attribute("familytree.latency_ms", metrics.latencyMs)
        if metrics.promptTokens is not None:
            span.set_attribute("gen_ai.usage.input_tokens", metrics.promptTokens)
        if metrics.completionTokens is not None:
            span.set_attribute("gen_ai.usage.output_tokens", metrics.completionTokens)

    def record_evaluation_event(
        self,
        *,
        outcome: str,
        request_id: str | None,
        prompt_version: str | None,
        claimed_count: int,
        materialized_person_count: int,
        materialized_union_count: int,
        ambiguity_count: int,
        quarantined_count: int,
    ) -> None:
        attributes: dict[str, str | int | float | bool] = {
            "gen_ai.evaluation.name": "human_proposal_review",
            "gen_ai.evaluation.score.label": outcome,
            "familytree.claimed_count": claimed_count,
            "familytree.materialized_person_count": materialized_person_count,
            "familytree.materialized_union_count": materialized_union_count,
            "familytree.ambiguity_count": ambiguity_count,
            "familytree.quarantined_count": quarantined_count,
        }
        score_value = _outcome_score_value(outcome)
        if score_value is not None:
            attributes["gen_ai.evaluation.score.value"] = score_value
        if request_id is not None:
            attributes["gen_ai.response.id"] = request_id
        if prompt_version is not None:
            attributes["familytree.prompt_version"] = prompt_version

        self._logger.emit(
            LogRecord(
                timestamp=time.time_ns(),
                event_name="gen_ai.evaluation.result",
                attributes=attributes,
            )
        )

    def shutdown(self) -> None:
        if self._is_shutdown:
            return
        self._is_shutdown = True
        self._tracer_provider.shutdown()
        self._logger_provider.shutdown()
