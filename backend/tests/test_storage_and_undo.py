from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from familytree.errors import AppError
from familytree.graph_engine import create_person, create_union, update_union
from familytree.models import PartialDate, PersonCreate, UnionCreate, UnionUpdate
from familytree.storage import MAX_SNAPSHOTS, SnapshotStore


def test_store_init_persistence_and_clean_windows_cleanup(tmp_path: Path) -> None:
    db_dir = tmp_path / "nested"
    db_path = db_dir / "personal.db"

    store = SnapshotStore(db_path)
    initial = store.get_head_state()
    assert initial.canUndo is False
    assert initial.graph.people == []

    res = store.run_mutation(
        "person_create",
        lambda head: create_person(head, PersonCreate(displayName="Arjun")),
    )
    assert res.canUndo is True
    assert len(res.graph.people) == 1
    store.close()

    # Re-open against same SQLite file to verify restart persistence
    reopened = SnapshotStore(db_path)
    state = reopened.get_head_state()
    assert state.canUndo is True
    assert [p.displayName for p in state.graph.people] == ["Arjun"]
    reopened.close()

    # Verify Windows WAL handle locks are completely released
    shutil.rmtree(db_dir)
    assert not db_dir.exists()


def test_failed_mutation_creates_zero_snapshots(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    store = SnapshotStore(db_path)

    def failing_mutator(_head: object) -> None:
        raise AppError("ERR_VALIDATION_FAILED", "Simulated failure", 422)

    with pytest.raises(AppError):
        store.run_mutation("person_create", failing_mutator)  # type: ignore[arg-type]

    state = store.get_head_state()
    assert state.canUndo is False
    assert state.graph.people == []
    store.close()


def test_retention_cap_and_multi_step_undo(tmp_path: Path) -> None:
    db_path = tmp_path / "cap.db"
    store = SnapshotStore(db_path)

    for i in range(MAX_SNAPSHOTS + 5):
        store.run_mutation(
            "person_create",
            lambda head, idx=i: create_person(head, PersonCreate(displayName=f"Person {idx}")),
        )

    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute("SELECT COUNT(*), MIN(action_type) FROM graph_snapshots;").fetchone()
        assert rows is not None
        assert rows[0] == MAX_SNAPSHOTS
        action_types = {
            r[0]
            for r in conn.execute("SELECT DISTINCT action_type FROM graph_snapshots;").fetchall()
        }
        assert action_types == {"person_create"}
    finally:
        conn.close()

    # Pop 99 snapshots until only 1 remains
    undo_res = None
    for _ in range(MAX_SNAPSHOTS - 1):
        undo_res = store.undo()
    assert undo_res is not None
    assert undo_res.canUndo is False

    # Next undo must raise 409 ERR_NOTHING_TO_UNDO
    with pytest.raises(AppError) as exc_info:
        store.undo()
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "ERR_NOTHING_TO_UNDO"
    store.close()


def test_move_existing_children_atomic_snapshot_and_rollback(tmp_path: Path) -> None:
    db_path = tmp_path / "move_children.db"
    store = SnapshotStore(db_path)
    try:
        p1 = store.run_mutation(
            "person_create",
            lambda h: create_person(
                h,
                PersonCreate(
                    displayName="Aravind", gender="male", birthDate=PartialDate(year=1960)
                ),
            ),
        ).affected.createdPersonId
        p2 = store.run_mutation(
            "person_create",
            lambda h: create_person(
                h,
                PersonCreate(
                    displayName="Meena", gender="female", birthDate=PartialDate(year=1962)
                ),
            ),
        ).affected.createdPersonId
        solo = store.run_mutation(
            "person_create",
            lambda h: create_person(h, PersonCreate(isPlaceholder=True, gender="male")),
        ).affected.createdPersonId
        c_only = store.run_mutation(
            "person_create",
            lambda h: create_person(
                h,
                PersonCreate(
                    displayName="Nila", gender="female", birthDate=PartialDate(year=1992)
                ),
            ),
        ).affected.createdPersonId
        c_existing = store.run_mutation(
            "person_create",
            lambda h: create_person(
                h,
                PersonCreate(
                    displayName="Vikram", gender="male", birthDate=PartialDate(year=1995)
                ),
            ),
        ).affected.createdPersonId
        c_young_child = store.run_mutation(
            "person_create",
            lambda h: create_person(
                h,
                PersonCreate(
                    displayName="Tara", gender="female", birthDate=PartialDate(year=2018)
                ),
            ),
        ).affected.createdPersonId
        c_root = store.run_mutation(
            "person_create",
            lambda h: create_person(h, PersonCreate(displayName="Root", gender="male")),
        ).affected.createdPersonId
        c_mid = store.run_mutation(
            "person_create",
            lambda h: create_person(h, PersonCreate(displayName="Mid", gender="male")),
        ).affected.createdPersonId
        c_leaf = store.run_mutation(
            "person_create",
            lambda h: create_person(h, PersonCreate(displayName="Leaf", gender="female")),
        ).affected.createdPersonId
        assert p1 and p2 and solo and c_only and c_existing and c_young_child
        assert c_root and c_mid and c_leaf

        u_solo = store.run_mutation(
            "union_create",
            lambda h: create_union(h, UnionCreate(partnerIds=[solo], childIds=[c_only])),
        ).affected.createdUnionId
        u_target = store.run_mutation(
            "union_create",
            lambda h: create_union(h, UnionCreate(partnerIds=[p1, p2], childIds=[c_existing])),
        ).affected.createdUnionId
        u_root = store.run_mutation(
            "union_create",
            lambda h: create_union(h, UnionCreate(partnerIds=[c_root], childIds=[c_mid])),
        ).affected.createdUnionId
        u_mid = store.run_mutation(
            "union_create",
            lambda h: create_union(h, UnionCreate(partnerIds=[c_mid], childIds=[c_leaf])),
        ).affected.createdUnionId
        u_young = store.run_mutation(
            "union_create",
            lambda h: create_union(
                h, UnionCreate(partnerIds=[c_existing], childIds=[c_young_child])
            ),
        ).affected.createdUnionId
        assert u_solo and u_target and u_root and u_mid and u_young

        before = store.get_head_state()

        # Cycle violation (c_mid -> c_root -> c_mid) fails atomically with zero new snapshots.
        with pytest.raises(AppError) as cycle_err:
            store.run_mutation(
                "union_update",
                lambda h: update_union(
                    h,
                    u_mid,
                    UnionUpdate(childIds=[c_leaf, c_root], moveExistingChildren=True),
                ),
            )
        assert cycle_err.value.code == "ERR_ANCESTRY_CYCLE"
        assert store.get_head_state().snapshotId == before.snapshotId
        assert store.get_head_state().graph == before.graph

        # Birth-date violation (moving c_only 1992 under c_existing 1995) writes zero snapshots.
        with pytest.raises(AppError) as date_err:
            store.run_mutation(
                "union_update",
                lambda h: update_union(
                    h,
                    u_young,
                    UnionUpdate(childIds=[c_young_child, c_only], moveExistingChildren=True),
                ),
            )
        assert date_err.value.code == "ERR_CHILD_NOT_YOUNGER_THAN_PARENT"
        after_fail = store.get_head_state()
        assert after_fail.snapshotId == before.snapshotId
        assert after_fail.graph == before.graph

        # Valid atomic move prunes solo source union and updates target union in 1 snapshot.
        moved = store.run_mutation(
            "union_update",
            lambda h: update_union(
                h,
                u_target,
                UnionUpdate(childIds=[c_existing, c_only], moveExistingChildren=True),
            ),
        )
        assert moved.snapshotId == before.snapshotId + 1
        assert moved.affected.updatedUnionIds == [u_target]
        assert moved.affected.prunedUnionIds == [u_solo]
        assert any(w.code == "WARN_UNION_PRUNED" for w in moved.warnings)
        assert u_solo not in {u.id for u in moved.graph.unions}

        # Single undo restores both target union and pruned solo source union.
        undone = store.undo()
        assert undone.graph == before.graph
    finally:
        store.close()
