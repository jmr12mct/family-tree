from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from uuid import UUID

from familytree.errors import AppError
from familytree.graph_engine import compare_partial_dates
from familytree.models import (
    EdgeType,
    FamilyGraph,
    KinshipHop,
    KinshipPath,
    Person,
    Seniority,
    SiblingKind,
    Union,
    UnionStatus,
)

_EDGE_TYPE_ORDER: dict[EdgeType, int] = {
    "spouse": 0,
    "up": 1,
    "down": 2,
    "sibling": 3,
}

_UNION_STATUS_PRIORITY: dict[UnionStatus, int] = {
    "active": 0,
    "widowed": 1,
    "divorced": 2,
    "unknown": 3,
}

HopSignature = tuple[tuple[str, str, str, str, str, str], ...]


def canonical_hop_signature(path: KinshipPath) -> HopSignature:
    return tuple(
        (
            h.edgeType,
            h.targetGender,
            h.seniority,
            h.siblingKind or "",
            h.unionStatus or "",
            str(h.nodeId),
        )
        for h in path.hops
    )


def _hops_signature(hops: tuple[KinshipHop, ...]) -> HopSignature:
    return tuple(
        (
            h.edgeType,
            h.targetGender,
            h.seniority,
            h.siblingKind or "",
            h.unionStatus or "",
            str(h.nodeId),
        )
        for h in hops
    )


_CANONICAL_MULTI_HOP_SHAPES: frozenset[tuple[EdgeType, ...]] = frozenset(
    {
        # 2-hop consanguineal
        ("up", "up"),
        ("down", "down"),
        ("up", "sibling"),
        ("sibling", "down"),
        # 2-hop affinal
        ("spouse", "up"),
        ("up", "spouse"),
        ("spouse", "sibling"),
        ("sibling", "spouse"),
        ("down", "spouse"),
        ("spouse", "down"),
        # 3-hop consanguineal (cross & parallel cousins, 3-gen direct Kollu)
        ("up", "sibling", "down"),
        ("up", "up", "up"),
        ("down", "down", "down"),
        # 3-hop affinal (parent's sibling's spouse, Sagalai / Orappadi)
        ("up", "sibling", "spouse"),
        ("spouse", "sibling", "spouse"),
        # 4-hop consanguineal (parent's parallel cousins & reverse)
        ("up", "up", "sibling", "down"),
        ("up", "sibling", "down", "down"),
    }
)


def _hop_shape_rank(hops: Sequence[KinshipHop]) -> int:
    if len(hops) == 1 or tuple(h.edgeType for h in hops) in _CANONICAL_MULTI_HOP_SHAPES:
        return 0
    return 1


def _path_sort_key(path: KinshipPath) -> tuple[int, int, int, HopSignature]:
    if path.hopCount == 1:
        tier = 1
    elif path.affinalHopCount == 0:
        tier = 2
    elif path.affinalHopCount == 1:
        tier = 3
    else:
        tier = 4
    return (tier, path.hopCount, _hop_shape_rank(path.hops), canonical_hop_signature(path))


def resolve_ego_vs_target_seniority(ego: Person, target: Person) -> Seniority:
    cmp = compare_partial_dates(target.birthDate, ego.birthDate)
    if cmp == -1:
        return "elder"
    if cmp == 1:
        return "younger"
    return "unknown"


