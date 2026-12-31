from __future__ import annotations

import datetime
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from familytree.errors import AppError
from familytree.graph_engine import (
    MutationResult,
    canonicalize_graph,
    compute_warnings,
)
from familytree.models import (
    ActionType,
    AffectedEntities,
    FamilyGraph,
    GraphMutationResponse,
    GraphStateResponse,
)

MAX_SNAPSHOTS: int = 100

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS graph_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    schema_version INTEGER NOT NULL,
    action_type TEXT NOT NULL,
    graph_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    request_id TEXT,
    prompt_version TEXT
);
"""


@dataclass(frozen=True)
class PoppedSnapshotMetadata:
    snapshot_id: int
    action_type: str
    request_id: str | None
    prompt_version: str | None


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


class SnapshotStore:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path: Path = Path(db_path)
        self._lock = threading.Lock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path),
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = FULL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn

    def initialize(self) -> None:
        with self._lock:
            conn = self._connect()
            in_tx = False
            try:
                conn.execute("BEGIN IMMEDIATE;")
                in_tx = True
                conn.execute(_CREATE_TABLE_SQL)
                existing_cols = {
                    str(col["name"])
                    for col in conn.execute("PRAGMA table_info(graph_snapshots);").fetchall()
                }
                if "request_id" not in existing_cols:
                    conn.execute("ALTER TABLE graph_snapshots ADD COLUMN request_id TEXT;")
                if "prompt_version" not in existing_cols:
                    conn.execute("ALTER TABLE graph_snapshots ADD COLUMN prompt_version TEXT;")
                row = conn.execute("SELECT COUNT(*) AS cnt FROM graph_snapshots;").fetchone()
                count = int(row["cnt"]) if row is not None else 0
                if count == 0:
                    empty_graph = canonicalize_graph(FamilyGraph(schemaVersion=1))
                    conn.execute(
                        """
                        INSERT INTO graph_snapshots (
                            schema_version, action_type, graph_json, created_at
                        ) VALUES (?, ?, ?, ?);
                        """,
                        (1, "init", empty_graph.model_dump_json(), _utc_now_iso()),
                    )
                conn.execute("COMMIT;")
                in_tx = False
            except Exception:
                if in_tx:
                    conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def _load_head_row(self, conn: sqlite3.Connection) -> tuple[int, FamilyGraph, int]:
        row = conn.execute(
            """
            SELECT id, schema_version, graph_json
            FROM graph_snapshots
            ORDER BY id DESC
            LIMIT 1;
            """
        ).fetchone()
        if row is None:
            raise AppError(
                "ERR_INTERNAL_ERROR",
                "Snapshot store is uninitialized.",
                500,
            )
        schema_version = int(row["schema_version"])
        if schema_version != 1:
            raise AppError(
                "ERR_UNSUPPORTED_SCHEMA_VERSION",
                "Unsupported stored snapshot schema version.",
                422,
            )
        cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM graph_snapshots;").fetchone()
        total = int(cnt_row["cnt"]) if cnt_row is not None else 0
        graph = FamilyGraph.model_validate_json(str(row["graph_json"]))
        return int(row["id"]), graph, total

    def check_health(self) -> bool:
        with self._lock:
            conn: sqlite3.Connection | None = None
            try:
                conn = self._connect()
                conn.execute("SELECT 1 FROM graph_snapshots LIMIT 1;").fetchone()
                return True
            except sqlite3.Error:
                return False
            finally:
                if conn is not None:
                    conn.close()

    def get_head_state(self) -> GraphStateResponse:
        with self._lock:
            conn = self._connect()
            try:
                snapshot_id, graph, total = self._load_head_row(conn)
            finally:
                conn.close()
        warnings = compute_warnings(graph)
        return GraphStateResponse(
            snapshotId=snapshot_id,
            canUndo=total > 1,
            graph=graph,
            warnings=warnings,
        )

    def get_head_graph(self) -> FamilyGraph:
        with self._lock:
            conn = self._connect()
            try:
                _, graph, _ = self._load_head_row(conn)
                return graph
            finally:
                conn.close()

    def run_mutation(
        self,
        action_type: ActionType,
        mutator: Callable[[FamilyGraph], MutationResult],
        expected_snapshot_id: int | None = None,
        request_id: str | None = None,
        prompt_version: str | None = None,
    ) -> GraphMutationResponse:
        with self._lock:
            conn = self._connect()
            in_tx = False
            try:
                conn.execute("BEGIN IMMEDIATE;")
                in_tx = True
                head_id, current_graph, _ = self._load_head_row(conn)
                if expected_snapshot_id is not None and head_id != expected_snapshot_id:
                    raise AppError(
                        "ERR_STALE_SNAPSHOT",
                        "Tree changed while reviewing proposal; please re-extract.",
                        409,
                    )
                result = mutator(current_graph)
                canonical = canonicalize_graph(result.graph)
                cursor = conn.execute(
                    """
                    INSERT INTO graph_snapshots (
                        schema_version,
                        action_type,
                        graph_json,
                        created_at,
                        request_id,
                        prompt_version
                    ) VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (
                        canonical.schemaVersion,
                        action_type,
                        canonical.model_dump_json(),
                        _utc_now_iso(),
                        request_id,
                        prompt_version,
                    ),
                )
                new_id_raw = cursor.lastrowid
                if new_id_raw is None:
                    raise AppError("ERR_INTERNAL_ERROR", "Failed to persist snapshot.", 500)
                new_id = int(new_id_raw)
                conn.execute(
                    """
                    DELETE FROM graph_snapshots
                    WHERE id NOT IN (
                        SELECT id FROM graph_snapshots ORDER BY id DESC LIMIT ?
                    );
                    """,
                    (MAX_SNAPSHOTS,),
                )
                cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM graph_snapshots;").fetchone()
                total = int(cnt_row["cnt"]) if cnt_row is not None else 1
                conn.execute("COMMIT;")
                in_tx = False
            except Exception:
                if in_tx:
                    conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

        return GraphMutationResponse(
            snapshotId=new_id,
            canUndo=total > 1,
            graph=canonical,
            warnings=result.warnings,
            affected=result.affected,
        )

    def undo(
        self,
        *,
        on_before_delete: Callable[[PoppedSnapshotMetadata], None] | None = None,
    ) -> GraphMutationResponse:
        with self._lock:
            conn = self._connect()
            in_tx = False
            try:
                conn.execute("BEGIN IMMEDIATE;")
                in_tx = True
                cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM graph_snapshots;").fetchone()
                total_before = int(cnt_row["cnt"]) if cnt_row is not None else 0
                if total_before <= 1:
                    raise AppError(
                        "ERR_NOTHING_TO_UNDO",
                        "Already at the initial baseline snapshot; nothing to undo.",
                        409,
                    )
                head_row = conn.execute(
                    """
                    SELECT id, action_type, request_id, prompt_version
                    FROM graph_snapshots
                    ORDER BY id DESC
                    LIMIT 1;
                    """
                ).fetchone()
                if head_row is None:
                    raise AppError(
                        "ERR_INTERNAL_ERROR",
                        "Snapshot store is uninitialized.",
                        500,
                    )
                meta = PoppedSnapshotMetadata(
                    snapshot_id=int(head_row["id"]),
                    action_type=str(head_row["action_type"]),
                    request_id=(
                        str(head_row["request_id"])
                        if head_row["request_id"] is not None
                        else None
                    ),
                    prompt_version=(
                        str(head_row["prompt_version"])
                        if head_row["prompt_version"] is not None
                        else None
                    ),
                )
                if on_before_delete is not None:
                    on_before_delete(meta)
                conn.execute(
                    "DELETE FROM graph_snapshots WHERE id = ?;",
                    (meta.snapshot_id,),
                )
                new_snapshot_id, restored_graph, total_after = self._load_head_row(conn)
                conn.execute("COMMIT;")
                in_tx = False
            except Exception:
                if in_tx:
                    conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

        warnings = compute_warnings(restored_graph)
        return GraphMutationResponse(
            snapshotId=new_snapshot_id,
            canUndo=total_after > 1,
            graph=restored_graph,
            warnings=warnings,
            affected=AffectedEntities(),
        )

    def close(self) -> None:
        """Close hook for explicit lifecycle symmetry; connections are closed per call."""
        return None
