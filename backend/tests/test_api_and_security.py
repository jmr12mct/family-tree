from __future__ import annotations

import asyncio
import logging
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from familytree.config import CRUD_MAX_BYTES, Settings
from familytree.main import create_app
from familytree.middleware import resolve_request_id


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(db_path=tmp_path / "api_test.db")
    app = create_app(settings=settings, init_store=True)
    return TestClient(app)


def test_config_rejects_non_loopback_hosts_and_origins(tmp_path: Path) -> None:
    for ok_host in ("127.0.0.1", "localhost", "::1"):
        s = Settings(host=ok_host, db_path=tmp_path / "ok.db")
        assert s.host == ok_host

    for bad_host in ("0.0.0.0", "::", "192.168.1.25", "example.com"):
        with pytest.raises(ValueError):
            Settings(host=bad_host, db_path=tmp_path / "bad.db")

    for bad_origin in ("*", "http://example.com", "https://192.168.1.5:5173", "ftp://localhost:5173"):
        with pytest.raises(ValueError):
            Settings(allowed_origins=(bad_origin,), db_path=tmp_path / "bad_origin.db")


def test_full_14_endpoint_lifecycle_and_lossless_roundtrip(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # 1. Health & initial graph
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "dbReachable": True, "schemaVersion": 1}

        g0 = client.get("/api/graph")
        assert g0.status_code == 200
        assert g0.json()["canUndo"] is False
        assert g0.json()["graph"]["people"] == []

        # 2. Create people (201)
        p1_resp = client.post(
            "/api/people",
            json={
                "displayName": "R. Senthil",
                "aliases": ["Kutty"],
                "gender": "male",
                "birthDate": {"year": 1965, "circa": True},
                "nativePlace": "Madurai",
            },
        )
        assert p1_resp.status_code == 201
        p1_id = p1_resp.json()["affected"]["createdPersonId"]

        p2_resp = client.post(
            "/api/people",
            json={"isPlaceholder": True, "gender": "female"},
        )
        assert p2_resp.status_code == 201
        p2_id = p2_resp.json()["affected"]["createdPersonId"]
        p2_node = next(p for p in p2_resp.json()["graph"]["people"] if p["id"] == p2_id)
        assert p2_node["displayName"] == "Unknown Mother"

        c1_resp = client.post(
            "/api/people",
            json={"displayName": "Karthik", "gender": "male", "birthDate": {"year": 1995}},
        )
        assert c1_resp.status_code == 201
        c1_id = c1_resp.json()["affected"]["createdPersonId"]

        # 3. Update person (200)
        patch_p2 = client.patch(
            f"/api/people/{p2_id}",
            json={"displayName": "Meenakshi", "isPlaceholder": False},
        )
        assert patch_p2.status_code == 200

        # 4. Create union (201) & update union (200)
        u_resp = client.post(
            "/api/unions",
            json={
                "partnerIds": [p1_id, p2_id],
                "childIds": [c1_id],
                "birthOrderKnown": True,
                "unionType": "marriage",
                "unionStatus": "active",
            },
        )
        assert u_resp.status_code == 201
        u_id = u_resp.json()["affected"]["createdUnionId"]

        u_patch = client.patch(f"/api/unions/{u_id}", json={"notes": "Married in Chennai"})
        assert u_patch.status_code == 200

        # 5. Delete impacts (200 & 404)
        p_impact = client.get(f"/api/people/{p1_id}/delete-impact")
        assert p_impact.status_code == 200
        assert p_impact.json()["partnerUnionCount"] == 1

        u_impact = client.get(f"/api/unions/{u_id}/delete-impact")
        assert u_impact.status_code == 200
        assert u_impact.json() == {"unionId": u_id, "partnerCount": 2, "childCount": 1}

        assert client.get(f"/api/people/{uuid4()}/delete-impact").status_code == 404
        assert client.get(f"/api/unions/{uuid4()}/delete-impact").status_code == 404

        # 6. Merge duplicate (200)
        dup_resp = client.post(
            "/api/people",
            json={"displayName": "Karthik S", "aliases": ["Karthi"], "gender": "male"},
        )
        assert dup_resp.status_code == 201
        dup_id = dup_resp.json()["affected"]["createdPersonId"]

        merge_resp = client.post(
            "/api/people/merge",
            json={"sourceId": dup_id, "targetId": c1_id},
        )
        assert merge_resp.status_code == 200

        # 7. Lossless export -> wipe -> import -> undo round-trip
        exported = client.get("/api/graph/export")
        assert exported.status_code == 200
        assert "attachment" in exported.headers["content-disposition"]
        exported_graph = exported.json()

        # Wipe by deleting union & people
        assert client.delete(f"/api/unions/{u_id}").status_code == 200
        for pid in (p1_id, p2_id, c1_id):
            assert client.delete(f"/api/people/{pid}").status_code == 200
        assert client.get("/api/graph").json()["graph"]["people"] == []

        # Import exported graph back
        imp = client.post("/api/graph/import", json=exported_graph)
        assert imp.status_code == 200
        assert imp.json()["graph"] == exported_graph

        # Undo import restores empty wiped state
        undone_imp = client.post("/api/graph/undo", json={})
        assert undone_imp.status_code == 200
        assert undone_imp.json()["graph"]["people"] == []

        # Undo down to baseline -> 409 ERR_NOTHING_TO_UNDO
        while client.get("/api/graph").json()["canUndo"]:
            r = client.post("/api/graph/undo", json={})
            assert r.status_code == 200
        baseline_err = client.post("/api/graph/undo", json={})
        assert baseline_err.status_code == 409
        assert baseline_err.json()["error"]["code"] == "ERR_NOTHING_TO_UNDO"


