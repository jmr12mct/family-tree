from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from familytree.errors import AppError
from familytree.graph_engine import validate_graph
from familytree.kinship import (
    format_kinship_path,
    format_kinship_paths,
    resolve_ego_vs_target_seniority,
    solve_kinship_paths,
    solve_primary_paths_from_ego,
)
from familytree.models import FamilyGraph, Gender, PartialDate, Person, Union


def _person(
    name: str,
    *,
    gender: Gender = "unknown",
    birth_year: int | None = None,
    birth_month: int | None = None,
    birth_day: int | None = None,
) -> Person:
    birth_date = (
        PartialDate(year=birth_year, month=birth_month, day=birth_day)
        if (birth_year is not None or birth_month is not None or birth_day is not None)
        else None
    )
    return Person(
        id=uuid4(),
        displayName=name,
        gender=gender,
        birthDate=birth_date,
    )


def _union(
    partners: list[UUID],
    children: list[UUID] | None = None,
    *,
    birth_order_known: bool = False,
    union_status: str = "active",
) -> Union:
    return Union(
        id=uuid4(),
        partnerIds=partners,
        childIds=children or [],
        birthOrderKnown=birth_order_known,
        unionStatus=union_status,  # type: ignore[arg-type]
    )


def test_missing_person_raises_not_found_and_self_returns_empty() -> None:
    alice = _person("Alice", gender="female")
    graph = FamilyGraph(schemaVersion=1, people=[alice], unions=[])
    missing = uuid4()

    with pytest.raises(AppError) as exc1:
        solve_kinship_paths(graph, alice.id, missing)
    assert exc1.value.code == "ERR_NOT_FOUND"
    assert exc1.value.status_code == 404

    with pytest.raises(AppError) as exc2:
        solve_kinship_paths(graph, missing, alice.id)
    assert exc2.value.code == "ERR_NOT_FOUND"

    with pytest.raises(AppError) as exc3:
        solve_primary_paths_from_ego(graph, missing)
    assert exc3.value.code == "ERR_NOT_FOUND"

    assert solve_kinship_paths(graph, alice.id, alice.id) == []
    assert solve_primary_paths_from_ego(graph, alice.id) == {}


def test_direct_one_hop_and_spouse_status_priority() -> None:
    father = _person("Arun", gender="male", birth_year=1960)
    mother = _person("Meena", gender="female", birth_year=1963)
    child = _person("Karthik", gender="male", birth_year=1990)
    divorced_union = _union([father.id, mother.id], [child.id], union_status="divorced")
    remarried_union = _union([father.id, mother.id], [], union_status="active")
    graph = FamilyGraph(
        schemaVersion=1,
        people=[father, mother, child],
        unions=[divorced_union, remarried_union],
    )
    validate_graph(graph)

    spouse_paths = solve_kinship_paths(graph, father.id, mother.id)
    assert len(spouse_paths) == 1
    assert spouse_paths[0].hopCount == 1
    assert spouse_paths[0].hops[0].edgeType == "spouse"
    assert spouse_paths[0].hops[0].unionStatus == "active"
    assert spouse_paths[0].affinalHopCount == 1
    assert spouse_paths[0].isConsanguineal is False

    up_paths = solve_kinship_paths(graph, child.id, father.id)
    assert len(up_paths) == 1
    assert up_paths[0].hops[0].edgeType == "up"
    assert up_paths[0].isConsanguineal is True

    down_paths = solve_kinship_paths(graph, mother.id, child.id)
    assert len(down_paths) == 1
    assert down_paths[0].hops[0].edgeType == "down"


def test_seniority_birth_order_known_dates_and_half_siblings() -> None:
    dad = _person("Dad", gender="male")
    mom1 = _person("Mom1", gender="female")
    mom2 = _person("Mom2", gender="female")
    s1 = _person("Sib1", gender="male")
    s2 = _person("Sib2", gender="female")
    half_s = _person("HalfSib", gender="male")

    u1 = _union([dad.id, mom1.id], [s1.id, s2.id], birth_order_known=True)
    u2 = _union([dad.id, mom2.id], [half_s.id], birth_order_known=False)
    graph = FamilyGraph(schemaVersion=1, people=[dad, mom1, mom2, s1, s2, half_s], unions=[u1, u2])
    validate_graph(graph)

    # birthOrderKnown=True resolves seniority without dates
    p_1_to_2 = solve_kinship_paths(graph, s1.id, s2.id)
    assert len(p_1_to_2) == 1
    assert p_1_to_2[0].hops[0].edgeType == "sibling"
    assert p_1_to_2[0].hops[0].siblingKind == "full"
    assert p_1_to_2[0].hops[0].seniority == "younger"

    p_2_to_1 = solve_kinship_paths(graph, s2.id, s1.id)
    assert len(p_2_to_1) == 1
    assert p_2_to_1[0].hops[0].seniority == "elder"

    # Dateless cross-union half-siblings must resolve deterministically to "unknown"
    p_half = solve_kinship_paths(graph, s1.id, half_s.id)
    assert len(p_half) == 1
    assert p_half[0].hops[0].edgeType == "sibling"
    assert p_half[0].hops[0].siblingKind == "half"
    assert p_half[0].hops[0].seniority == "unknown"


