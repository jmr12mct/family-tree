from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from familytree.errors import AppError
from familytree.graph_engine import (
    compute_warnings,
    create_union,
    delete_person,
    delete_union,
    get_person_delete_impact,
    get_union_delete_impact,
    import_graph,
    merge_people,
    update_union,
    validate_graph,
)
from familytree.models import (
    FamilyGraph,
    Gender,
    MergeFieldOverrides,
    PartialDate,
    Person,
    Union,
    UnionCreate,
    UnionUpdate,
)


def _person(
    name: str = "Person",
    *,
    gender: Gender = "unknown",
    birth_year: int | None = None,
    death_year: int | None = None,
    is_living: bool | None = None,
    is_placeholder: bool = False,
    aliases: list[str] | None = None,
    native_place: str | None = None,
    notes: str | None = None,
) -> Person:
    return Person(
        id=uuid4(),
        displayName=name,
        gender=gender,
        birthDate=PartialDate(year=birth_year) if birth_year is not None else None,
        deathDate=PartialDate(year=death_year) if death_year is not None else None,
        isLiving=is_living,
        isPlaceholder=is_placeholder,
        aliases=aliases or [],
        nativePlace=native_place,
        notes=notes,
    )


def _union(
    partners: list[UUID],
    children: list[UUID] | None = None,
    *,
    birth_order_known: bool = False,
    union_status: str = "unknown",
    start_year: int | None = None,
    end_year: int | None = None,
) -> Union:
    return Union(
        id=uuid4(),
        partnerIds=partners,
        childIds=children or [],
        birthOrderKnown=birth_order_known,
        unionStatus=union_status,  # type: ignore[arg-type]
        startDate=PartialDate(year=start_year) if start_year is not None else None,
        endDate=PartialDate(year=end_year) if end_year is not None else None,
    )


def _expect_err(graph: FamilyGraph, code: str) -> None:
    with pytest.raises(AppError) as exc_info:
        validate_graph(graph)
    assert exc_info.value.code == code