def test_security_csrf_content_type_and_payload_caps(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # Allowed origin succeeds
        ok_post = client.post(
            "/api/people",
            json={"displayName": "Allowed"},
            headers={"Origin": "http://localhost:5173"},
        )
        assert ok_post.status_code == 201

        # Forbidden Origin on POST / PATCH / DELETE -> 403 ERR_FORBIDDEN_ORIGIN
        for method, path in (
            ("POST", "/api/people"),
            ("PATCH", f"/api/people/{uuid4()}"),
            ("DELETE", f"/api/people/{uuid4()}"),
            ("POST", "/api/graph/undo"),
        ):
            r = client.request(
                method,
                path,
                json={} if method in ("POST", "PATCH") else None,
                headers={"Origin": "https://evil.example"},
            )
            assert r.status_code == 403
            assert r.json()["error"]["code"] == "ERR_FORBIDDEN_ORIGIN"

        # Null origin blocked
        r_null = client.post("/api/graph/undo", json={}, headers={"Origin": "null"})
        assert r_null.status_code == 403
        assert r_null.json()["error"]["code"] == "ERR_FORBIDDEN_ORIGIN"

        # Referer fallback check when Origin absent
        r_ref_bad = client.delete(
            f"/api/people/{uuid4()}",
            headers={"Referer": "https://evil.example/page"},
        )
        assert r_ref_bad.status_code == 403
        assert r_ref_bad.json()["error"]["code"] == "ERR_FORBIDDEN_ORIGIN"

        r_ref_ok = client.post(
            "/api/people",
            json={"displayName": "ViaReferer"},
            headers={"Referer": "http://127.0.0.1:5173/workspace"},
        )
        assert r_ref_ok.status_code == 201

        # Userinfo smuggling in Origin or Referer must be rejected -> 403 ERR_FORBIDDEN_ORIGIN
        r_userinfo_origin = client.post(
            "/api/graph/undo",
            json={},
            headers={"Origin": "http://evil.com@localhost:5173"},
        )
        assert r_userinfo_origin.status_code == 403
        assert r_userinfo_origin.json()["error"]["code"] == "ERR_FORBIDDEN_ORIGIN"

        r_userinfo_referer = client.delete(
            f"/api/people/{uuid4()}",
            headers={"Referer": "http://evil.com@localhost:5173/page"},
        )
        assert r_userinfo_referer.status_code == 403
        assert r_userinfo_referer.json()["error"]["code"] == "ERR_FORBIDDEN_ORIGIN"

        r_userinfo_pass = client.post(
            "/api/graph/undo",
            json={},
            headers={"Referer": "http://user:pass@127.0.0.1:5173/page"},
        )
        assert r_userinfo_pass.status_code == 403
        assert r_userinfo_pass.json()["error"]["code"] == "ERR_FORBIDDEN_ORIGIN"

        # Missing or wrong Content-Type on POST / PATCH -> 415 ERR_UNSUPPORTED_MEDIA_TYPE
        r_ct = client.post(
            "/api/people",
            content='{"displayName": "NoCT"}',
            headers={"Content-Type": "text/plain"},
        )
        assert r_ct.status_code == 415
        assert r_ct.json()["error"]["code"] == "ERR_UNSUPPORTED_MEDIA_TYPE"

        r_undo_ct = client.post("/api/graph/undo", content="{}")
        assert r_undo_ct.status_code == 415
        assert r_undo_ct.json()["error"]["code"] == "ERR_UNSUPPORTED_MEDIA_TYPE"

        # Payload > 256 KiB on CRUD -> 413 ERR_PAYLOAD_TOO_LARGE
        oversized_notes = "A" * (CRUD_MAX_BYTES + 1024)
        r_big = client.post(
            "/api/people",
            json={"displayName": "BigPayload", "notes": oversized_notes},
        )
        assert r_big.status_code == 413
        assert r_big.json()["error"]["code"] == "ERR_PAYLOAD_TOO_LARGE"

        # Streaming chunked body exceeding cap without Content-Length -> 413 ERR_PAYLOAD_TOO_LARGE
        def chunk_gen() -> object:
            yield b'{"displayName": "Stream", "notes": "'
            yield b"B" * (CRUD_MAX_BYTES + 512)
            yield b'"}'

        r_stream = client.post(
            "/api/people",
            content=chunk_gen(),  # type: ignore[arg-type]
            headers={"Content-Type": "application/json"},
        )
        assert r_stream.status_code == 413
        assert r_stream.json()["error"]["code"] == "ERR_PAYLOAD_TOO_LARGE"

        # Import endpoint allows > 256 KiB (up to 10 MiB) and rejects > 10 MiB
        padding_people = [
            {"id": str(uuid4()), "displayName": f"Person {i}", "notes": "N" * 500}
            for i in range(600)
        ]
        r_imp_ok = client.post(
            "/api/graph/import",
            json={"schemaVersion": 1, "people": padding_people, "unions": []},
        )
        assert r_imp_ok.status_code == 200

        oversized_import = b'{"schemaVersion": 1, "people": [], "unions": [], "pad": "' + (
            b"X" * (10 * 1024 * 1024 + 1024)
        ) + b'"}'
        r_imp_big = client.post(
            "/api/graph/import",
            content=oversized_import,
            headers={"Content-Type": "application/json"},
        )
        assert r_imp_big.status_code == 413
        assert r_imp_big.json()["error"]["code"] == "ERR_PAYLOAD_TOO_LARGE"


def test_canary_pii_never_leaks_in_errors_or_logs(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    canary = "CanaryMalathiSecretName"
    query_canary = "CanaryQuerySecretValue"

    settings = Settings(db_path=tmp_path / "pii_test.db")
    app = create_app(settings=settings, init_store=True)

    @app.get("/api/test-boom")
    def _boom() -> dict[str, str]:
        raise RuntimeError(f"boom involving {canary}")

    with caplog.at_level(logging.INFO, logger="familytree"):
        with TestClient(app, raise_server_exceptions=False) as client:
            # 1. Pydantic validation error (invalid gender + canary name)
            r_val = client.post(
                f"/api/people?search={query_canary}",
                json={"displayName": canary, "gender": "invalid_gender"},
            )
            assert r_val.status_code == 422
            assert canary not in r_val.text
            assert query_canary not in r_val.text
            assert r_val.json()["error"]["code"] == "ERR_VALIDATION_FAILED"

            # 2. Malformed JSON containing canary PII
            r_json = client.post(
                "/api/people",
                content=f'{{"displayName": "{canary}", bad json',
                headers={"Content-Type": "application/json"},
            )
            assert r_json.status_code == 422
            assert canary not in r_json.text

            # 3. Domain invariant error (isLiving=True with deathDate)
            r_dom = client.post(
                "/api/people",
                json={
                    "displayName": canary,
                    "isLiving": True,
                    "deathDate": {"year": 2010},
                },
            )
            assert r_dom.status_code == 422
            assert canary not in r_dom.text
            assert r_dom.json()["error"]["code"] == "ERR_LIVING_WITH_DEATH_DATE"

            # 4. Unhandled 500 error containing canary in exception message
            r_500 = client.get(f"/api/test-boom?q={query_canary}")
            assert r_500.status_code == 500
            assert canary not in r_500.text
            assert query_canary not in r_500.text
            assert r_500.json()["error"]["code"] == "ERR_INTERNAL_ERROR"

            # 5. Invalid UUID path param + merge notes overflow with canary PII
            r_bad_uuid = client.patch(
                f"/api/people/not-a-valid-uuid?q={query_canary}",
                json={"displayName": canary},
            )
            assert r_bad_uuid.status_code == 422
            assert canary not in r_bad_uuid.text
            assert query_canary not in r_bad_uuid.text

            p_a = client.post("/api/people", json={"displayName": "A", "notes": "A" * 2500}).json()[
                "affected"
            ]["createdPersonId"]
            p_b = client.post(
                "/api/people", json={"displayName": "B", "notes": canary + ("B" * 2500)}
            ).json()["affected"]["createdPersonId"]
            r_merge_overflow = client.post(
                "/api/people/merge",
                json={"sourceId": p_a, "targetId": p_b},
            )
            assert r_merge_overflow.status_code == 422
            assert canary not in r_merge_overflow.text

    assert canary not in caplog.text
    assert query_canary not in caplog.text


def test_default_allowed_origins_include_same_origin_and_honor_explicit_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s_default = Settings(db_path=tmp_path / "default.db")
    assert "http://localhost:5173" in s_default.allowed_origins
    assert "http://127.0.0.1:5173" in s_default.allowed_origins
    assert "http://127.0.0.1:8000" in s_default.allowed_origins
    assert "http://localhost:8000" in s_default.allowed_origins

    s_custom_port = Settings(host="::1", port=9001, db_path=tmp_path / "v6.db")
    assert "http://127.0.0.1:9001" in s_custom_port.allowed_origins
    assert "http://localhost:9001" in s_custom_port.allowed_origins
    assert "http://[::1]:9001" in s_custom_port.allowed_origins

    s_explicit = Settings(
        port=9001,
        allowed_origins=("http://localhost:5173",),
        db_path=tmp_path / "explicit.db",
    )
    assert s_explicit.allowed_origins == ("http://localhost:5173",)

    static_dir = tmp_path / "dist"
    monkeypatch.setenv("FAMILYTREE_PORT", "8123")
    monkeypatch.setenv("FAMILYTREE_STATIC_DIR", str(static_dir))
    monkeypatch.setenv("FAMILYTREE_DB_PATH", str(tmp_path / "env.db"))
    monkeypatch.delenv("FAMILYTREE_ALLOWED_ORIGINS", raising=False)
    s_env = Settings.from_env()
    assert s_env.static_dir == static_dir
    assert "http://127.0.0.1:8123" in s_env.allowed_origins
    assert "http://localhost:8123" in s_env.allowed_origins

    monkeypatch.setenv("FAMILYTREE_ALLOWED_ORIGINS", "http://127.0.0.1:5173")
    s_env_explicit = Settings.from_env()
    assert s_env_explicit.allowed_origins == ("http://127.0.0.1:5173",)


def test_same_origin_csrf_acceptance_and_evil_origin_rejection(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        for origin in ("http://127.0.0.1:8000", "http://localhost:8000"):
            resp = client.post(
                "/api/people",
                json={"displayName": "SameOrigin"},
                headers={"Origin": origin},
            )
            assert resp.status_code == 201

        bad = client.post(
            "/api/people",
            json={"displayName": "Evil"},
            headers={"Origin": "https://evil.example"},
        )
        assert bad.status_code == 403
        assert bad.json()["error"]["code"] == "ERR_FORBIDDEN_ORIGIN"


def test_static_dist_serving_spa_fallback_api_404_traversal_and_openapi_parity(
    tmp_path: Path,
) -> None:
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    index_html = "<!doctype html><html><body>FamilyTree SPA</body></html>"
    (dist_dir / "index.html").write_text(index_html, encoding="utf-8")
    (assets_dir / "app-123.js").write_text("console.log('ok');", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("TOP_SECRET", encoding="utf-8")

    no_static_app = create_app(
        settings=Settings(db_path=tmp_path / "no_static.db", static_dir=tmp_path / "missing"),
        init_store=True,
    )
    static_app = create_app(
        settings=Settings(db_path=tmp_path / "static.db", static_dir=dist_dir),
        init_store=True,
    )

    assert static_app.openapi() == no_static_app.openapi()

    with TestClient(static_app) as client:
        root_resp = client.get("/")
        assert root_resp.status_code == 200
        assert root_resp.text == index_html
        assert root_resp.headers.get("cache-control") == "no-cache"

        head_resp = client.head("/")
        assert head_resp.status_code == 200

        asset_resp = client.get("/assets/app-123.js")
        assert asset_resp.status_code == 200
        assert "console.log('ok');" in asset_resp.text

        missing_asset = client.get("/assets/does-not-exist.js")
        assert missing_asset.status_code == 404
        assert missing_asset.json()["error"]["code"] == "ERR_NOT_FOUND"

        spa_fallback = client.get("/tree/person-123")
        assert spa_fallback.status_code == 200
        assert spa_fallback.text == index_html
        assert spa_fallback.headers.get("cache-control") == "no-cache"

        api_missing = client.get("/api/nonexistent")
        assert api_missing.status_code == 404
        assert api_missing.json()["error"]["code"] == "ERR_NOT_FOUND"

        api_root = client.get("/api")
        assert api_root.status_code == 404
        assert api_root.json()["error"]["code"] == "ERR_NOT_FOUND"

        traversal_encoded = client.get("/%2e%2e/secret.txt")
        assert traversal_encoded.status_code == 404
        assert "TOP_SECRET" not in traversal_encoded.text

        traversal_assets = client.get("/assets/%2e%2e/%2e%2e/secret.txt")
        assert traversal_assets.status_code == 404
        assert "TOP_SECRET" not in traversal_assets.text

    # Also verify raw un-normalized ASGI paths cannot traverse outside static_dir.
    async def _raw_asgi_get(raw_path: str) -> tuple[int, bytes]:
        status = 0
        chunks: list[bytes] = []

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: MutableMapping[str, Any]) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
            elif message["type"] == "http.response.body":
                chunks.append(bytes(message.get("body", b"")))

        scope: dict[str, Any] = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": raw_path,
            "raw_path": raw_path.encode("ascii"),
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 50000),
            "server": ("127.0.0.1", 8000),
        }
        await static_app(scope, receive, send)
        return status, b"".join(chunks)

    for raw_traversal in ("/../secret.txt", "/assets/../../secret.txt"):
        status_code, body = asyncio.run(_raw_asgi_get(raw_traversal))
        assert status_code == 404
        assert b"TOP_SECRET" not in body


def test_patch_union_move_existing_children_and_single_step_undo(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        def _create_person(
            display_name: str | None,
            *,
            gender: str,
            birth_year: int | None = None,
            is_placeholder: bool = False,
        ) -> str:
            payload: dict[str, Any] = {"gender": gender, "isPlaceholder": is_placeholder}
            if display_name is not None:
                payload["displayName"] = display_name
            if birth_year is not None:
                payload["birthDate"] = {"year": birth_year}
            resp = client.post("/api/people", json=payload)
            assert resp.status_code == 201
            return str(resp.json()["affected"]["createdPersonId"])

        p1 = _create_person("Aravind", gender="male", birth_year=1960)
        p2 = _create_person("Meena", gender="female", birth_year=1962)
        p3 = _create_person("Suresh", gender="male", birth_year=1965)
        p4 = _create_person("Priya", gender="female", birth_year=1967)
        solo = _create_person(None, gender="male", is_placeholder=True)
        p_young = _create_person("Divya", gender="female", birth_year=1990)

        c1 = _create_person("Anbu", gender="male", birth_year=1988)
        c2 = _create_person("Nila", gender="female", birth_year=1991)
        c3 = _create_person("Vikram", gender="male", birth_year=1994)
        c_solo = _create_person("Kavya", gender="female", birth_year=1992)
        c_mid = _create_person("Deepak", gender="male", birth_year=1985)
        c_young = _create_person("Tara", gender="female", birth_year=2016)

        u_src = client.post(
            "/api/unions",
            json={
                "partnerIds": [p1, p2],
                "childIds": [c1, c2, c3],
                "birthOrderKnown": True,
            },
        ).json()["affected"]["createdUnionId"]
        u_tgt = client.post(
            "/api/unions",
            json={"partnerIds": [p3, p4], "childIds": []},
        ).json()["affected"]["createdUnionId"]
        u_solo = client.post(
            "/api/unions",
            json={"partnerIds": [solo], "childIds": [c_solo]},
        ).json()["affected"]["createdUnionId"]
        u_old = client.post(
            "/api/unions",
            json={"partnerIds": [p1], "childIds": [c_mid]},
        ).json()["affected"]["createdUnionId"]
        u_young = client.post(
            "/api/unions",
            json={"partnerIds": [p_young], "childIds": [c_young]},
        ).json()["affected"]["createdUnionId"]

        before_all = client.get("/api/graph").json()

        # Default omitted, null, and false all reject dual parent union with 422.
        for extra in ({}, {"moveExistingChildren": None}, {"moveExistingChildren": False}):
            r_reject = client.patch(f"/api/unions/{u_tgt}", json={"childIds": [c2], **extra})
            assert r_reject.status_code == 422
            assert r_reject.json()["error"]["code"] == "ERR_MULTIPLE_PARENT_UNIONS"

        # Invalid birth-date move fails atomically with zero new snapshots.
        r_bad_date = client.patch(
            f"/api/unions/{u_young}",
            json={"childIds": [c_young, c_mid], "moveExistingChildren": True},
        )
        assert r_bad_date.status_code == 422
        assert r_bad_date.json()["error"]["code"] == "ERR_CHILD_NOT_YOUNGER_THAN_PARENT"
        after_fail = client.get("/api/graph").json()
        assert after_fail["snapshotId"] == before_all["snapshotId"]
        assert after_fail["graph"] == before_all["graph"]
        assert any(
            u["id"] == u_old and u["childIds"] == [c_mid]
            for u in after_fail["graph"]["unions"]
        )

        # Move middle child from 2-parent union preserving sibling order & birthOrderKnown.
        r_move_two = client.patch(
            f"/api/unions/{u_tgt}",
            json={"childIds": [c2], "moveExistingChildren": True},
        )
        assert r_move_two.status_code == 200
        move_two_body = r_move_two.json()
        assert move_two_body["snapshotId"] == before_all["snapshotId"] + 1
        assert move_two_body["affected"]["updatedUnionIds"] == sorted([u_src, u_tgt])
        assert move_two_body["affected"]["prunedUnionIds"] == []
        unions_after_two = {u["id"]: u for u in move_two_body["graph"]["unions"]}
        assert unions_after_two[u_src]["childIds"] == [c1, c3]
        assert unions_after_two[u_src]["birthOrderKnown"] is True
        assert unions_after_two[u_tgt]["childIds"] == [c2]

        # Single undo restores both source and target unions.
        r_undo_two = client.post("/api/graph/undo", json={})
        assert r_undo_two.status_code == 200
        assert r_undo_two.json()["graph"] == before_all["graph"]

        # Move sole child out of solo-parent union -> prunes solo union atomically.
        before_solo = client.get("/api/graph").json()
        r_move_solo = client.patch(
            f"/api/unions/{u_tgt}",
            json={"childIds": [c_solo], "moveExistingChildren": True},
        )
        assert r_move_solo.status_code == 200
        solo_body = r_move_solo.json()
        assert solo_body["snapshotId"] > before_solo["snapshotId"]
        assert solo_body["affected"]["updatedUnionIds"] == [u_tgt]
        assert solo_body["affected"]["prunedUnionIds"] == [u_solo]
        assert any(
            w["code"] == "WARN_UNION_PRUNED" and w["entityIds"] == [u_solo]
            for w in solo_body["warnings"]
        )
        assert u_solo not in {u["id"] for u in solo_body["graph"]["unions"]}

        # One single undo step restores both target union and pruned solo source union.
        r_undo_solo = client.post("/api/graph/undo", json={})
        assert r_undo_solo.status_code == 200
        assert r_undo_solo.json()["snapshotId"] == before_solo["snapshotId"]
        assert r_undo_solo.json()["graph"] == before_solo["graph"]


def test_x_request_id_validation_echo_cors_and_log_correlation(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    valid_upper = str(uuid4()).upper()
    valid_lower = valid_upper.lower()
    assert resolve_request_id(valid_upper) == valid_lower
    assert resolve_request_id(f"  {valid_upper}  ") == valid_lower

    for bad_id in (
        None,
        "",
        "   ",
        "CanaryHeaderSecret999",
        f"{valid_lower}\r\nX-Injected: 1",
        f"{valid_lower}\n",
        f"{valid_lower[:12]} {valid_lower[13:]}",
        "a" * 65,
        f"{valid_lower}\x00",
    ):
        generated = resolve_request_id(bad_id)
        assert str(UUID(generated)) == generated
        if bad_id is not None and bad_id.strip():
            assert bad_id.strip() not in generated

    settings = Settings(db_path=tmp_path / "req_id.db", log_dir=tmp_path / "logs")
    app = create_app(settings=settings, init_store=True)

    @app.get("/api/test-req-boom")
    def _boom() -> dict[str, str]:
        raise RuntimeError("boom canary secret")

    with caplog.at_level(logging.INFO, logger="familytree"):
        with TestClient(app, raise_server_exceptions=False) as client:
            # 200 echoes normalized lowercase UUID
            r_200 = client.get("/api/health", headers={"X-Request-ID": valid_upper})
            assert r_200.status_code == 200
            assert r_200.headers.get("x-request-id") == valid_lower

            # 404 echoes valid UUID
            r_404 = client.get(
                f"/api/people/{uuid4()}/delete-impact",
                headers={"X-Request-ID": valid_upper},
            )
            assert r_404.status_code == 404
            assert r_404.headers.get("x-request-id") == valid_lower

            # 409 echoes valid UUID
            r_409 = client.post(
                "/api/graph/undo",
                json={},
                headers={"X-Request-ID": valid_upper},
            )
            assert r_409.status_code == 409
            assert r_409.headers.get("x-request-id") == valid_lower

            # 422 echoes valid UUID
            r_422 = client.post(
                "/api/people",
                json={"displayName": "Valid", "gender": "bad_gender"},
                headers={"X-Request-ID": valid_upper},
            )
            assert r_422.status_code == 422
            assert r_422.headers.get("x-request-id") == valid_lower

            # Middleware 403 / 413 / 415 echo valid UUID
            r_403 = client.post(
                "/api/people",
                json={"displayName": "Blocked"},
                headers={"Origin": "https://evil.example", "X-Request-ID": valid_upper},
            )
            assert r_403.status_code == 403
            assert r_403.headers.get("x-request-id") == valid_lower

            r_413 = client.post(
                "/api/people",
                json={"displayName": "TooBig", "notes": "A" * (CRUD_MAX_BYTES + 128)},
                headers={"X-Request-ID": valid_upper},
            )
            assert r_413.status_code == 413
            assert r_413.headers.get("x-request-id") == valid_lower

            r_415 = client.post(
                "/api/people",
                content='{"displayName": "Plain"}',
                headers={"Content-Type": "text/plain", "X-Request-ID": valid_upper},
            )
            assert r_415.status_code == 415
            assert r_415.headers.get("x-request-id") == valid_lower

            # 500 error log carries matching request_id
            r_500 = client.get("/api/test-req-boom", headers={"X-Request-ID": valid_upper})
            assert r_500.status_code == 500
            assert r_500.headers.get("x-request-id") == valid_lower

            # Invalid canary header is replaced with fresh UUID4
            canary_hdr = "CanaryHeaderSecret999"
            r_bad = client.get("/api/health", headers={"X-Request-ID": canary_hdr})
            assert r_bad.status_code == 200
            echoed_bad = r_bad.headers.get("x-request-id", "")
            assert str(UUID(echoed_bad)) == echoed_bad
            assert canary_hdr not in echoed_bad
            assert canary_hdr not in r_bad.text

            # CORS preflight allows X-Request-ID; normal CORS response exposes it
            r_opt = client.options(
                "/api/health",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Content-Type, X-Request-ID",
                },
            )
            assert r_opt.status_code == 200
            allow_hdrs = r_opt.headers.get("access-control-allow-headers", "").lower()
            assert "x-request-id" in allow_hdrs

            r_cors = client.get(
                "/api/health",
                headers={"Origin": "http://localhost:5173", "X-Request-ID": valid_upper},
            )
            assert r_cors.status_code == 200
            expose_hdrs = r_cors.headers.get("access-control-expose-headers", "").lower()
            assert "x-request-id" in expose_hdrs
            assert r_cors.headers.get("x-request-id") == valid_lower

    # Raw ASGI request with CRLF canary X-Request-ID header must replace cleanly
    crlf_canary = f"{valid_lower}\r\nCanaryCrlfHeader888"

    async def _raw_asgi_crlf() -> dict[str, str]:
        resp_headers: dict[str, str] = {}

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: MutableMapping[str, Any]) -> None:
            if message["type"] == "http.response.start":
                for k, v in message.get("headers", []):
                    resp_headers[k.decode("latin-1").lower()] = v.decode("latin-1")

        scope: dict[str, Any] = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/health",
            "raw_path": b"/api/health",
            "query_string": b"",
            "headers": [(b"x-request-id", crlf_canary.encode("latin-1"))],
            "client": ("127.0.0.1", 50000),
            "server": ("127.0.0.1", 8000),
        }
        await app(scope, receive, send)
        return resp_headers

    raw_hdrs = asyncio.run(_raw_asgi_crlf())
    raw_echo = raw_hdrs.get("x-request-id", "")
    assert str(UUID(raw_echo)) == raw_echo
    assert raw_echo != valid_lower
    assert "CanaryCrlfHeader888" not in raw_echo

    assert f"request_id={valid_lower}" in caplog.text
    assert f"unhandled_middleware_error request_id={valid_lower}" in caplog.text
    assert "CanaryHeaderSecret999" not in caplog.text
    assert "CanaryCrlfHeader888" not in caplog.text

