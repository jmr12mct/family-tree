from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from familytree.config import Settings
from familytree.errors import AppError
from familytree.graph_engine import create_person
from familytree.ingestion.schemas import (
    ExtractedClaim,
    ExtractedPerson,
    Stage1Extraction,
)
from familytree.llm import OllamaAdapter
from familytree.main import create_app
from familytree.models import PersonCreate
from familytree.observability import LlmCallTelemetry, ProposalOutcomeEvent, TelemetryLogger
from familytree.storage import SnapshotStore


def _make_app_and_client(
    tmp_path: Path,
    handler: Any = None,
    *,
    model: str = "gemma4:e4b",
) -> tuple[Any, TestClient, Path, Path]:
    db_path = tmp_path / "ingestion_test.db"
    log_dir = tmp_path / "logs"
    settings = Settings(db_path=db_path, log_dir=log_dir, ollama_model=model)
    app = create_app(settings=settings, init_store=True)
    if handler is not None:
        app.state.llm_adapter = OllamaAdapter(
            settings,
            transport=httpx.MockTransport(handler),
        )
    return app, TestClient(app, raise_server_exceptions=False), db_path, log_dir


def _snapshot_rows(db_path: Path) -> list[tuple[int, str]]:
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT id, action_type FROM graph_snapshots ORDER BY id ASC;"
        ).fetchall()
        return [(int(r[0]), str(r[1])) for r in rows]
    finally:
        conn.close()


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [json.loads(line) for line in lines]


def _create_person(client: TestClient, name: str, gender: str = "unknown") -> str:
    resp = client.post("/api/people", json={"displayName": name, "gender": gender})
    assert resp.status_code == 201
    return str(resp.json()["affected"]["createdPersonId"])


def test_ingestion_status_states_and_loopback_violation(tmp_path: Path) -> None:
    # 1. Ready state
    def ready_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
        if request.url.path == "/api/ps":
            return httpx.Response(
                200,
                json={"models": [{"name": "gemma4:e4b", "size": 4_000, "size_vram": 4_000}]},
            )
        return httpx.Response(404)

    _, client_ready, _, _ = _make_app_and_client(tmp_path / "ready", ready_handler)
    with client_ready:
        r = client_ready.get("/api/ingestion/status")
        assert r.status_code == 200
        data = r.json()
        assert data["ollamaReachable"] is True
        assert data["modelAvailable"] is True
        assert data["modelLoaded"] is True
        assert data["vramFullyResident"] is True
        assert data["warnings"] == []

    # 2. Ollama off
    def offline_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    _, client_off, _, _ = _make_app_and_client(tmp_path / "off", offline_handler)
    with client_off:
        r = client_off.get("/api/ingestion/status")
        assert r.status_code == 200
        data = r.json()
        assert data["ollamaReachable"] is False
        assert data["modelAvailable"] is False
        assert "Start Ollama" in data["guidance"]

    # 3. Model missing
    def missing_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "other:latest"}]})
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": []})
        return httpx.Response(404)

    _, client_missing, _, _ = _make_app_and_client(tmp_path / "missing", missing_handler)
    with client_missing:
        r = client_missing.get("/api/ingestion/status")
        assert r.status_code == 200
        data = r.json()
        assert data["ollamaReachable"] is True
        assert data["modelAvailable"] is False
        assert "ollama pull gemma4:e4b" in data["guidance"]

    # 4. Partial RAM offload -> WARN_VRAM_OFFLOAD
    def offload_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
        if request.url.path == "/api/ps":
            return httpx.Response(
                200,
                json={"models": [{"name": "gemma4:e4b", "size": 5_000, "size_vram": 2_500}]},
            )
        return httpx.Response(404)

    _, client_offload, _, _ = _make_app_and_client(tmp_path / "offload", offload_handler)
    with client_offload:
        r = client_offload.get("/api/ingestion/status")
        assert r.status_code == 200
        data = r.json()
        assert data["vramFullyResident"] is False
        assert [w["code"] for w in data["warnings"]] == ["WARN_VRAM_OFFLOAD"]

    # 5. Runtime loopback violation -> 500 ERR_LOOPBACK_VIOLATION
    app_bad, client_bad, _, _ = _make_app_and_client(tmp_path / "loopback", ready_handler)
    app_bad.state.llm_adapter._base_url = "https://remote.example.com"  # noqa: SLF001
    with client_bad:
        r = client_bad.get("/api/ingestion/status")
        assert r.status_code == 500
        assert r.json()["error"]["code"] == "ERR_LOOPBACK_VIOLATION"