def test_all_hard_invariant_error_codes() -> None:
    a = _person("Alice", gender="female", birth_year=1960)
    b = _person("Bob", gender="male", birth_year=1958)
    c = _person("Carol", gender="female", birth_year=1985)
    d = _person("Dan", gender="male", birth_year=1988)
    missing = uuid4()

    # ERR_UNSUPPORTED_SCHEMA_VERSION
    bad_ver = FamilyGraph.model_construct(schemaVersion=2, people=[], unions=[])
    _expect_err(bad_ver, "ERR_UNSUPPORTED_SCHEMA_VERSION")

    # Scale cap -> ERR_VALIDATION_FAILED
    too_many = [Person.model_construct(id=uuid4(), displayName="P") for _ in range(10_001)]
    _expect_err(
        FamilyGraph.model_construct(schemaVersion=1, people=too_many, unions=[]),
        "ERR_VALIDATION_FAILED",
    )

    # ERR_DUPLICATE_ENTITY_ID
    _expect_err(FamilyGraph(schemaVersion=1, people=[a, a], unions=[]), "ERR_DUPLICATE_ENTITY_ID")
    u_dup = _union([a.id, b.id])
    _expect_err(
        FamilyGraph(schemaVersion=1, people=[a, b], unions=[u_dup, u_dup]),
        "ERR_DUPLICATE_ENTITY_ID",
    )

    # ERR_DANGLING_PERSON_REF
    _expect_err(
        FamilyGraph(schemaVersion=1, people=[a], unions=[_union([a.id, missing])]),
        "ERR_DANGLING_PERSON_REF",
    )
    _expect_err(
        FamilyGraph(schemaVersion=1, people=[a], unions=[_union([a.id], [missing])]),
        "ERR_DANGLING_PERSON_REF",
    )

    # ERR_INVALID_PARTNER_COUNT
    _expect_err(
        FamilyGraph(schemaVersion=1, people=[a], unions=[_union([], [a.id])]),
        "ERR_INVALID_PARTNER_COUNT",
    )
    _expect_err(
        FamilyGraph(schemaVersion=1, people=[a, b, c], unions=[_union([a.id, b.id, c.id])]),
        "ERR_INVALID_PARTNER_COUNT",
    )

    # ERR_SELF_PARTNER
    _expect_err(
        FamilyGraph(schemaVersion=1, people=[a], unions=[_union([a.id, a.id])]),
        "ERR_SELF_PARTNER",
    )

    # ERR_DUPLICATE_CHILD
    _expect_err(
        FamilyGraph(schemaVersion=1, people=[a, c], unions=[_union([a.id], [c.id, c.id])]),
        "ERR_DUPLICATE_CHILD",
    )

    # ERR_EMPTY_SOLO_UNION on direct create_union
    with pytest.raises(AppError) as solo_exc:
        create_union(
            FamilyGraph(schemaVersion=1, people=[a], unions=[]),
            UnionCreate(partnerIds=[a.id], childIds=[]),
        )
    assert solo_exc.value.code == "ERR_EMPTY_SOLO_UNION"

    # ERR_MULTIPLE_PARENT_UNIONS
    _expect_err(
        FamilyGraph(
            schemaVersion=1,
            people=[a, b, c],
            unions=[_union([a.id], [c.id]), _union([b.id], [c.id])],
        ),
        "ERR_MULTIPLE_PARENT_UNIONS",
    )

    # ERR_ANCESTRY_CYCLE (self-parent and 2-node cycle)
    _expect_err(
        FamilyGraph(schemaVersion=1, people=[a], unions=[_union([a.id], [a.id])]),
        "ERR_ANCESTRY_CYCLE",
    )
    p_no_dates_1 = _person("X")
    p_no_dates_2 = _person("Y")
    _expect_err(
        FamilyGraph(
            schemaVersion=1,
            people=[p_no_dates_1, p_no_dates_2],
            unions=[
                _union([p_no_dates_1.id], [p_no_dates_2.id]),
                _union([p_no_dates_2.id], [p_no_dates_1.id]),
            ],
        ),
        "ERR_ANCESTRY_CYCLE",
    )

    # ERR_ANCESTOR_DESCENDANT_UNION (grandparent - grandchild)
    gp = _person("GP")
    par = _person("Par")
    gc = _person("GC")
    _expect_err(
        FamilyGraph(
            schemaVersion=1,
            people=[gp, par, gc],
            unions=[
                _union([gp.id], [par.id]),
                _union([par.id], [gc.id]),
                _union([gp.id, gc.id]),
            ],
        ),
        "ERR_ANCESTOR_DESCENDANT_UNION",
    )

    # ERR_SIBLING_UNION (half-siblings sharing one parent)
    p1 = _person("P1")
    p2 = _person("P2")
    p3 = _person("P3")
    s1 = _person("S1")
    s2 = _person("S2")
    _expect_err(
        FamilyGraph(
            schemaVersion=1,
            people=[p1, p2, p3, s1, s2],
            unions=[
                _union([p1.id, p2.id], [s1.id]),
                _union([p1.id, p3.id], [s2.id]),
                _union([s1.id, s2.id]),
            ],
        ),
        "ERR_SIBLING_UNION",
    )

    # ERR_LIVING_WITH_DEATH_DATE
    bad_living = Person.model_construct(
        id=uuid4(),
        displayName="Bad",
        isLiving=True,
        deathDate=PartialDate(year=2000),
        aliases=[],
        isPlaceholder=False,
        gender="unknown",
    )
    _expect_err(
        FamilyGraph.model_construct(schemaVersion=1, people=[bad_living], unions=[]),
        "ERR_LIVING_WITH_DEATH_DATE",
    )

    # ERR_DEATH_BEFORE_BIRTH
    _expect_err(
        FamilyGraph(
            schemaVersion=1,
            people=[_person("TimeTravel", birth_year=1990, death_year=1989)],
            unions=[],
        ),
        "ERR_DEATH_BEFORE_BIRTH",
    )

    # ERR_CHILD_NOT_YOUNGER_THAN_PARENT (older and same year)
    same_year_child = _person("SameYear", birth_year=1960)
    _expect_err(
        FamilyGraph(
            schemaVersion=1,
            people=[a, same_year_child],
            unions=[_union([a.id], [same_year_child.id])],
        ),
        "ERR_CHILD_NOT_YOUNGER_THAN_PARENT",
    )

    # ERR_UNION_END_BEFORE_START
    _expect_err(
        FamilyGraph(
            schemaVersion=1,
            people=[c, d],
            unions=[_union([c.id, d.id], start_year=2015, end_year=2010)],
        ),
        "ERR_UNION_END_BEFORE_START",
    )


