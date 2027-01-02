from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from familytree.config import Settings
from familytree.errors import AppError
from familytree.graph_engine import create_person
from familytree.ingestion.schemas import (
    STAGE1_PROMPT_VERSION,
    ExtractedClaim,
    ExtractedPerson,
    Stage1Extraction,
)
from familytree.llm import OllamaAdapter
from familytree.main import create_app
from familytree.models import PersonCreate
from familytree.observability import (
    LlmCallTelemetry,
    ProposalOutcomeEvent,
    TelemetryLogger,
    summarize_proposal_outcomes,
)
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
            action_type: Any,
            mutator: Any,
            expected_snapshot_id: int | None = None,
            request_id: str | None = None,
            prompt_version: str | None = None,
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
                request_id=request_id,
                prompt_version=prompt_version,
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
    canary_header = "CanaryHeaderSecret999"
    all_canaries = (
        canary_note,
        canary_llm_raw,
        canary_person,
        canary_db_param,
        canary_query,
        canary_header,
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
            bad_req_headers = {"X-Request-ID": f"invalid-{canary_header}"}
            mode = "success"
            r_ok = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={
                    "noteText": f"{canary_note} sister of {canary_person}",
                    "anchorPersonId": anchor_id,
                },
                headers=bad_req_headers,
            )
            assert r_ok.status_code == 200
            assert canary_header not in r_ok.headers.get("x-request-id", "")
            assert str(UUID(r_ok.headers["x-request-id"])) == r_ok.headers["x-request-id"]
            prop = r_ok.json()
            r_apply = client.post(
                f"/api/ingestion/apply?q={canary_query}",
                json={
                    "baseSnapshotId": prop["baseSnapshotId"],
                    "extraction": prop["extraction"],
                    "resolutions": {"anchorPersonId": anchor_id},
                    "requestId": prop["metrics"]["requestId"],
                    "promptVersion": prop["metrics"]["promptVersion"],
                },
                headers=bad_req_headers,
            )
            assert r_apply.status_code == 200
            assert canary_header not in r_apply.headers.get("x-request-id", "")

            # Path 2: Malformed/schema-invalid LLM raw output -> 502 ERR_LLM_SCHEMA_FAILED
            mode = "malformed_then_schema_fail"
            r_502_schema = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={"noteText": canary_note, "anchorPersonId": anchor_id},
                headers=bad_req_headers,
            )
            assert r_502_schema.status_code == 502
            assert canary_header not in r_502_schema.headers.get("x-request-id", "")
            for c in all_canaries:
                assert c not in r_502_schema.text

            # Path 3: Exhausted non-JSON raw Ollama body -> 502 ERR_LLM_SCHEMA_FAILED
            mode = "non_json_raw"
            r_502_raw = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={"noteText": canary_note, "anchorPersonId": anchor_id},
                headers=bad_req_headers,
            )
            assert r_502_raw.status_code == 502
            assert canary_header not in r_502_raw.headers.get("x-request-id", "")
            for c in all_canaries:
                assert c not in r_502_raw.text

            # Path 4: Ollama unreachable -> 503 ERR_OLLAMA_UNAVAILABLE
            mode = "unreachable"
            r_503 = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={"noteText": canary_note, "anchorPersonId": anchor_id},
                headers=bad_req_headers,
            )
            assert r_503.status_code == 503
            assert canary_header not in r_503.headers.get("x-request-id", "")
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

            # Invalid requestId / promptVersion containing canaries must return 422 without echo
            for endpoint, base_body in (
                (
                    "/api/ingestion/apply",
                    {
                        "baseSnapshotId": prop["baseSnapshotId"],
                        "extraction": prop["extraction"],
                        "resolutions": {},
                    },
                ),
                (
                    "/api/ingestion/reject",
                    {"claimedCount": 1, "ambiguityCount": 0, "quarantinedCount": 0},
                ),
            ):
                r_bad_req_id = client.post(
                    f"{endpoint}?q={canary_query}",
                    json={**base_body, "requestId": f"not-a-uuid-{canary_db_param}"},
                )
                assert r_bad_req_id.status_code == 422
                for c in all_canaries:
                    assert c not in r_bad_req_id.text

                r_bad_pv = client.post(
                    f"{endpoint}?q={canary_query}",
                    json={**base_body, "promptVersion": f"bad version {canary_note}"},
                )
                assert r_bad_pv.status_code == 422
                for c in all_canaries:
                    assert c not in r_bad_pv.text

            # Undo applied batch so undone_after_apply telemetry is also canary-checked;
            # response returns restored graph (anchor canary_person), never other canaries.
            r_undo = client.post(f"/api/graph/undo?q={canary_query}", json={})
            assert r_undo.status_code == 200
            for c in (canary_note, canary_llm_raw, canary_db_param, canary_query):
                assert c not in r_undo.text

    # Assert zero canary strings in any familytree.* logs or JSONL telemetry files
    for c in all_canaries:
        assert c not in caplog.text

    for jsonl_name in ("llm_telemetry.jsonl", "proposal_outcomes.jsonl", "otel_genai.jsonl"):
        jsonl_path = log_dir / jsonl_name
        assert jsonl_path.exists()
        matching_files = list(log_dir.glob(f"{jsonl_name}*"))
        assert matching_files
        for candidate in matching_files:
            raw_jsonl = candidate.read_text(encoding="utf-8")
            for c in all_canaries:
                assert c not in raw_jsonl

    otel_rows = _read_jsonl(log_dir / "otel_genai.jsonl")
    assert any(row["recordType"] == "span" for row in otel_rows)
    assert any(
        row["recordType"] == "event" and row["eventName"] == "gen_ai.evaluation.result"
        for row in otel_rows
    )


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