def test_ingestion_extract_success_and_error_paths_with_telemetry(tmp_path: Path) -> None:
    extraction_payload = {
        "people": [
            {"tempId": "p1", "displayName": "Kavitha", "gender": "female", "nativePlace": "Salem"}
        ],
        "claims": [
            {
                "claimId": "c1",
                "subjectRef": "p1",
                "objectRef": "ANCHOR",
                "claimKind": "kinship_term",
                "relationTerm": "chithi",
            }
        ],
        "ambiguityNotes": ["chithi side unspecified"],
    }

    call_count = 0

    def ok_handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        assert request.url.path == "/api/chat"
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps(extraction_payload)},
                "prompt_eval_count": 120,
                "eval_count": 45,
            },
        )

    _, client, _, log_dir = _make_app_and_client(tmp_path / "ok", ok_handler)
    with client:
        # 404 on unknown anchorPersonId BEFORE calling adapter
        r_404 = client.post(
            "/api/ingestion/extract",
            json={"noteText": "Kavitha is my chithi.", "anchorPersonId": str(uuid4())},
        )
        assert r_404.status_code == 404
        assert r_404.json()["error"]["code"] == "ERR_NOT_FOUND"
        assert call_count == 0
        assert _read_jsonl(log_dir / "llm_telemetry.jsonl") == []

        # 422 on blank noteText BEFORE calling adapter
        r_422 = client.post("/api/ingestion/extract", json={"noteText": "   "})
        assert r_422.status_code == 422
        assert r_422.json()["error"]["code"] == "ERR_VALIDATION_FAILED"
        assert call_count == 0

        # 200 success with valid anchorPersonId
        anchor_id = _create_person(client, "Anand", "male")
        r_ok = client.post(
            "/api/ingestion/extract",
            json={"noteText": "My chithi Kavitha lives in Salem.", "anchorPersonId": anchor_id},
        )
        assert r_ok.status_code == 200
        body = r_ok.json()
        assert call_count == 1
        assert body["anchorPersonId"] == anchor_id
        assert body["unresolvedAmbiguityCount"] == 1
        assert body["ambiguities"][0]["relationTerm"] == "chithi"
        assert body["metrics"]["model"] == "gemma4:e4b"
        assert body["metrics"]["promptTokens"] == 120
        assert body["metrics"]["completionTokens"] == 45
        assert body["metrics"]["retryTriggered"] is False

        rows = _read_jsonl(log_dir / "llm_telemetry.jsonl")
        assert len(rows) == 1
        assert rows[0]["schemaValid"] is True
        assert rows[0]["errorType"] == "none"
        assert rows[0]["promptTokens"] == 120
        assert rows[0]["completionTokens"] == 45

    # 429 ERR_INGESTION_BUSY when adapter lock is held
    app_busy, client_busy, _, log_dir_busy = _make_app_and_client(tmp_path / "busy", ok_handler)

    async def _run_busy_check() -> None:
        lock = app_busy.state.llm_adapter._lock  # noqa: SLF001
        await lock.acquire()
        try:
            r_busy = client_busy.post(
                "/api/ingestion/extract",
                json={"noteText": "Kavitha is my chithi."},
            )
            assert r_busy.status_code == 429
            assert r_busy.json()["error"]["code"] == "ERR_INGESTION_BUSY"
        finally:
            lock.release()

    with client_busy:
        asyncio.run(_run_busy_check())
    busy_rows = _read_jsonl(log_dir_busy / "llm_telemetry.jsonl")
    assert len(busy_rows) == 1
    assert busy_rows[0]["errorType"] == "busy"
    assert busy_rows[0]["schemaValid"] is False

    # 502 ERR_LLM_SCHEMA_FAILED after retry exhaustion
    def bad_schema_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": '{"people": "not-a-list"}'}})

    _, client_502, _, log_dir_502 = _make_app_and_client(
        tmp_path / "bad_schema", bad_schema_handler
    )
    with client_502:
        r_502 = client_502.post(
            "/api/ingestion/extract",
            json={"noteText": "Kavitha is my chithi."},
        )
        assert r_502.status_code == 502
        assert r_502.json()["error"]["code"] == "ERR_LLM_SCHEMA_FAILED"
    rows_502 = _read_jsonl(log_dir_502 / "llm_telemetry.jsonl")
    assert len(rows_502) == 1
    assert rows_502[0]["errorType"] == "schema_validation"
    assert rows_502[0]["retryTriggered"] is True
    assert rows_502[0]["schemaValid"] is False

    # 503 ERR_OLLAMA_UNAVAILABLE on connect error and timeout
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    _, client_503, _, log_dir_503 = _make_app_and_client(tmp_path / "timeout", timeout_handler)
    with client_503:
        r_503 = client_503.post(
            "/api/ingestion/extract",
            json={"noteText": "Kavitha is my chithi."},
        )
        assert r_503.status_code == 503
        assert r_503.json()["error"]["code"] == "ERR_OLLAMA_UNAVAILABLE"
    rows_503 = _read_jsonl(log_dir_503 / "llm_telemetry.jsonl")
    assert len(rows_503) == 1
    assert rows_503[0]["errorType"] == "timeout"
    assert rows_503[0]["schemaValid"] is False


