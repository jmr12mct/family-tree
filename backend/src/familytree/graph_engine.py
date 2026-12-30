from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID, uuid4

from familytree.errors import AppError
from familytree.models import (
    MAX_ALIASES,
    MAX_GRAPH_PEOPLE,
    MAX_GRAPH_UNIONS,
    MAX_NOTES_LEN,
    AffectedEntities,
    FamilyGraph,
    Gender,
    MergeFieldOverrides,
    PartialDate,
    Person,
    PersonCreate,
    PersonDeleteImpactResponse,
    PersonUpdate,
    Union,
    UnionCreate,
    UnionDeleteImpactResponse,
    UnionUpdate,
    WarningItem,
    default_placeholder_name,
    normalize_aliases,
)


@dataclass(frozen=True)
class MutationResult:
    graph: FamilyGraph
    warnings: list[WarningItem]
    affected: AffectedEntities


def compare_partial_dates(
    a: PartialDate | None, b: PartialDate | None
) -> Literal[-1, 0, 1] | None:
    """Strict partial-order comparator for PartialDate.

    Compares year, then month (when equal and both present), then day (when equal and both
    present). Returns None whenever insufficient shared precision prevents strict ordering.
    """
    if a is None or b is None:
        return None
    if a.year is None or b.year is None:
        return None
    if a.year < b.year:
        return -1
    if a.year > b.year:
        return 1

    if a.month is None and b.month is None:
        return 0
    if a.month is None or b.month is None:
        return None
    if a.month < b.month:
        return -1
    if a.month > b.month:
        return 1

    if a.day is None and b.day is None:
        return 0
    if a.day is None or b.day is None:
        return None
    if a.day < b.day:
        return -1
    if a.day > b.day:
        return 1
    return 0


def canonicalize_graph(graph: FamilyGraph) -> FamilyGraph:
    sorted_people = sorted(graph.people, key=lambda p: str(p.id))
    sorted_unions = sorted(graph.unions, key=lambda u: str(u.id))
    return FamilyGraph(
        schemaVersion=graph.schemaVersion,
        people=sorted_people,
        unions=sorted_unions,
    )


def normalize_and_prune_unions(
    graph: FamilyGraph,
) -> tuple[FamilyGraph, list[UUID], list[WarningItem]]:
    pruned_ids: list[UUID] = []
    kept_unions: list[Union] = []
    for union in sorted(graph.unions, key=lambda u: str(u.id)):
        if len(union.partnerIds) == 0 or (
            len(union.partnerIds) == 1 and len(union.childIds) == 0
        ):
            pruned_ids.append(union.id)
        else:
            kept_unions.append(union)

    warnings: list[WarningItem] = []
    if pruned_ids:
        warnings.append(
            WarningItem(
                code="WARN_UNION_PRUNED",
                message=f"Automatically pruned {len(pruned_ids)} empty or solo childless union(s).",
                entityIds=list(pruned_ids),
            )
        )
    normalized = canonicalize_graph(
        FamilyGraph(
            schemaVersion=graph.schemaVersion,
            people=graph.people,
            unions=kept_unions,
        )
    )
    return normalized, pruned_ids, warnings


def _validate_union_local_fields(
    union: Union,
    people_by_id: dict[UUID, Person],
    *,
    allow_solo_childless: bool = False,
) -> None:
    if len(union.partnerIds) < 1 or len(union.partnerIds) > 2:
        raise AppError(
            "ERR_INVALID_PARTNER_COUNT",
            "Each union must have 1 or 2 partners.",
            422,
        )
    if len(union.partnerIds) == 2 and union.partnerIds[0] == union.partnerIds[1]:
        raise AppError(
            "ERR_SELF_PARTNER",
            "A person cannot be partnered with themselves.",
            422,
        )
    if len(set(union.partnerIds)) != len(union.partnerIds):
        raise AppError(
            "ERR_DUPLICATE_PARTNER",
            "Union partnerIds must be unique.",
            422,
        )
    if len(set(union.childIds)) != len(union.childIds):
        raise AppError(
            "ERR_DUPLICATE_CHILD",
            "Union childIds must not contain duplicates.",
            422,
        )
    for pid in union.partnerIds:
        if pid not in people_by_id:
            raise AppError(
                "ERR_DANGLING_PERSON_REF",
                "Union references a non-existent partner.",
                422,
            )
    for cid in union.childIds:
        if cid not in people_by_id:
            raise AppError(
                "ERR_DANGLING_PERSON_REF",
                "Union references a non-existent child.",
                422,
            )
    if not allow_solo_childless and len(union.partnerIds) == 1 and len(union.childIds) == 0:
        raise AppError(
            "ERR_EMPTY_SOLO_UNION",
            "Single-partner unions must have at least one child.",
            422,
        )
    if compare_partial_dates(union.endDate, union.startDate) == -1:
        raise AppError(
            "ERR_UNION_END_BEFORE_START",
            "Union endDate cannot be earlier than startDate.",
            422,
        )