def _build_kinship_adjacency(
    graph: FamilyGraph,
) -> tuple[dict[UUID, Person], dict[UUID, set[UUID]], dict[UUID, list[KinshipHop]]]:
    people_by_id: dict[UUID, Person] = {
        p.id: p for p in sorted(graph.people, key=lambda p: str(p.id))
    }
    parents_of: dict[UUID, set[UUID]] = {pid: set() for pid in people_by_id}
    parent_union_of: dict[UUID, Union] = {}
    children_of_parent: dict[UUID, list[UUID]] = {pid: [] for pid in people_by_id}

    adjacency: dict[UUID, list[KinshipHop]] = {pid: [] for pid in people_by_id}
    up_down_seen: set[tuple[UUID, EdgeType, UUID]] = set()
    spouse_edges: dict[tuple[UUID, UUID], UnionStatus] = {}

    for union in sorted(graph.unions, key=lambda u: str(u.id)):
        valid_partners = [pid for pid in union.partnerIds if pid in people_by_id]
        valid_children = [cid for cid in union.childIds if cid in people_by_id]

        for cid in valid_children:
            if cid not in parent_union_of:
                parent_union_of[cid] = union
            for pid in valid_partners:
                parents_of[cid].add(pid)
                if cid not in children_of_parent[pid]:
                    children_of_parent[pid].append(cid)
                up_key = (cid, "up", pid)
                if up_key not in up_down_seen:
                    up_down_seen.add(up_key)
                    adjacency[cid].append(
                        KinshipHop(
                            edgeType="up",
                            targetGender=people_by_id[pid].gender,
                            seniority="unknown",
                            siblingKind=None,
                            unionStatus=None,
                            nodeId=pid,
                        )
                    )
                down_key = (pid, "down", cid)
                if down_key not in up_down_seen:
                    up_down_seen.add(down_key)
                    adjacency[pid].append(
                        KinshipHop(
                            edgeType="down",
                            targetGender=people_by_id[cid].gender,
                            seniority="unknown",
                            siblingKind=None,
                            unionStatus=None,
                            nodeId=cid,
                        )
                    )

        if len(union.partnerIds) == 2:
            p1, p2 = union.partnerIds
            if p1 in people_by_id and p2 in people_by_id and p1 != p2:
                for src, dst in ((p1, p2), (p2, p1)):
                    existing_status = spouse_edges.get((src, dst))
                    if (
                        existing_status is None
                        or _UNION_STATUS_PRIORITY[union.unionStatus]
                        < _UNION_STATUS_PRIORITY[existing_status]
                    ):
                        spouse_edges[(src, dst)] = union.unionStatus

    for (src, dst), status in spouse_edges.items():
        adjacency[src].append(
            KinshipHop(
                edgeType="spouse",
                targetGender=people_by_id[dst].gender,
                seniority="unknown",
                siblingKind=None,
                unionStatus=status,
                nodeId=dst,
            )
        )

    sibling_pairs: set[tuple[UUID, UUID]] = set()
    for children in children_of_parent.values():
        n = len(children)
        for i in range(n):
            for j in range(i + 1, n):
                a, b = children[i], children[j]
                if a == b:
                    continue
                pair = (a, b) if str(a) < str(b) else (b, a)
                sibling_pairs.add(pair)

    for a, b in sorted(sibling_pairs, key=lambda pair: (str(pair[0]), str(pair[1]))):
        pu_a = parent_union_of.get(a)
        pu_b = parent_union_of.get(b)
        same_union = pu_a is not None and pu_b is not None and pu_a.id == pu_b.id
        if same_union or (len(parents_of[a]) == 2 and parents_of[a] == parents_of[b]):
            sibling_kind: SiblingKind = "full"
        else:
            sibling_kind = "half"

        if same_union and pu_a is not None and pu_a.birthOrderKnown:
            idx_a = pu_a.childIds.index(a)
            idx_b = pu_a.childIds.index(b)
            if idx_b < idx_a:
                seniority_ab: Seniority = "elder"
                seniority_ba: Seniority = "younger"
            else:
                seniority_ab = "younger"
                seniority_ba = "elder"
        else:
            cmp_ab = compare_partial_dates(people_by_id[b].birthDate, people_by_id[a].birthDate)
            if cmp_ab == -1:
                seniority_ab = "elder"
                seniority_ba = "younger"
            elif cmp_ab == 1:
                seniority_ab = "younger"
                seniority_ba = "elder"
            else:
                seniority_ab = "unknown"
                seniority_ba = "unknown"

        adjacency[a].append(
            KinshipHop(
                edgeType="sibling",
                targetGender=people_by_id[b].gender,
                seniority=seniority_ab,
                siblingKind=sibling_kind,
                unionStatus=None,
                nodeId=b,
            )
        )
        adjacency[b].append(
            KinshipHop(
                edgeType="sibling",
                targetGender=people_by_id[a].gender,
                seniority=seniority_ba,
                siblingKind=sibling_kind,
                unionStatus=None,
                nodeId=a,
            )
        )

    for hops in adjacency.values():
        hops.sort(key=lambda h: (_EDGE_TYPE_ORDER[h.edgeType], str(h.nodeId)))

    return people_by_id, parents_of, adjacency