def test_request_id_prompt_version_audit_trail_and_undo_telemetry(tmp_path: Path) -> None:
    extraction_payload = {
        "people": [{"tempId": "p1", "displayName": "Revathi", "gender": "female"}],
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

    def ok_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps(extraction_payload)},
                "prompt_eval_count": 90,
                "eval_count": 30,
            },
        )

    _, client, db_path, log_dir = _make_app_and_client(tmp_path / "audit", ok_handler)
    with client:
        anchor_id = _create_person(client, "Anand", "male")

        # Extract returns valid UUID requestId + STAGE1_PROMPT_VERSION
        r_ext = client.post(
            "/api/ingestion/extract",
            json={"noteText": "Revathi is my sister.", "anchorPersonId": anchor_id},
        )
        assert r_ext.status_code == 200
        proposal = r_ext.json()
        req_id = proposal["metrics"]["requestId"]
        prompt_ver = proposal["metrics"]["promptVersion"]
        assert str(UUID(req_id)) == req_id
        assert prompt_ver == STAGE1_PROMPT_VERSION

        llm_rows = _read_jsonl(log_dir / "llm_telemetry.jsonl")
        assert len(llm_rows) == 1
        assert llm_rows[0]["requestId"] == req_id
        assert llm_rows[0]["promptVersion"] == STAGE1_PROMPT_VERSION

        # Apply persists request_id & prompt_version into graph_snapshots and approved telemetry
        r_apply = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": proposal["baseSnapshotId"],
                "extraction": proposal["extraction"],
                "resolutions": {"anchorPersonId": anchor_id},
                "requestId": req_id,
                "promptVersion": prompt_ver,
            },
        )
        assert r_apply.status_code == 200

        conn = sqlite3.connect(str(db_path))
        try:
            snap_row = conn.execute(
                """
                SELECT action_type, request_id, prompt_version
                FROM graph_snapshots
                ORDER BY id DESC
                LIMIT 1;
                """
            ).fetchone()
            assert snap_row == ("ingestion_apply", req_id, STAGE1_PROMPT_VERSION)
        finally:
            conn.close()

        # Undo emits undone_after_apply carrying exact requestId & promptVersion
        r_undo = client.post("/api/graph/undo", json={})
        assert r_undo.status_code == 200

        # Manual edit + undo must NOT emit undone_after_apply
        _create_person(client, "ManualPerson", "male")
        assert client.post("/api/graph/undo", json={}).status_code == 200
        # Undo anchor creation back to baseline, then baseline 409 must NOT emit event
        assert client.post("/api/graph/undo", json={}).status_code == 200
        r_base = client.post("/api/graph/undo", json={})
        assert r_base.status_code == 409

        # Reject and stale_rejected preserve requestId & promptVersion
        r_rej = client.post(
            "/api/ingestion/reject",
            json={
                "claimedCount": 1,
                "ambiguityCount": 0,
                "quarantinedCount": 0,
                "requestId": req_id,
                "promptVersion": prompt_ver,
            },
        )
        assert r_rej.status_code == 200

        r_stale = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": 99999,
                "extraction": proposal["extraction"],
                "resolutions": {},
                "requestId": req_id,
                "promptVersion": prompt_ver,
            },
        )
        assert r_stale.status_code == 409

    outcomes = _read_jsonl(log_dir / "proposal_outcomes.jsonl")
    assert [(o["outcome"], o.get("requestId"), o.get("promptVersion")) for o in outcomes] == [
        ("approved", req_id, STAGE1_PROMPT_VERSION),
        ("undone_after_apply", req_id, STAGE1_PROMPT_VERSION),
        ("rejected", req_id, STAGE1_PROMPT_VERSION),
        ("stale_rejected", req_id, STAGE1_PROMPT_VERSION),
    ]
    assert outcomes[1]["claimedCount"] == 0
    assert outcomes[1]["materializedPersonCount"] == 0