def validate_graph(graph: FamilyGraph) -> None:
    if graph.schemaVersion != 1:
        raise AppError(
            "ERR_UNSUPPORTED_SCHEMA_VERSION",
            "Unsupported schemaVersion; expected 1.",
            422,
        )
    if len(graph.people) > MAX_GRAPH_PEOPLE or len(graph.unions) > MAX_GRAPH_UNIONS:
        raise AppError(
            "ERR_VALIDATION_FAILED",
            f"Graph exceeds safety cap ({MAX_GRAPH_PEOPLE} people / {MAX_GRAPH_UNIONS} unions).",
            422,
        )

    people_by_id: dict[UUID, Person] = {}
    for person in graph.people:
        if person.id in people_by_id:
            raise AppError(
                "ERR_DUPLICATE_ENTITY_ID",
                "Graph contains duplicate Person IDs.",
                422,
            )
        if not person.isPlaceholder and not person.displayName.strip():
            raise AppError(
                "ERR_VALIDATION_FAILED",
                "displayName is required for non-placeholder people.",
                422,
            )
        if person.isLiving is True and person.deathDate is not None:
            raise AppError(
                "ERR_LIVING_WITH_DEATH_DATE",
                "Person cannot have isLiving=true with a non-null deathDate.",
                422,
            )
        if compare_partial_dates(person.deathDate, person.birthDate) == -1:
            raise AppError(
                "ERR_DEATH_BEFORE_BIRTH",
                "Person deathDate cannot be earlier than birthDate.",
                422,
            )
        people_by_id[person.id] = person

    unions_by_id: dict[UUID, Union] = {}
    child_parent_union_seen: set[UUID] = set()
    children_of: dict[UUID, list[UUID]] = {pid: [] for pid in people_by_id}
    parents_of: dict[UUID, set[UUID]] = {pid: set() for pid in people_by_id}
    in_degree: dict[UUID, int] = {pid: 0 for pid in people_by_id}

    for union in graph.unions:
        if union.id in unions_by_id:
            raise AppError(
                "ERR_DUPLICATE_ENTITY_ID",
                "Graph contains duplicate Union IDs.",
                422,
            )
        unions_by_id[union.id] = union
        _validate_union_local_fields(union, people_by_id, allow_solo_childless=False)

        for cid in union.childIds:
            if cid in child_parent_union_seen:
                raise AppError(
                    "ERR_MULTIPLE_PARENT_UNIONS",
                    "A person can appear as a child in at most one parent union in v1.",
                    422,
                )
            child_parent_union_seen.add(cid)

        for pid in union.partnerIds:
            parent_person = people_by_id[pid]
            for cid in union.childIds:
                if pid == cid:
                    raise AppError(
                        "ERR_ANCESTRY_CYCLE",
                        "A person cannot be their own parent.",
                        422,
                    )
                child_person = people_by_id[cid]
                if compare_partial_dates(child_person.birthDate, parent_person.birthDate) in (
                    -1,
                    0,
                ):
                    raise AppError(
                        "ERR_CHILD_NOT_YOUNGER_THAN_PARENT",
                        "Child birthDate must be strictly later than parent birthDate.",
                        422,
                    )
                if cid not in parents_of or pid not in parents_of[cid]:
                    children_of[pid].append(cid)
                    parents_of[cid].add(pid)
                    in_degree[cid] += 1

    # Iterative Kahn's topological sort to detect ancestry cycles and build ancestor bitmasks.
    node_ids = sorted(people_by_id.keys(), key=str)
    idx_of = {pid: i for i, pid in enumerate(node_ids)}
    anc_mask: list[int] = [0] * len(node_ids)

    queue: deque[UUID] = deque(pid for pid in node_ids if in_degree[pid] == 0)
    visited_count = 0
    while queue:
        curr = queue.popleft()
        visited_count += 1
        curr_idx = idx_of[curr]
        curr_anc = anc_mask[curr_idx] | (1 << curr_idx)
        for child_id in children_of[curr]:
            child_idx = idx_of[child_id]
            anc_mask[child_idx] |= curr_anc
            in_degree[child_id] -= 1
            if in_degree[child_id] == 0:
                queue.append(child_id)

    if visited_count != len(node_ids):
        raise AppError(
            "ERR_ANCESTRY_CYCLE",
            "Parent-child ancestry graph contains a cycle.",
            422,
        )

    for union in graph.unions:
        if len(union.partnerIds) == 2:
            a_id, b_id = union.partnerIds
            a_idx = idx_of[a_id]
            b_idx = idx_of[b_id]
            a_is_anc_of_b = bool((anc_mask[b_idx] >> a_idx) & 1)
            b_is_anc_of_a = bool((anc_mask[a_idx] >> b_idx) & 1)
            if a_is_anc_of_b or b_is_anc_of_a:
                raise AppError(
                    "ERR_ANCESTOR_DESCENDANT_UNION",
                    "Ancestors and descendants cannot be partners in a union.",
                    422,
                )
            if parents_of[a_id] & parents_of[b_id]:
                raise AppError(
                    "ERR_SIBLING_UNION",
                    "Full or half siblings cannot be partners in a union.",
                    422,
                )