def test_recompile_apply_single_snapshot_undo_and_reject(tmp_path: Path) -> None:
    extraction = {
        "people": [
            {"tempId": "p1", "displayName": "Kavitha", "gender": "female", "nativePlace": "Salem"},
            {"tempId": "p2", "displayName": "Ramesh", "gender": "male"},
        ],
        "claims": [
            {
                "claimId": "c1",
                "subjectRef": "p1",
                "objectRef": "ANCHOR",
                "claimKind": "kinship_term",
                "relationTerm": "chithi",
            },
            {
                "claimId": "c2",
                "subjectRef": "p2",
                "objectRef": "p1",
                "claimKind": "direct",
                "directRelation": "spouse_of",
            },
        ],
        "ambiguityNotes": ["chithi side unspecified"],
    }

    llm_calls = 0

    def extract_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal llm_calls
        llm_calls += 1
        return httpx.Response(200, json={"message": {"content": json.dumps(extraction)}})

    _, client, db_path, log_dir = _make_app_and_client(tmp_path, extract_handler)
    with client:
        anchor_id = _create_person(client, "Anand", "male")
        before_rows = _snapshot_rows(db_path)

        # Extract
        r_ext = client.post(
            "/api/ingestion/extract",
            json={
                "noteText": "My chithi Kavitha lives in Salem and married Ramesh.",
                "anchorPersonId": anchor_id,
            },
        )
        assert r_ext.status_code == 200
        proposal = r_ext.json()
        base_id = proposal["baseSnapshotId"]
        assert proposal["unresolvedAmbiguityCount"] == 1
        assert llm_calls == 1
        candidates = proposal["ambiguities"][0]["candidates"]
        chosen_key = next(c["patternKey"] for c in candidates if c["side"] == "maternal")

        # Apply with unresolved ambiguities -> 422 ERR_UNRESOLVED_AMBIGUITIES and NO outcome log
        r_unres = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_id,
                "extraction": proposal["extraction"],
                "resolutions": {"anchorPersonId": anchor_id},
            },
        )
        assert r_unres.status_code == 422
        assert r_unres.json()["error"]["code"] == "ERR_UNRESOLVED_AMBIGUITIES"
        assert _read_jsonl(log_dir / "proposal_outcomes.jsonl") == []
        assert _snapshot_rows(db_path) == before_rows

        # Apply with missing anchor/entityLink -> 404 and NO outcome log
        r_missing_link = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_id,
                "extraction": proposal["extraction"],
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "termChoices": {"c1": chosen_key},
                    "entityLinks": {"p1": str(uuid4())},
                },
            },
        )
        assert r_missing_link.status_code == 404
        assert _read_jsonl(log_dir / "proposal_outcomes.jsonl") == []

        # Recompile resolves ambiguity with zero LLM calls
        r_recomp = client.post(
            "/api/ingestion/recompile",
            json={
                "baseSnapshotId": base_id,
                "extraction": proposal["extraction"],
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "termChoices": {"c1": chosen_key},
                },
            },
        )
        assert r_recomp.status_code == 200
        recompiled = r_recomp.json()
        assert llm_calls == 1
        assert recompiled["unresolvedAmbiguityCount"] == 0

        # Recompile with missing entity link -> 404
        r_recomp_404 = client.post(
            "/api/ingestion/recompile",
            json={
                "baseSnapshotId": base_id,
                "extraction": proposal["extraction"],
                "resolutions": {"anchorPersonId": str(uuid4())},
            },
        )
        assert r_recomp_404.status_code == 404

        # Apply -> single "ingestion_apply" snapshot
        r_apply = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_id,
                "extraction": proposal["extraction"],
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "termChoices": {"c1": chosen_key},
                },
            },
        )
        assert r_apply.status_code == 200
        applied = r_apply.json()
        assert applied["canUndo"] is True
        applied_names = {p["displayName"] for p in applied["graph"]["people"]}
        assert {"Anand", "Kavitha", "Ramesh"}.issubset(applied_names)

        after_apply_rows = _snapshot_rows(db_path)
        assert len(after_apply_rows) == len(before_rows) + 1
        assert after_apply_rows[-1][1] == "ingestion_apply"

        outcomes = _read_jsonl(log_dir / "proposal_outcomes.jsonl")
        assert len(outcomes) == 1
        assert outcomes[0]["outcome"] == "approved"
        assert outcomes[0]["claimedCount"] == 2
        assert outcomes[0]["materializedPersonCount"] >= 2
        assert outcomes[0]["materializedUnionCount"] >= 1
        assert outcomes[0]["ambiguityCount"] == 1
        assert outcomes[0]["quarantinedCount"] == 0

        # 1-click Undo reverts the entire ingestion batch cleanly
        r_undo = client.post("/api/graph/undo", json={})
        assert r_undo.status_code == 200
        undone_names = [p["displayName"] for p in r_undo.json()["graph"]["people"]]
        assert undone_names == ["Anand"]
        assert _snapshot_rows(db_path) == before_rows

        # Stale snapshot on /recompile -> 409 (checked before 404!)
        r_recomp_stale = client.post(
            "/api/ingestion/recompile",
            json={
                "baseSnapshotId": base_id + 999,
                "extraction": proposal["extraction"],
                "resolutions": {"anchorPersonId": str(uuid4())},
            },
        )
        assert r_recomp_stale.status_code == 409
        assert r_recomp_stale.json()["error"]["code"] == "ERR_STALE_SNAPSHOT"

        # Stale snapshot on /apply -> 409 ERR_STALE_SNAPSHOT + logs stale_rejected
        r_apply_stale = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_id + 999,
                "extraction": proposal["extraction"],
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "termChoices": {"c1": chosen_key},
                },
            },
        )
        assert r_apply_stale.status_code == 409
        assert r_apply_stale.json()["error"]["code"] == "ERR_STALE_SNAPSHOT"
        outcomes_after_stale = _read_jsonl(log_dir / "proposal_outcomes.jsonl")
        assert outcomes_after_stale[-1]["outcome"] == "stale_rejected"

        # Reject -> { recorded: true }, zero DB mutation, logs rejected
        rows_before_reject = _snapshot_rows(db_path)
        r_reject = client.post(
            "/api/ingestion/reject",
            json={"claimedCount": 2, "ambiguityCount": 1, "quarantinedCount": 0},
        )
        assert r_reject.status_code == 200
        assert r_reject.json() == {"recorded": True}
        assert _snapshot_rows(db_path) == rows_before_reject
        outcomes_after_reject = _read_jsonl(log_dir / "proposal_outcomes.jsonl")
        assert outcomes_after_reject[-1]["outcome"] == "rejected"
        assert outcomes_after_reject[-1]["claimedCount"] == 2
        assert outcomes_after_reject[-1]["materializedPersonCount"] == 0