def test_permitted_dravidian_and_complex_topologies() -> None:
    # Grandparents -> Elder Sister (female) & Maternal Uncle (male)
    gf = _person("Thatha", gender="male", birth_year=1930)
    gm = _person("Paati", gender="female", birth_year=1935)
    elder_sis = _person("Akka", gender="female", birth_year=1960)
    uncle = _person("Maama", gender="male", birth_year=1965)
    bil = _person("Attan", gender="male", birth_year=1957)
    niece = _person("Niece", gender="female", birth_year=1985)
    son_of_uncle = _person("Son", gender="male", birth_year=1986)

    # Consecutive/reciprocal uncle-niece + remarriage + concurrent active + disconnected
    solo_parent = _person("Solo", gender="female", is_placeholder=True)
    solo_child = _person("SoloChild", gender="male")
    partner2 = _person("SecondSpouse", gender="female", birth_year=1970)

    graph = FamilyGraph(
        schemaVersion=1,
        people=[
            gf,
            gm,
            elder_sis,
            uncle,
            bil,
            niece,
            son_of_uncle,
            solo_parent,
            solo_child,
            partner2,
        ],
        unions=[
            _union([gf.id, gm.id], [elder_sis.id, uncle.id], birth_order_known=True),
            _union([elder_sis.id, bil.id], [niece.id]),
            # Maternal uncle marries elder sister's daughter (uncle-niece diamond)
            _union([uncle.id, niece.id], [son_of_uncle.id], union_status="divorced"),
            # Same-couple remarriage
            _union([uncle.id, niece.id], union_status="active"),
            # Concurrent union for uncle
            _union([uncle.id, partner2.id], union_status="active"),
            # Disconnected single-parent placeholder component
            _union([solo_parent.id], [solo_child.id]),
        ],
    )
    validate_graph(graph)
    warnings = compute_warnings(graph)
    # Uncle-niece MUST NOT emit WARN_AUNT_NEPHEW_UNION
    assert not any(w.code == "WARN_AUNT_NEPHEW_UNION" for w in warnings)
    assert not any(w.code == "WARN_PARALLEL_COUSIN_UNION" for w in warnings)


def test_soft_warnings_birth_order_parallel_cousin_and_aunt_nephew() -> None:
    gf = _person("GF", gender="male")
    gm = _person("GM", gender="female")
    bro1 = _person("Bro1", gender="male")
    bro2 = _person("Bro2", gender="male")
    sis = _person("Sis", gender="female")
    sp1 = _person("Sp1", gender="female")
    sp2 = _person("Sp2", gender="female")
    sp3 = _person("Sp3", gender="male")

    pc1 = _person("PC1", gender="male", birth_year=1992)
    pc2 = _person("PC2", gender="female", birth_year=1990)  # listed after pc1 despite older year
    nephew = _person("Nephew", gender="male", birth_year=1995)

    graph = FamilyGraph(
        schemaVersion=1,
        people=[gf, gm, bro1, bro2, sis, sp1, sp2, sp3, pc1, pc2, nephew],
        unions=[
            _union([gf.id, gm.id], [bro1.id, bro2.id, sis.id]),
            # birthOrderKnown=True with conflicting birth years (pc1=1992 before pc2=1990)
            _union([bro1.id, sp1.id], [pc1.id, pc2.id], birth_order_known=True),
            _union([bro2.id, sp2.id], [nephew.id]),
            _union([sis.id, sp3.id]),
            # Parallel cousins (bro1 + bro2 both male siblings)
            _union([pc1.id, pc2.id]),  # Wait: pc1 & pc2 are siblings above, skip; pair nephew + pc2
        ],
    )
    # Replace last union with parallel cousins (nephew & pc2) + aunt-nephew (sis & nephew)
    graph = FamilyGraph(
        schemaVersion=1,
        people=[gf, gm, bro1, bro2, sis, sp1, sp2, sp3, pc1, pc2, nephew],
        unions=[
            _union([gf.id, gm.id], [bro1.id, bro2.id, sis.id]),
            _union([bro1.id, sp1.id], [pc1.id, pc2.id], birth_order_known=True),
            _union([bro2.id, sp2.id], [nephew.id]),
            # Parallel cousin union: pc2 (father bro1) + nephew (father bro2)
            _union([pc2.id, nephew.id]),
            # Aunt-nephew union: sis (female) + nephew (male)
            _union([sis.id, nephew.id]),
        ],
    )
    validate_graph(graph)
    codes = {w.code for w in compute_warnings(graph)}
    assert "WARN_BIRTH_ORDER_DATE_CONFLICT" in codes
    assert "WARN_PARALLEL_COUSIN_UNION" in codes
    assert "WARN_AUNT_NEPHEW_UNION" in codes


