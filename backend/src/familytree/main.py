from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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
    mark_scope_error_code,
)
from familytree.observability import TelemetryLogger
from familytree.routes import graph, health, ingestion, kinship, people, unions
from familytree.storage import SnapshotStore


def create_app(
    settings: Settings | None = None,
    *,
    init_store: bool = True,
) -> FastAPI:
    resolved_settings = settings if settings is not None else Settings.from_env()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        if getattr(app_instance.state, "store", None) is None:
            app_instance.state.store = SnapshotStore(resolved_settings.db_path)
        try:
            yield
        finally:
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
    app.state.telemetry = TelemetryLogger(resolved_settings.log_dir)
    if init_store:
        app.state.store = SnapshotStore(resolved_settings.db_path)

    # Added first so CORSMiddleware wraps outside SecurityAndLoggingMiddleware.
    app.add_middleware(SecurityAndLoggingMiddleware, settings=resolved_settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved_settings.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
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
            "unhandled_error path=%s exc_type=%s",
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

    return app


app = create_app(init_store=False)


def run_server() -> None:
    settings = Settings.from_env()
    server_app = create_app(settings=settings, init_store=True)
    uvicorn.run(
        server_app,
        host=settings.host,
        port=settings.port,
        access_log=False,
    )


if __name__ == "__main__":
    run_server()