def test_summarize_proposal_outcomes_and_cli(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    log_path = log_dir / "proposal_outcomes.jsonl"

    # Missing file -> all zeros, rate=None
    missing = summarize_proposal_outcomes(log_path)
    assert missing.approvedCount == 0
    assert missing.undoneAfterApplyCount == 0
    assert missing.escapedGraphErrorRate is None
    assert missing.byPromptVersion == {}
    assert missing.skippedMalformedLines == 0

    # Empty file -> all zeros, rate=None
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path.write_text("", encoding="utf-8")
    empty = summarize_proposal_outcomes(log_path)
    assert empty.approvedCount == 0
    assert empty.escapedGraphErrorRate is None
    assert empty.skippedMalformedLines == 0

    # Mixed legacy (missing promptVersion), versioned, zero-approved version, and malformed lines
    lines = [
        # Pre-Slice-4 legacy line without promptVersion/requestId
        json.dumps(
            {
                "timestamp": "2026-01-01T00:00:00+00:00",
                "outcome": "approved",
                "claimedCount": 2,
                "materializedPersonCount": 2,
                "materializedUnionCount": 1,
                "ambiguityCount": 0,
                "quarantinedCount": 0,
            }
        ),
        json.dumps(
            ProposalOutcomeEvent(
                outcome="approved",
                requestId=str(uuid4()),
                promptVersion="stage1-v1.0.0",
                claimedCount=1,
            ).model_dump(mode="json")
        ),
        json.dumps(
            ProposalOutcomeEvent(
                outcome="approved",
                requestId=str(uuid4()),
                promptVersion="stage1-v1.0.0",
                claimedCount=1,
            ).model_dump(mode="json")
        ),
        json.dumps(
            ProposalOutcomeEvent(
                outcome="undone_after_apply",
                requestId=str(uuid4()),
                promptVersion="stage1-v1.0.0",
            ).model_dump(mode="json")
        ),
        json.dumps(
            ProposalOutcomeEvent(
                outcome="stale_rejected",
                requestId=str(uuid4()),
                promptVersion="stage1-v1.0.0",
            ).model_dump(mode="json")
        ),
        json.dumps(
            ProposalOutcomeEvent(
                outcome="rejected",
                requestId=str(uuid4()),
                promptVersion="stage1-v1.1.0",
            ).model_dump(mode="json")
        ),
        "{not valid json",
        json.dumps({"outcome": "unknown_event", "extra_field": "bad"}),
        "",
    ]
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary = summarize_proposal_outcomes(log_path)
    assert summary.approvedCount == 3
    assert summary.undoneAfterApplyCount == 1
    assert summary.rejectedCount == 1
    assert summary.staleRejectedCount == 1
    assert summary.escapedGraphErrorRate == round(1 / 3, 4)
    assert summary.skippedMalformedLines == 2

    assert set(summary.byPromptVersion.keys()) == {"unknown", "stage1-v1.0.0", "stage1-v1.1.0"}
    assert summary.byPromptVersion["unknown"].approvedCount == 1
    assert summary.byPromptVersion["unknown"].escapedGraphErrorRate == 0.0
    assert summary.byPromptVersion["stage1-v1.0.0"].approvedCount == 2
    assert summary.byPromptVersion["stage1-v1.0.0"].undoneAfterApplyCount == 1
    assert summary.byPromptVersion["stage1-v1.0.0"].staleRejectedCount == 1
    assert summary.byPromptVersion["stage1-v1.0.0"].escapedGraphErrorRate == 0.5
    assert summary.byPromptVersion["stage1-v1.1.0"].approvedCount == 0
    assert summary.byPromptVersion["stage1-v1.1.0"].rejectedCount == 1
    assert summary.byPromptVersion["stage1-v1.1.0"].escapedGraphErrorRate is None

    assert TelemetryLogger(log_dir).summarize_outcomes() == summary

    # CLI --json output
    proc_json = subprocess.run(
        [
            sys.executable,
            "-m",
            "familytree.observability.telemetry",
            "--log-dir",
            str(log_dir),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    parsed_cli = json.loads(proc_json.stdout)
    assert parsed_cli == summary.model_dump(mode="json")

    # CLI human-readable output
    proc_text = subprocess.run(
        [
            sys.executable,
            "-m",
            "familytree.observability.telemetry",
            "--log-dir",
            str(log_dir),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Escaped error rate" in proc_text.stdout
    assert "stage1-v1.0.0" in proc_text.stdout
    assert "stage1-v1.1.0" in proc_text.stdout
    assert "unknown" in proc_text.stdout
    assert "Skipped malformed:  2" in proc_text.stdout


def test_telemetry_log_rotation_settings_and_backup_aggregation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Settings defaults, env parsing, and validation bounds
    s_default = Settings(db_path=tmp_path / "defaults.db")
    assert s_default.log_max_bytes == 5 * 1024 * 1024
    assert s_default.log_backup_count == 3

    monkeypatch.setenv("FAMILYTREE_LOG_MAX_BYTES", "4096")
    monkeypatch.setenv("FAMILYTREE_LOG_BACKUP_COUNT", "5")
    s_env = Settings.from_env()
    assert s_env.log_max_bytes == 4096
    assert s_env.log_backup_count == 5

    app = create_app(settings=s_env, init_store=False)
    assert app.state.telemetry.max_bytes == 4096
    assert app.state.telemetry.backup_count == 5

    with pytest.raises(ValueError, match="log_max_bytes"):
        Settings(db_path=tmp_path / "bad.db", log_max_bytes=1023)
    with pytest.raises(ValueError, match="log_max_bytes"):
        Settings(db_path=tmp_path / "bad.db", log_max_bytes=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="log_backup_count"):
        Settings(db_path=tmp_path / "bad.db", log_backup_count=-1)
    with pytest.raises(ValueError, match="log_backup_count"):
        Settings(db_path=tmp_path / "bad.db", log_backup_count=21)
    with pytest.raises(ValueError, match="log_backup_count"):
        Settings(db_path=tmp_path / "bad.db", log_backup_count=False)  # type: ignore[arg-type]

    # 2. Rotation across .1-.3 capped at backup_count=3 and aggregated oldest-first
    rot_dir = tmp_path / "rotated_logs"
    logger = TelemetryLogger(rot_dir, max_bytes=1024, backup_count=3)
    for idx in range(18):
        outcome = "undone_after_apply" if idx % 6 == 5 else "approved"
        logger.record_proposal_outcome(
            ProposalOutcomeEvent(
                outcome=outcome,
                requestId=str(uuid4()),
                promptVersion=f"stage1-v1.{idx // 6}.0",
                claimedCount=idx,
            )
        )

    active = logger.outcome_log_path
    assert active.exists()
    assert active.with_name(f"{active.name}.1").exists()
    assert active.with_name(f"{active.name}.2").exists()
    assert active.with_name(f"{active.name}.3").exists()
    assert not active.with_name(f"{active.name}.4").exists()

    for candidate in (
        active,
        active.with_name(f"{active.name}.1"),
        active.with_name(f"{active.name}.2"),
        active.with_name(f"{active.name}.3"),
    ):
        assert candidate.stat().st_size <= 1024

    summary = summarize_proposal_outcomes(active)
    total_events = (
        summary.approvedCount
        + summary.rejectedCount
        + summary.staleRejectedCount
        + summary.undoneAfterApplyCount
    )
    # Earlier rotated files beyond backup_count=3 are dropped; all retained files are counted.
    retained_lines = sum(
        len([ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()])
        for p in (
            active.with_name(f"{active.name}.3"),
            active.with_name(f"{active.name}.2"),
            active.with_name(f"{active.name}.1"),
            active,
        )
    )
    assert total_events == retained_lines
    assert total_events > len(
        [ln for ln in active.read_text(encoding="utf-8").splitlines() if ln.strip()]
    )

    # 3. Numeric descending discovery order (.10 before .2 before .1 before active) and
    #    ignoring non-numeric suffixes
    from familytree.observability.telemetry import _discover_log_files_oldest_first

    order_dir = tmp_path / "order_logs"
    order_dir.mkdir()
    base = order_dir / "proposal_outcomes.jsonl"
    for suffix in (".1", ".2", ".10", ".tmp", ".bak", ""):
        target = base.with_name(f"{base.name}{suffix}") if suffix else base
        target.write_text("", encoding="utf-8")
    discovered = [p.name for p in _discover_log_files_oldest_first(base)]
    assert discovered == [
        "proposal_outcomes.jsonl.10",
        "proposal_outcomes.jsonl.2",
        "proposal_outcomes.jsonl.1",
        "proposal_outcomes.jsonl",
    ]

    # 4. backup_count=0 truncates/replaces active log with zero backup files
    zero_dir = tmp_path / "zero_backup"
    zero_logger = TelemetryLogger(zero_dir, max_bytes=1024, backup_count=0)
    for idx in range(10):
        zero_logger.record_proposal_outcome(
            ProposalOutcomeEvent(
                outcome="approved",
                requestId=str(uuid4()),
                promptVersion="stage1-v1.0.0",
                claimedCount=idx,
            )
        )
    assert zero_logger.outcome_log_path.exists()
    assert not zero_logger.outcome_log_path.with_name(
        f"{zero_logger.outcome_log_path.name}.1"
    ).exists()
    assert zero_logger.outcome_log_path.stat().st_size <= 1024
    zero_summary = summarize_proposal_outcomes(zero_logger.outcome_log_path)
    assert 0 < zero_summary.approvedCount < 10


def test_observability_cli_emits_zero_stderr_and_lazy_exports(tmp_path: Path) -> None:
    import familytree.observability as obs_pkg

    for symbol in obs_pkg.__all__:
        assert symbol in dir(obs_pkg)
        assert getattr(obs_pkg, symbol) is not None

    with pytest.raises(AttributeError):
        _ = obs_pkg.DoesNotExistSymbol  # type: ignore[attr-defined]

    log_dir = tmp_path / "clean_cli_logs"
    logger = TelemetryLogger(log_dir)
    logger.record_proposal_outcome(
        ProposalOutcomeEvent(
            outcome="approved",
            requestId=str(uuid4()),
            promptVersion="stage1-v1.0.0",
            claimedCount=1,
        )
    )

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "familytree.observability.telemetry",
            "--log-dir",
            str(log_dir),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stderr == ""
    payload = json.loads(proc.stdout)
    assert payload["approvedCount"] == 1
    assert payload["byPromptVersion"]["stage1-v1.0.0"]["approvedCount"] == 1


def test_apply_empty_selection_guard_check_order_and_partial_apply_undo(tmp_path: Path) -> None:
    _, client, db_path, log_dir = _make_app_and_client(tmp_path)
    with client:
        anchor_id = _create_person(client, "Anand", "male")
        head_resp = client.get("/api/graph")
        assert head_resp.status_code == 200
        base_snapshot_id = head_resp.json()["snapshotId"]
        prior_graph = head_resp.json()["graph"]
        prior_snapshots = _snapshot_rows(db_path)

        extraction = Stage1Extraction(
            people=[
                ExtractedPerson(tempId="p_amb", displayName="Ramesh", gender="male"),
                ExtractedPerson(tempId="p_keep", displayName="Kavitha", gender="female"),
            ],
            claims=[
                ExtractedClaim(
                    claimId="c_amb",
                    subjectRef="p_amb",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="chittapa",
                ),
                ExtractedClaim(
                    claimId="c_keep",
                    subjectRef="p_keep",
                    objectRef="ANCHOR",
                    claimKind="direct",
                    directRelation="sibling_of",
                    seniorityHint="younger",
                ),
            ],
        ).model_dump(mode="json")

        req_id = str(uuid4())
        outcome_log = log_dir / "proposal_outcomes.jsonl"

        # 1. Check order: 409 ERR_STALE_SNAPSHOT beats 422 ambiguity and 422 empty apply
        r_stale = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_snapshot_id - 1,
                "requestId": req_id,
                "promptVersion": STAGE1_PROMPT_VERSION,
                "extraction": extraction,
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "skippedPersonTempIds": ["p_amb", "p_keep"],
                },
            },
        )
        assert r_stale.status_code == 409
        assert r_stale.json()["error"]["code"] == "ERR_STALE_SNAPSHOT"

        # 2. Check order: 422 ERR_UNRESOLVED_AMBIGUITIES beats 422 empty apply
        r_amb = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_snapshot_id,
                "requestId": req_id,
                "promptVersion": STAGE1_PROMPT_VERSION,
                "extraction": extraction,
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "skippedPersonTempIds": ["p_keep"],
                },
            },
        )
        assert r_amb.status_code == 422
        assert r_amb.json()["error"]["code"] == "ERR_UNRESOLVED_AMBIGUITIES"

        # 3. 0-change apply returns 422 ERR_VALIDATION_FAILED with 0 new snapshots & 0 approved logs
        events_before_empty = _read_jsonl(outcome_log)
        r_empty = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_snapshot_id,
                "requestId": req_id,
                "promptVersion": STAGE1_PROMPT_VERSION,
                "extraction": extraction,
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "skippedPersonTempIds": ["p_amb", "p_keep"],
                },
            },
        )
        assert r_empty.status_code == 422
        assert r_empty.json()["error"]["code"] == "ERR_VALIDATION_FAILED"
        assert (
            r_empty.json()["error"]["message"]
            == "Select at least one person or relationship to apply, or reject the proposal."
        )
        assert _snapshot_rows(db_path) == prior_snapshots
        assert _read_jsonl(outcome_log) == events_before_empty

        # 4. Partial apply commits 1 "ingestion_apply" snapshot with only Kavitha
        r_partial = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_snapshot_id,
                "requestId": req_id,
                "promptVersion": STAGE1_PROMPT_VERSION,
                "extraction": extraction,
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "skippedPersonTempIds": ["p_amb"],
                },
            },
        )
        assert r_partial.status_code == 200
        snaps_after_apply = _snapshot_rows(db_path)
        assert len(snaps_after_apply) == len(prior_snapshots) + 1
        assert snaps_after_apply[-1][1] == "ingestion_apply"
        applied_names = {p["displayName"] for p in r_partial.json()["graph"]["people"]}
        assert "Anand" in applied_names
        assert "Kavitha" in applied_names
        assert "Ramesh" not in applied_names

        # 5. Undo restores exact prior graph and records undone_after_apply with matching IDs
        r_undo = client.post("/api/graph/undo", json={})
        assert r_undo.status_code == 200
        assert r_undo.json()["graph"] == prior_graph

        events = _read_jsonl(outcome_log)
        assert [(e["outcome"], e["requestId"], e["promptVersion"]) for e in events] == [
            ("stale_rejected", req_id, STAGE1_PROMPT_VERSION),
            ("approved", req_id, STAGE1_PROMPT_VERSION),
            ("undone_after_apply", req_id, STAGE1_PROMPT_VERSION),
        ]