def test_birth_order_known_overrides_dates_and_false_uses_dates() -> None:
    p1 = _person("Parent1", gender="male", birth_year=1950)
    p2 = _person("Parent2", gender="female", birth_year=1952)
    older_date = _person("C1", gender="male", birth_year=1980)
    younger_date = _person("C2", gender="male", birth_year=1985)

    # birthOrderKnown=True puts younger_date first in childIds -> authoritative elder
    u_known = _union([p1.id, p2.id], [younger_date.id, older_date.id], birth_order_known=True)
    g_known = FamilyGraph(
        schemaVersion=1, people=[p1, p2, older_date, younger_date], unions=[u_known]
    )
    paths_known = solve_kinship_paths(g_known, older_date.id, younger_date.id)
    assert paths_known[0].hops[0].seniority == "elder"
    assert resolve_ego_vs_target_seniority(older_date, younger_date) == "younger"

    # birthOrderKnown=False uses PartialDate comparison
    u_unknown = _union([p1.id, p2.id], [younger_date.id, older_date.id], birth_order_known=False)
    g_unknown = FamilyGraph(
        schemaVersion=1, people=[p1, p2, older_date, younger_date], unions=[u_unknown]
    )
    paths_unknown = solve_kinship_paths(g_unknown, older_date.id, younger_date.id)
    assert paths_unknown[0].hops[0].seniority == "younger"


def test_detour_suppressions_and_step_preservation() -> None:
    dad = _person("Dad", gender="male", birth_year=1960)
    mom = _person("Mom", gender="female", birth_year=1962)
    step_dad = _person("StepDad", gender="male", birth_year=1959)
    ego = _person("Ego", gender="male", birth_year=1990)
    sis = _person("Sis", gender="female", birth_year=1992)
    bro_in_law = _person("BroInLaw", gender="male", birth_year=1989)
    step_child = _person("StepChild", gender="female", birth_year=2012)
    ego_spouse = _person("EgoSpouse", gender="female", birth_year=1991)
    shared_child = _person("SharedChild", gender="male", birth_year=2020)

    u_parents = _union([dad.id, mom.id], [ego.id, sis.id])
    u_mom_step = _union([mom.id, step_dad.id], [], union_status="active")
    u_ego_spouse = _union([ego.id, ego_spouse.id], [shared_child.id])
    u_spouse_prev = _union([ego_spouse.id], [step_child.id])
    u_sis = _union([sis.id, bro_in_law.id], [])

    graph = FamilyGraph(
        schemaVersion=1,
        people=[dad, mom, step_dad, ego, sis, bro_in_law, step_child, ego_spouse, shared_child],
        unions=[u_parents, u_mom_step, u_ego_spouse, u_spouse_prev, u_sis],
    )
    validate_graph(graph)

    # Rule 1: sibling uses 1-hop sibling, no up -> down
    sis_paths = solve_kinship_paths(graph, ego.id, sis.id)
    assert len(sis_paths) == 1
    assert [h.edgeType for h in sis_paths[0].hops] == ["sibling"]

    # Rule 2: co-parent up -> spouse suppressed, true step-parent up -> spouse preserved
    dad_paths = solve_kinship_paths(graph, ego.id, dad.id)
    assert [h.edgeType for h in dad_paths[0].hops] == ["up"]
    assert not any([h.edgeType for h in p.hops] == ["up", "spouse"] for p in dad_paths)

    step_dad_paths = solve_kinship_paths(graph, ego.id, step_dad.id)
    assert [h.edgeType for h in step_dad_paths[0].hops] == ["up", "spouse"]

    # Rule 3: spouse -> down to shared child suppressed, true step-child spouse -> down preserved
    shared_paths = solve_kinship_paths(graph, ego.id, shared_child.id)
    assert [h.edgeType for h in shared_paths[0].hops] == ["down"]
    assert not any([h.edgeType for h in p.hops] == ["spouse", "down"] for p in shared_paths)

    step_child_paths = solve_kinship_paths(graph, ego.id, step_child.id)
    assert any([h.edgeType for h in p.hops] == ["spouse", "down"] for p in step_child_paths)


