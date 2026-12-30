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
        d_child_id = _create_person(client, "ChildD", "male")
        p1_id = _create_person(client, "ParentBC", "male")
        _create_union(client, [p1_id], [b_id, c_id])
        _create_union(client, [a_id, b_id], [])
        _create_union(client, [c_id, d_id], [])
        _create_union(client, [d_id], [d_child_id])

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

        # 3-hop 2-affinal path (Husband's Sister's Husband) returns fallback (NOT Sagalai/Orappadi)
        r_two_affinal = client.get(
            f"/api/kinship/between?egoId={a_id}&targetId={d_id}&pack=ta-IN"
        )
        assert r_two_affinal.status_code == 200
        assert (
            r_two_affinal.json()["primary"]["primaryLabel"] == "Husband's Younger Sister's Husband"
        )
        assert r_two_affinal.json()["primary"]["fallbackApplied"] is True
        assert r_two_affinal.json()["primary"]["affinalHopCount"] == 2
        assert r_two_affinal.json()["primary"]["hopCount"] == 3

        # 4-hop 2-affinal path (d_id's child) exceeds 3-hop Tier-4 cap -> primary=None
        r_four_hop_two_affinal = client.get(
            f"/api/kinship/between?egoId={a_id}&targetId={d_child_id}"
        )
        assert r_four_hop_two_affinal.status_code == 200
        assert r_four_hop_two_affinal.json()["primary"] is None
        assert r_four_hop_two_affinal.json()["message"] == "No relationship path within 8 hops."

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


def test_kinship_api_married_in_periyamma_chithi_anni_maama_and_step_mother_no_detours(
    tmp_path: Path,
) -> None:
    client, _ = _make_client(tmp_path)
    with client:
        gf = _create_person(client, "Thatha", "male", birth_year=1930)
        gm = _create_person(client, "Paati", "female", birth_year=1935)
        periyappa = _create_person(client, "Periyappa", "male", birth_year=1956)
        father = _create_person(client, "Father", "male", birth_year=1960)
        chithappa = _create_person(client, "Chithappa", "male", birth_year=1964)
        athai = _create_person(client, "Athai", "female", birth_year=1967)

        periyamma = _create_person(client, "Periyamma", "female", birth_year=1958)
        cousin_d = _create_person(client, "CousinD", "female", birth_year=1985)
        cousin_yb = _create_person(client, "CousinYB", "male", birth_year=1988)

        chithi = _create_person(client, "Chithi", "female", birth_year=1966)
        ch_c1 = _create_person(client, "ChC1", "female", birth_year=1992)
        ch_c2 = _create_person(client, "ChC2", "male", birth_year=1995)

        maama_fsh = _create_person(client, "MaamaFSH", "male", birth_year=1963)
        at_c1 = _create_person(client, "AtC1", "female", birth_year=1993)
        at_c2 = _create_person(client, "AtC2", "male", birth_year=1996)

        mgf = _create_person(client, "MGF", "male", birth_year=1932)
        mgm = _create_person(client, "MGM", "female", birth_year=1937)
        m_elder_sis = _create_person(client, "MElderSis", "female", birth_year=1959)
        mother = _create_person(client, "Mother", "female", birth_year=1963)
        m_periyappa = _create_person(client, "MPeriyappa", "male", birth_year=1957)
        mes_c1 = _create_person(client, "MESC1", "female", birth_year=1986)
        mes_c2 = _create_person(client, "MESC2", "male", birth_year=1989)

        elder_bro = _create_person(client, "ElderBro", "male", birth_year=1986)
        ego = _create_person(client, "Ego", "male", birth_year=1990)
        anni = _create_person(client, "Anni", "female", birth_year=1988)
        n1 = _create_person(client, "Nephew1", "male", birth_year=2014)
        n2 = _create_person(client, "Nephew2", "female", birth_year=2017)

        step_mom = _create_person(client, "StepMom", "female", birth_year=1968)
        half_sib = _create_person(client, "HalfSib", "male", birth_year=1996)

        _create_union(client, [gf, gm], [periyappa, father, chithappa, athai])
        _create_union(client, [periyappa, periyamma], [cousin_d, cousin_yb])
        _create_union(client, [chithappa, chithi], [ch_c1, ch_c2])
        _create_union(client, [athai, maama_fsh], [at_c1, at_c2])
        _create_union(client, [mgf, mgm], [m_elder_sis, mother])
        _create_union(client, [m_elder_sis, m_periyappa], [mes_c1, mes_c2])
        _create_union(client, [father, mother], [elder_bro, ego])
        _create_union(client, [elder_bro, anni], [n1, n2])
        _create_union(client, [father, step_mom], [half_sib])

        expectations = [
            (periyamma, "Periyamma / பெரியம்மா", "Father's Elder Brother's Wife"),
            (chithi, "Chithi / சித்தி", "Father's Younger Brother's Wife"),
            (m_periyappa, "Periyappa / பெரியப்பா", "Mother's Elder Sister's Husband"),
            (anni, "Anni / அண்ணி", "Elder Brother's Wife"),
            (maama_fsh, "Maama / மாமா", "Father's Sister's Husband"),
            (step_mom, "Father's Wife (Step-Mother)", "Father's Wife (Step-Mother)"),
        ]
        for target_id, expected_label, expected_gloss in expectations:
            r = client.get(f"/api/kinship/between?egoId={ego}&targetId={target_id}&pack=ta-IN")
            assert r.status_code == 200
            body = r.json()
            assert body["primary"]["primaryLabel"] == expected_label
            assert body["primary"]["englishGloss"] == expected_gloss
            assert body["secondary"] == []

        r_from = client.get(f"/api/kinship/from/{ego}?pack=ta-IN")
        assert r_from.status_code == 200
        labels = r_from.json()["labels"]
        assert labels[periyamma]["primaryLabel"] == "Periyamma / பெரியம்மா"
        assert labels[chithi]["primaryLabel"] == "Chithi / சித்தி"
        assert labels[m_periyappa]["primaryLabel"] == "Periyappa / பெரியப்பா"
        assert labels[anni]["primaryLabel"] == "Anni / அண்ணி"
        assert labels[maama_fsh]["primaryLabel"] == "Maama / மாமா"
        assert labels[step_mom]["primaryLabel"] == "Father's Wife (Step-Mother)"