def _is_suppressed_detour(
    prev_node_id: UUID,
    prev_hop: KinshipHop,
    curr_id: UUID,
    edge: KinshipHop,
    parents_of: dict[UUID, set[UUID]],
) -> bool:
    next_id = edge.nodeId
    # 1. No Sibling up -> down Expansion
    if (
        prev_hop.edgeType == "up"
        and edge.edgeType == "down"
        and bool(parents_of[prev_node_id] & parents_of[next_id])
    ):
        return True
    # 2. No Co-Parent Spouse Detour
    if (
        prev_hop.edgeType == "up"
        and edge.edgeType == "spouse"
        and next_id in parents_of[prev_node_id]
    ):
        return True
    # 3. No Spouse-Backtrack Child Detour
    if (
        prev_hop.edgeType == "spouse"
        and edge.edgeType == "down"
        and prev_node_id in parents_of[next_id]
    ):
        return True
    # 4. No Co-Parent down -> up Detour
    if (
        prev_hop.edgeType == "down"
        and edge.edgeType == "up"
        and next_id in parents_of[curr_id]
    ):
        return True
    # 5. No Sibling Triangle sibling -> sibling Detour
    if (
        prev_hop.edgeType == "sibling"
        and edge.edgeType == "sibling"
        and bool(parents_of[prev_node_id] & parents_of[next_id])
    ):
        return True
    # 6. No Sibling -> Parent Detour (shared parent is direct `up`;
    # non-shared parent is `up -> spouse`)
    if prev_hop.edgeType == "sibling" and edge.edgeType == "up":
        return True
    # 7. No Remarriage / Co-Spouse spouse -> spouse Detour
    if prev_hop.edgeType == "spouse" and edge.edgeType == "spouse":
        return True
    return False


def _reverse_distances(
    target_id: UUID,
    adjacency: dict[UUID, list[KinshipHop]],
    *,
    max_hops: int,
    allow_spouse: bool,
) -> dict[UUID, int]:
    distances: dict[UUID, int] = {target_id: 0}
    queue: deque[UUID] = deque([target_id])
    while queue:
        curr = queue.popleft()
        curr_dist = distances[curr]
        if curr_dist >= max_hops:
            continue
        for edge in adjacency[curr]:
            if not allow_spouse and edge.edgeType == "spouse":
                continue
            if edge.nodeId not in distances:
                distances[edge.nodeId] = curr_dist + 1
                queue.append(edge.nodeId)
    return distances


def _build_kinship_path(
    ego: Person,
    target: Person,
    hops: tuple[KinshipHop, ...],
    people_by_id: dict[UUID, Person],
) -> KinshipPath:
    affinal_count = sum(1 for h in hops if h.edgeType == "spouse")
    if len(hops) == 4 and tuple(h.edgeType for h in hops) == ("up", "up", "sibling", "down"):
        parent_vs_target = resolve_ego_vs_target_seniority(people_by_id[hops[0].nodeId], target)
    else:
        parent_vs_target = "unknown"
    return KinshipPath(
        egoId=ego.id,
        targetId=target.id,
        egoGender=ego.gender,
        targetGender=target.gender,
        egoVsTargetSeniority=resolve_ego_vs_target_seniority(ego, target),
        parentVsTargetSeniority=parent_vs_target,
        hops=list(hops),
        hopCount=len(hops),
        affinalHopCount=affinal_count,
        isConsanguineal=(affinal_count == 0),
    )