def test_global_union_pruning_and_delete_impact() -> None:
    p1 = _person("P1")
    p2 = _person("P2")
    c1 = _person("C1")
    u_couple = _union([p1.id, p2.id], [c1.id])
    u_solo_no_child = _union([p1.id, p2.id])

    graph = FamilyGraph(
        schemaVersion=1,
        people=[p1, p2, c1],
        unions=[u_couple, u_solo_no_child],
    )
    impact = get_person_delete_impact(graph, p2.id)
    assert impact.partnerUnionCount == 2
    assert impact.childUnionCount == 0
    assert impact.wouldPruneUnionIds == [u_solo_no_child.id]

    del_res = delete_person(graph, p2.id)
    assert del_res.affected.deletedPersonIds == [p2.id]
    assert del_res.affected.prunedUnionIds == [u_solo_no_child.id]
    assert del_res.affected.updatedUnionIds == [u_couple.id]
    assert any(w.code == "WARN_UNION_PRUNED" for w in del_res.warnings)
    assert len(del_res.graph.unions) == 1

    # PATCH union removing partnerIds to [] must fail ERR_INVALID_PARTNER_COUNT
    with pytest.raises(AppError) as empty_exc:
        update_union(del_res.graph, u_couple.id, UnionUpdate(partnerIds=[]))
    assert empty_exc.value.code == "ERR_INVALID_PARTNER_COUNT"

    # PATCH union removing last child from solo union prunes it
    prune_res = update_union(del_res.graph, u_couple.id, UnionUpdate(childIds=[]))
    assert prune_res.affected.prunedUnionIds == [u_couple.id]
    assert len(prune_res.graph.unions) == 0

    # Union delete impact & delete leaves people intact
    g2 = FamilyGraph(schemaVersion=1, people=[p1, p2, c1], unions=[u_couple])
    u_impact = get_union_delete_impact(g2, u_couple.id)
    assert u_impact.partnerCount == 2
    assert u_impact.childCount == 1
    u_del = delete_union(g2, u_couple.id)
    assert len(u_del.graph.people) == 3
    assert len(u_del.graph.unions) == 0
    assert u_del.affected.deletedUnionIds == [u_couple.id]

    # Import rejects 0-partner union, prunes solo childless union
    zero_p = FamilyGraph(schemaVersion=1, people=[p1], unions=[_union([])])
    with pytest.raises(AppError) as imp_err:
        import_graph(zero_p)
    assert imp_err.value.code == "ERR_INVALID_PARTNER_COUNT"

    solo_p = FamilyGraph(schemaVersion=1, people=[p1], unions=[_union([p1.id])])
    imp_res = import_graph(solo_p)
    assert len(imp_res.graph.unions) == 0
    assert len(imp_res.affected.prunedUnionIds) == 1
    assert any(w.code == "WARN_UNION_PRUNED" for w in imp_res.warnings)


