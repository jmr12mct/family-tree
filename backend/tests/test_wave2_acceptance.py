from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from familytree.config import Settings
from familytree.errors import AppError
from familytree.llm import OllamaAdapter
from familytree.main import create_app


def _make_app_and_client(
    tmp_path: Path,
    handler: Any,
    *,
    model: str = "gemma4:e4b",
) -> tuple[Any, TestClient, Path, Path]:
    db_path = tmp_path / "wave2_acceptance.db"
    log_dir = tmp_path / "logs"
    settings = Settings(db_path=db_path, log_dir=log_dir, ollama_model=model)
    app = create_app(settings=settings, init_store=True)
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


def _create_person(
    client: TestClient,
    display_name: str,
    gender: str = "unknown",
    *,
    native_place: str | None = None,
) -> str:
    payload: dict[str, Any] = {"displayName": display_name, "gender": gender}
    if native_place is not None:
        payload["nativePlace"] = native_place
    resp = client.post("/api/people", json=payload)
    assert resp.status_code == 201
    return str(resp.json()["affected"]["createdPersonId"])


def test_wave2_full_tanglish_ingestion_kinship_and_single_click_undo(tmp_path: Path) -> None:
    """Acceptance flow 1: anchor -> status -> extract -> recompile -> apply -> kinship -> undo."""
    extraction_json = {
        "people": [
            {
                "tempId": "p_senthil",
                "displayName": "M. Senthil",
                "gender": "male",
                "nativePlace": "Madurai",
            },
            {
                "tempId": "p_chithi",
                "displayName": "Unknown Chithi",
                "gender": "female",
                "isPlaceholderHint": True,
            },
            {
                "tempId": "p_ramesh",
                "displayName": "Ramesh",
                "gender": "male",
            },
        ],
        "claims": [
            {
                "claimId": "c_maama",
                "subjectRef": "p_senthil",
                "objectRef": "ANCHOR",
                "claimKind": "kinship_term",
                "relationTerm": "maama",
            },
            {
                "claimId": "c_chithi",
                "subjectRef": "p_chithi",
                "objectRef": "ANCHOR",
                "claimKind": "kinship_term",
                "relationTerm": "chithi",
            },
            {
                "claimId": "c_ramesh",
                "subjectRef": "p_ramesh",
                "objectRef": "p_chithi",
                "claimKind": "direct",
                "directRelation": "spouse_of",
            },
        ],
        "ambiguityNotes": ["maama and chithi maternal/paternal side unspecified"],
    }

    chat_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal chat_calls
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:e4b"}]})
        if request.url.path == "/api/ps":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "gemma4:e4b", "size": 4_000_000, "size_vram": 4_000_000}
                    ]
                },
            )
        if request.url.path == "/api/chat":
            chat_calls += 1
            wrapped_content = (
                "<think>Analyzing Tanglish note for Anand</think>\n"
                "```json\n"
                f"{json.dumps(extraction_json)}\n"
                "```\n"
                "<think>trailing unclosed reasoning"
            )
            return httpx.Response(
                200,
                json={
                    "prompt_eval_count": 210,
                    "eval_count": 95,
                    "message": {"role": "assistant", "content": wrapped_content},
                },
            )
        return httpx.Response(404)

    _, client, db_path, log_dir = _make_app_and_client(tmp_path, handler)
    with client:
        anand_id = _create_person(client, "Anand", "male")
        r_senthil_id = _create_person(client, "R. Senthil", "male", native_place="Trichy")
        kavitha_id = _create_person(client, "Kavitha", "female", native_place="Salem")

        baseline_graph = client.get("/api/graph").json()
        baseline_snapshot_id = baseline_graph["snapshotId"]
        baseline_rows = _snapshot_rows(db_path)

        # 1. Status probe
        r_status = client.get("/api/ingestion/status")
        assert r_status.status_code == 200
        status_body = r_status.json()
        assert status_body["ollamaReachable"] is True
        assert status_body["modelAvailable"] is True
        assert status_body["modelLoaded"] is True
        assert status_body["vramFullyResident"] is True
        assert status_body["warnings"] == []

        # 2. Extract Tanglish note with think blocks, fenced JSON, ambiguities, initial conflict,
        #    and placeholder chain ("my chithi's husband Ramesh")
        r_extract = client.post(
            "/api/ingestion/extract",
            json={
                "noteText": (
                    "En maama M. Senthil lives in Madurai. "
                    "My chithi's husband Ramesh came with us."
                ),
                "anchorPersonId": anand_id,
            },
        )
        assert r_extract.status_code == 200
        proposal = r_extract.json()
        assert chat_calls == 1
        assert proposal["baseSnapshotId"] == baseline_snapshot_id
        assert proposal["anchorPersonId"] == anand_id
        assert proposal["unresolvedAmbiguityCount"] == 2
        assert proposal["metrics"]["retryTriggered"] is False
        assert proposal["metrics"]["promptTokens"] == 210
        assert proposal["metrics"]["completionTokens"] == 95

        amb_by_claim = {a["claimId"]: a for a in proposal["ambiguities"]}
        assert set(amb_by_claim) == {"c_maama", "c_chithi"}
        maama_maternal_key = next(
            c["patternKey"]
            for c in amb_by_claim["c_maama"]["candidates"]
            if c["patternKey"] == "mothers_brother"
        )
        chithi_maternal_key = next(
            c["patternKey"]
            for c in amb_by_claim["c_chithi"]["candidates"]
            if c["patternKey"] == "mothers_younger_sister"
        )

        # Patronymic initial conflict: M. Senthil vs R. Senthil -> conflict emitted, no fuzzy match
        conflicts = proposal["initialConflicts"]
        assert len(conflicts) == 1
        assert conflicts[0]["extractedName"] == "M. Senthil"
        assert conflicts[0]["existingPersonId"] == r_senthil_id
        assert conflicts[0]["existingDisplayName"] == "R. Senthil"
        assert "WARN_INITIAL_CONFLICT" in [w["code"] for w in proposal["warnings"]]
        assert all(fm["tempId"] != "p_senthil" for fm in proposal["fuzzyMatches"])

        # 3. Recompile deterministically (0 LLM calls): resolve both terms + link chithi -> Kavitha
        resolutions = {
            "anchorPersonId": anand_id,
            "termChoices": {
                "c_maama": maama_maternal_key,
                "c_chithi": chithi_maternal_key,
            },
            "entityLinks": {
                "p_chithi": kavitha_id,
            },
        }
        r_recompile = client.post(
            "/api/ingestion/recompile",
            json={
                "baseSnapshotId": baseline_snapshot_id,
                "extraction": proposal["extraction"],
                "resolutions": resolutions,
            },
        )
        assert r_recompile.status_code == 200
        assert chat_calls == 1
        recompiled = r_recompile.json()
        assert recompiled["unresolvedAmbiguityCount"] == 0
        proposed_names = {p["displayName"] for p in recompiled["proposedGraph"]["people"]}
        assert {"Anand", "R. Senthil", "Kavitha", "M. Senthil", "Ramesh"}.issubset(proposed_names)
        assert "Unknown Chithi" not in proposed_names

        # 4. Apply in 1 atomic snapshot
        r_apply = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": baseline_snapshot_id,
                "extraction": proposal["extraction"],
                "resolutions": resolutions,
            },
        )
        assert r_apply.status_code == 200
        applied = r_apply.json()
        assert applied["canUndo"] is True
        assert applied["snapshotId"] == baseline_snapshot_id + 1

        after_apply_rows = _snapshot_rows(db_path)
        assert len(after_apply_rows) == len(baseline_rows) + 1
        assert after_apply_rows[-1][1] == "ingestion_apply"

        # 5. Verify persisted graph and /api/kinship/between agree
        graph_after = client.get("/api/graph").json()["graph"]
        people_by_name = {p["displayName"]: p for p in graph_after["people"]}
        assert {"Anand", "R. Senthil", "Kavitha", "M. Senthil", "Ramesh"}.issubset(people_by_name)
        assert people_by_name["Kavitha"]["id"] == kavitha_id
        m_senthil_id = people_by_name["M. Senthil"]["id"]
        ramesh_id = people_by_name["Ramesh"]["id"]

        r_kin_maama = client.get(
            f"/api/kinship/between?egoId={anand_id}&targetId={m_senthil_id}&pack=ta-IN"
        )
        assert r_kin_maama.status_code == 200
        assert r_kin_maama.json()["primary"]["primaryLabel"] == "Maama / மாமா"
        assert r_kin_maama.json()["primary"]["englishGloss"] == "Mother's Brother"

        r_kin_chithi = client.get(
            f"/api/kinship/between?egoId={anand_id}&targetId={kavitha_id}&pack=ta-IN"
        )
        assert r_kin_chithi.status_code == 200
        assert r_kin_chithi.json()["primary"]["primaryLabel"] == "Chithi / சித்தி"
        assert r_kin_chithi.json()["primary"]["englishGloss"] == "Mother's Younger Sister"

        r_kin_ramesh = client.get(
            f"/api/kinship/between?egoId={anand_id}&targetId={ramesh_id}&pack=ta-IN"
        )
        assert r_kin_ramesh.status_code == 200
        assert r_kin_ramesh.json()["primary"]["primaryLabel"] == "Chithappa / சித்தப்பா"
        assert (
            r_kin_ramesh.json()["primary"]["englishGloss"] == "Mother's Younger Sister's Husband"
        )

        outcomes = _read_jsonl(log_dir / "proposal_outcomes.jsonl")
        assert len(outcomes) == 1
        assert outcomes[0]["outcome"] == "approved"

        # 6. 1-click Undo reverts the entire ingestion batch atomically
        r_undo = client.post("/api/graph/undo", json={})
        assert r_undo.status_code == 200
        undone = r_undo.json()
        assert undone["snapshotId"] == baseline_snapshot_id
        assert {p["displayName"] for p in undone["graph"]["people"]} == {
            "Anand",
            "R. Senthil",
            "Kavitha",
        }
        assert undone["graph"]["unions"] == []
        assert _snapshot_rows(db_path) == baseline_rows


