from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from familytree.config import CRUD_MAX_BYTES, IMPORT_MAX_BYTES, Settings
from familytree.errors import AppError

access_logger = logging.getLogger("familytree.access")
error_logger = logging.getLogger("familytree.error")

_MUTATING_METHODS: frozenset[str] = frozenset({"POST", "PATCH", "DELETE"})
_BODY_CT_METHODS: frozenset[str] = frozenset({"POST", "PATCH"})


def _extract_origin_from_url(raw_url: str) -> str | None:
    cleaned = raw_url.strip()
    if not cleaned or cleaned.lower() == "null":
        return None
    try:
        parsed = urlsplit(cleaned)
    except ValueError:
        return None
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    hostname = (parsed.hostname or "").lower()
    if not hostname:
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    port_part = f":{port}" if port is not None else ""
    host_display = f"[{hostname}]" if ":" in hostname else hostname
    return f"{parsed.scheme.lower()}://{host_display}{port_part}"


def resolve_request_id(raw_header: str | None) -> str:
    if raw_header is None:
        return str(uuid4())
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in raw_header):
        return str(uuid4())
    cleaned = raw_header.strip()
    if not cleaned or len(cleaned) > 64:
        return str(uuid4())
    if any(ch.isspace() for ch in cleaned):
        return str(uuid4())
    try:
        return str(UUID(cleaned))
    except ValueError:
        return str(uuid4())


def get_scope_request_id(scope: Scope) -> str:
    state = scope.get("state")
    if isinstance(state, dict):
        raw = state.get("familytree_request_id")
        if isinstance(raw, str):
            return resolve_request_id(raw)
    return str(uuid4())


def _json_error_response(app_err: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=app_err.status_code,
        content=app_err.to_response().model_dump(mode="json"),
    )


class SecurityAndLoggingMiddleware:
    """Pure ASGI middleware enforcing CSRF origin checks, Content-Type, streaming
    payload caps, and PII-safe access logging without buffering request bodies.
    """

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.allowed_origins: frozenset[str] = frozenset(settings.allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        method = str(scope.get("method", "GET")).upper()
        path = str(scope.get("path", "/"))
        headers_dict: dict[str, str] = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }
        request_id = resolve_request_id(headers_dict.get("x-request-id"))
        state = scope.setdefault("state", {})
        if isinstance(state, dict):
            state["familytree_request_id"] = request_id

        status_code = 500
        error_code: str | None = None
        response_started = False

        async def send_and_record(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = int(message["status"])
                raw_headers = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.lower() != b"x-request-id"
                ]
                raw_headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": raw_headers}
            await send(message)

        try:
            if method in _MUTATING_METHODS:
                origin_header = headers_dict.get("origin")
                if origin_header is not None:
                    normalized_origin = _extract_origin_from_url(origin_header)
                    if (
                        normalized_origin is None
                        or normalized_origin not in self.allowed_origins
                    ):
                        raise AppError(
                            "ERR_FORBIDDEN_ORIGIN",
                            "Request origin is not in the loopback allowlist.",
                            403,
                        )
                else:
                    referer_header = headers_dict.get("referer")
                    if referer_header is not None:
                        normalized_ref = _extract_origin_from_url(referer_header)
                        if (
                            normalized_ref is None
                            or normalized_ref not in self.allowed_origins
                        ):
                            raise AppError(
                                "ERR_FORBIDDEN_ORIGIN",
                                "Request referer origin is not in the loopback allowlist.",
                                403,
                            )

            if method in _BODY_CT_METHODS:
                raw_ct = headers_dict.get("content-type", "")
                media_type = raw_ct.split(";", 1)[0].strip().lower()
                if media_type != "application/json":
                    raise AppError(
                        "ERR_UNSUPPORTED_MEDIA_TYPE",
                        "Content-Type must be application/json.",
                        415,
                    )

            max_bytes = (
                IMPORT_MAX_BYTES
                if method == "POST" and path == "/api/graph/import"
                else CRUD_MAX_BYTES
            )

            content_length_raw = headers_dict.get("content-length")
            if content_length_raw is not None:
                try:
                    content_length = int(content_length_raw.strip())
                except ValueError as exc:
                    raise AppError(
                        "ERR_VALIDATION_FAILED",
                        "Invalid Content-Length header.",
                        422,
                    ) from exc
                if content_length < 0:
                    raise AppError(
                        "ERR_VALIDATION_FAILED",
                        "Invalid Content-Length header.",
                        422,
                    )
                if content_length > max_bytes:
                    raise AppError(
                        "ERR_PAYLOAD_TOO_LARGE",
                        f"Request payload exceeds {max_bytes} byte limit.",
                        413,
                    )

            if method in _BODY_CT_METHODS:
                chunks: list[bytes] = []
                bytes_received = 0
                while True:
                    message = await receive()
                    msg_type = message.get("type")
                    if msg_type == "http.disconnect":
                        raise AppError(
                            "ERR_VALIDATION_FAILED",
                            "Client disconnected before completing request body.",
                            400,
                        )
                    if msg_type == "http.request":
                        body_chunk = bytes(message.get("body", b""))
                        bytes_received += len(body_chunk)
                        if bytes_received > max_bytes:
                            raise AppError(
                                "ERR_PAYLOAD_TOO_LARGE",
                                f"Request payload exceeds {max_bytes} byte limit.",
                                413,
                            )
                        chunks.append(body_chunk)
                        if not message.get("more_body", False):
                            break

                full_body = b"".join(chunks)
                body_sent = False

                async def replay_receive() -> Message:
                    nonlocal body_sent
                    if not body_sent:
                        body_sent = True
                        return {
                            "type": "http.request",
                            "body": full_body,
                            "more_body": False,
                        }
                    return await receive()

                await self.app(scope, replay_receive, send_and_record)
            else:
                await self.app(scope, receive, send_and_record)
            tracked = scope.get("state")
            if isinstance(tracked, dict):
                raw_err_code = tracked.get("familytree_error_code")
                if isinstance(raw_err_code, str):
                    error_code = raw_err_code

        except AppError as app_err:
            error_code = app_err.code
            status_code = app_err.status_code
            if not response_started:
                resp = _json_error_response(app_err)
                await resp(scope, receive, send_and_record)
        except Exception as exc:
            error_code = "ERR_INTERNAL_ERROR"
            status_code = 500
            error_logger.error(
                "unhandled_middleware_error request_id=%s path=%s exc_type=%s",
                request_id,
                path,
                type(exc).__name__,
            )
            if not response_started:
                resp = _json_error_response(
                    AppError(
                        "ERR_INTERNAL_ERROR",
                        "An unexpected internal error occurred.",
                        500,
                    )
                )
                await resp(scope, receive, send_and_record)
        finally:
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            access_logger.info(
                "request_id=%s method=%s path=%s status=%d error_code=%s latency_ms=%.2f",
                request_id,
                method,
                path,
                status_code,
                error_code or "-",
                latency_ms,
            )


def mark_scope_error_code(scope: Scope, code: str) -> None:
    state = scope.setdefault("state", {})
    if isinstance(state, dict):
        state["familytree_error_code"] = code


RouteCallable = Callable[..., Awaitable[object]]
