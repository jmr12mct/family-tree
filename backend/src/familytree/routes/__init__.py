from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from familytree.errors import AppError
from familytree.storage import SnapshotStore


def get_store(request: Request) -> SnapshotStore:
    store = getattr(request.app.state, "store", None)
    if not isinstance(store, SnapshotStore):
        raise AppError("ERR_INTERNAL_ERROR", "Snapshot store is not initialized.", 500)
    return store


StoreDep = Annotated[SnapshotStore, Depends(get_store)]
