from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from familytree.errors import ErrorResponse
from familytree.graph_engine import (
    create_person,
    delete_person,
    get_person_delete_impact,
    merge_people,
    update_person,
)
from familytree.models import (
    GraphMutationResponse,
    MergePeopleRequest,
    PersonCreate,
    PersonDeleteImpactResponse,
    PersonUpdate,
)
from familytree.routes import StoreDep

router = APIRouter(prefix="/api/people", tags=["people"])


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
def create_person_endpoint(
    payload: PersonCreate,
    store: StoreDep,
) -> GraphMutationResponse:
    return store.run_mutation("person_create", lambda head: create_person(head, payload))


@router.post(
    "/merge",
    response_model=GraphMutationResponse,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def merge_people_endpoint(
    payload: MergePeopleRequest,
    store: StoreDep,
) -> GraphMutationResponse:
    return store.run_mutation(
        "person_merge",
        lambda head: merge_people(
            head,
            payload.sourceId,
            payload.targetId,
            payload.fieldOverrides,
        ),
    )


@router.patch(
    "/{personId}",
    response_model=GraphMutationResponse,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def update_person_endpoint(
    personId: UUID,
    payload: PersonUpdate,
    store: StoreDep,
) -> GraphMutationResponse:
    return store.run_mutation(
        "person_update",
        lambda head: update_person(head, personId, payload),
    )


@router.get(
    "/{personId}/delete-impact",
    response_model=PersonDeleteImpactResponse,
    responses={
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def get_person_delete_impact_endpoint(
    personId: UUID,
    store: StoreDep,
) -> PersonDeleteImpactResponse:
    return get_person_delete_impact(store.get_head_graph(), personId)


@router.delete(
    "/{personId}",
    response_model=GraphMutationResponse,
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def delete_person_endpoint(
    personId: UUID,
    store: StoreDep,
) -> GraphMutationResponse:
    return store.run_mutation("person_delete", lambda head: delete_person(head, personId))