def test_wave2_staleness_protection_blocks_recompile_and_apply(tmp_path: Path) -> None:
    """Acceptance flow 2: extract at N, mutate to N+1, recompile/apply -> 409 ERR_STALE_SNAPSHOT."""
    extraction_json = {
        "people": [{"tempId": "p1", "displayName": "Arun", "gender": "male"}],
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

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": json.dumps(extraction_json)}})

    _, client, db_path, log_dir = _make_app_and_client(tmp_path, handler)
    with client:
        anchor_id = _create_person(client, "Meena", "female")
        r_extract = client.post(
            "/api/ingestion/extract",
            json={"noteText": "Arun is my brother.", "anchorPersonId": anchor_id},
        )
        assert r_extract.status_code == 200
        proposal = r_extract.json()
        stale_snapshot_id = proposal["baseSnapshotId"]

        # Mutate graph via /api/people -> moves head to N+1
        _create_person(client, "Concurrent Person", "unknown")
        head_after_mutation = client.get("/api/graph").json()["snapshotId"]
        assert head_after_mutation == stale_snapshot_id + 1
        rows_before_stale = _snapshot_rows(db_path)

        # /recompile at stale snapshot N -> 409 ERR_STALE_SNAPSHOT
        r_recomp = client.post(
            "/api/ingestion/recompile",
            json={
                "baseSnapshotId": stale_snapshot_id,
                "extraction": proposal["extraction"],
                "resolutions": {"anchorPersonId": anchor_id},
            },
        )
        assert r_recomp.status_code == 409
        assert r_recomp.json()["error"]["code"] == "ERR_STALE_SNAPSHOT"

        # /apply at stale N -> 409 ERR_STALE_SNAPSHOT + stale_rejected telemetry, no DB write
        r_apply = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": stale_snapshot_id,
                "extraction": proposal["extraction"],
                "resolutions": {"anchorPersonId": anchor_id},
            },
        )
        assert r_apply.status_code == 409
        assert r_apply.json()["error"]["code"] == "ERR_STALE_SNAPSHOT"
        assert _snapshot_rows(db_path) == rows_before_stale

        outcomes = _read_jsonl(log_dir / "proposal_outcomes.jsonl")
        assert len(outcomes) == 1
        assert outcomes[0]["outcome"] == "stale_rejected"


