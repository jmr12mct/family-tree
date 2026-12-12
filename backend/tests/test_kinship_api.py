from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from familytree.config import Settings
from familytree.main import create_app


def _make_client(tmp_path: Path) -> tuple[TestClient, Path]:
    db_path = tmp_path / "kinship_api_test.db"
    settings = Settings(db_path=db_path)
    app = create_app(settings=settings, init_store=True)
    return TestClient(app), db_path


def _snapshot_stats(db_path: Path) -> tuple[int, int]:
    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(MAX(id), 0) AS max_id FROM graph_snapshots;"
        ).fetchone()
        assert row is not None
        return int(row[0]), int(row[1])
    finally:
        conn.close()


def _create_person(
    client: TestClient,
    display_name: str,
    gender: str = "unknown",
    *,
    birth_year: int | None = None,
    aliases: list[str] | None = None,
    notes: str | None = None,
) -> str:
    payload: dict[str, object] = {
        "displayName": display_name,
        "gender": gender,
    }
    if birth_year is not None:
        payload["birthDate"] = {"year": birth_year}
    if aliases is not None:
        payload["aliases"] = aliases
    if notes is not None:
        payload["notes"] = notes
    resp = client.post("/api/people", json=payload)
    assert resp.status_code == 201
    return str(resp.json()["affected"]["createdPersonId"])


def _create_union(
    client: TestClient,
    partner_ids: list[str],
    child_ids: list[str] | None = None,
    *,
    birth_order_known: bool = True,
    union_status: str = "active",
) -> str:
    resp = client.post(
        "/api/unions",
        json={
            "partnerIds": partner_ids,
            "childIds": child_ids or [],
            "birthOrderKnown": birth_order_known,
            "unionType": "marriage" if len(partner_ids) == 2 else "unknown",
            "unionStatus": union_status,
        },
    )
    assert resp.status_code == 201
    return str(resp.json()["affected"]["createdUnionId"])


def test_kinship_between_and_from_happy_paths_en_and_ta(tmp_path: Path) -> None:
    client, db_path = _make_client(tmp_path)
    with client:
        # Build synthetic Tamil family fixture:
        # Grandparents: Thatha (M) + Paati (F) -> children: Mother (F), Maama (M)
        # Mother (F) + Father (M) -> Ego (F)
        # Maama (M) + Maami (F) -> CrossCousinSon (M)
        # Ego (F) also married Maama (M) in uncle-niece union to test Tier 1 > Tier 2 + secondary
        thatha_id = _create_person(client, "Thatha", "male", birth_year=1935)
        paati_id = _create_person(client, "Paati", "female", birth_year=1940)
        mother_id = _create_person(client, "Mother", "female", birth_year=1965)
        maama_id = _create_person(client, "Maama", "male", birth_year=1968)
        father_id = _create_person(client, "Father", "male", birth_year=1962)
        ego_id = _create_person(client, "Ego", "female", birth_year=1992)
        maami_id = _create_person(client, "Maami", "female", birth_year=1972)
        cousin_id = _create_person(client, "CrossCousin", "male", birth_year=1994)
        stranger_id = _create_person(client, "Disconnected", "male", birth_year=1990)

        _create_union(client, [thatha_id, paati_id], [mother_id, maama_id])
        _create_union(client, [father_id, mother_id], [ego_id])
        _create_union(client, [maama_id, maami_id], [cousin_id])
        _create_union(client, [ego_id, maama_id], [])

        count_before, head_before = _snapshot_stats(db_path)

        # Default pack is en-generic; Tier 1 Husband wins over Tier 2 Mother's Brother
        r_en = client.get(f"/api/kinship/between?egoId={ego_id}&targetId={maama_id}")
        assert r_en.status_code == 200
        body_en = r_en.json()
        assert body_en["egoId"] == ego_id
        assert body_en["targetId"] == maama_id
        assert body_en["pack"] == "en-generic"
        assert body_en["message"] is None
        assert body_en["primary"]["primaryLabel"] == "Husband"
        assert body_en["primary"]["romanized"] is None
        assert body_en["primary"]["tamilScript"] is None
        assert body_en["primary"]["hopCount"] == 1
        assert body_en["primary"]["affinalHopCount"] == 1
        assert body_en["primary"]["isConsanguineal"] is False
        assert any(s["primaryLabel"] == "Mother's Brother" for s in body_en["secondary"])

        # Explicit ta-IN pack
        r_ta = client.get(f"/api/kinship/between?egoId={ego_id}&targetId={maama_id}&pack=ta-IN")
        assert r_ta.status_code == 200
        body_ta = r_ta.json()
        assert body_ta["pack"] == "ta-IN"
        assert body_ta["message"] is None
        assert body_ta["primary"]["primaryLabel"] == "Kanavar / கணவர்"
        assert body_ta["primary"]["romanized"] == "Kanavar"
        assert body_ta["primary"]["tamilScript"] == "கணவர்"
        assert body_ta["primary"]["englishGloss"] == "Husband"
        assert any(s["primaryLabel"] == "Maama / மாமா" for s in body_ta["secondary"])

        # Cross-cousin via /between (ta-IN)
        r_cousin = client.get(
            f"/api/kinship/between?egoId={ego_id}&targetId={cousin_id}&pack=ta-IN"
        )
        assert r_cousin.status_code == 200
        cousin_body = r_cousin.json()
        assert cousin_body["primary"]["primaryLabel"] == "Maama Magan / மாமா மகன்"
        assert cousin_body["primary"]["englishGloss"] == "Mother's Brother's Son"

        # /api/kinship/from/{egoId} with en-generic
        r_from_en = client.get(f"/api/kinship/from/{ego_id}?pack=en-generic")
        assert r_from_en.status_code == 200
        from_en = r_from_en.json()
        assert from_en["egoId"] == ego_id
        assert from_en["pack"] == "en-generic"
        assert ego_id not in from_en["labels"]
        assert stranger_id not in from_en["labels"]
        assert from_en["labels"][mother_id]["primaryLabel"] == "Mother"
        assert from_en["labels"][father_id]["primaryLabel"] == "Father"
        assert from_en["labels"][maama_id]["primaryLabel"] == "Husband"
        assert from_en["labels"][thatha_id]["primaryLabel"] == "Maternal Grandfather"

        # /api/kinship/from/{egoId} with ta-IN
        r_from_ta = client.get(f"/api/kinship/from/{ego_id}?pack=ta-IN")
        assert r_from_ta.status_code == 200
        from_ta = r_from_ta.json()
        assert from_ta["pack"] == "ta-IN"
        assert from_ta["labels"][maama_id]["primaryLabel"] == "Kanavar / கணவர்"
        assert from_ta["labels"][maama_id]["romanized"] == "Kanavar"
        assert from_ta["labels"][maama_id]["tamilScript"] == "கணவர்"
        assert from_ta["labels"][thatha_id]["primaryLabel"] == "Thatha / தாத்தா"
        assert from_ta["labels"][paati_id]["primaryLabel"] == "Paati / பாட்டி"

        # Strictly read-only: zero new SQLite snapshots
        count_after, head_after = _snapshot_stats(db_path)
        assert count_after == count_before
        assert head_after == head_before