def test_merge_people_promotion_conflicts_overrides_and_errors() -> None:
    placeholder = _person(
        "Unknown Father",
        gender="male",
        is_placeholder=True,
        notes="Placeholder note",
    )
    real = _person(
        "R. Senthil",
        gender="male",
        birth_year=1965,
        aliases=["Kutty"],
        native_place="Madurai",
        notes="Real note",
    )
    spouse = _person("Lakshmi", gender="female", birth_year=1968)
    child = _person("Karthik", gender="male", birth_year=1992)
    u1 = _union([placeholder.id, spouse.id], [child.id])

    graph = FamilyGraph(
        schemaVersion=1,
        people=[placeholder, real, spouse, child],
        unions=[u1],
    )
    # Promote placeholder target from non-placeholder source
    promoted = merge_people(graph, source_id=real.id, target_id=placeholder.id)
    merged_p = next(p for p in promoted.graph.people if p.id == placeholder.id)
    assert merged_p.isPlaceholder is False
    assert merged_p.displayName == "R. Senthil"
    assert "Unknown Father" not in merged_p.aliases
    assert merged_p.aliases == ["Kutty"]
    assert merged_p.nativePlace == "Madurai"
    assert merged_p.notes == "Placeholder note\n\n---\n\nReal note"
    assert promoted.graph.unions[0].partnerIds == [placeholder.id, spouse.id]

    # Merge conflict + fieldOverrides
    t = _person(
        "M. Kumar",
        gender="male",
        native_place="Trichy",
        is_living=True,
        aliases=["Kumar"],
    )
    s = _person(
        "Mani Kumar",
        gender="male",
        native_place="Salem",
        death_year=2021,
        is_living=False,
        aliases=["Mani"],
    )
    conflict_graph = FamilyGraph(schemaVersion=1, people=[t, s], unions=[])

    # Unresolved target.isLiving=True vs source.deathDate -> ERR_LIVING_WITH_DEATH_DATE
    with pytest.raises(AppError) as living_err:
        merge_people(conflict_graph, s.id, t.id)
    assert living_err.value.code == "ERR_LIVING_WITH_DEATH_DATE"

    # Resolve with fieldOverrides.isLiving=False; nativePlace still conflicts -> target wins
    resolved = merge_people(
        conflict_graph,
        s.id,
        t.id,
        field_overrides=MergeFieldOverrides(isLiving=False),
    )
    target_after = resolved.graph.people[0]
    assert target_after.nativePlace == "Trichy"
    assert target_after.deathDate == PartialDate(year=2021)
    assert target_after.isLiving is False
    assert "Mani Kumar" in target_after.aliases
    assert "Mani" in target_after.aliases
    conflict_warn = next(w for w in resolved.warnings if w.code == "WARN_MERGE_FIELD_CONFLICT")
    assert conflict_warn.fields == ["nativePlace"]

    # Self-merge & co-partner merge rejections
    with pytest.raises(AppError) as self_err:
        merge_people(conflict_graph, t.id, t.id)
    assert self_err.value.code == "ERR_MERGE_SELF"

    copartner_graph = FamilyGraph(
        schemaVersion=1,
        people=[t, s],
        unions=[_union([t.id, s.id])],
    )
    with pytest.raises(AppError) as partner_err:
        merge_people(copartner_graph, s.id, t.id)
    assert partner_err.value.code == "ERR_MERGE_PARTNERS"

    # Rewiring causing multiple parent unions fails atomically
    pa = _person("PA")
    pb = _person("PB")
    c_a = _person("CA")
    c_b = _person("CB")
    dual_parent_graph = FamilyGraph(
        schemaVersion=1,
        people=[pa, pb, c_a, c_b],
        unions=[_union([pa.id], [c_a.id]), _union([pb.id], [c_b.id])],
    )
    with pytest.raises(AppError) as dual_err:
        merge_people(dual_parent_graph, c_a.id, c_b.id)
    assert dual_err.value.code == "ERR_MULTIPLE_PARENT_UNIONS"