def test_wave2_unresolved_ambiguity_guard_skip_resolution_and_reject(tmp_path: Path) -> None:
    """Acceptance flow 3: 422 ERR_UNRESOLVED_AMBIGUITIES, skip resolution, and /reject telemetry."""
    extraction_json = {
        "people": [
            {"tempId": "p1", "displayName": "Valli", "gender": "female"},
            {"tempId": "p2", "displayName": "Bala", "gender": "male"},
        ],
        "claims": [
            {
                "claimId": "c_chithi",
                "subjectRef": "p1",
                "objectRef": "ANCHOR",
                "claimKind": "kinship_term",
                "relationTerm": "chithi",
            },
            {
                "claimId": "c_maama",
                "subjectRef": "p2",
                "objectRef": "ANCHOR",
                "claimKind": "kinship_term",
                "relationTerm": "maama",
            },
        ],
        "ambiguityNotes": ["side unspecified"],
    }

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": json.dumps(extraction_json)}})

    _, client, db_path, log_dir = _make_app_and_client(tmp_path, handler)
    with client:
        anchor_id = _create_person(client, "Kavin", "male")
        rows_before = _snapshot_rows(db_path)

        r_ext = client.post(
            "/api/ingestion/extract",
            json={"noteText": "Valli is chithi and Bala is maama.", "anchorPersonId": anchor_id},
        )
        assert r_ext.status_code == 200
        proposal = r_ext.json()
        base_id = proposal["baseSnapshotId"]
        assert proposal["unresolvedAmbiguityCount"] == 2

        # Unresolved apply -> 422 ERR_UNRESOLVED_AMBIGUITIES, zero DB mutation, zero outcome logged
        r_apply_blocked = client.post(
            "/api/ingestion/apply",
            json={
                "baseSnapshotId": base_id,
                "extraction": proposal["extraction"],
                "resolutions": {"anchorPersonId": anchor_id},
            },
        )
        assert r_apply_blocked.status_code == 422
        assert r_apply_blocked.json()["error"]["code"] == "ERR_UNRESOLVED_AMBIGUITIES"
        assert _snapshot_rows(db_path) == rows_before
        assert _read_jsonl(log_dir / "proposal_outcomes.jsonl") == []

        # Skip c_chithi and resolve c_maama -> recompile clears unresolved count & excludes Valli
        r_recomp = client.post(
            "/api/ingestion/recompile",
            json={
                "baseSnapshotId": base_id,
                "extraction": proposal["extraction"],
                "resolutions": {
                    "anchorPersonId": anchor_id,
                    "termChoices": {"c_maama": "mothers_brother"},
                    "skippedClaimIds": ["c_chithi"],
                },
            },
        )
        assert r_recomp.status_code == 200
        recompiled = r_recomp.json()
        assert recompiled["unresolvedAmbiguityCount"] == 0
        amb_map = {a["claimId"]: a for a in recompiled["ambiguities"]}
        assert amb_map["c_chithi"]["isSkipped"] is True
        assert amb_map["c_chithi"]["resolved"] is True
        proposed_names = {p["displayName"] for p in recompiled["proposedGraph"]["people"]}
        assert "Bala" in proposed_names
        assert "Valli" not in proposed_names

        # Reject -> zero DB mutation and logs rejected outcome
        r_reject = client.post(
            "/api/ingestion/reject",
            json={"claimedCount": 2, "ambiguityCount": 2, "quarantinedCount": 0},
        )
        assert r_reject.status_code == 200
        assert r_reject.json() == {"recorded": True}
        assert _snapshot_rows(db_path) == rows_before
        outcomes = _read_jsonl(log_dir / "proposal_outcomes.jsonl")
        assert len(outcomes) == 1
        assert outcomes[0]["outcome"] == "rejected"
        assert outcomes[0]["claimedCount"] == 2
        assert outcomes[0]["materializedPersonCount"] == 0