def test_rule4_down_up_suppression_prevents_consanguineal_inlaw_misclassification() -> None:
    ego = _person("Ego", gender="male", birth_year=1990)
    bro = _person("Brother", gender="male", birth_year=1988)
    bro_wife = _person("BroWife", gender="female", birth_year=1991)
    nephew = _person("Nephew", gender="male", birth_year=2015)
    mom = _person("Mom", gender="female", birth_year=1962)

    u_parent = _union([mom.id], [ego.id, bro.id])
    u_bro = _union([bro.id, bro_wife.id], [nephew.id])
    graph = FamilyGraph(
        schemaVersion=1,
        people=[ego, bro, bro_wife, nephew, mom],
        unions=[u_parent, u_bro],
    )
    validate_graph(graph)

    paths = solve_kinship_paths(graph, ego.id, bro_wife.id)
    assert len(paths) == 1
    assert [h.edgeType for h in paths[0].hops] == ["sibling", "spouse"]
    assert paths[0].affinalHopCount == 1
    assert paths[0].isConsanguineal is False


def test_rule5_large_sibling_clique_and_step_sibling_preservation() -> None:
    dad = _person("Dad", gender="male", birth_year=1950)
    mom = _person("Mom", gender="female", birth_year=1955)
    siblings = [_person(f"S{i}", gender="male", birth_year=1975 + i) for i in range(12)]
    u1 = _union([dad.id, mom.id], [s.id for s in siblings], birth_order_known=True)
    clique_graph = FamilyGraph(schemaVersion=1, people=[dad, mom, *siblings], unions=[u1])
    validate_graph(clique_graph)

    # Sibling clique must not blow up with sibling -> sibling triangles
    clique_paths = solve_kinship_paths(clique_graph, siblings[0].id, siblings[11].id)
    assert len(clique_paths) == 1
    assert clique_paths[0].hopCount == 1

    # Step-siblings sharing no parent:
    # Dad+Mom -> siblings[0]; Mom+Other -> half_sib; Other+StepMom -> step_sib
    step_mom = _person("StepMom", gender="female", birth_year=1960)
    other = _person("Other", gender="male", birth_year=1956)
    half_sib = _person("HalfSib", gender="female", birth_year=1985)
    step_sib = _person("StepSib", gender="female", birth_year=1990)

    u2 = _union([mom.id, other.id], [half_sib.id])
    u3 = _union([other.id, step_mom.id], [step_sib.id])
    step_graph = FamilyGraph(
        schemaVersion=1,
        people=[dad, mom, step_mom, other, half_sib, step_sib, *siblings],
        unions=[u1, u2, u3],
    )
    validate_graph(step_graph)

    # Step-sibling (siblings[0] -> half_sib (share mom) -> step_sib (share other)) is preserved!
    step_paths = solve_kinship_paths(step_graph, siblings[0].id, step_sib.id)
    assert any([h.edgeType for h in p.hops] == ["sibling", "sibling"] for p in step_paths)


def test_uncle_niece_consecutive_and_reciprocal_diamonds_tier_equivalence() -> None:
    # Grandparents -> Mother & Uncle (Maama)
    gf = _person("Grandpa", gender="male", birth_year=1935)
    gm = _person("Grandma", gender="female", birth_year=1940)
    mother = _person("Mother", gender="female", birth_year=1962)
    uncle = _person("Uncle", gender="male", birth_year=1966)
    father = _person("Father", gender="male", birth_year=1958)
    niece = _person("Niece", gender="female", birth_year=1988)
    niece_child = _person("NieceChild", gender="male", birth_year=2012)
    uncle_other_wife = _person("OtherWife", gender="female", birth_year=1968)
    uncle_other_child = _person("UncleOtherChild", gender="female", birth_year=1992)

    u_gp = _union([gf.id, gm.id], [mother.id, uncle.id], birth_order_known=True)
    u_parents = _union([father.id, mother.id], [niece.id])
    # Uncle-niece marriage (Mother's younger brother marries Mother's daughter)
    u_un = _union([uncle.id, niece.id], [niece_child.id], union_status="active")
    # Consecutive union for Uncle
    u_uncle_other = _union(
        [uncle.id, uncle_other_wife.id],
        [uncle_other_child.id],
        union_status="divorced",
    )

    graph = FamilyGraph(
        schemaVersion=1,
        people=[
            gf,
            gm,
            mother,
            uncle,
            father,
            niece,
            niece_child,
            uncle_other_wife,
            uncle_other_child,
        ],
        unions=[u_gp, u_parents, u_un, u_uncle_other],
    )
    validate_graph(graph)

    # Niece -> Uncle: Tier 1 spouse MUST beat Tier 2 Maama (up -> sibling)
    paths = solve_kinship_paths(graph, niece.id, uncle.id)
    assert len(paths) >= 2
    assert paths[0].hopCount == 1
    assert paths[0].hops[0].edgeType == "spouse"
    assert paths[1].hopCount == 2
    assert [h.edgeType for h in paths[1].hops] == ["up", "sibling"]

    # Verify solve_primary_paths_from_ego == solve_kinship_paths[0] for every pair
    for ego in graph.people:
        batch = solve_primary_paths_from_ego(graph, ego.id)
        for target in graph.people:
            if target.id == ego.id:
                assert target.id not in batch
                continue
            pairwise = solve_kinship_paths(graph, ego.id, target.id)
            if not pairwise:
                assert target.id not in batch
            else:
                assert target.id in batch
                assert batch[target.id] == pairwise[0]