def test_kinship_between_same_person_and_disconnected_or_beyond_bounds(tmp_path: Path) -> None:
    client, db_path = _make_client(tmp_path)
    with client:
        # Build a 10-person linear ancestor chain (0 -> 9, 9 hops apart) plus a disconnected node
        chain_ids = [
            _create_person(client, f"Gen {i}", "male", birth_year=1900 + i * 20)
            for i in range(10)
        ]
        for i in range(9):
            _create_union(client, [chain_ids[i]], [chain_ids[i + 1]])

        isolated_id = _create_person(client, "Isolated", "female")

        # 2-affinal-only path: A -spouse- B -sibling- C -spouse- D
        a_id = _create_person(client, "SpouseA", "female")
        b_id = _create_person(client, "SpouseB", "male")
        c_id = _create_person(client, "SibC", "female")
        d_id = _create_person(client, "SpouseD", "male")
        p1_id = _create_person(client, "ParentBC", "male")
        _create_union(client, [p1_id], [b_id, c_id])
        _create_union(client, [a_id, b_id], [])
        _create_union(client, [c_id, d_id], [])

        count_before, head_before = _snapshot_stats(db_path)

        # Same person
        r_same = client.get(
            f"/api/kinship/between?egoId={chain_ids[0]}&targetId={chain_ids[0]}&pack=ta-IN"
        )
        assert r_same.status_code == 200
        assert r_same.json() == {
            "egoId": chain_ids[0],
            "targetId": chain_ids[0],
            "pack": "ta-IN",
            "primary": None,
            "secondary": [],
            "message": "Same person selected.",
        }

        # Disconnected
        r_disc = client.get(
            f"/api/kinship/between?egoId={chain_ids[0]}&targetId={isolated_id}"
        )
        assert r_disc.status_code == 200
        assert r_disc.json() == {
            "egoId": chain_ids[0],
            "targetId": isolated_id,
            "pack": "en-generic",
            "primary": None,
            "secondary": [],
            "message": "No relationship path within 8 hops.",
        }

        # Beyond 8 hops (9 hops)
        r_far = client.get(
            f"/api/kinship/between?egoId={chain_ids[0]}&targetId={chain_ids[9]}"
        )
        assert r_far.status_code == 200
        assert r_far.json()["primary"] is None
        assert r_far.json()["secondary"] == []
        assert r_far.json()["message"] == "No relationship path within 8 hops."

        # 2-affinal-hop path excluded -> beyond bounds
        r_two_affinal = client.get(
            f"/api/kinship/between?egoId={a_id}&targetId={d_id}"
        )
        assert r_two_affinal.status_code == 200
        assert r_two_affinal.json()["primary"] is None
        assert r_two_affinal.json()["message"] == "No relationship path within 8 hops."

        # /from/{egoId} includes 8-hop descendant, omits 9-hop descendant and self
        r_from = client.get(f"/api/kinship/from/{chain_ids[0]}")
        assert r_from.status_code == 200
        labels = r_from.json()["labels"]
        assert chain_ids[8] in labels
        assert chain_ids[9] not in labels
        assert chain_ids[0] not in labels
        assert isolated_id not in labels

        count_after, head_after = _snapshot_stats(db_path)
        assert count_after == count_before
        assert head_after == head_before