def test_storage_expected_snapshot_id_and_apply_toctou_race(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = SnapshotStore(tmp_path / "toctou.db")
    try:
        s0 = store.get_head_state()
        store.run_mutation(
            "person_create",
            lambda head: create_person(head, PersonCreate(displayName="First")),
            expected_snapshot_id=s0.snapshotId,
        )
        # Passing stale s0.snapshotId must fail atomically with 409 ERR_STALE_SNAPSHOT
        with pytest.raises(AppError) as exc_info:
            store.run_mutation(
                "person_create",
                lambda head: create_person(head, PersonCreate(displayName="Second")),
                expected_snapshot_id=s0.snapshotId,
            )
        assert exc_info.value.code == "ERR_STALE_SNAPSHOT"
        assert exc_info.value.status_code == 409
        assert [p.displayName for p in store.get_head_graph().people] == ["First"]
    finally:
        store.close()

    # Simulate TOCTOU race inside POST /api/ingestion/apply between get_head_state and run_mutation
    app, client, _, log_dir = _make_app_and_client(tmp_path / "route_toctou")
    with client:
        base_id = client.get("/api/graph").json()["snapshotId"]
        real_run_mutation = app.state.store.run_mutation

        def racing_run_mutation(
            action_type: Any, mutator: Any, expected_snapshot_id: int | None = None
        ) -> Any:
            # Sneak a concurrent mutation in before checking expected_snapshot_id
            real_run_mutation(
                "person_create",
                lambda head: create_person(head, PersonCreate(displayName="Concurrent")),
            )
            return real_run_mutation(
                action_type,
                mutator,
                expected_snapshot_id=expected_snapshot_id,
            )

        monkeypatch.setattr(app.state.store, "run_mutation", racing_run_mutation)
        extraction = Stage1Extraction(
            people=[ExtractedPerson(tempId="p1", displayName="NewPerson", gender="female")],
            claims=[],
        )
        r = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_id,
                "extraction": extraction.model_dump(mode="json"),
                "resolutions": {},
            },
        )
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "ERR_STALE_SNAPSHOT"
        outcomes = _read_jsonl(log_dir / "proposal_outcomes.jsonl")
        assert len(outcomes) == 1
        assert outcomes[0]["outcome"] == "stale_rejected"