def test_cross_cousin_marriage_and_bounds_exceeded() -> None:
    gf = _person("GF", gender="male", birth_year=1930)
    gm = _person("GM", gender="female", birth_year=1935)
    mom = _person("Mom", gender="female", birth_year=1960)
    uncle = _person("Uncle", gender="male", birth_year=1963)
    ego = _person("Ego", gender="female", birth_year=1990)
    cousin = _person("Cousin", gender="male", birth_year=1988)

    u_gp = _union([gf.id, gm.id], [mom.id, uncle.id])
    u_m = _union([mom.id], [ego.id])
    u_u = _union([uncle.id], [cousin.id])
    u_cc = _union([ego.id, cousin.id], [])

    # 10-generation chain (> 8 hops) and 2-affinal chain
    chain = [_person(f"Gen{i}", gender="male", birth_year=1900 + i * 20) for i in range(10)]
    chain_unions = [_union([chain[i].id], [chain[i + 1].id]) for i in range(9)]

    w1 = _person("W1", gender="female", birth_year=1990)
    w1_sis = _person("W1Sis", gender="female", birth_year=1992)
    w1_mom = _person("W1Mom", gender="female", birth_year=1965)
    sagalai = _person("Sagalai", gender="male", birth_year=1989)
    u_w1_parent = _union([w1_mom.id], [w1.id, w1_sis.id])
    u_ego_w1 = _union([chain[0].id, w1.id], [])
    u_sis_sag = _union([w1_sis.id, sagalai.id], [])

    graph = FamilyGraph(
        schemaVersion=1,
        people=[gf, gm, mom, uncle, ego, cousin, *chain, w1, w1_sis, w1_mom, sagalai],
        unions=[u_gp, u_m, u_u, u_cc, *chain_unions, u_w1_parent, u_ego_w1, u_sis_sag],
    )
    validate_graph(graph)

    # Cross-cousin marriage: Tier 1 spouse beats Tier 2 3-hop cross-cousin
    cc_paths = solve_kinship_paths(graph, ego.id, cousin.id)
    assert cc_paths[0].hopCount == 1
    assert cc_paths[0].hops[0].edgeType == "spouse"
    assert cc_paths[1].hopCount == 3
    assert [h.edgeType for h in cc_paths[1].hops] == ["up", "sibling", "down"]

    # > 8 hops returns empty
    assert solve_kinship_paths(graph, chain[0].id, chain[9].id) == []
    # 8 hops succeeds
    eight_hop = solve_kinship_paths(graph, chain[0].id, chain[8].id)
    assert len(eight_hop) == 1
    assert eight_hop[0].hopCount == 8

    # 2-affinal path (chain[0] -> w1 (spouse) -> w1_sis (sibling) -> sagalai (spouse)) returns empty
    assert solve_kinship_paths(graph, chain[0].id, sagalai.id) == []

    # Disconnected components return empty
    assert solve_kinship_paths(graph, ego.id, chain[0].id) == []