def test_kinship_api_parallel_cousin_parent_seniority_and_dateless_fallbacks(
    tmp_path: Path,
) -> None:
    client, _ = _make_client(tmp_path)
    with client:
        gf = _create_person(client, "Thatha", "male", birth_year=1930)
        gm = _create_person(client, "Paati", "female", birth_year=1935)
        periyappa = _create_person(client, "Periyappa", "male", birth_year=1956)
        father = _create_person(client, "Father", "male", birth_year=1960)
        chithappa = _create_person(client, "Chithappa", "male", birth_year=1964)

        ego = _create_person(client, "Ego", "male", birth_year=1990)
        dateless_cousin_f = _create_person(client, "DatelessDaughter", "female")
        younger_dated_cousin_m = _create_person(client, "YoungerSon", "male", birth_year=1993)
        older_dated_cousin_f = _create_person(client, "OlderDaughter", "female", birth_year=1987)

        _create_union(client, [gf, gm], [periyappa, father, chithappa])
        _create_union(client, [father], [ego])
        _create_union(
            client,
            [periyappa],
            [dateless_cousin_f, younger_dated_cousin_m],
            birth_order_known=False,
        )
        _create_union(client, [chithappa], [older_dated_cousin_f])

        r_dateless_ta = client.get(
            f"/api/kinship/between?egoId={ego}&targetId={dateless_cousin_f}&pack=ta-IN"
        )
        assert r_dateless_ta.status_code == 200
        b_ta = r_dateless_ta.json()["primary"]
        assert b_ta["primaryLabel"] == "Akka / Thangai"
        assert b_ta["englishGloss"] == "Father's Elder Brother's Daughter"
        assert b_ta["fallbackApplied"] is True
        assert b_ta["romanized"] is None
        assert b_ta["tamilScript"] is None

        r_dateless_en = client.get(
            f"/api/kinship/between?egoId={ego}&targetId={dateless_cousin_f}&pack=en-generic"
        )
        assert r_dateless_en.status_code == 200
        b_en = r_dateless_en.json()["primary"]
        assert b_en["primaryLabel"] == "Parallel Cousin"
        assert b_en["englishGloss"] == "Father's Elder Brother's Daughter"
        assert b_en["fallbackApplied"] is True

        r_dated_younger = client.get(
            f"/api/kinship/between?egoId={ego}&targetId={younger_dated_cousin_m}&pack=ta-IN"
        )
        assert r_dated_younger.status_code == 200
        assert r_dated_younger.json()["primary"]["primaryLabel"] == "Thambi / தம்பி"
        assert (
            r_dated_younger.json()["primary"]["englishGloss"]
            == "Father's Elder Brother's Son (Younger)"
        )

        r_dated_older = client.get(
            f"/api/kinship/between?egoId={ego}&targetId={older_dated_cousin_f}&pack=ta-IN"
        )
        assert r_dated_older.status_code == 200
        assert r_dated_older.json()["primary"]["primaryLabel"] == "Akka / அக்கா"
        assert (
            r_dated_older.json()["primary"]["englishGloss"]
            == "Father's Younger Brother's Daughter (Elder)"
        )