def compute_warnings(graph: FamilyGraph) -> list[WarningItem]:
    people_by_id: dict[UUID, Person] = {p.id: p for p in graph.people}
    parents_of: dict[UUID, set[UUID]] = {p.id: set() for p in graph.people}
    for union in graph.unions:
        for cid in union.childIds:
            if cid in parents_of:
                for pid in union.partnerIds:
                    if pid in people_by_id:
                        parents_of[cid].add(pid)

    def are_siblings(x: UUID, y: UUID) -> bool:
        return x != y and bool(parents_of.get(x, set()) & parents_of.get(y, set()))

    warnings: list[WarningItem] = []
    for union in sorted(graph.unions, key=lambda u: str(u.id)):
        if union.birthOrderKnown and len(union.childIds) >= 2:
            conflicting_children: list[UUID] = []
            for i in range(len(union.childIds)):
                c_i = people_by_id.get(union.childIds[i])
                if c_i is None:
                    continue
                for j in range(i + 1, len(union.childIds)):
                    c_j = people_by_id.get(union.childIds[j])
                    if c_j is None:
                        continue
                    if compare_partial_dates(c_i.birthDate, c_j.birthDate) == 1:
                        if c_i.id not in conflicting_children:
                            conflicting_children.append(c_i.id)
                        if c_j.id not in conflicting_children:
                            conflicting_children.append(c_j.id)
            if conflicting_children:
                warnings.append(
                    WarningItem(
                        code="WARN_BIRTH_ORDER_DATE_CONFLICT",
                        message=(
                            "Birth order is marked known, but child birth dates conflict with "
                            "the listed order."
                        ),
                        entityIds=[union.id, *conflicting_children],
                    )
                )

        if len(union.partnerIds) == 2:
            a_id, b_id = union.partnerIds
            if a_id not in people_by_id or b_id not in people_by_id:
                continue

            is_parallel_cousin = False
            for pa in parents_of.get(a_id, set()):
                ga = people_by_id[pa].gender
                if ga not in ("male", "female"):
                    continue
                for pb in parents_of.get(b_id, set()):
                    if people_by_id[pb].gender == ga and are_siblings(pa, pb):
                        is_parallel_cousin = True
                        break
                if is_parallel_cousin:
                    break
            if is_parallel_cousin:
                warnings.append(
                    WarningItem(
                        code="WARN_PARALLEL_COUSIN_UNION",
                        message=(
                            "Partners appear to be parallel cousins (parents are same-gender "
                            "siblings); please double-check."
                        ),
                        entityIds=[union.id, a_id, b_id],
                    )
                )

            is_aunt_nephew = False
            for aunt_id, nephew_id in ((a_id, b_id), (b_id, a_id)):
                if (
                    people_by_id[aunt_id].gender == "female"
                    and people_by_id[nephew_id].gender == "male"
                ):
                    for py in parents_of.get(nephew_id, set()):
                        if are_siblings(aunt_id, py):
                            is_aunt_nephew = True
                            break
                if is_aunt_nephew:
                    break
            if is_aunt_nephew:
                warnings.append(
                    WarningItem(
                        code="WARN_AUNT_NEPHEW_UNION",
                        message=(
                            "Union pairs an aunt with her nephew; please double-check this "
                            "relationship."
                        ),
                        entityIds=[union.id, a_id, b_id],
                    )
                )

    return warnings