def test_batch_solver_preserves_tier2_over_tier3_across_visited_chokepoint() -> None:
    """Regression: solve_primary_paths_from_ego must match solve_kinship_paths[0].

    When two Phase 1 prefixes reach the same (curr, prev, edgeType) state at equal depth
    and the lexicographically earlier prefix already visited a chokepoint node (`child`),
    collapsing state without preserving distinct visited sets drops the valid 6-hop Tier 2
    consanguineal path and falls back to a 2-hop Tier 3 affinal path (or omits the target
    when max_affinal_hops=0).
    """
    parent = _person("Parent", gender="male", birth_year=1930)
    ego = _person("Ego", gender="female", birth_year=1955)
    sib = _person("Sibling", gender="male", birth_year=1958)

    spouse_parent = _person("SpouseParent", gender="male", birth_year=1930)
    spouse = _person("Spouse", gender="male", birth_year=1954)
    spouse_sib = _person("SpouseSib", gender="female", birth_year=1957)

    child = _person("Child", gender="female", birth_year=1978)
    other_parent = _person("OtherParent", gender="male", birth_year=1976)
    gc1 = _person("Grandchild1", gender="male", birth_year=2000)
    gc2 = _person("Grandchild2", gender="female", birth_year=2002)

    graph = FamilyGraph(
        schemaVersion=1,
        people=[parent, ego, sib, spouse_parent, spouse, spouse_sib, child, other_parent, gc1, gc2],
        unions=[
            _union([parent.id], [ego.id, sib.id]),
            _union([spouse_parent.id], [spouse.id, spouse_sib.id]),
            _union([ego.id, spouse.id], [child.id]),
            _union([sib.id, child.id], [gc1.id]),
            _union([child.id, other_parent.id], [gc2.id]),
        ],
    )
    validate_graph(graph)

    pairwise = solve_kinship_paths(graph, ego.id, spouse_sib.id)
    assert len(pairwise) >= 1
    assert pairwise[0].hopCount == 2
    assert pairwise[0].affinalHopCount == 1
    assert [h.edgeType for h in pairwise[0].hops] == ["spouse", "sibling"]

    batch = solve_primary_paths_from_ego(graph, ego.id)
    assert batch[spouse_sib.id] == pairwise[0]

    pairwise_consang = solve_kinship_paths(graph, ego.id, spouse_sib.id, max_affinal_hops=0)
    batch_consang = solve_primary_paths_from_ego(graph, ego.id, max_affinal_hops=0)
    assert pairwise_consang == []
    assert spouse_sib.id not in batch_consang

    for src in graph.people:
        batch_src = solve_primary_paths_from_ego(graph, src.id)
        for dst in graph.people:
            if dst.id == src.id:
                assert dst.id not in batch_src
                continue
            pw = solve_kinship_paths(graph, src.id, dst.id)
            if pw:
                assert batch_src[dst.id] == pw[0]
            else:
                assert dst.id not in batch_src


def test_batch_solver_rule4_visited_diamond_tier2_and_phase2_equivalence() -> None:
    """Regression: Rule 4 (down -> up) + visited diamond counterexample.

    Path A visits chokepoint `v` at depth 5, while Path B avoids `v` and reaches `next_node`
    at depth 6 before traversing `next_node -> v (up) -> t (up)` at depth 8.
    """
    gp0 = _person("GP0", gender="male", birth_year=1900)
    gp1 = _person("GP1", gender="female", birth_year=1925)
    a1 = _person("A1", gender="female", birth_year=1928)
    other_parent = _person("OtherParent", gender="male", birth_year=1922)
    ego = _person("Ego", gender="female", birth_year=1950)
    s = _person("S", gender="male", birth_year=1952)
    t = _person("T", gender="female", birth_year=1953)
    v = _person("V", gender="male", birth_year=1975)
    p2 = _person("P2", gender="male", birth_year=1954)
    p3 = _person("P3", gender="female", birth_year=1955)
    x = _person("X", gender="female", birth_year=1998)
    curr = _person("Curr", gender="male", birth_year=1980)
    next_node = _person("Next", gender="female", birth_year=1999)

    # Case 1: Tier 2 (8-hop consanguineal) vs Tier 3 (2-hop ego -> s -> t)
    g_tier2 = FamilyGraph(
        schemaVersion=1,
        people=[gp0, gp1, a1, other_parent, ego, s, t, v, p2, p3, x, curr, next_node],
        unions=[
            _union([gp0.id], [gp1.id, a1.id]),
            _union([other_parent.id], [ego.id]),
            _union([other_parent.id, gp1.id], [s.id]),
            _union([s.id, t.id], [v.id]),
            _union([a1.id], [p3.id]),
            _union([v.id, p3.id], [x.id]),
            _union([p2.id, p3.id], [curr.id]),
            _union([v.id, p2.id], [next_node.id]),
        ],
    )
    validate_graph(g_tier2)

    pw_tier2 = solve_kinship_paths(g_tier2, ego.id, t.id)
    assert len(pw_tier2) == 1
    assert pw_tier2[0].hopCount == 2
    assert pw_tier2[0].affinalHopCount == 1
    assert [h.edgeType for h in pw_tier2[0].hops] == ["sibling", "spouse"]
    batch_tier2 = solve_primary_paths_from_ego(g_tier2, ego.id)
    assert batch_tier2[t.id] == pw_tier2[0]

    # Case 2: Phase 2 (ego --spouse--> s already uses 1 affinal hop; Rule 6 blocks sibling -> up)
    g_phase2 = FamilyGraph(
        schemaVersion=1,
        people=[gp0, gp1, a1, ego, s, t, v, p2, p3, x, curr, next_node],
        unions=[
            _union([ego.id, s.id], [], union_status="divorced"),
            _union([gp0.id], [gp1.id, a1.id]),
            _union([gp1.id], [s.id]),
            _union([s.id, t.id], [v.id]),
            _union([a1.id], [p3.id]),
            _union([v.id, p3.id], [x.id]),
            _union([p2.id, p3.id], [curr.id]),
            _union([v.id, p2.id], [next_node.id]),
        ],
    )
    validate_graph(g_phase2)

    assert solve_kinship_paths(g_phase2, ego.id, t.id) == []
    assert t.id not in solve_primary_paths_from_ego(g_phase2, ego.id)

    # All-pairs Pareto-dominance equivalence on both multi-diamond pedigrees
    for pedigree in (g_tier2, g_phase2):
        for src in pedigree.people:
            batch_src = solve_primary_paths_from_ego(pedigree, src.id)
            for dst in pedigree.people:
                if dst.id == src.id:
                    assert dst.id not in batch_src
                    continue
                pw = solve_kinship_paths(pedigree, src.id, dst.id)
                if pw:
                    assert batch_src[dst.id] == pw[0]
                else:
                    assert dst.id not in batch_src


