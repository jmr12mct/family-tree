from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response

from familytree.config import Settings
from familytree.errors import (
    AppError,
    ErrorBody,
    ErrorResponse,
    sanitize_pydantic_errors,
)
from familytree.llm import OllamaAdapter
from familytree.middleware import (
    SecurityAndLoggingMiddleware,
    error_logger,
    get_scope_request_id,
    mark_scope_error_code,
)
from familytree.observability import TelemetryLogger
from familytree.routes import graph, health, ingestion, kinship, people, unions
from familytree.storage import SnapshotStore


def create_app(
    settings: Settings | None = None,
    *,
    init_store: bool = True,
    warmup_on_startup: bool = False,
) -> FastAPI:
    resolved_settings = settings if settings is not None else Settings.from_env()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        if getattr(app_instance.state, "store", None) is None:
            app_instance.state.store = SnapshotStore(resolved_settings.db_path)
        if warmup_on_startup:
            adapter = getattr(app_instance.state, "llm_adapter", None)
            if isinstance(adapter, OllamaAdapter):
                adapter.start_warmup()
        try:
            yield
        finally:
            adapter = getattr(app_instance.state, "llm_adapter", None)
            if isinstance(adapter, OllamaAdapter):
                await adapter.cancel_warmup()
            telemetry = getattr(app_instance.state, "telemetry", None)
            if isinstance(telemetry, TelemetryLogger):
                telemetry.shutdown()
            store = getattr(app_instance.state, "store", None)
            if isinstance(store, SnapshotStore):
                store.close()

    app = FastAPI(
        title="FamilyTree API",
        version="0.1.0",
        description="Local-first deterministic Family Tree DAG API.",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.llm_adapter = OllamaAdapter(resolved_settings)
    app.state.telemetry = TelemetryLogger(
        resolved_settings.log_dir,
        max_bytes=resolved_settings.log_max_bytes,
        backup_count=resolved_settings.log_backup_count,
    )
    if init_store:
        app.state.store = SnapshotStore(resolved_settings.db_path)

    # Added first so CORSMiddleware wraps outside SecurityAndLoggingMiddleware.
    app.add_middleware(SecurityAndLoggingMiddleware, settings=resolved_settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved_settings.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        mark_scope_error_code(request.scope, exc.code)
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.to_response().model_dump(mode="json"),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        code, message, details = sanitize_pydantic_errors(exc.errors())
        mark_scope_error_code(request.scope, code)
        body = ErrorResponse(
            error=ErrorBody(code=code, message=message, details=details)
        )
        return JSONResponse(
            status_code=422,
            content=body.model_dump(mode="json"),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        mark_scope_error_code(request.scope, "ERR_INTERNAL_ERROR")
        error_logger.error(
            "unhandled_error request_id=%s path=%s exc_type=%s",
            get_scope_request_id(request.scope),
            request.url.path,
            type(exc).__name__,
        )
        body = ErrorResponse(
            error=ErrorBody(
                code="ERR_INTERNAL_ERROR",
                message="An unexpected internal error occurred.",
                details=[],
            )
        )
        return JSONResponse(
            status_code=500,
            content=body.model_dump(mode="json"),
        )

    app.include_router(health.router)
    app.include_router(graph.router)
    app.include_router(people.router)
    app.include_router(unions.router)
    app.include_router(kinship.router)
    app.include_router(ingestion.router)

    static_root = _resolve_static_root(resolved_settings.static_dir)
    if static_root is not None:
        _register_static_fallback(app, static_root)

    return app


def _resolve_static_root(configured_dir: Path | None) -> Path | None:
    candidate = (
        configured_dir
        if configured_dir is not None
        else Path(__file__).resolve().parents[3] / "frontend" / "dist"
    )
    if (candidate / "index.html").is_file():
        return candidate.resolve()
    return None


def _not_found_json_response(request: Request, message: str) -> JSONResponse:
    err = AppError("ERR_NOT_FOUND", message, 404)
    mark_scope_error_code(request.scope, err.code)
    return JSONResponse(
        status_code=err.status_code,
        content=err.to_response().model_dump(mode="json"),
    )


def _register_static_fallback(app: FastAPI, static_root: Path) -> None:
    index_file = static_root / "index.html"

    @app.exception_handler(StarletteHTTPException)
    async def handle_static_spa_fallback(
        request: Request, exc: StarletteHTTPException
    ) -> Response:
        if exc.status_code != 404:
            return await http_exception_handler(request, exc)

        rel_path = request.url.path.lstrip("/").replace("\\", "/")
        if rel_path == "api" or rel_path.startswith("api/"):
            return _not_found_json_response(request, "Endpoint not found.")

        if request.method not in {"GET", "HEAD"}:
            return await http_exception_handler(request, exc)

        try:
            target = (static_root / rel_path).resolve()
        except (OSError, ValueError):
            return _not_found_json_response(request, "Resource not found.")

        if not target.is_relative_to(static_root):
            return _not_found_json_response(request, "Resource not found.")

        if target.is_file():
            if target == index_file:
                return FileResponse(target, headers={"Cache-Control": "no-cache"})
            return FileResponse(target)

        rel_parts = target.relative_to(static_root).parts
        if rel_parts and rel_parts[0] == "assets":
            return _not_found_json_response(request, "Static asset not found.")

        return FileResponse(index_file, headers={"Cache-Control": "no-cache"})


app = create_app(init_store=False)


def run_server() -> None:
    settings = Settings.from_env()
    server_app = create_app(
        settings=settings,
        init_store=True,
        warmup_on_startup=settings.ollama_warmup_on_startup,
    )
    uvicorn.run(
        server_app,
        host=settings.host,
        port=settings.port,
        access_log=False,
    )


if __name__ == "__main__":
    run_server()
