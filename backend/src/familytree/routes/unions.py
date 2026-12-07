from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from familytree.errors import ErrorResponse
from familytree.graph_engine import (
    create_union,
    delete_union,
    get_union_delete_impact,
    update_union,
)
from familytree.models import (
    GraphMutationResponse,
    UnionCreate,
    UnionDeleteImpactResponse,
    UnionUpdate,
)
from familytree.routes import StoreDep

router = APIRouter(prefix="/api/unions", tags=["unions"])


@router.post(
    "",
    response_model=GraphMutationResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def create_union_endpoint(
    payload: UnionCreate,
    store: StoreDep,
) -> GraphMutationResponse:
    return store.run_mutation("union_create", lambda head: create_union(head, payload))


@router.patch(
    "/{unionId}",
    response_model=GraphMutationResponse,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def update_union_endpoint(
    unionId: UUID,
    payload: UnionUpdate,
    store: StoreDep,
) -> GraphMutationResponse:
    return store.run_mutation(
        "union_update",
        lambda head: update_union(head, unionId, payload),
    )


@router.get(
    "/{unionId}/delete-impact",
    response_model=UnionDeleteImpactResponse,
    responses={
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def get_union_delete_impact_endpoint(
    unionId: UUID,
    store: StoreDep,
) -> UnionDeleteImpactResponse:
    return get_union_delete_impact(store.get_head_graph(), unionId)


@router.delete(
    "/{unionId}",
    response_model=GraphMutationResponse,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def delete_union_endpoint(
    unionId: UUID,
    store: StoreDep,
) -> GraphMutationResponse:
    return store.run_mutation("union_delete", lambda head: delete_union(head, unionId))