def test_batch_solver_200_person_tree_with_15_sibling_clique_performance() -> None:
    import time

    people: list[Person] = []
    unions: list[Union] = []

    root_m = _person("RootM", gender="male", birth_year=1900)
    root_f = _person("RootF", gender="female", birth_year=1902)
    people.extend([root_m, root_f])

    clique = [
        _person(
            f"Sib{i}",
            gender="male" if i % 2 == 0 else "female",
            birth_year=1925 + i,
        )
        for i in range(15)
    ]
    people.extend(clique)
    unions.append(_union([root_m.id, root_f.id], [c.id for c in clique], birth_order_known=True))

    # Build ~183 descendants across remaining generations to reach 200 people total
    year = 1950
    frontier = list(clique)
    while len(people) < 200:
        next_frontier: list[Person] = []
        for idx, parent in enumerate(frontier):
            if len(people) >= 200:
                break
            spouse = _person(
                f"Sp_{len(people)}",
                gender="female" if parent.gender == "male" else "male",
                birth_year=year - 25,
            )
            people.append(spouse)
            children: list[Person] = []
            for _ in range(2):
                if len(people) >= 200:
                    break
                child = _person(
                    f"Ch_{len(people)}",
                    gender="male" if len(people) % 2 == 0 else "female",
                    birth_year=year + idx % 5,
                )
                people.append(child)
                children.append(child)
                next_frontier.append(child)
            unions.append(_union([parent.id, spouse.id], [c.id for c in children]))
        frontier = next_frontier
        year += 25

    graph = FamilyGraph(schemaVersion=1, people=people, unions=unions)
    validate_graph(graph)

    t0 = time.perf_counter()
    batch = solve_primary_paths_from_ego(graph, clique[0].id)
    elapsed = time.perf_counter() - t0

    assert elapsed < 1.0
    assert len(batch) > 50
    # Spot-check exact equivalence with pairwise solver on sample targets
    for sample in (root_m, clique[14], people[-1], people[len(people) // 2]):
        pairwise = solve_kinship_paths(graph, clique[0].id, sample.id)
        if pairwise:
            assert batch[sample.id] == pairwise[0]
        else:
            assert sample.id not in batch


def test_rule6_suppresses_sibling_up_detours_for_married_in_and_step_relatives() -> None:
    # 1. Manual-entry style graph with birthOrderKnown=True and 2+ children per couple
    gf = _person("Thatha", gender="male", birth_year=1930)
    gm = _person("Paati", gender="female", birth_year=1935)
    periyappa = _person("Periyappa", gender="male", birth_year=1956)
    father = _person("Father", gender="male", birth_year=1960)
    chithappa = _person("Chithappa", gender="male", birth_year=1964)
    athai = _person("Athai", gender="female", birth_year=1967)

    periyamma = _person("Periyamma", gender="female", birth_year=1958)
    cousin_d = _person("CousinDaughter", gender="female", birth_year=1985)
    cousin_yb = _person("CousinYoungerBro", gender="male", birth_year=1988)

    chithi = _person("Chithi", gender="female", birth_year=1966)
    chithi_c1 = _person("ChithiC1", gender="female", birth_year=1992)
    chithi_c2 = _person("ChithiC2", gender="male", birth_year=1995)

    maama_fsh = _person("MaamaFSH", gender="male", birth_year=1963)
    athai_c1 = _person("AthaiC1", gender="female", birth_year=1993)
    athai_c2 = _person("AthaiC2", gender="male", birth_year=1996)

    mgf = _person("MGF", gender="male", birth_year=1932)
    mgm = _person("MGM", gender="female", birth_year=1937)
    m_elder_sis = _person("MotherElderSis", gender="female", birth_year=1959)
    mother = _person("Mother", gender="female", birth_year=1963)
    m_periyappa = _person("MaternalPeriyappa", gender="male", birth_year=1957)
    mes_c1 = _person("MESC1", gender="female", birth_year=1986)
    mes_c2 = _person("MESC2", gender="male", birth_year=1989)

    elder_bro = _person("ElderBro", gender="male", birth_year=1986)
    ego = _person("Ego", gender="male", birth_year=1990)
    anni = _person("Anni", gender="female", birth_year=1988)
    nephew1 = _person("Nephew1", gender="male", birth_year=2014)
    nephew2 = _person("Nephew2", gender="female", birth_year=2017)

    manual_graph = FamilyGraph(
        schemaVersion=1,
        people=[
            gf,
            gm,
            periyappa,
            father,
            chithappa,
            athai,
            periyamma,
            cousin_d,
            cousin_yb,
            chithi,
            chithi_c1,
            chithi_c2,
            maama_fsh,
            athai_c1,
            athai_c2,
            mgf,
            mgm,
            m_elder_sis,
            mother,
            m_periyappa,
            mes_c1,
            mes_c2,
            elder_bro,
            ego,
            anni,
            nephew1,
            nephew2,
        ],
        unions=[
            _union(
                [gf.id, gm.id],
                [periyappa.id, father.id, chithappa.id, athai.id],
                birth_order_known=True,
            ),
            _union(
                [periyappa.id, periyamma.id],
                [cousin_d.id, cousin_yb.id],
                birth_order_known=True,
            ),
            _union([chithappa.id, chithi.id], [chithi_c1.id, chithi_c2.id], birth_order_known=True),
            _union([athai.id, maama_fsh.id], [athai_c1.id, athai_c2.id], birth_order_known=True),
            _union([mgf.id, mgm.id], [m_elder_sis.id, mother.id], birth_order_known=True),
            _union(
                [m_elder_sis.id, m_periyappa.id],
                [mes_c1.id, mes_c2.id],
                birth_order_known=True,
            ),
            _union([father.id, mother.id], [elder_bro.id, ego.id], birth_order_known=True),
            _union([elder_bro.id, anni.id], [nephew1.id, nephew2.id], birth_order_known=True),
        ],
    )
    validate_graph(manual_graph)

    periyamma_paths = solve_kinship_paths(manual_graph, ego.id, periyamma.id)
    assert len(periyamma_paths) == 1
    assert [h.edgeType for h in periyamma_paths[0].hops] == ["up", "sibling", "spouse"]
    periyamma_labels = format_kinship_paths(periyamma_paths, pack="ta-IN")
    assert [lbl.primaryLabel for lbl in periyamma_labels] == ["Periyamma / பெரியம்மா"]
    assert periyamma_labels[0].englishGloss == "Father's Elder Brother's Wife"
    assert not any(
        "Daughter's Younger Brother's Mother" in lbl.englishGloss for lbl in periyamma_labels
    )

    chithi_paths = solve_kinship_paths(manual_graph, ego.id, chithi.id)
    assert len(chithi_paths) == 1
    assert [h.edgeType for h in chithi_paths[0].hops] == ["up", "sibling", "spouse"]
    assert format_kinship_path(chithi_paths[0], pack="ta-IN").primaryLabel == "Chithi / சித்தி"

    m_periyappa_paths = solve_kinship_paths(manual_graph, ego.id, m_periyappa.id)
    assert len(m_periyappa_paths) == 1
    assert [h.edgeType for h in m_periyappa_paths[0].hops] == ["up", "sibling", "spouse"]
    m_periyappa_lbl = format_kinship_path(m_periyappa_paths[0], pack="ta-IN")
    assert m_periyappa_lbl.primaryLabel == "Periyappa / பெரியப்பா"
    assert m_periyappa_lbl.englishGloss == "Mother's Elder Sister's Husband"

    anni_paths = solve_kinship_paths(manual_graph, ego.id, anni.id)
    assert len(anni_paths) == 1
    assert [h.edgeType for h in anni_paths[0].hops] == ["sibling", "spouse"]
    assert format_kinship_path(anni_paths[0], pack="ta-IN").primaryLabel == "Anni / அண்ணி"

    maama_paths = solve_kinship_paths(manual_graph, ego.id, maama_fsh.id)
    assert len(maama_paths) == 1
    assert [h.edgeType for h in maama_paths[0].hops] == ["up", "sibling", "spouse"]
    maama_lbl = format_kinship_path(maama_paths[0], pack="ta-IN")
    assert maama_lbl.primaryLabel == "Maama / மாமா"
    assert maama_lbl.englishGloss == "Father's Sister's Husband"

    # 2. AI-entry style graph (placeholder parent, birthOrderKnown=False, dateless cousins,
    #    plus Father + Step-Mother having a half-sibling of Ego)
    ai_gp = Person(id=uuid4(), displayName="Unknown Parent", gender="unknown", isPlaceholder=True)
    ai_periyappa = _person("AIPeriyappa", gender="male", birth_year=1956)
    ai_father = _person("AIFather", gender="male", birth_year=1960)
    ai_mother = _person("AIMother", gender="female", birth_year=1964)
    ai_step_mother = _person("AIStepMother", gender="female", birth_year=1968)
    ai_periyamma = _person("AIPeriyamma", gender="female", birth_year=1959)
    ai_ego = _person("AIEgo", gender="male", birth_year=1990)
    ai_half_sib = _person("AIHalfSib", gender="male", birth_year=1996)
    ai_cousin_1 = _person("AICousin1", gender="female")
    ai_cousin_2 = _person("AICousin2", gender="male")

    ai_graph = FamilyGraph(
        schemaVersion=1,
        people=[
            ai_gp,
            ai_periyappa,
            ai_father,
            ai_mother,
            ai_step_mother,
            ai_periyamma,
            ai_ego,
            ai_half_sib,
            ai_cousin_1,
            ai_cousin_2,
        ],
        unions=[
            _union([ai_gp.id], [ai_periyappa.id, ai_father.id], birth_order_known=False),
            _union(
                [ai_periyappa.id, ai_periyamma.id],
                [ai_cousin_1.id, ai_cousin_2.id],
                birth_order_known=False,
            ),
            _union([ai_father.id, ai_mother.id], [ai_ego.id], birth_order_known=False),
            _union([ai_father.id, ai_step_mother.id], [ai_half_sib.id], birth_order_known=False),
        ],
    )
    validate_graph(ai_graph)

    ai_periyamma_paths = solve_kinship_paths(ai_graph, ai_ego.id, ai_periyamma.id)
    assert len(ai_periyamma_paths) == 1
    assert [h.edgeType for h in ai_periyamma_paths[0].hops] == ["up", "sibling", "spouse"]
    assert (
        format_kinship_path(ai_periyamma_paths[0], pack="ta-IN").primaryLabel
        == "Periyamma / பெரியம்மா"
    )

    step_mom_paths = solve_kinship_paths(ai_graph, ai_ego.id, ai_step_mother.id)
    assert len(step_mom_paths) == 1
    assert [h.edgeType for h in step_mom_paths[0].hops] == ["up", "spouse"]
    step_mom_lbl = format_kinship_path(step_mom_paths[0], pack="ta-IN")
    assert step_mom_lbl.primaryLabel == "Father's Wife (Step-Mother)"
    assert step_mom_lbl.englishGloss == "Father's Wife (Step-Mother)"
    assert not any([h.edgeType for h in p.hops] == ["sibling", "up"] for p in step_mom_paths)

    batch_ai = solve_primary_paths_from_ego(ai_graph, ai_ego.id)
    assert batch_ai[ai_periyamma.id] == ai_periyamma_paths[0]
    assert batch_ai[ai_step_mother.id] == step_mom_paths[0]


def test_canonical_shape_beats_fallback_on_tied_hop_count_with_parity() -> None:
    """Regression (#55): Maama Magan (up->sibling->down) beats stepped half-sibling detour."""
    from familytree.kinship.tamil_pack import format_kinship_path_summaries

    m_gp = _person("N. Venkatachalam", gender="male", birth_year=1929)
    m_gm = _person("R. Gomathi", gender="female", birth_year=1936)
    father = _person("D. Balasubramanian", gender="male", birth_year=1953)
    mother = _person("V. Shanthi", gender="female", birth_year=1955)
    maama = _person("V. Elangovan", gender="male", birth_year=1970)
    first_wife = _person("C. Kalaivani", gender="female", birth_year=1972)
    karthik = _person("B. Karthik", gender="male", birth_year=1979)
    deepika = _person("B. Deepika", gender="female", birth_year=1984)
    harish = _person("E. Harish", gender="male", birth_year=1997)
    varsha = _person("E. Varsha", gender="female", birth_year=2013)

    graph = FamilyGraph(
        schemaVersion=1,
        people=[m_gp, m_gm, father, mother, maama, first_wife, karthik, deepika, harish, varsha],
        unions=[
            _union([m_gp.id, m_gm.id], [mother.id, maama.id]),
            _union([father.id, mother.id], [karthik.id, deepika.id]),
            _union([maama.id, first_wife.id], [harish.id], union_status="widowed"),
            _union([maama.id, deepika.id], [varsha.id], union_status="active"),
        ],
    )
    validate_graph(graph)

    paths = solve_kinship_paths(graph, karthik.id, harish.id)
    summaries = format_kinship_path_summaries(paths, pack="ta-IN")
    batch = solve_primary_paths_from_ego(graph, karthik.id)

    assert len(summaries) >= 2
    assert batch[harish.id] == paths[0]
    assert summaries[0].primaryLabel == "Maama Magan / மாமா மகன்"
    assert summaries[0].fallbackApplied is False
    assert (
        format_kinship_path(batch[harish.id], pack="ta-IN").primaryLabel
        == "Maama Magan / மாமா மகன்"
    )
    assert any(
        s.fallbackApplied is True and "Half-Elder Brother" in s.primaryLabel
        for s in summaries[1:]
    )
