from __future__ import annotations

import asyncio
import copy
import logging
import re
import time
from contextlib import suppress
from typing import Any, TypeGuard
from uuid import uuid4

import httpx
from pydantic import ValidationError

from familytree.config import Settings, validate_ollama_base_url
from familytree.errors import AppError, ErrorDetail, sanitize_pydantic_errors
from familytree.llm.adapter import (
    AdapterCallFailedError,
    ExtractionCallMetrics,
    ExtractionResult,
    LlmErrorType,
    OllamaStatusInfo,
    TModel,
)
from familytree.middleware import resolve_request_id
from familytree.models import WarningItem

_INNERMOST_THINK_RE = re.compile(
    r"<think>(?:(?!<think>).)*?</think>", re.IGNORECASE | re.DOTALL
)
_UNCLOSED_THINK_RE = re.compile(r"<think>.*$", re.IGNORECASE | re.DOTALL)
_CODE_FENCE_START_RE = re.compile(r"^\s*```(?:json)?\s*\r?\n?", re.IGNORECASE)
_CODE_FENCE_END_RE = re.compile(r"\r?\n?\s*```\s*$")
_logger = logging.getLogger("familytree.llm")


def _strip_reasoning_and_fences(raw_text: str) -> str:
    cleaned = raw_text
    while True:
        cleaned, count = _INNERMOST_THINK_RE.subn("", cleaned)
        if count == 0:
            break
    cleaned = _UNCLOSED_THINK_RE.sub("", cleaned)
    cleaned = cleaned.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_START_RE.sub("", cleaned)
        cleaned = _CODE_FENCE_END_RE.sub("", cleaned)
        cleaned = cleaned.strip()
    return cleaned


def _is_valid_non_bool_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _remaining_budget(started: float, budget: float) -> float:
    """Return remaining seconds without `(t + budget) - t` float cancellation."""
    return budget - max(0.0, time.monotonic() - started)


def _matches_model_tag(candidate: Any, configured_model: str) -> bool:
    if not isinstance(candidate, str):
        return False
    tag = candidate.strip()
    if tag == configured_model:
        return True
    if ":" not in configured_model and tag == f"{configured_model}:latest":
        return True
    return False


def _entry_matches_model(entry: Any, configured_model: str) -> bool:
    if not isinstance(entry, dict):
        return False
    return _matches_model_tag(entry.get("name"), configured_model) or _matches_model_tag(
        entry.get("model"), configured_model
    )


_OLLAMA_GRAMMAR_UNSUPPORTED_KEYS: frozenset[str] = frozenset({"maxLength", "maxItems"})
_WARMUP_PROBE_TIMEOUT_SECONDS: float = 3.0
_STATUS_PROBE_TIMEOUT_SECONDS: float = 5.0