def solve_kinship_paths(
    graph: FamilyGraph,
    ego_id: UUID,
    target_id: UUID,
    *,
    max_hops: int = 8,
    max_affinal_hops: int = 2,
    max_two_affinal_hops: int = 3,
    max_paths: int = 8,
) -> list[KinshipPath]:
    people_by_id, parents_of, adjacency = _build_kinship_adjacency(graph)
    if ego_id not in people_by_id or target_id not in people_by_id:
        raise AppError("ERR_NOT_FOUND", "Person not found.", 404)
    if ego_id == target_id or max_hops < 1 or max_paths <= 0:
        return []

    min_dist_to_target = _reverse_distances(
        target_id, adjacency, max_hops=max_hops, allow_spouse=(max_affinal_hops > 0)
    )
    if ego_id not in min_dist_to_target:
        return []

    min_consang_dist_to_target = _reverse_distances(
        target_id, adjacency, max_hops=max_hops, allow_spouse=False
    )

    tier4_cap = min(max_hops, max_two_affinal_hops)
    ego = people_by_id[ego_id]
    target = people_by_id[target_id]
    found_paths: list[KinshipPath] = []

    queue: deque[tuple[UUID, UUID | None, tuple[KinshipHop, ...], int, frozenset[UUID]]] = deque(
        [(ego_id, None, (), 0, frozenset({ego_id}))]
    )

    while queue:
        curr_id, prev_node_id, hops, affinal_count, visited = queue.popleft()
        depth = len(hops)
        if depth >= max_hops:
            continue

        for edge in adjacency[curr_id]:
            next_id = edge.nodeId
            if next_id in visited:
                continue

            new_affinal = affinal_count + (1 if edge.edgeType == "spouse" else 0)
            if new_affinal > max_affinal_hops:
                continue
            if new_affinal >= 2 and depth + 1 > max_two_affinal_hops:
                continue

            if prev_node_id is not None and _is_suppressed_detour(
                prev_node_id, hops[-1], curr_id, edge, parents_of
            ):
                continue

            if new_affinal >= 2:
                rem_min = min_consang_dist_to_target.get(next_id, max_hops + 1)
                if (depth + 1) + rem_min > tier4_cap:
                    continue
            elif new_affinal == max_affinal_hops or (
                new_affinal == 1 and depth + 1 >= max_two_affinal_hops
            ):
                rem_min = min_consang_dist_to_target.get(next_id, max_hops + 1)
                if (depth + 1) + rem_min > max_hops:
                    continue
            else:
                rem_min = min_dist_to_target.get(next_id, max_hops + 1)
                if (depth + 1) + rem_min > max_hops:
                    continue

            new_hops = (*hops, edge)
            if next_id == target_id:
                found_paths.append(_build_kinship_path(ego, target, new_hops, people_by_id))
            else:
                queue.append((next_id, curr_id, new_hops, new_affinal, visited | {next_id}))

    found_paths.sort(key=_path_sort_key)
    return found_paths[:max_paths]


