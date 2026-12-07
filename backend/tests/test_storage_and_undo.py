from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from familytree.errors import AppError
from familytree.graph_engine import create_person
from familytree.models import PersonCreate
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