def _sanitize_ollama_format_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Strip upper-bound repetition keywords that blow up llama.cpp GBNF grammar compilation.

    Pydantic still enforces maxLength/maxItems strictly during `model_validate_json`.
    """
    cleaned = copy.deepcopy(schema)

    def _walk(node: Any, *, in_properties: bool = False) -> None:
        if isinstance(node, dict):
            if not in_properties:
                for key in _OLLAMA_GRAMMAR_UNSUPPORTED_KEYS:
                    node.pop(key, None)
            for k, value in node.items():
                _walk(value, in_properties=(k == "properties" and not in_properties))
        elif isinstance(node, list):
            for item in node:
                _walk(item, in_properties=False)

    _walk(cleaned)
    defs = cleaned.get("$defs")
    if isinstance(defs, dict):
        person_def = defs.get("ExtractedPerson")
        if isinstance(person_def, dict) and isinstance(person_def.get("properties"), dict):
            temp_id_prop = person_def["properties"].get("tempId")
            if isinstance(temp_id_prop, dict) and temp_id_prop.get("type") == "string":
                temp_id_prop["pattern"] = "^p[1-9][0-9]*$"
        claim_def = defs.get("ExtractedClaim")
        if isinstance(claim_def, dict) and isinstance(claim_def.get("properties"), dict):
            for ref_field in ("subjectRef", "objectRef"):
                ref_prop = claim_def["properties"].get(ref_field)
                if isinstance(ref_prop, dict) and ref_prop.get("type") == "string":
                    ref_prop["pattern"] = "^(ANCHOR|p[1-9][0-9]*)$"
    return cleaned


def _format_compact_errors(details: list[ErrorDetail]) -> str:
    if not details:
        return "root: Output must be valid JSON matching the schema."
    parts: list[str] = []
    for item in details[:8]:
        loc_str = ".".join(item.loc) if item.loc else "root"
        parts.append(f"{loc_str}: {item.msg}")
    return "; ".join(parts)


class OllamaAdapter:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url: str = validate_ollama_base_url(settings.ollama_base_url)
        self._model: str = settings.ollama_model
        self._num_ctx: int = settings.ollama_num_ctx
        self._num_predict: int = settings.ollama_num_predict
        self._timeout_seconds: int = settings.ollama_timeout_seconds
        self._keep_alive: str = settings.ollama_keep_alive
        self._transport: httpx.AsyncBaseTransport | None = transport
        self._lock: asyncio.Lock = asyncio.Lock()
        self._warmup_task: asyncio.Task[None] | None = None
        self._warming_up: bool = False

    def _build_client(
        self, base_url: str, *, timeout_seconds: float | None = None
    ) -> httpx.AsyncClient:
        effective_timeout = (
            self._timeout_seconds if timeout_seconds is None else timeout_seconds
        )
        return httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(effective_timeout),
            follow_redirects=False,
            trust_env=False,
            transport=self._transport,
        )

    def start_warmup(self) -> None:
        if self._warmup_task is not None and not self._warmup_task.done():
            return
        self._warmup_task = asyncio.create_task(self._run_warmup())

    async def cancel_warmup(self) -> None:
        task = self._warmup_task
        self._warmup_task = None
        if task is not None:
            if not task.done():
                task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        self._warming_up = False

    async def _probe_tags_model_available(
        self, client: httpx.AsyncClient, *, timeout_seconds: float | None = None
    ) -> bool | None:
        """Return True/False if /api/tags responded validly, or None if unreachable/invalid."""
        try:
            if timeout_seconds is None:
                tags_resp = await client.get("/api/tags")
            else:
                tags_resp = await asyncio.wait_for(
                    client.get("/api/tags", timeout=httpx.Timeout(timeout_seconds)),
                    timeout=timeout_seconds,
                )
        except (httpx.RequestError, httpx.TimeoutException, TimeoutError):
            return None

        if tags_resp.status_code != 200:
            return None

        try:
            tags_payload = tags_resp.json()
        except ValueError:
            return None

        if not isinstance(tags_payload, dict) or not isinstance(
            tags_payload.get("models"), list
        ):
            return None

        return any(
            _entry_matches_model(entry, self._model) for entry in tags_payload["models"]
        )

    async def _probe_ps_entry(
        self, client: httpx.AsyncClient, *, timeout_seconds: float | None = None
    ) -> tuple[bool, dict[str, Any] | None]:
        """Return (ps_ok, matched_entry_or_none) from /api/ps."""
        try:
            if timeout_seconds is None:
                ps_resp = await client.get("/api/ps")
            else:
                ps_resp = await asyncio.wait_for(
                    client.get("/api/ps", timeout=httpx.Timeout(timeout_seconds)),
                    timeout=timeout_seconds,
                )
            if ps_resp.status_code != 200:
                return False, None
            ps_payload = ps_resp.json()
            if not isinstance(ps_payload, dict) or not isinstance(
                ps_payload.get("models"), list
            ):
                return False, None
            matched_ps = next(
                (
                    entry
                    for entry in ps_payload["models"]
                    if isinstance(entry, dict) and _entry_matches_model(entry, self._model)
                ),
                None,
            )
            return True, matched_ps
        except (httpx.RequestError, httpx.TimeoutException, TimeoutError, ValueError, TypeError):
            return False, None

    async def _run_warmup(self) -> None:
        try:
            validated_url = validate_ollama_base_url(self._base_url)
        except AppError:
            return

        async with self._build_client(
            validated_url, timeout_seconds=_WARMUP_PROBE_TIMEOUT_SECONDS
        ) as probe_client:
            model_available = await self._probe_tags_model_available(probe_client)
            if not model_available:
                return
            ps_ok, matched_ps = await self._probe_ps_entry(probe_client)
            if not ps_ok or matched_ps is not None:
                return

        if self._lock.locked():
            return

        self._warming_up = True
        try:
            async with self._lock:
                current_task = asyncio.current_task()
                if current_task is not None and current_task.cancelled():
                    return
                async with self._build_client(validated_url) as client:
                    try:
                        resp = await client.post(
                            "/api/chat",
                            json={
                                "model": self._model,
                                "messages": [],
                                "keep_alive": self._keep_alive,
                                "options": {"num_ctx": self._num_ctx},
                            },
                        )
                        if resp.status_code >= 400:
                            _logger.warning("ollama_warmup_failed status=%d", resp.status_code)
                    except (httpx.RequestError, httpx.TimeoutException):
                        return
        finally:
            self._warming_up = False

    async def check_status(self) -> OllamaStatusInfo:
        validated_url = validate_ollama_base_url(self._base_url)
        offline_status = OllamaStatusInfo(
            ollamaReachable=False,
            modelConfigured=self._model,
            modelAvailable=False,
            modelLoaded=False,
            warmingUp=False,
            vramFullyResident=None,
            sizeBytes=None,
            sizeVramBytes=None,
            warnings=[],
            guidance="Local Ollama is not running. Start Ollama and click Retry.",
        )

        started = time.monotonic()
        async with self._build_client(
            validated_url, timeout_seconds=_STATUS_PROBE_TIMEOUT_SECONDS
        ) as client:
            tags_remaining = _remaining_budget(started, _STATUS_PROBE_TIMEOUT_SECONDS)
            if tags_remaining <= 0:
                return offline_status
            model_available = await self._probe_tags_model_available(
                client, timeout_seconds=tags_remaining
            )
            if model_available is None:
                return offline_status

            model_loaded = False
            vram_fully_resident: bool | None = None
            size_bytes: int | None = None
            size_vram_bytes: int | None = None
            warnings: list[WarningItem] = []

            ps_remaining = _remaining_budget(started, _STATUS_PROBE_TIMEOUT_SECONDS)
            if ps_remaining > 0:
                ps_ok, matched_ps = await self._probe_ps_entry(
                    client, timeout_seconds=ps_remaining
                )
                if ps_ok and matched_ps is not None:
                    raw_size = matched_ps.get("size")
                    raw_vram = matched_ps.get("size_vram")
                    if (
                        _is_valid_non_bool_int(raw_size)
                        and _is_valid_non_bool_int(raw_vram)
                        and raw_size > 0
                    ):
                        model_loaded = True
                        size_bytes = raw_size
                        size_vram_bytes = raw_vram
                        if raw_vram < raw_size:
                            vram_fully_resident = False
                            warnings.append(
                                WarningItem(
                                    code="WARN_VRAM_OFFLOAD",
                                    message=(
                                        "Configured model is partially offloaded to "
                                        "system RAM; extraction may run slower."
                                    ),
                                )
                            )
                        else:
                            vram_fully_resident = True

        is_warming_up = self._warming_up and model_available and not model_loaded

        if not model_available:
            guidance = f"Model not found locally. Run: ollama pull {self._model}"
        elif is_warming_up:
            guidance = (
                "Warming up local AI model in the background. "
                "You can start typing your note now."
            )
        elif vram_fully_resident is False:
            guidance = "Local AI ready (partial system RAM offload detected)."
        else:
            guidance = "Local AI ready (loads configured model on demand)."

        return OllamaStatusInfo(
            ollamaReachable=True,
            modelConfigured=self._model,
            modelAvailable=model_available,
            modelLoaded=model_loaded,
            warmingUp=is_warming_up,
            vramFullyResident=vram_fully_resident,
            sizeBytes=size_bytes,
            sizeVramBytes=size_vram_bytes,
            warnings=warnings,
            guidance=guidance,
        )

    async def extract_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        prompt_version: str = "unknown",
        request_id: str | None = None,
    ) -> ExtractionResult[TModel]:
        resolved_request_id = (
            resolve_request_id(request_id) if request_id is not None else str(uuid4())
        )
        if self._lock.locked():
            busy_metrics = ExtractionCallMetrics(
                requestId=resolved_request_id,
                promptVersion=prompt_version,
                model=self._model,
                latencyMs=0.0,
                promptTokens=None,
                completionTokens=None,
                schemaValid=False,
                retryTriggered=False,
                errorType="busy",
            )
            raise AdapterCallFailedError(
                "ERR_INGESTION_BUSY",
                "Another AI note extraction is already in progress. Please wait and retry.",
                429,
                metrics=busy_metrics,
            )

        async with self._lock:
            start = time.perf_counter()
            started = time.monotonic()
            prompt_tokens_total = 0
            completion_tokens_total = 0
            has_prompt_tokens = False
            has_completion_tokens = False
            retry_triggered = False

            def _make_metrics(
                *,
                schema_valid: bool,
                error_type: LlmErrorType,
            ) -> ExtractionCallMetrics:
                latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                return ExtractionCallMetrics(
                    requestId=resolved_request_id,
                    promptVersion=prompt_version,
                    model=self._model,
                    latencyMs=latency_ms,
                    promptTokens=prompt_tokens_total if has_prompt_tokens else None,
                    completionTokens=completion_tokens_total if has_completion_tokens else None,
                    schemaValid=schema_valid,
                    retryTriggered=retry_triggered,
                    errorType=error_type,
                )

            def _make_timeout_error() -> AdapterCallFailedError:
                return AdapterCallFailedError(
                    "ERR_OLLAMA_UNAVAILABLE",
                    "Local Ollama request timed out; you can continue editing manually.",
                    503,
                    metrics=_make_metrics(schema_valid=False, error_type="timeout"),
                )

            try:
                validated_url = validate_ollama_base_url(self._base_url)
            except AppError as exc:
                raise AdapterCallFailedError(
                    exc.code,
                    exc.message,
                    exc.status_code,
                    metrics=_make_metrics(schema_valid=False, error_type="loopback_violation"),
                ) from exc

            schema_json = _sanitize_ollama_format_schema(response_model.model_json_schema())

            async def _invoke_chat(
                client: httpx.AsyncClient, messages: list[dict[str, str]]
            ) -> tuple[TModel | None, list[ErrorDetail]]:
                nonlocal prompt_tokens_total, completion_tokens_total
                nonlocal has_prompt_tokens, has_completion_tokens

                remaining = _remaining_budget(started, float(self._timeout_seconds))
                if remaining <= 0:
                    raise _make_timeout_error()

                payload: dict[str, Any] = {
                    "model": self._model,
                    "stream": False,
                    "think": False,
                    "keep_alive": self._keep_alive,
                    "format": schema_json,
                    "options": {
                        "temperature": 0,
                        "num_ctx": self._num_ctx,
                        "num_predict": self._num_predict,
                    },
                    "messages": messages,
                }
                try:
                    resp = await asyncio.wait_for(
                        client.post(
                            "/api/chat",
                            json=payload,
                            timeout=httpx.Timeout(remaining),
                        ),
                        timeout=remaining,
                    )
                except (httpx.TimeoutException, TimeoutError) as exc:
                    raise _make_timeout_error() from exc
                except httpx.RequestError as exc:
                    raise AdapterCallFailedError(
                        "ERR_OLLAMA_UNAVAILABLE",
                        "Local Ollama is unreachable; start Ollama or continue editing manually.",
                        503,
                        metrics=_make_metrics(
                            schema_valid=False, error_type="ollama_unavailable"
                        ),
                    ) from exc

                if 300 <= resp.status_code < 400:
                    raise AdapterCallFailedError(
                        "ERR_LOOPBACK_VIOLATION",
                        "Ollama endpoint attempted an HTTP redirect, which is forbidden.",
                        500,
                        metrics=_make_metrics(
                            schema_valid=False, error_type="loopback_violation"
                        ),
                    )
                if resp.status_code >= 400:
                    raise AdapterCallFailedError(
                        "ERR_OLLAMA_UNAVAILABLE",
                        (
                            "Local Ollama service returned an error; you can continue "
                            "editing manually."
                        ),
                        503,
                        metrics=_make_metrics(
                            schema_valid=False, error_type="ollama_unavailable"
                        ),
                    )

                try:
                    outer = resp.json()
                except ValueError:
                    return None, [
                        ErrorDetail(
                            loc=None,
                            msg="Ollama response body was not valid JSON.",
                            code="invalid_ollama_response",
                        )
                    ]

                if not isinstance(outer, dict):
                    return None, [
                        ErrorDetail(
                            loc=None,
                            msg="Ollama response payload must be a JSON object.",
                            code="invalid_ollama_response",
                        )
                    ]

                p_count = outer.get("prompt_eval_count")
                if _is_valid_non_bool_int(p_count):
                    prompt_tokens_total += p_count
                    has_prompt_tokens = True
                c_count = outer.get("eval_count")
                if _is_valid_non_bool_int(c_count):
                    completion_tokens_total += c_count
                    has_completion_tokens = True

                message_obj = outer.get("message")
                if not isinstance(message_obj, dict) or not isinstance(
                    message_obj.get("content"), str
                ):
                    return None, [
                        ErrorDetail(
                            loc=None,
                            msg="Ollama response lacked string message content.",
                            code="invalid_ollama_response",
                        )
                    ]

                cleaned_json = _strip_reasoning_and_fences(message_obj["content"])
                try:
                    parsed = response_model.model_validate_json(cleaned_json)
                    return parsed, []
                except ValidationError as exc:
                    _, _, details = sanitize_pydantic_errors(exc.errors())
                    return None, details

            async with self._build_client(validated_url) as client:
                attempt1_messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ]
                parsed, details = await _invoke_chat(client, attempt1_messages)
                if parsed is not None:
                    return ExtractionResult(
                        parsed=parsed,
                        metrics=_make_metrics(schema_valid=True, error_type="none"),
                    )

                if _remaining_budget(started, float(self._timeout_seconds)) <= 0:
                    raise _make_timeout_error()

                retry_triggered = True
                compact_errors = _format_compact_errors(details)
                attempt2_messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                    {
                        "role": "user",
                        "content": (
                            "Your previous JSON output failed schema validation with these "
                            f"structural errors: {compact_errors}. Return ONLY a single valid "
                            "JSON object matching the schema."
                        ),
                    },
                ]
                parsed2, details2 = await _invoke_chat(client, attempt2_messages)
                if parsed2 is not None:
                    return ExtractionResult(
                        parsed=parsed2,
                        metrics=_make_metrics(schema_valid=True, error_type="none"),
                    )

                raise AdapterCallFailedError(
                    "ERR_LLM_SCHEMA_FAILED",
                    (
                        "Local model output failed schema validation after retry; "
                        "please enter details manually."
                    ),
                    502,
                    details=details2,
                    metrics=_make_metrics(schema_valid=False, error_type="schema_validation"),
                )
