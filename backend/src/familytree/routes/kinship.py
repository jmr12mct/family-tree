from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter

from familytree.errors import ErrorResponse
from familytree.kinship import (
    format_kinship_path,
    format_kinship_path_summaries,
    solve_kinship_paths,
    solve_primary_paths_from_ego,
)
from familytree.models import (
    KinshipAnchorLabel,
    KinshipBetweenResponse,
    KinshipFromResponse,
    LanguagePack,
)
from familytree.routes import StoreDep

router = APIRouter(prefix="/api/kinship", tags=["kinship"])


@router.get(
    "/between",
    response_model=KinshipBetweenResponse,
    responses={
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def get_kinship_between(
    egoId: UUID,
    targetId: UUID,
    store: StoreDep,
    pack: LanguagePack = "en-generic",
) -> KinshipBetweenResponse:
    graph = store.get_head_graph()
    paths = solve_kinship_paths(graph, egoId, targetId)
    if egoId == targetId:
        return KinshipBetweenResponse(
            egoId=egoId,
            targetId=targetId,
            pack=pack,
            primary=None,
            secondary=[],
            message="Same person selected.",
        )

    summaries = format_kinship_path_summaries(paths, pack=pack)
    if not summaries:
        return KinshipBetweenResponse(
            egoId=egoId,
            targetId=targetId,
            pack=pack,
            primary=None,
            secondary=[],
            message="No relationship path within 8 hops.",
        )

    return KinshipBetweenResponse(
        egoId=egoId,
        targetId=targetId,
        pack=pack,
        primary=summaries[0],
        secondary=summaries[1:],
        message=None,
    )


@router.get(
    "/from/{egoId}",
    response_model=KinshipFromResponse,
    responses={
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def get_kinship_from(
    egoId: UUID,
    store: StoreDep,
    pack: LanguagePack = "en-generic",
) -> KinshipFromResponse:
    graph = store.get_head_graph()
    primary_paths = solve_primary_paths_from_ego(graph, egoId)

    labels: dict[str, KinshipAnchorLabel] = {}
    for target_id in sorted(primary_paths, key=str):
        resolved = format_kinship_path(primary_paths[target_id], pack=pack)
        labels[str(target_id)] = KinshipAnchorLabel(
            primaryLabel=resolved.primaryLabel,
            romanized=resolved.romanized,
            tamilScript=resolved.tamilScript,
            englishGloss=resolved.englishGloss,
            hopCount=resolved.hopCount,
            isConsanguineal=resolved.isConsanguineal,
            fallbackApplied=resolved.fallbackApplied,
        )

    return KinshipFromResponse(
        egoId=egoId,
        pack=pack,
        labels=labels,
    )