def create_person(
    graph: FamilyGraph,
    payload: PersonCreate,
    person_id: UUID | None = None,
) -> MutationResult:
    new_id = person_id if person_id is not None else uuid4()
    display_name = payload.displayName or default_placeholder_name(payload.gender)
    person = Person(
        id=new_id,
        displayName=display_name,
        aliases=payload.aliases,
        isPlaceholder=payload.isPlaceholder,
        gender=payload.gender,
        birthDate=payload.birthDate,
        deathDate=payload.deathDate,
        isLiving=payload.isLiving,
        nativePlace=payload.nativePlace,
        notes=payload.notes,
    )
    updated_graph = canonicalize_graph(
        FamilyGraph(
            schemaVersion=1,
            people=[*graph.people, person],
            unions=list(graph.unions),
        )
    )
    validate_graph(updated_graph)
    warnings = compute_warnings(updated_graph)
    return MutationResult(
        graph=updated_graph,
        warnings=warnings,
        affected=AffectedEntities(createdPersonId=person.id),
    )


def update_person(
    graph: FamilyGraph,
    person_id: UUID,
    payload: PersonUpdate,
) -> MutationResult:
    people_map = {p.id: p for p in graph.people}
    existing = people_map.get(person_id)
    if existing is None:
        raise AppError("ERR_NOT_FOUND", "Person not found.", 404)

    fs = payload.model_fields_set

    if "isPlaceholder" in fs:
        if payload.isPlaceholder is None:
            raise AppError("ERR_VALIDATION_FAILED", "isPlaceholder cannot be null.", 422)
        new_is_placeholder = payload.isPlaceholder
    else:
        new_is_placeholder = existing.isPlaceholder

    if "gender" in fs:
        if payload.gender is None:
            raise AppError("ERR_VALIDATION_FAILED", "gender cannot be null.", 422)
        new_gender: Gender = payload.gender
    else:
        new_gender = existing.gender

    if "displayName" in fs:
        if payload.displayName is None or not payload.displayName:
            if new_is_placeholder:
                new_display_name = default_placeholder_name(new_gender)
            else:
                raise AppError(
                    "ERR_VALIDATION_FAILED",
                    "displayName is required for non-placeholder people.",
                    422,
                )
        else:
            new_display_name = payload.displayName
    else:
        new_display_name = existing.displayName

    if "aliases" in fs:
        if payload.aliases is None:
            raise AppError("ERR_VALIDATION_FAILED", "aliases cannot be null.", 422)
        raw_aliases = payload.aliases
    else:
        raw_aliases = existing.aliases

    try:
        new_aliases = normalize_aliases(raw_aliases, new_display_name)
    except ValueError as exc:
        raise AppError("ERR_VALIDATION_FAILED", str(exc), 422) from exc

    new_birth_date = payload.birthDate if "birthDate" in fs else existing.birthDate
    new_death_date = payload.deathDate if "deathDate" in fs else existing.deathDate
    new_native_place = payload.nativePlace if "nativePlace" in fs else existing.nativePlace
    new_notes = payload.notes if "notes" in fs else existing.notes

    if "isLiving" in fs and payload.isLiving is True:
        if new_death_date is not None:
            raise AppError(
                "ERR_LIVING_WITH_DEATH_DATE",
                "Person cannot have isLiving=true with a non-null deathDate.",
                422,
            )
        new_is_living: bool | None = True
    elif new_death_date is not None:
        new_is_living = False
    elif "isLiving" in fs:
        new_is_living = payload.isLiving
    else:
        new_is_living = existing.isLiving

    updated_person = Person(
        id=existing.id,
        displayName=new_display_name,
        aliases=new_aliases,
        isPlaceholder=new_is_placeholder,
        gender=new_gender,
        birthDate=new_birth_date,
        deathDate=new_death_date,
        isLiving=new_is_living,
        nativePlace=new_native_place,
        notes=new_notes,
    )
    new_people = [updated_person if p.id == person_id else p for p in graph.people]
    updated_graph = canonicalize_graph(
        FamilyGraph(
            schemaVersion=1,
            people=new_people,
            unions=list(graph.unions),
        )
    )
    validate_graph(updated_graph)
    warnings = compute_warnings(updated_graph)
    return MutationResult(
        graph=updated_graph,
        warnings=warnings,
        affected=AffectedEntities(updatedPersonIds=[person_id]),
    )


