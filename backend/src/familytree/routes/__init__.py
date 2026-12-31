from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from familytree.errors import AppError
from familytree.observability import TelemetryLogger
from familytree.storage import SnapshotStore


def get_store(request: Request) -> SnapshotStore:
    store = getattr(request.app.state, "store", None)
    if not isinstance(store, SnapshotStore):
        raise AppError("ERR_INTERNAL_ERROR", "Snapshot store is not initialized.", 500)
    return store


def get_telemetry(request: Request) -> TelemetryLogger:
    telemetry = getattr(request.app.state, "telemetry", None)
    if not isinstance(telemetry, TelemetryLogger):
        raise AppError("ERR_INTERNAL_ERROR", "Telemetry logger is not initialized.", 500)
    return telemetry


StoreDep = Annotated[SnapshotStore, Depends(get_store)]
TelemetryDep = Annotated[TelemetryLogger, Depends(get_telemetry)]

__all__ = [
    "StoreDep",
    "TelemetryDep",
    "get_store",
    "get_telemetry",
]