def solve_primary_paths_from_ego(
    graph: FamilyGraph,
    ego_id: UUID,
    *,
    max_hops: int = 8,
    max_affinal_hops: int = 2,
    max_two_affinal_hops: int = 3,
) -> dict[UUID, KinshipPath]:
    people_by_id, parents_of, adjacency = _build_kinship_adjacency(graph)
    if ego_id not in people_by_id:
        raise AppError("ERR_NOT_FOUND", "Person not found.", 404)
    if max_hops < 1:
        return {}

    ego = people_by_id[ego_id]
    results: dict[UUID, KinshipPath] = {}

    bit_of: dict[UUID, int] = {pid: 1 << idx for idx, pid in enumerate(people_by_id)}
    ego_bit = bit_of[ego_id]
    blocked_cache: dict[tuple[UUID, EdgeType, UUID], int] = {}

    def get_blocked_mask(prev_node_id: UUID, prev_edge_type: EdgeType, curr_id: UUID) -> int:
        key = (prev_node_id, prev_edge_type, curr_id)
        cached = blocked_cache.get(key)
        if cached is not None:
            return cached
        dummy_prev = KinshipHop(
            edgeType=prev_edge_type,
            targetGender=people_by_id[curr_id].gender,
            seniority="unknown",
            siblingKind=None,
            unionStatus=None,
            nodeId=curr_id,
        )
        mask = 0
        for idx, edge in enumerate(adjacency[curr_id]):
            if _is_suppressed_detour(prev_node_id, dummy_prev, curr_id, edge, parents_of):
                mask |= 1 << idx
        blocked_cache[key] = mask
        return mask

    # Tier 1: 1-hop direct links (spouse, up, down, sibling)
    for edge in adjacency[ego_id]:
        if edge.edgeType == "spouse" and max_affinal_hops < 1:
            continue
        target_id = edge.nodeId
        if target_id == ego_id:
            continue
        candidate = _build_kinship_path(ego, people_by_id[target_id], (edge,), people_by_id)
        existing = results.get(target_id)
        if existing is None or _path_sort_key(candidate) < _path_sort_key(existing):
            results[target_id] = candidate

    if max_hops == 1:
        return results

    # Phase 1: Tier 2 shortest consanguineal paths (affinalHopCount == 0)
    # Sound Pareto dominance per node: keep path B iff no earlier/lower-sig path A
    # has visited_A <= visited_B and blocked_A <= blocked_B.
    p1_pareto: dict[UUID, list[tuple[int, int]]] = {}
    p1_frontier: list[tuple[UUID, tuple[KinshipHop, ...], int, int]] = [
        (ego_id, (), ego_bit, 0)
    ]
    p1_tier2_best: dict[UUID, tuple[int, int, HopSignature, tuple[KinshipHop, ...]]] = {}

    for depth in range(max_hops):
        new_depth = depth + 1
        expand_next = new_depth < max_hops
        candidates_p1: list[tuple[HopSignature, UUID, tuple[KinshipHop, ...], int, int]] = []

        for curr_id, hops, visited_mask, blocked_mask in p1_frontier:
            for idx, edge in enumerate(adjacency[curr_id]):
                if edge.edgeType == "spouse":
                    continue
                if (blocked_mask >> idx) & 1:
                    continue
                next_id = edge.nodeId
                next_bit = bit_of[next_id]
                if visited_mask & next_bit:
                    continue

                new_hops = (*hops, edge)
                sig = _hops_signature(new_hops)

                if next_id != ego_id and next_id not in results and new_depth >= 2:
                    shape_rank = _hop_shape_rank(new_hops)
                    prev_best = p1_tier2_best.get(next_id)
                    if prev_best is None or (new_depth, shape_rank, sig) < (
                        prev_best[0],
                        prev_best[1],
                        prev_best[2],
                    ):
                        p1_tier2_best[next_id] = (new_depth, shape_rank, sig, new_hops)

                if expand_next:
                    new_visited = visited_mask | next_bit
                    new_blocked = get_blocked_mask(curr_id, edge.edgeType, next_id)
                    candidates_p1.append((sig, next_id, new_hops, new_visited, new_blocked))

        if not expand_next or not candidates_p1:
            break

        candidates_p1.sort(key=lambda item: item[0])
        p1_frontier = []
        for _, next_id, new_hops, new_visited, new_blocked in candidates_p1:
            existing_states = p1_pareto.setdefault(next_id, [])
            if any(
                (v_prev & new_visited) == v_prev and (b_prev & new_blocked) == b_prev
                for v_prev, b_prev in existing_states
            ):
                continue
            existing_states.append((new_visited, new_blocked))
            p1_frontier.append((next_id, new_hops, new_visited, new_blocked))

    for target_id, (_, _, _, best_hops) in p1_tier2_best.items():
        if target_id not in results:
            results[target_id] = _build_kinship_path(
                ego, people_by_id[target_id], best_hops, people_by_id
            )

    # Phase 2: Tier 3 1-affinal paths (affinalHopCount == 1)
    if max_affinal_hops >= 1:
        p2_pareto: dict[tuple[UUID, int], list[tuple[int, int]]] = {}
        p2_frontier: list[tuple[UUID, tuple[KinshipHop, ...], int, int, int]] = [
            (ego_id, (), 0, ego_bit, 0)
        ]
        p2_tier3_best: dict[UUID, tuple[int, int, HopSignature, tuple[KinshipHop, ...]]] = {}

        for depth in range(max_hops):
            new_depth = depth + 1
            expand_next = new_depth < max_hops
            candidates_p2: list[
                tuple[HopSignature, UUID, tuple[KinshipHop, ...], int, int, int]
            ] = []

            for curr_id, hops, affinal_count, visited_mask, blocked_mask in p2_frontier:
                for idx, edge in enumerate(adjacency[curr_id]):
                    if (blocked_mask >> idx) & 1:
                        continue
                    new_affinal = affinal_count + (1 if edge.edgeType == "spouse" else 0)
                    if new_affinal > 1:
                        continue
                    next_id = edge.nodeId
                    next_bit = bit_of[next_id]
                    if visited_mask & next_bit:
                        continue

                    new_hops = (*hops, edge)
                    sig = _hops_signature(new_hops)

                    if (
                        next_id != ego_id
                        and next_id not in results
                        and new_affinal == 1
                        and new_depth >= 2
                    ):
                        shape_rank = _hop_shape_rank(new_hops)
                        prev_best = p2_tier3_best.get(next_id)
                        if prev_best is None or (new_depth, shape_rank, sig) < (
                            prev_best[0],
                            prev_best[1],
                            prev_best[2],
                        ):
                            p2_tier3_best[next_id] = (new_depth, shape_rank, sig, new_hops)

                    if expand_next:
                        new_visited = visited_mask | next_bit
                        new_blocked = get_blocked_mask(curr_id, edge.edgeType, next_id)
                        candidates_p2.append(
                            (sig, next_id, new_hops, new_affinal, new_visited, new_blocked)
                        )

            if not expand_next or not candidates_p2:
                break

            candidates_p2.sort(key=lambda item: item[0])
            p2_frontier = []
            for _, next_id, new_hops, new_affinal, new_visited, new_blocked in candidates_p2:
                state_key = (next_id, new_affinal)
                existing_states = p2_pareto.setdefault(state_key, [])
                if any(
                    (v_prev & new_visited) == v_prev and (b_prev & new_blocked) == b_prev
                    for v_prev, b_prev in existing_states
                ):
                    continue
                existing_states.append((new_visited, new_blocked))
                p2_frontier.append((next_id, new_hops, new_affinal, new_visited, new_blocked))

        for target_id, (_, _, _, best_hops) in p2_tier3_best.items():
            if target_id not in results:
                results[target_id] = _build_kinship_path(
                    ego, people_by_id[target_id], best_hops, people_by_id
                )

    # Phase 3: Tier 4 bounded 2-affinal paths (affinalHopCount == 2, hops <= tier4_cap)
    tier4_cap = min(max_hops, max_two_affinal_hops)
    if max_affinal_hops >= 2 and tier4_cap >= 2:
        p3_pareto: dict[tuple[UUID, int, tuple[EdgeType, ...]], list[tuple[int, int]]] = {}
        p3_frontier: list[tuple[UUID, tuple[KinshipHop, ...], int, int, int]] = [
            (ego_id, (), 0, ego_bit, 0)
        ]
        p3_tier4_best: dict[UUID, tuple[int, int, HopSignature, tuple[KinshipHop, ...]]] = {}

        for depth in range(tier4_cap):
            new_depth = depth + 1
            expand_next = new_depth < tier4_cap
            candidates_p3: list[
                tuple[HopSignature, UUID, tuple[KinshipHop, ...], int, int, int]
            ] = []

            for curr_id, hops, affinal_count, visited_mask, blocked_mask in p3_frontier:
                for idx, edge in enumerate(adjacency[curr_id]):
                    if (blocked_mask >> idx) & 1:
                        continue
                    new_affinal = affinal_count + (1 if edge.edgeType == "spouse" else 0)
                    if new_affinal > 2:
                        continue
                    next_id = edge.nodeId
                    next_bit = bit_of[next_id]
                    if visited_mask & next_bit:
                        continue

                    new_hops = (*hops, edge)
                    sig = _hops_signature(new_hops)

                    if (
                        next_id != ego_id
                        and next_id not in results
                        and new_affinal == 2
                        and new_depth >= 2
                    ):
                        shape_rank = _hop_shape_rank(new_hops)
                        prev_best = p3_tier4_best.get(next_id)
                        if prev_best is None or (new_depth, shape_rank, sig) < (
                            prev_best[0],
                            prev_best[1],
                            prev_best[2],
                        ):
                            p3_tier4_best[next_id] = (new_depth, shape_rank, sig, new_hops)

                    if expand_next:
                        new_visited = visited_mask | next_bit
                        new_blocked = get_blocked_mask(curr_id, edge.edgeType, next_id)
                        candidates_p3.append(
                            (sig, next_id, new_hops, new_affinal, new_visited, new_blocked)
                        )

            if not expand_next or not candidates_p3:
                break

            candidates_p3.sort(key=lambda item: item[0])
            p3_frontier = []
            for _, next_id, new_hops, new_affinal, new_visited, new_blocked in candidates_p3:
                edge_shape: tuple[EdgeType, ...] = tuple(h.edgeType for h in new_hops)
                state_key_p3: tuple[UUID, int, tuple[EdgeType, ...]] = (
                    next_id,
                    new_affinal,
                    edge_shape,
                )
                existing_states = p3_pareto.setdefault(state_key_p3, [])
                if any(
                    (v_prev & new_visited) == v_prev and (b_prev & new_blocked) == b_prev
                    for v_prev, b_prev in existing_states
                ):
                    continue
                existing_states.append((new_visited, new_blocked))
                p3_frontier.append((next_id, new_hops, new_affinal, new_visited, new_blocked))

        for target_id, (_, _, _, best_hops) in p3_tier4_best.items():
            if target_id not in results:
                results[target_id] = _build_kinship_path(
                    ego, people_by_id[target_id], best_hops, people_by_id
                )

    return results