def test_update_union_move_existing_children_defaults_and_local_validation() -> None:
    p1 = _person("Aravind", gender="male", birth_year=1960)
    p2 = _person("Meena", gender="female", birth_year=1962)
    p3 = _person("Suresh", gender="male", birth_year=1965)
    p4 = _person("Priya", gender="female", birth_year=1967)
    c1 = _person("Nila", gender="female", birth_year=1990)

    u_source = _union([p1.id, p2.id], [c1.id])
    u_target = _union([p3.id, p4.id], [])
    graph = FamilyGraph(
        schemaVersion=1,
        people=[p1, p2, p3, p4, c1],
        unions=[u_source, u_target],
    )

    for payload in (
        UnionUpdate(childIds=[c1.id]),
        UnionUpdate(childIds=[c1.id], moveExistingChildren=None),
        UnionUpdate(childIds=[c1.id], moveExistingChildren=False),
    ):
        with pytest.raises(AppError) as err:
            update_union(graph, u_target.id, payload)
        assert err.value.status_code == 422
        assert err.value.code == "ERR_MULTIPLE_PARENT_UNIONS"

    # moveExistingChildren=True without childIds in payload leaves other unions untouched.
    note_res = update_union(
        graph,
        u_target.id,
        UnionUpdate(notes="No child change", moveExistingChildren=True),
    )
    assert note_res.affected.updatedUnionIds == [u_target.id]
    assert note_res.affected.prunedUnionIds == []
    src_after = next(u for u in note_res.graph.unions if u.id == u_source.id)
    assert src_after.childIds == [c1.id]

    # Local field validation still runs before detaching from source unions.
    with pytest.raises(AppError) as dup_err:
        update_union(
            graph,
            u_target.id,
            UnionUpdate(childIds=[c1.id, c1.id], moveExistingChildren=True),
        )
    assert dup_err.value.code == "ERR_DUPLICATE_CHILD"

    with pytest.raises(AppError) as dang_err:
        update_union(
            graph,
            u_target.id,
            UnionUpdate(childIds=[c1.id, uuid4()], moveExistingChildren=True),
        )
    assert dang_err.value.code == "ERR_DANGLING_PERSON_REF"

    with pytest.raises(AppError) as empty_partner_err:
        update_union(
            graph,
            u_target.id,
            UnionUpdate(partnerIds=[], childIds=[c1.id], moveExistingChildren=True),
        )
    assert empty_partner_err.value.code == "ERR_INVALID_PARTNER_COUNT"


def test_update_union_move_existing_children_from_two_parent_union_preserves_order() -> None:
    p1 = _person("Aravind", gender="male", birth_year=1960)
    p2 = _person("Meena", gender="female", birth_year=1962)
    p3 = _person("Suresh", gender="male", birth_year=1965)
    p4 = _person("Priya", gender="female", birth_year=1967)
    c1 = _person("Anbu", gender="male", birth_year=1988)
    c2 = _person("Nila", gender="female", birth_year=1990)
    c3 = _person("Vikram", gender="male", birth_year=1993)

    u_source = _union([p1.id, p2.id], [c1.id, c2.id, c3.id], birth_order_known=True)
    u_target = _union([p3.id, p4.id], [])
    graph = FamilyGraph(
        schemaVersion=1,
        people=[p1, p2, p3, p4, c1, c2, c3],
        unions=[u_source, u_target],
    )

    res = update_union(
        graph,
        u_target.id,
        UnionUpdate(childIds=[c2.id], moveExistingChildren=True),
    )
    assert res.affected.updatedUnionIds == sorted([u_source.id, u_target.id], key=str)
    assert res.affected.prunedUnionIds == []
    assert not any(w.code == "WARN_UNION_PRUNED" for w in res.warnings)

    src_after = next(u for u in res.graph.unions if u.id == u_source.id)
    tgt_after = next(u for u in res.graph.unions if u.id == u_target.id)
    assert src_after.childIds == [c1.id, c3.id]
    assert src_after.birthOrderKnown is True
    assert tgt_after.childIds == [c2.id]

    # Moving the remaining children out of a 2-parent union keeps it unpruned.
    res_empty = update_union(
        res.graph,
        u_target.id,
        UnionUpdate(childIds=[c2.id, c1.id, c3.id], moveExistingChildren=True),
    )
    assert res_empty.affected.updatedUnionIds == sorted([u_source.id, u_target.id], key=str)
    assert res_empty.affected.prunedUnionIds == []
    src_empty = next(u for u in res_empty.graph.unions if u.id == u_source.id)
    assert src_empty.childIds == []
    assert src_empty.birthOrderKnown is True