def test_telemetry_logger_thread_safety(tmp_path: Path) -> None:
    logger = TelemetryLogger(tmp_path / "logs")

    def _worker(idx: int) -> None:
        logger.record_llm_call(
            LlmCallTelemetry(
                requestId=f"req-{idx}",
                model="gemma4:e4b",
                latencyMs=12.5,
                promptTokens=10,
                completionTokens=5,
                schemaValid=True,
                retryTriggered=False,
                errorType="none",
            )
        )
        logger.record_proposal_outcome(
            ProposalOutcomeEvent(
                outcome="approved",
                claimedCount=1,
                materializedPersonCount=1,
                materializedUnionCount=0,
                ambiguityCount=0,
                quarantinedCount=0,
            )
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_worker, range(40)))

    llm_rows = _read_jsonl(logger.llm_log_path)
    outcome_rows = _read_jsonl(logger.outcome_log_path)
    assert len(llm_rows) == 40
    assert len(outcome_rows) == 40


def test_five_path_canary_pii_negative_suite(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    canary_note = "CanaryNoteSecretMalathi111"
    canary_llm_raw = "CanaryRawLlmSecretVelu222"
    canary_person = "CanaryPersonSecretSundar333"
    canary_db_param = "CanaryDbParamSecretKaveri444"
    canary_query = "CanaryQuerySecretPoompuhar555"
    all_canaries = (
        canary_note,
        canary_llm_raw,
        canary_person,
        canary_db_param,
        canary_query,
    )

    mode = "success"

    def handler(_request: httpx.Request) -> httpx.Response:
        if mode == "success":
            payload = {
                "people": [
                    {
                        "tempId": "p1",
                        "displayName": canary_person,
                        "aliases": [canary_db_param],
                        "gender": "female",
                        "nativePlace": "Madurai",
                    }
                ],
                "claims": [
                    {
                        "claimId": "c1",
                        "subjectRef": "p1",
                        "objectRef": "ANCHOR",
                        "claimKind": "direct",
                        "directRelation": "sibling_of",
                    }
                ],
                "ambiguityNotes": [],
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})
        if mode == "malformed_then_schema_fail":
            return httpx.Response(
                200,
                json={
                    "message": {
                        "content": json.dumps(
                            {
                                "people": [
                                    {
                                        "tempId": canary_llm_raw,  # exceeds 16 chars -> input_value
                                        "displayName": canary_llm_raw,
                                        "gender": "invalid_gender_" + canary_llm_raw,
                                    }
                                ],
                                "claims": [],
                            }
                        )
                    }
                },
            )
        if mode == "non_json_raw":
            return httpx.Response(200, text=f"NOT JSON {canary_llm_raw}")
        raise httpx.ConnectError(f"Connection refused {canary_llm_raw}", request=_request)

    _, client, _, log_dir = _make_app_and_client(tmp_path, handler)

    with caplog.at_level(logging.INFO, logger="familytree"):
        with client:
            anchor_id = _create_person(client, canary_person, "male")

            # Path 1: Extraction success + Apply + Undo (logs & telemetry must stay PII-free)
            mode = "success"
            r_ok = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={
                    "noteText": f"{canary_note} sister of {canary_person}",
                    "anchorPersonId": anchor_id,
                },
            )
            assert r_ok.status_code == 200
            prop = r_ok.json()
            r_apply = client.post(
                f"/api/ingestion/apply?q={canary_query}",
                json={
                    "baseSnapshotId": prop["baseSnapshotId"],
                    "extraction": prop["extraction"],
                    "resolutions": {"anchorPersonId": anchor_id},
                },
            )
            assert r_apply.status_code == 200

            # Path 2: Malformed/schema-invalid LLM raw output -> 502 ERR_LLM_SCHEMA_FAILED
            mode = "malformed_then_schema_fail"
            r_502_schema = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={"noteText": canary_note, "anchorPersonId": anchor_id},
            )
            assert r_502_schema.status_code == 502
            for c in all_canaries:
                assert c not in r_502_schema.text

            # Path 3: Exhausted non-JSON raw Ollama body -> 502 ERR_LLM_SCHEMA_FAILED
            mode = "non_json_raw"
            r_502_raw = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={"noteText": canary_note, "anchorPersonId": anchor_id},
            )
            assert r_502_raw.status_code == 502
            for c in all_canaries:
                assert c not in r_502_raw.text

            # Path 4: Ollama unreachable -> 503 ERR_OLLAMA_UNAVAILABLE
            mode = "unreachable"
            r_503 = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={"noteText": canary_note, "anchorPersonId": anchor_id},
            )
            assert r_503.status_code == 503
            for c in all_canaries:
                assert c not in r_503.text

            # Path 5: Invalid Pydantic request validation & invalid JSON & stale/missing DB errors
            r_422_len = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={"noteText": canary_note + ("x" * 8000)},
            )
            assert r_422_len.status_code == 422
            for c in all_canaries:
                assert c not in r_422_len.text

            r_422_json = client.post(
                f"/api/ingestion/apply?q={canary_query}",
                content=f'{{"baseSnapshotId": 0, "bad": "{canary_db_param}"',
                headers={"Content-Type": "application/json"},
            )
            assert r_422_json.status_code == 422
            for c in all_canaries:
                assert c not in r_422_json.text

            r_422_claim = client.post(
                f"/api/ingestion/recompile?q={canary_query}",
                json={
                    "baseSnapshotId": prop["baseSnapshotId"],
                    "extraction": {
                        "people": [{"tempId": "p1", "displayName": canary_person}],
                        "claims": [
                            ExtractedClaim(
                                claimId="c1",
                                subjectRef="p1",
                                objectRef="ANCHOR",
                                claimKind="direct",
                                directRelation="parent_of",
                            ).model_dump(mode="json")
                        ],
                    },
                    "resolutions": {"unexpectedField": canary_db_param},
                },
            )
            assert r_422_claim.status_code == 422
            for c in all_canaries:
                assert c not in r_422_claim.text

            r_409_stale = client.post(
                f"/api/ingestion/apply?q={canary_query}",
                json={
                    "baseSnapshotId": 0,
                    "extraction": {
                        "people": [{"tempId": "p1", "displayName": canary_db_param}],
                        "claims": [],
                    },
                    "resolutions": {},
                },
            )
            assert r_409_stale.status_code == 409
            for c in all_canaries:
                assert c not in r_409_stale.text

            r_reject = client.post(
                f"/api/ingestion/reject?q={canary_query}",
                json={"claimedCount": 1, "ambiguityCount": 0, "quarantinedCount": 0},
            )
            assert r_reject.status_code == 200
            for c in all_canaries:
                assert c not in r_reject.text

    # Assert zero canary strings in any familytree.* logs or JSONL telemetry files
    for c in all_canaries:
        assert c not in caplog.text

    for jsonl_name in ("llm_telemetry.jsonl", "proposal_outcomes.jsonl"):
        jsonl_path = log_dir / jsonl_name
        assert jsonl_path.exists()
        raw_jsonl = jsonl_path.read_text(encoding="utf-8")
        for c in all_canaries:
            assert c not in raw_jsonl