def get_person_delete_impact(graph: FamilyGraph, person_id: UUID) -> PersonDeleteImpactResponse:
    if not any(p.id == person_id for p in graph.people):
        raise AppError("ERR_NOT_FOUND", "Person not found.", 404)

    partner_union_count = 0
    child_union_count = 0
    would_prune_union_ids: list[UUID] = []

    for union in sorted(graph.unions, key=lambda u: str(u.id)):
        in_partners = person_id in union.partnerIds
        in_children = person_id in union.childIds
        if in_partners:
            partner_union_count += 1
        if in_children:
            child_union_count += 1
        if in_partners or in_children:
            rem_partners = [p for p in union.partnerIds if p != person_id]
            rem_children = [c for c in union.childIds if c != person_id]
            if len(rem_partners) == 0 or (len(rem_partners) == 1 and len(rem_children) == 0):
                would_prune_union_ids.append(union.id)

    return PersonDeleteImpactResponse(
        personId=person_id,
        partnerUnionCount=partner_union_count,
        childUnionCount=child_union_count,
        wouldPruneUnionIds=would_prune_union_ids,
    )


def delete_person(graph: FamilyGraph, person_id: UUID) -> MutationResult:
    if not any(p.id == person_id for p in graph.people):
        raise AppError("ERR_NOT_FOUND", "Person not found.", 404)

    remaining_people = [p for p in graph.people if p.id != person_id]
    touched_union_ids: list[UUID] = []
    updated_unions: list[Union] = []
    for union in graph.unions:
        new_partners = [pid for pid in union.partnerIds if pid != person_id]
        new_children = [cid for cid in union.childIds if cid != person_id]
        if len(new_partners) != len(union.partnerIds) or len(new_children) != len(union.childIds):
            touched_union_ids.append(union.id)
        updated_unions.append(
            union.model_copy(update={"partnerIds": new_partners, "childIds": new_children})
        )

    pre_prune_graph = FamilyGraph(
        schemaVersion=1,
        people=remaining_people,
        unions=updated_unions,
    )
    pruned_graph, pruned_ids, prune_warnings = normalize_and_prune_unions(pre_prune_graph)
    validate_graph(pruned_graph)
    pruned_set = set(pruned_ids)
    kept_updated_union_ids = sorted(
        [uid for uid in touched_union_ids if uid not in pruned_set],
        key=str,
    )
    warnings = compute_warnings(pruned_graph) + prune_warnings
    return MutationResult(
        graph=pruned_graph,
        warnings=warnings,
        affected=AffectedEntities(
            deletedPersonIds=[person_id],
            updatedUnionIds=kept_updated_union_ids,
            prunedUnionIds=pruned_ids,
        ),
    )


def create_union(
    graph: FamilyGraph,
    payload: UnionCreate,
    union_id: UUID | None = None,
) -> MutationResult:
    if len(payload.partnerIds) < 1 or len(payload.partnerIds) > 2:
        raise AppError(
            "ERR_INVALID_PARTNER_COUNT",
            "Each union must have 1 or 2 partners.",
            422,
        )
    if len(payload.partnerIds) == 1 and len(payload.childIds) == 0:
        raise AppError(
            "ERR_EMPTY_SOLO_UNION",
            "Cannot create a single-partner union with zero children.",
            422,
        )

    new_union = Union(
        id=union_id if union_id is not None else uuid4(),
        partnerIds=list(payload.partnerIds),
        childIds=list(payload.childIds),
        birthOrderKnown=payload.birthOrderKnown,
        unionType=payload.unionType,
        unionStatus=payload.unionStatus,
        startDate=payload.startDate,
        endDate=payload.endDate,
        notes=payload.notes,
    )
    updated_graph = canonicalize_graph(
        FamilyGraph(
            schemaVersion=1,
            people=list(graph.people),
            unions=[*graph.unions, new_union],
        )
    )
    validate_graph(updated_graph)
    warnings = compute_warnings(updated_graph)
    return MutationResult(
        graph=updated_graph,
        warnings=warnings,
        affected=AffectedEntities(createdUnionId=new_union.id),
    )


