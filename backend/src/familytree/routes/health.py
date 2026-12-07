from __future__ import annotations

from fastapi import APIRouter

from familytree.models import HealthResponse
from familytree.routes import StoreDep

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health(store: StoreDep) -> HealthResponse:
    return HealthResponse(
        status="ok",
        dbReachable=store.check_health(),
        schemaVersion=1,
    )