def test_ingestion_inline_overrides_recompile_apply_and_undo(tmp_path: Path) -> None:
    def ok_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": "{}"}})

    _, client, _, _ = _make_app_and_client(tmp_path / "overrides", ok_handler)
    with client:
        anchor_id = _create_person(client, "Kavin", "male")
        base_head = client.get("/api/graph").json()["snapshotId"]

        extraction = {
            "people": [
                {"tempId": "p1", "displayName": "Appa Name", "gender": "unknown"},
                {"tempId": "p2", "displayName": "Amma Name", "gender": "unknown"},
            ],
            "claims": [
                {
                    "claimId": "c1",
                    "subjectRef": "p1",
                    "objectRef": "ANCHOR",
                    "claimKind": "direct",
                    "directRelation": "parent_of",
                },
                {
                    "claimId": "c2",
                    "subjectRef": "p2",
                    "objectRef": "ANCHOR",
                    "claimKind": "direct",
                    "directRelation": "parent_of",
                },
            ],
            "ambiguityNotes": [],
        }

        r1 = client.post(
            "/api/ingestion/recompile",
            json={
                "baseSnapshotId": base_head,
                "extraction": extraction,
                "resolutions": {"anchorPersonId": anchor_id},
            },
        )
        assert r1.status_code == 200
        p1_data = r1.json()
        assert len(p1_data["diff"]["unions"]) == 1
        union_key = p1_data["diff"]["unions"][0]["unionKey"]
        assert union_key == "new:tmp:p1+tmp:p2"

        r2 = client.post(
            "/api/ingestion/recompile",
            json={
                "baseSnapshotId": base_head,
                "extraction": extraction,
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "personOverrides": {
                        "p1": {"gender": "male", "isLiving": "living"},
                        "p2": {"gender": "female", "isLiving": "living"},
                    },
                    "unionOverrides": {
                        union_key: {"unionType": "marriage", "unionStatus": "active"}
                    },
                },
            },
        )
        assert r2.status_code == 200
        p2_data = r2.json()
        u_diff = p2_data["diff"]["unions"][0]
        assert u_diff["unionKey"] == union_key
        assert u_diff["unionType"] == "marriage"
        assert u_diff["unionStatus"] == "active"

        r_apply = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_head,
                "extraction": extraction,
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "personOverrides": {
                        "p1": {"gender": "male", "isLiving": "living"},
                        "p2": {"gender": "female", "isLiving": "living"},
                    },
                    "unionOverrides": {
                        union_key: {"unionType": "marriage", "unionStatus": "active"}
                    },
                },
            },
        )
        assert r_apply.status_code == 200
        graph_after = r_apply.json()["graph"]
        appa = next(p for p in graph_after["people"] if p["displayName"] == "Appa Name")
        amma = next(p for p in graph_after["people"] if p["displayName"] == "Amma Name")
        assert appa["gender"] == "male" and appa["isLiving"] is True
        assert amma["gender"] == "female" and amma["isLiving"] is True
        parent_union = next(u for u in graph_after["unions"] if anchor_id in u["childIds"])
        assert parent_union["unionType"] == "marriage"
        assert parent_union["unionStatus"] == "active"

        # 1-click Undo reverts cleanly
        r_undo = client.post("/api/graph/undo", json={})
        assert r_undo.status_code == 200
        assert len(r_undo.json()["graph"]["people"]) == 1