def update_union(
    graph: FamilyGraph,
    union_id: UUID,
    payload: UnionUpdate,
) -> MutationResult:
    unions_map = {u.id: u for u in graph.unions}
    existing = unions_map.get(union_id)
    if existing is None:
        raise AppError("ERR_NOT_FOUND", "Union not found.", 404)

    fs = payload.model_fields_set

    if "partnerIds" in fs:
        if payload.partnerIds is None:
            raise AppError("ERR_VALIDATION_FAILED", "partnerIds cannot be null.", 422)
        new_partner_ids = list(payload.partnerIds)
    else:
        new_partner_ids = list(existing.partnerIds)

    if "childIds" in fs:
        if payload.childIds is None:
            raise AppError("ERR_VALIDATION_FAILED", "childIds cannot be null.", 422)
        new_child_ids = list(payload.childIds)
    else:
        new_child_ids = list(existing.childIds)

    if "birthOrderKnown" in fs:
        if payload.birthOrderKnown is None:
            raise AppError("ERR_VALIDATION_FAILED", "birthOrderKnown cannot be null.", 422)
        new_birth_order_known = payload.birthOrderKnown
    else:
        new_birth_order_known = existing.birthOrderKnown

    if "unionType" in fs:
        if payload.unionType is None:
            raise AppError("ERR_VALIDATION_FAILED", "unionType cannot be null.", 422)
        new_union_type = payload.unionType
    else:
        new_union_type = existing.unionType

    if "unionStatus" in fs:
        if payload.unionStatus is None:
            raise AppError("ERR_VALIDATION_FAILED", "unionStatus cannot be null.", 422)
        new_union_status = payload.unionStatus
    else:
        new_union_status = existing.unionStatus

    new_start_date = payload.startDate if "startDate" in fs else existing.startDate
    new_end_date = payload.endDate if "endDate" in fs else existing.endDate
    new_notes = payload.notes if "notes" in fs else existing.notes

    updated_union = Union(
        id=existing.id,
        partnerIds=new_partner_ids,
        childIds=new_child_ids,
        birthOrderKnown=new_birth_order_known,
        unionType=new_union_type,
        unionStatus=new_union_status,
        startDate=new_start_date,
        endDate=new_end_date,
        notes=new_notes,
    )

    people_by_id = {p.id: p for p in graph.people}
    # Validate partner count/duplicates/references before detaching or pruning so invalid IDs
    # or 0 partners are never silently pruned away.
    _validate_union_local_fields(updated_union, people_by_id, allow_solo_childless=True)

    detached_from_union_ids: list[UUID] = []
    move_existing = bool(payload.moveExistingChildren) and "childIds" in fs
    target_child_set: set[UUID] = set(new_child_ids) if move_existing else set()

    pre_prune_unions: list[Union] = []
    for u in graph.unions:
        if u.id == union_id:
            pre_prune_unions.append(updated_union)
        elif move_existing and target_child_set:
            remaining_children = [cid for cid in u.childIds if cid not in target_child_set]
            if len(remaining_children) != len(u.childIds):
                detached_from_union_ids.append(u.id)
                pre_prune_unions.append(u.model_copy(update={"childIds": remaining_children}))
            else:
                pre_prune_unions.append(u)
        else:
            pre_prune_unions.append(u)

    pre_prune_graph = FamilyGraph(
        schemaVersion=1,
        people=list(graph.people),
        unions=pre_prune_unions,
    )
    pruned_graph, pruned_ids, prune_warnings = normalize_and_prune_unions(pre_prune_graph)
    validate_graph(pruned_graph)

    warnings = compute_warnings(pruned_graph) + prune_warnings
    pruned_set = set(pruned_ids)
    updated_ids = sorted(
        {uid for uid in [union_id, *detached_from_union_ids] if uid not in pruned_set},
        key=str,
    )
    affected = AffectedEntities(updatedUnionIds=updated_ids, prunedUnionIds=pruned_ids)
    return MutationResult(graph=pruned_graph, warnings=warnings, affected=affected)


def get_union_delete_impact(graph: FamilyGraph, union_id: UUID) -> UnionDeleteImpactResponse:
    union = next((u for u in graph.unions if u.id == union_id), None)
    if union is None:
        raise AppError("ERR_NOT_FOUND", "Union not found.", 404)
    return UnionDeleteImpactResponse(
        unionId=union_id,
        partnerCount=len(union.partnerIds),
        childCount=len(union.childIds),
    )


def delete_union(graph: FamilyGraph, union_id: UUID) -> MutationResult:
    if not any(u.id == union_id for u in graph.unions):
        raise AppError("ERR_NOT_FOUND", "Union not found.", 404)

    updated_graph = canonicalize_graph(
        FamilyGraph(
            schemaVersion=1,
            people=list(graph.people),
            unions=[u for u in graph.unions if u.id != union_id],
        )
    )
    validate_graph(updated_graph)
    warnings = compute_warnings(updated_graph)
    return MutationResult(
        graph=updated_graph,
        warnings=warnings,
        affected=AffectedEntities(deletedUnionIds=[union_id]),
    )