def test_kinship_api_sagalai_orappadi_kollu_and_four_hop_parallel(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    with client:
        ggf = _create_person(client, "GGF", "male", birth_year=1905)
        ggm = _create_person(client, "GGM", "female", birth_year=1910)
        gf = _create_person(client, "GF", "male", birth_year=1932)
        gf_ebro = _create_person(client, "GF_EBro", "male", birth_year=1928)
        gm_m = _create_person(client, "GM_M", "female", birth_year=1935)
        gm_m_ysis = _create_person(client, "GM_M_YSis", "female", birth_year=1938)
        father = _create_person(client, "Father", "male", birth_year=1960)
        mother = _create_person(client, "Mother", "female", birth_year=1963)
        f_elder_m = _create_person(client, "FElderM", "male", birth_year=1956)
        f_younger_m = _create_person(client, "FYoungerM", "male", birth_year=1965)
        f_f = _create_person(client, "FF", "female", birth_year=1962)
        m_elder_f = _create_person(client, "MElderF", "female", birth_year=1959)
        m_younger_f = _create_person(client, "MYoungerF", "female", birth_year=1967)
        m_m = _create_person(client, "MM", "male", birth_year=1964)
        ego_m = _create_person(client, "EgoM", "male", birth_year=1990)
        ego_f = _create_person(client, "EgoF", "female", birth_year=1992)
        rev_son = _create_person(client, "RevSon", "male", birth_year=1993)

        # Sagalai / Orappadi branch
        s_parent = _create_person(client, "SParent", "male", birth_year=1960)
        sis1 = _create_person(client, "Sis1", "female", birth_year=1991)
        sis2 = _create_person(client, "Sis2", "female", birth_year=1994)
        sagalai = _create_person(client, "Sagalai", "male", birth_year=1989)

        _create_union(client, [ggf, ggm], [gf_ebro, gf])
        _create_union(client, [gm_m], [mother])
        gg_m_p = _create_person(client, "GGMP", "male", birth_year=1908)
        _create_union(client, [gg_m_p], [gm_m, gm_m_ysis])
        _create_union(client, [gf], [father])
        _create_union(client, [father, mother], [ego_m, ego_f])
        _create_union(client, [gf_ebro], [f_elder_m, f_younger_m, f_f])
        _create_union(client, [gm_m_ysis], [m_elder_f, m_younger_f, m_m])
        _create_union(client, [f_f], [rev_son])
        _create_union(client, [s_parent], [sis1, sis2])
        _create_union(client, [ego_m, sis1], [])
        _create_union(client, [sagalai, sis2], [])
        assert gg_m_p  # keep lint clean

        expectations = [
            (ego_m, ggf, "Kollu Thatha / கொள்ளுத் தாத்தா"),
            (ggf, ego_m, "Kollu Peran / கொள்ளுப் பேரன்"),
            (ego_m, sagalai, "Sagalai / சகலை"),
            (ego_m, f_f, "Athai / அத்தை"),
            (ego_m, f_elder_m, "Periyappa / பெரியப்பா"),
            (ego_m, f_younger_m, "Chithappa / சித்தப்பா"),
            (ego_m, m_m, "Maama / மாமா"),
            (ego_m, m_elder_f, "Periyamma / பெரியம்மா"),
            (ego_m, m_younger_f, "Chithi / சித்தி"),
            (f_elder_m, rev_son, "Marumagan / மருமகன்"),
            (father, rev_son, "Marumagan / மருமகன்"),
        ]
        r_from_cache: dict[str, dict[str, dict[str, object]]] = {}
        for ego_id, target_id, expected in expectations:
            r_b = client.get(
                f"/api/kinship/between?egoId={ego_id}&targetId={target_id}&pack=ta-IN"
            )
            assert r_b.status_code == 200
            assert r_b.json()["primary"]["primaryLabel"] == expected
            if ego_id not in r_from_cache:
                r_f = client.get(f"/api/kinship/from/{ego_id}?pack=ta-IN")
                assert r_f.status_code == 200
                r_from_cache[ego_id] = r_f.json()["labels"]
            assert r_from_cache[ego_id][target_id]["primaryLabel"] == expected

        # Verify Orappadi API
        b_parent = _create_person(client, "BParent", "male", birth_year=1958)
        bro1 = _create_person(client, "Bro1", "male", birth_year=1986)
        bro2 = _create_person(client, "Bro2", "male", birth_year=1989)
        w1 = _create_person(client, "W1", "female", birth_year=1988)
        w2 = _create_person(client, "W2", "female", birth_year=1991)
        _create_union(client, [b_parent], [bro1, bro2])
        _create_union(client, [bro1, w1], [])
        _create_union(client, [bro2, w2], [])
        r_ora = client.get(f"/api/kinship/between?egoId={w1}&targetId={w2}&pack=ta-IN")
        assert r_ora.status_code == 200
        assert r_ora.json()["primary"]["primaryLabel"] == "Orappadi / ஓரப்படி"
        r_ora_from = client.get(f"/api/kinship/from/{w1}?pack=ta-IN")
        assert r_ora_from.status_code == 200
        assert r_ora_from.json()["labels"][w2]["primaryLabel"] == "Orappadi / ஓரப்படி"