def test_update_union_move_existing_children_prunes_solo_source_union() -> None:
    solo = _person("Unknown Father", gender="male", is_placeholder=True)
    p1 = _person("Kavitha", gender="female", birth_year=1964)
    p2 = _person("Rajan", gender="male", birth_year=1961)
    c_only = _person("Nila", gender="female", birth_year=1992)
    c_existing = _person("Vikram", gender="male", birth_year=1995)

    u_solo = _union([solo.id], [c_only.id])
    u_target = _union([p1.id, p2.id], [c_existing.id])
    graph = FamilyGraph(
        schemaVersion=1,
        people=[solo, p1, p2, c_only, c_existing],
        unions=[u_solo, u_target],
    )

    res = update_union(
        graph,
        u_target.id,
        UnionUpdate(childIds=[c_existing.id, c_only.id], moveExistingChildren=True),
    )
    assert res.affected.updatedUnionIds == [u_target.id]
    assert res.affected.prunedUnionIds == [u_solo.id]
    assert len(res.graph.unions) == 1
    assert res.graph.unions[0].id == u_target.id
    assert res.graph.unions[0].childIds == [c_existing.id, c_only.id]

    prune_warns = [w for w in res.warnings if w.code == "WARN_UNION_PRUNED"]
    assert len(prune_warns) == 1
    assert prune_warns[0].entityIds == [u_solo.id]


def test_update_union_move_existing_children_rejects_cycle_and_birth_order_atomically() -> None:
    # Cycle: root -> gp -> par -> child; moving gp into par's union creates par -> gp -> par.
    root = _person("Root", gender="male")
    gp = _person("GP", gender="male")
    par = _person("Par", gender="female")
    child = _person("Child", gender="male")
    u_root = _union([root.id], [gp.id])
    u_gp = _union([gp.id], [par.id])
    u_par = _union([par.id], [child.id])
    cycle_graph = FamilyGraph(
        schemaVersion=1,
        people=[root, gp, par, child],
        unions=[u_root, u_gp, u_par],
    )
    snapshot_before_cycle = cycle_graph.model_dump(mode="json")

    with pytest.raises(AppError) as cycle_err:
        update_union(
            cycle_graph,
            u_par.id,
            UnionUpdate(childIds=[child.id, gp.id], moveExistingChildren=True),
        )
    assert cycle_err.value.status_code == 422
    assert cycle_err.value.code == "ERR_ANCESTRY_CYCLE"
    assert cycle_graph.model_dump(mode="json") == snapshot_before_cycle

    # Birth-date violation: moving c_mid (1985) from p_old (1960) into p_young (1990).
    p_old = _person("OldParent", gender="male", birth_year=1960)
    p_young = _person("YoungParent", gender="female", birth_year=1990)
    c_mid = _person("MidChild", gender="male", birth_year=1985)
    c_valid = _person("ValidChild", gender="female", birth_year=2015)
    u_old = _union([p_old.id], [c_mid.id])
    u_young = _union([p_young.id], [c_valid.id])
    date_graph = FamilyGraph(
        schemaVersion=1,
        people=[p_old, p_young, c_mid, c_valid],
        unions=[u_old, u_young],
    )
    snapshot_before_date = date_graph.model_dump(mode="json")

    with pytest.raises(AppError) as date_err:
        update_union(
            date_graph,
            u_young.id,
            UnionUpdate(childIds=[c_valid.id, c_mid.id], moveExistingChildren=True),
        )
    assert date_err.value.status_code == 422
    assert date_err.value.code == "ERR_CHILD_NOT_YOUNGER_THAN_PARENT"
    assert date_graph.model_dump(mode="json") == snapshot_before_date