def _is_scalar_empty(field_name: str, value: Any) -> bool:
    if field_name == "gender":
        return value == "unknown"
    return value is None


def merge_people(
    graph: FamilyGraph,
    source_id: UUID,
    target_id: UUID,
    field_overrides: MergeFieldOverrides | None = None,
) -> MutationResult:
    people_by_id = {p.id: p for p in graph.people}
    source = people_by_id.get(source_id)
    target = people_by_id.get(target_id)
    if source is None or target is None:
        raise AppError("ERR_NOT_FOUND", "Source or target person not found.", 404)
    if source_id == target_id:
        raise AppError("ERR_MERGE_SELF", "Cannot merge a person with themselves.", 422)
    for union in graph.unions:
        if source_id in union.partnerIds and target_id in union.partnerIds:
            raise AppError(
                "ERR_MERGE_PARTNERS",
                "Cannot merge two people who are co-partners in a union.",
                422,
            )

    overrides = field_overrides if field_overrides is not None else MergeFieldOverrides()
    ofs = overrides.model_fields_set

    # 1. displayName & placeholder promotion
    if "displayName" in ofs and overrides.displayName is not None:
        if not overrides.displayName.strip():
            raise AppError(
                "ERR_VALIDATION_FAILED",
                "Override displayName cannot be blank.",
                422,
            )
        merged_display_name = overrides.displayName.strip()
        merged_is_placeholder = target.isPlaceholder and source.isPlaceholder
    elif target.isPlaceholder and not source.isPlaceholder:
        merged_is_placeholder = False
        merged_display_name = source.displayName
    else:
        merged_is_placeholder = target.isPlaceholder and source.isPlaceholder
        merged_display_name = target.displayName

    # 2. aliases
    raw_aliases: list[str] = [*target.aliases, *source.aliases]
    if not source.isPlaceholder and (
        source.displayName.casefold() != merged_display_name.casefold()
    ):
        raw_aliases.append(source.displayName)
    if (
        not target.isPlaceholder
        and "displayName" in ofs
        and target.displayName.casefold() != merged_display_name.casefold()
    ):
        raw_aliases.append(target.displayName)
    try:
        merged_aliases = normalize_aliases(raw_aliases, merged_display_name)
    except ValueError as exc:
        raise AppError(
            "ERR_VALIDATION_FAILED",
            f"Merged aliases invalid (max {MAX_ALIASES}): {exc}",
            422,
        ) from exc

    # 3. scalar fields (gender, birthDate, deathDate, isLiving, nativePlace)
    conflict_fields: list[str] = []
    scalar_values: dict[str, Any] = {}
    for field_name in ("gender", "birthDate", "deathDate", "isLiving", "nativePlace"):
        if field_name in ofs:
            override_val = getattr(overrides, field_name)
            if field_name == "gender" and override_val is None:
                raise AppError("ERR_VALIDATION_FAILED", "Override gender cannot be null.", 422)
            scalar_values[field_name] = override_val
            continue

        t_val = getattr(target, field_name)
        s_val = getattr(source, field_name)
        if _is_scalar_empty(field_name, t_val):
            scalar_values[field_name] = s_val
        elif _is_scalar_empty(field_name, s_val):
            scalar_values[field_name] = t_val
        elif t_val == s_val:
            scalar_values[field_name] = t_val
        else:
            scalar_values[field_name] = t_val
            conflict_fields.append(field_name)

    merged_death_date: PartialDate | None = scalar_values["deathDate"]
    merged_is_living: bool | None = scalar_values["isLiving"]
    if merged_death_date is not None:
        if merged_is_living is True:
            raise AppError(
                "ERR_LIVING_WITH_DEATH_DATE",
                "Merged person cannot have isLiving=true with a non-null deathDate.",
                422,
            )
        merged_is_living = False

    # 4. notes
    if "notes" in ofs:
        merged_notes = overrides.notes
    elif target.notes is None:
        merged_notes = source.notes
    elif source.notes is None:
        merged_notes = target.notes
    elif target.notes == source.notes:
        merged_notes = target.notes
    else:
        merged_notes = f"{target.notes}\n\n---\n\n{source.notes}"

    if merged_notes is not None and len(merged_notes) > MAX_NOTES_LEN:
        raise AppError(
            "ERR_VALIDATION_FAILED",
            f"Merged notes exceed maximum length of {MAX_NOTES_LEN} characters.",
            422,
        )

    merged_target = Person(
        id=target.id,
        displayName=merged_display_name,
        aliases=merged_aliases,
        isPlaceholder=merged_is_placeholder,
        gender=scalar_values["gender"],
        birthDate=scalar_values["birthDate"],
        deathDate=merged_death_date,
        isLiving=merged_is_living,
        nativePlace=scalar_values["nativePlace"],
        notes=merged_notes,
    )

    # 5. Rewire unions & deduplicate lists preserving first-seen order
    rewired_unions: list[Union] = []
    touched_union_ids: list[UUID] = []
    for union in graph.unions:
        new_partners: list[UUID] = []
        for pid in union.partnerIds:
            mapped = target_id if pid == source_id else pid
            if mapped not in new_partners:
                new_partners.append(mapped)

        new_children: list[UUID] = []
        for cid in union.childIds:
            mapped = target_id if cid == source_id else cid
            if mapped not in new_children:
                new_children.append(mapped)

        if new_partners != union.partnerIds or new_children != union.childIds:
            touched_union_ids.append(union.id)
        rewired_unions.append(
            union.model_copy(update={"partnerIds": new_partners, "childIds": new_children})
        )

    remaining_people = [
        merged_target if p.id == target_id else p
        for p in graph.people
        if p.id != source_id
    ]
    pre_prune_graph = FamilyGraph(
        schemaVersion=1,
        people=remaining_people,
        unions=rewired_unions,
    )
    pruned_graph, pruned_ids, prune_warnings = normalize_and_prune_unions(pre_prune_graph)
    validate_graph(pruned_graph)

    pruned_set = set(pruned_ids)
    kept_updated_union_ids = sorted(
        [uid for uid in touched_union_ids if uid not in pruned_set],
        key=str,
    )

    warnings = compute_warnings(pruned_graph) + prune_warnings
    if conflict_fields:
        warnings.append(
            WarningItem(
                code="WARN_MERGE_FIELD_CONFLICT",
                message=(
                    "Merge kept target values for conflicting non-empty fields: "
                    + ", ".join(conflict_fields)
                ),
                entityIds=[target_id],
                fields=conflict_fields,
            )
        )

    return MutationResult(
        graph=pruned_graph,
        warnings=warnings,
        affected=AffectedEntities(
            updatedPersonIds=[target_id],
            updatedUnionIds=kept_updated_union_ids,
            deletedPersonIds=[source_id],
            prunedUnionIds=pruned_ids,
        ),
    )