def test_ingestion_status_reports_warmup_and_cancels_on_shutdown(tmp_path: Path) -> None:
    async def _run() -> None:
        preload_started = asyncio.Event()
        preload_release = asyncio.Event()
        model_loaded = False
        status_read_timeouts: list[float] = []

        async def handler(request: httpx.Request) -> httpx.Response:
            timeout_ext = request.extensions.get("timeout", {})
            if (
                request.url.path in {"/api/tags", "/api/ps"}
                and isinstance(timeout_ext, dict)
                and isinstance(timeout_ext.get("read"), (int, float))
            ):
                status_read_timeouts.append(float(timeout_ext["read"]))

            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            if request.url.path == "/api/ps":
                models = (
                    [{"name": "gemma4:e4b", "size": 4_000, "size_vram": 4_000}]
                    if model_loaded
                    else []
                )
                return httpx.Response(200, json={"models": models})
            if request.url.path == "/api/chat":
                preload_started.set()
                await preload_release.wait()
                return httpx.Response(200, json={"done": True})
            return httpx.Response(404)

        settings = Settings(
            db_path=tmp_path / "warmup_api.db",
            log_dir=tmp_path / "logs",
            ollama_model="gemma4:e4b",
            ollama_warmup_on_startup=True,
        )
        app = create_app(settings=settings, init_store=True, warmup_on_startup=True)
        adapter = OllamaAdapter(settings, transport=httpx.MockTransport(handler))
        app.state.llm_adapter = adapter

        async with app.router.lifespan_context(app):
            await asyncio.wait_for(preload_started.wait(), timeout=2.0)

            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1:8000"
            ) as client:
                r_warming = await client.get("/api/ingestion/status")
                assert r_warming.status_code == 200
                data = r_warming.json()
                assert data["ollamaReachable"] is True
                assert data["modelAvailable"] is True
                assert data["modelLoaded"] is False
                assert data["warmingUp"] is True
                assert "Warming up local AI model" in data["guidance"]

                # Finish warm-up and verify status transitions cleanly.
                model_loaded = True
                preload_release.set()
                assert adapter._warmup_task is not None  # noqa: SLF001
                await asyncio.wait_for(adapter._warmup_task, timeout=2.0)  # noqa: SLF001

                r_ready = await client.get("/api/ingestion/status")
                assert r_ready.status_code == 200
                ready_data = r_ready.json()
                assert ready_data["warmingUp"] is False
                assert ready_data["modelLoaded"] is True
                assert ready_data["vramFullyResident"] is True

        assert all(t <= 5.0 for t in status_read_timeouts)

        # Shutdown mid-warmup cancels task cleanly and resets warmingUp.
        started_cancel = asyncio.Event()
        never_release = asyncio.Event()

        async def hang_handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
            if request.url.path == "/api/ps":
                return httpx.Response(200, json={"models": []})
            started_cancel.set()
            await never_release.wait()
            return httpx.Response(200, json={"done": True})

        settings_cancel = Settings(
            db_path=tmp_path / "warmup_cancel.db",
            log_dir=tmp_path / "logs_cancel",
            ollama_model="gemma4:e4b",
        )
        app_cancel = create_app(
            settings=settings_cancel, init_store=True, warmup_on_startup=True
        )
        adapter_cancel = OllamaAdapter(
            settings_cancel, transport=httpx.MockTransport(hang_handler)
        )
        app_cancel.state.llm_adapter = adapter_cancel

        async with app_cancel.router.lifespan_context(app_cancel):
            await asyncio.wait_for(started_cancel.wait(), timeout=2.0)
            assert adapter_cancel._warming_up is True  # noqa: SLF001

        assert adapter_cancel._warmup_task is None  # noqa: SLF001
        assert adapter_cancel._warming_up is False  # noqa: SLF001
        assert adapter_cancel._lock.locked() is False  # noqa: SLF001

    asyncio.run(_run())