def test_wave2_security_concurrency_fallback_and_canary_pii_boundaries(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Acceptance flow 4: loopback, 429 busy, 502 schema retry, 503 down, and canary-PII."""
    canary_note = "CanaryNoteSecretThamarai901"
    canary_raw = "CanaryRawLlmSecretNandini902"
    canary_person = "CanaryPersonSecretKaran903"
    canary_query = "CanaryQuerySecretVaigai904"
    canary_url_secret = "https://canary-user:canary-pass@remote.example.com:11434"
    canaries = (canary_note, canary_raw, canary_person, canary_query, "canary-user", "canary-pass")

    # 1. Settings rejects non-loopback / credentialed URLs before any client/transport exists
    with pytest.raises(AppError) as url_exc:
        Settings(db_path=tmp_path / "bad_url.db", ollama_base_url=canary_url_secret)
    assert url_exc.value.code == "ERR_LOOPBACK_VIOLATION"
    for c in canaries:
        assert c not in url_exc.value.message

    mode = "hold_inflight"
    outbound_requests = 0
    chat_attempts = 0
    inflight_entered = threading.Event()
    inflight_release = threading.Event()

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal outbound_requests, chat_attempts
        outbound_requests += 1
        if mode == "hold_inflight":
            inflight_entered.set()
            while not inflight_release.is_set():
                await asyncio.sleep(0.01)
            payload = {
                "people": [{"tempId": "p1", "displayName": canary_person, "gender": "male"}],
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
        if mode == "schema_fail":
            chat_attempts += 1
            bad_payload = {
                "people": [
                    {
                        "tempId": f"id_{canary_raw}",
                        "displayName": canary_raw,
                        "gender": f"bad_{canary_raw}",
                    }
                ],
                "claims": [],
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(bad_payload)}})
        if mode == "down":
            raise httpx.ConnectError(f"Connection refused {canary_raw}", request=request)
        return httpx.Response(404)

    app, client, db_path, log_dir = _make_app_and_client(tmp_path, handler)

    with caplog.at_level(logging.INFO, logger="familytree"):
        with client:
            anchor_id = _create_person(client, canary_person, "male")
            rows_before = _snapshot_rows(db_path)

            # 2. Single-flight busy (429 ERR_INGESTION_BUSY) while real /extract is in flight
            mode = "hold_inflight"
            with ThreadPoolExecutor(max_workers=2) as pool:
                fut_first = pool.submit(
                    client.post,
                    f"/api/ingestion/extract?q={canary_query}",
                    json={"noteText": f"{canary_note} brother", "anchorPersonId": anchor_id},
                )
                assert inflight_entered.wait(timeout=5.0)
                r_busy = client.post(
                    f"/api/ingestion/extract?q={canary_query}",
                    json={"noteText": canary_note, "anchorPersonId": anchor_id},
                )
                inflight_release.set()
                r_first = fut_first.result(timeout=5.0)

            assert r_first.status_code == 200
            assert r_busy.status_code == 429
            assert r_busy.json()["error"]["code"] == "ERR_INGESTION_BUSY"
            for c in canaries:
                assert c not in r_busy.text

            # 3. Schema retry exhaustion -> 502 ERR_LLM_SCHEMA_FAILED after 2 attempts, no DB write
            mode = "schema_fail"
            chat_attempts = 0
            r_502 = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={"noteText": canary_note, "anchorPersonId": anchor_id},
            )
            assert r_502.status_code == 502
            assert r_502.json()["error"]["code"] == "ERR_LLM_SCHEMA_FAILED"
            assert chat_attempts == 2
            assert _snapshot_rows(db_path) == rows_before
            for c in canaries:
                assert c not in r_502.text

            # 4. Ollama down -> 503 ERR_OLLAMA_UNAVAILABLE, no DB write
            mode = "down"
            r_503 = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={"noteText": canary_note, "anchorPersonId": anchor_id},
            )
            assert r_503.status_code == 503
            assert r_503.json()["error"]["code"] == "ERR_OLLAMA_UNAVAILABLE"
            assert _snapshot_rows(db_path) == rows_before
            for c in canaries:
                assert c not in r_503.text

            # 5. Loopback violation at runtime -> 0 outbound requests
            app.state.llm_adapter._base_url = "https://remote.example.com"  # noqa: SLF001
            outbound_before = outbound_requests
            r_loop_status = client.get(f"/api/ingestion/status?q={canary_query}")
            r_loop_extract = client.post(
                f"/api/ingestion/extract?q={canary_query}",
                json={"noteText": canary_note, "anchorPersonId": anchor_id},
            )
            assert outbound_requests == outbound_before
            assert r_loop_status.status_code == 500
            assert r_loop_status.json()["error"]["code"] == "ERR_LOOPBACK_VIOLATION"
            assert r_loop_extract.status_code == 500
            assert r_loop_extract.json()["error"]["code"] == "ERR_LOOPBACK_VIOLATION"
            for resp in (r_loop_status, r_loop_extract):
                for c in canaries:
                    assert c not in resp.text

    # 6. Verify telemetry error types and zero canary PII in logs or JSONL files
    llm_rows = _read_jsonl(log_dir / "llm_telemetry.jsonl")
    assert [row["errorType"] for row in llm_rows] == [
        "busy",
        "none",
        "schema_validation",
        "ollama_unavailable",
        "loopback_violation",
    ]
    assert llm_rows[2]["retryTriggered"] is True
    assert llm_rows[2]["schemaValid"] is False

    for c in canaries:
        assert c not in caplog.text

    for jsonl_file in log_dir.glob("*.jsonl"):
        content = jsonl_file.read_text(encoding="utf-8")
        for c in canaries:
            assert c not in content