def import_graph(imported: FamilyGraph) -> MutationResult:
    if imported.schemaVersion != 1:
        raise AppError(
            "ERR_UNSUPPORTED_SCHEMA_VERSION",
            "Unsupported schemaVersion; expected 1.",
            422,
        )
    if len(imported.people) > MAX_GRAPH_PEOPLE or len(imported.unions) > MAX_GRAPH_UNIONS:
        raise AppError(
            "ERR_VALIDATION_FAILED",
            f"Graph exceeds safety cap ({MAX_GRAPH_PEOPLE} people / {MAX_GRAPH_UNIONS} unions).",
            422,
        )

    people_by_id: dict[UUID, Person] = {}
    for person in imported.people:
        if person.id in people_by_id:
            raise AppError(
                "ERR_DUPLICATE_ENTITY_ID",
                "Graph contains duplicate Person IDs.",
                422,
            )
        people_by_id[person.id] = person

    unions_by_id: set[UUID] = set()
    for union in imported.unions:
        if union.id in unions_by_id:
            raise AppError(
                "ERR_DUPLICATE_ENTITY_ID",
                "Graph contains duplicate Union IDs.",
                422,
            )
        unions_by_id.add(union.id)
        # Validate partner counts, duplicates, and dangling references before pruning
        # solo childless unions, so 0-partner or invalid unions are always rejected.
        _validate_union_local_fields(union, people_by_id, allow_solo_childless=True)

    pruned_graph, pruned_ids, prune_warnings = normalize_and_prune_unions(imported)
    validate_graph(pruned_graph)
    warnings = compute_warnings(pruned_graph) + prune_warnings
    return MutationResult(
        graph=pruned_graph,
        warnings=warnings,
        affected=AffectedEntities(prunedUnionIds=pruned_ids),
    )