def test_kinship_api_404_and_422_errors(tmp_path: Path) -> None:
    client, db_path = _make_client(tmp_path)
    with client:
        valid_id = _create_person(client, "ValidPerson", "male")
        missing_id = str(uuid4())
        count_before, head_before = _snapshot_stats(db_path)

        # 404 ERR_NOT_FOUND on /between when egoId or targetId missing
        r_missing_ego = client.get(
            f"/api/kinship/between?egoId={missing_id}&targetId={valid_id}"
        )
        assert r_missing_ego.status_code == 404
        assert r_missing_ego.json()["error"]["code"] == "ERR_NOT_FOUND"

        r_missing_target = client.get(
            f"/api/kinship/between?egoId={valid_id}&targetId={missing_id}"
        )
        assert r_missing_target.status_code == 404
        assert r_missing_target.json()["error"]["code"] == "ERR_NOT_FOUND"

        # 404 ERR_NOT_FOUND on /from/{egoId}
        r_from_missing = client.get(f"/api/kinship/from/{missing_id}")
        assert r_from_missing.status_code == 404
        assert r_from_missing.json()["error"]["code"] == "ERR_NOT_FOUND"

        # 422 ERR_VALIDATION_FAILED on invalid UUID or invalid pack or missing params
        for bad_url in (
            f"/api/kinship/between?egoId=not-a-uuid&targetId={valid_id}",
            f"/api/kinship/between?egoId={valid_id}&targetId=not-a-uuid",
            f"/api/kinship/between?egoId={valid_id}",
            f"/api/kinship/between?egoId={valid_id}&targetId={valid_id}&pack=fr-FR",
            "/api/kinship/from/not-a-uuid",
            f"/api/kinship/from/{valid_id}?pack=ta",
        ):
            resp = client.get(bad_url)
            assert resp.status_code == 422, f"Expected 422 for {bad_url}, got {resp.status_code}"
            assert resp.json()["error"]["code"] == "ERR_VALIDATION_FAILED"

        count_after, head_after = _snapshot_stats(db_path)
        assert count_after == count_before
        assert head_after == head_before


def test_kinship_api_zero_pii_in_logs_and_errors(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    canary_name = "CanarySecretAncestor"
    canary_alias = "CanarySecretPetName"
    canary_notes = "CanarySecretPrivateNote"
    canary_query = "CanarySecretQueryParam"

    client, _ = _make_client(tmp_path)
    with caplog.at_level(logging.INFO, logger="familytree"):
        with client:
            p1_id = _create_person(
                client,
                canary_name,
                "male",
                aliases=[canary_alias],
                notes=canary_notes,
            )
            p2_id = _create_person(client, "CanaryChild", "female")
            _create_union(client, [p1_id], [p2_id])

            r_between = client.get(
                f"/api/kinship/between?egoId={p2_id}&targetId={p1_id}&pack=ta-IN&q={canary_query}"
            )
            assert r_between.status_code == 200
            assert canary_name not in r_between.text
            assert canary_alias not in r_between.text
            assert canary_notes not in r_between.text
            assert canary_query not in r_between.text

            r_from = client.get(
                f"/api/kinship/from/{p2_id}?pack=ta-IN&q={canary_query}"
            )
            assert r_from.status_code == 200
            assert canary_name not in r_from.text
            assert canary_alias not in r_from.text
            assert canary_notes not in r_from.text
            assert canary_query not in r_from.text

            r_bad = client.get(
                f"/api/kinship/between?egoId={p1_id}&targetId={p2_id}&pack={canary_query}"
            )
            assert r_bad.status_code == 422
            assert canary_query not in r_bad.text
            assert canary_name not in r_bad.text

            r_404 = client.get(
                f"/api/kinship/from/{uuid4()}?q={canary_query}"
            )
            assert r_404.status_code == 404
            assert canary_query not in r_404.text
            assert canary_name not in r_404.text

    assert canary_name not in caplog.text
    assert canary_alias not in caplog.text
    assert canary_notes not in caplog.text
    assert canary_query not in caplog.text