def test_otel_genai_spans_eval_events_correlation_and_rotation(tmp_path: Path) -> None:
    from opentelemetry import trace as otel_trace
    from opentelemetry.logs import LogRecord
    from opentelemetry.sdk.logs import ReadableLogRecord
    from opentelemetry.sdk.resources import Resource

    from familytree.llm.adapter import ExtractionCallMetrics
    from familytree.observability.otel import (
        ALLOWED_EVAL_EVENT_ATTRIBUTES,
        ALLOWED_SPAN_ATTRIBUTES,
        LocalJsonlLogRecordExporter,
        OtelGenAiRecorder,
    )

    global_provider_before = otel_trace.get_tracer_provider()

    extraction_payload = {
        "people": [{"tempId": "p1", "displayName": "Selvi", "gender": "female"}],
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

    # 1. Unified correlation ID (uppercase normalized lowercase) + success span + eval events
    def ok_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps(extraction_payload)},
                "prompt_eval_count": 111,
                "eval_count": 29,
            },
        )

    inbound_upper = str(uuid4()).upper()
    inbound_lower = inbound_upper.lower()
    _, client_ok, db_path_ok, log_dir_ok = _make_app_and_client(tmp_path / "ok", ok_handler)
    with client_ok:
        anchor_id = _create_person(client_ok, "Anand", "male")

        # Pre-adapter 404 & 422 emit zero telemetry and zero OTel spans
        assert (
            client_ok.post(
                "/api/ingestion/extract",
                json={"noteText": "Selvi is my sister.", "anchorPersonId": str(uuid4())},
                headers={"X-Request-ID": inbound_upper},
            ).status_code
            == 404
        )
        assert (
            client_ok.post(
                "/api/ingestion/extract",
                json={"noteText": "   "},
                headers={"X-Request-ID": inbound_upper},
            ).status_code
            == 422
        )
        assert _read_jsonl(log_dir_ok / "llm_telemetry.jsonl") == []
        assert _read_jsonl(log_dir_ok / "otel_genai.jsonl") == []

        r_ext = client_ok.post(
            "/api/ingestion/extract",
            json={"noteText": "Selvi is my sister.", "anchorPersonId": anchor_id},
            headers={"X-Request-ID": inbound_upper},
        )
        assert r_ext.status_code == 200
        assert r_ext.headers.get("x-request-id") == inbound_lower
        proposal = r_ext.json()
        assert proposal["metrics"]["requestId"] == inbound_lower

        # 422 empty-selection apply guard emits zero outcome rows & zero eval events
        r_guard = client_ok.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": proposal["baseSnapshotId"],
                "extraction": proposal["extraction"],
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "skippedPersonTempIds": ["p1"],
                },
                "requestId": inbound_lower,
                "promptVersion": STAGE1_PROMPT_VERSION,
            },
            headers={"X-Request-ID": inbound_upper},
        )
        assert r_guard.status_code == 422
        assert _read_jsonl(log_dir_ok / "proposal_outcomes.jsonl") == []
        assert [
            r
            for r in _read_jsonl(log_dir_ok / "otel_genai.jsonl")
            if r["recordType"] == "event"
        ] == []

        # Apply -> approved (1.0)
        r_apply = client_ok.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": proposal["baseSnapshotId"],
                "extraction": proposal["extraction"],
                "resolutions": {"anchorPersonId": anchor_id},
                "requestId": inbound_lower,
                "promptVersion": STAGE1_PROMPT_VERSION,
            },
            headers={"X-Request-ID": inbound_upper},
        )
        assert r_apply.status_code == 200
        assert r_apply.headers.get("x-request-id") == inbound_lower

        conn = sqlite3.connect(str(db_path_ok))
        try:
            snap_req_id = conn.execute(
                "SELECT request_id FROM graph_snapshots WHERE action_type = 'ingestion_apply' "
                "ORDER BY id DESC LIMIT 1;"
            ).fetchone()[0]
        finally:
            conn.close()
        assert snap_req_id == inbound_lower

        # Undo -> undone_after_apply (0.0)
        assert (
            client_ok.post(
                "/api/graph/undo",
                json={},
                headers={"X-Request-ID": inbound_upper},
            ).status_code
            == 200
        )

        # Reject -> rejected (0.0)
        assert (
            client_ok.post(
                "/api/ingestion/reject",
                json={
                    "claimedCount": 1,
                    "ambiguityCount": 0,
                    "quarantinedCount": 0,
                    "requestId": inbound_lower,
                    "promptVersion": STAGE1_PROMPT_VERSION,
                },
                headers={"X-Request-ID": inbound_upper},
            ).status_code
            == 200
        )

        # Stale apply -> stale_rejected (no score.value)
        assert (
            client_ok.post(
                "/api/ingestion/apply",
                json={
                    "baseSnapshotId": 99999,
                    "extraction": proposal["extraction"],
                    "resolutions": {},
                    "requestId": inbound_lower,
                    "promptVersion": STAGE1_PROMPT_VERSION,
                },
                headers={"X-Request-ID": inbound_upper},
            ).status_code
            == 409
        )

    assert otel_trace.get_tracer_provider() is global_provider_before

    llm_rows = _read_jsonl(log_dir_ok / "llm_telemetry.jsonl")
    assert len(llm_rows) == 1
    assert llm_rows[0]["requestId"] == inbound_lower

    outcome_rows = _read_jsonl(log_dir_ok / "proposal_outcomes.jsonl")
    assert all(r["requestId"] == inbound_lower for r in outcome_rows)

    otel_rows = _read_jsonl(log_dir_ok / "otel_genai.jsonl")
    spans = [r for r in otel_rows if r["recordType"] == "span"]
    events = [r for r in otel_rows if r["recordType"] == "event"]
    assert len(spans) == 1
    span = spans[0]
    assert span["name"] == "chat gemma4:e4b"
    assert span["statusCode"] == "OK"
    assert span["traceId"] and len(span["traceId"]) == 32
    assert span["spanId"] and len(span["spanId"]) == 16
    assert set(span["attributes"].keys()).issubset(ALLOWED_SPAN_ATTRIBUTES)
    assert "error.type" not in span["attributes"]
    assert span["attributes"]["gen_ai.operation.name"] == "chat"
    assert span["attributes"]["gen_ai.provider.name"] == "ollama"
    assert span["attributes"]["gen_ai.request.model"] == "gemma4:e4b"
    assert span["attributes"]["gen_ai.response.id"] == inbound_lower
    assert span["attributes"]["gen_ai.usage.input_tokens"] == 111
    assert span["attributes"]["gen_ai.usage.output_tokens"] == 29
    assert span["attributes"]["familytree.request_id"] == inbound_lower
    assert span["attributes"]["familytree.prompt_version"] == STAGE1_PROMPT_VERSION
    assert span["attributes"]["familytree.schema_valid"] is True
    assert span["attributes"]["familytree.retry_triggered"] is False

    assert len(events) == 4
    expected_scores: list[tuple[str, float | None]] = [
        ("approved", 1.0),
        ("undone_after_apply", 0.0),
        ("rejected", 0.0),
        ("stale_rejected", None),
    ]
    for ev, (expected_label, expected_score) in zip(events, expected_scores, strict=True):
        assert ev["eventName"] == "gen_ai.evaluation.result"
        attrs = ev["attributes"]
        assert set(attrs.keys()).issubset(ALLOWED_EVAL_EVENT_ATTRIBUTES)
        assert attrs["gen_ai.evaluation.name"] == "human_proposal_review"
        assert attrs["gen_ai.evaluation.score.label"] == expected_label
        assert attrs["gen_ai.response.id"] == inbound_lower
        assert attrs["familytree.prompt_version"] == STAGE1_PROMPT_VERSION
        if expected_score is None:
            assert "gen_ai.evaluation.score.value" not in attrs
        else:
            assert attrs["gen_ai.evaluation.score.value"] == expected_score

    # 2. Failure spans for ollama_unavailable, timeout, schema_validation, busy
    error_cases: list[tuple[str, Any, int, str]] = [
        (
            "ollama_unavailable",
            lambda req: (_ for _ in ()).throw(httpx.ConnectError("down", request=req)),
            503,
            "ollama_unavailable",
        ),
        (
            "timeout",
            lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("slow", request=req)),
            503,
            "timeout",
        ),
        (
            "schema_validation",
            lambda _req: httpx.Response(200, json={"message": {"content": '{"people": 123}'}}),
            502,
            "schema_validation",
        ),
    ]
    for case_name, handler, expected_status, expected_err_type in error_cases:
        _, err_client, _, err_log_dir = _make_app_and_client(tmp_path / case_name, handler)
        req_id = str(uuid4())
        with err_client:
            resp = err_client.post(
                "/api/ingestion/extract",
                json={"noteText": "Selvi is my sister."},
                headers={"X-Request-ID": req_id},
            )
            assert resp.status_code == expected_status
        err_spans = [
            r for r in _read_jsonl(err_log_dir / "otel_genai.jsonl") if r["recordType"] == "span"
        ]
        assert len(err_spans) == 1
        assert err_spans[0]["statusCode"] == "ERROR"
        assert err_spans[0]["attributes"]["error.type"] == expected_err_type
        assert err_spans[0]["attributes"]["gen_ai.response.id"] == req_id

    app_busy, client_busy, _, log_dir_busy = _make_app_and_client(
        tmp_path / "busy_otel", ok_handler
    )
    busy_req_id = str(uuid4())

    async def _run_busy() -> None:
        lock = app_busy.state.llm_adapter._lock  # noqa: SLF001
        await lock.acquire()
        try:
            r_busy = client_busy.post(
                "/api/ingestion/extract",
                json={"noteText": "Selvi is my sister."},
                headers={"X-Request-ID": busy_req_id},
            )
            assert r_busy.status_code == 429
        finally:
            lock.release()

    with client_busy:
        asyncio.run(_run_busy())
    busy_spans = [
        r for r in _read_jsonl(log_dir_busy / "otel_genai.jsonl") if r["recordType"] == "span"
    ]
    assert len(busy_spans) == 1
    assert busy_spans[0]["statusCode"] == "ERROR"
    assert busy_spans[0]["attributes"]["error.type"] == "busy"
    assert busy_spans[0]["attributes"]["gen_ai.response.id"] == busy_req_id

    # 3. Unexpected non-AdapterCallFailedError emits error.type="unexpected_error" without text leak
    captured_lines: list[str] = []
    recorder = OtelGenAiRecorder(captured_lines.append)
    unexpected_canary = "CanaryUnexpectedException777"
    with pytest.raises(RuntimeError, match=unexpected_canary):
        with recorder.trace_extraction(
            request_id=str(uuid4()),
            model="gemma4:e4b",
            prompt_version=STAGE1_PROMPT_VERSION,
        ):
            raise RuntimeError(unexpected_canary)
    assert len(captured_lines) == 1
    assert unexpected_canary not in captured_lines[0]
    unexp_span = json.loads(captured_lines[0])
    assert unexp_span["statusCode"] == "ERROR"
    assert unexp_span["attributes"]["error.type"] == "unexpected_error"
    recorder.shutdown()

    # 4. Exporter allowlist drops unknown/PII attributes and omits free-text bodies
    ev_lines: list[str] = []
    ev_exporter = LocalJsonlLogRecordExporter(ev_lines.append)
    ev_exporter.export(
        [
            ReadableLogRecord(
                log_record=LogRecord(
                    event_name="gen_ai.evaluation.result",
                    body="CanaryBodyMustBeDropped",
                    attributes={
                        "gen_ai.evaluation.name": "human_proposal_review",
                        "gen_ai.evaluation.score.label": "approved",
                        "user.secret": "CanaryAttrMustBeDropped",
                    },
                ),
                resource=Resource.create({}),
            )
        ]
    )
    assert len(ev_lines) == 1
    assert "CanaryBodyMustBeDropped" not in ev_lines[0]
    assert "CanaryAttrMustBeDropped" not in ev_lines[0]

    # 5. Rotation of otel_genai.jsonl under small max_bytes
    rot_dir = tmp_path / "otel_rot"
    rot_logger = TelemetryLogger(rot_dir, max_bytes=1024, backup_count=2)
    try:
        for _ in range(12):
            rid = str(uuid4())
            with rot_logger.trace_genai_extraction(
                request_id=rid,
                model="gemma4:e4b",
                prompt_version=STAGE1_PROMPT_VERSION,
            ) as handle:
                handle.set_metrics(
                    ExtractionCallMetrics(
                        requestId=rid,
                        promptVersion=STAGE1_PROMPT_VERSION,
                        model="gemma4:e4b",
                        latencyMs=10.5,
                        promptTokens=50,
                        completionTokens=25,
                        schemaValid=True,
                        retryTriggered=False,
                        errorType="none",
                    )
                )
    finally:
        rot_logger.shutdown()

    otel_active = rot_logger.otel_log_path
    assert otel_active.exists()
    assert otel_active.with_name(f"{otel_active.name}.1").exists()
    assert otel_active.with_name(f"{otel_active.name}.2").exists()
    assert not otel_active.with_name(f"{otel_active.name}.3").exists()
    for candidate in (
        otel_active,
        otel_active.with_name(f"{otel_active.name}.1"),
        otel_active.with_name(f"{otel_active.name}.2"),
    ):
        assert candidate.stat().st_size <= 1024
        for ln in candidate.read_text(encoding="utf-8").splitlines():
            assert json.loads(ln)["recordType"] == "span"
