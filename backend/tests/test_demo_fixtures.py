from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from uuid import UUID

from familytree.graph_engine import canonicalize_graph, compute_warnings, validate_graph
from familytree.kinship import (
    format_kinship_path,
    solve_kinship_paths,
    solve_primary_paths_from_ego,
)
from familytree.models import (
    FamilyGraph,
    KinshipAnchorLabel,
    KinshipPathSummary,
    LanguagePack,
    Person,
    Union,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PRESETS_PATH = REPO_ROOT / "frontend" / "src" / "demo" / "presets.json"
KINSHIP_PATH = REPO_ROOT / "frontend" / "src" / "demo" / "kinship.json"
EXPORT_SCRIPT_PATH = REPO_ROOT / "backend" / "scripts" / "export_demo_kinship.py"

UUID_V4_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
PATRONYMIC_INITIAL_RE = re.compile(r"^[A-Z]\.\s+\S+")

# Mirror secret patterns without embedding literal test secrets that trigger hygiene scans.
SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bAIza[0-9A-Za-z_-]{16,}\b"),
    re.compile(r"(?<![A-Za-z0-9_-])sk-ant-[0-9A-Za-z_-]{16,}(?![A-Za-z0-9_-])"),
    re.compile(r"(?<![A-Za-z0-9_-])sk-(?!ant-)[A-Za-z0-9_-]{16,}(?![A-Za-z0-9_-])"),
    re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16,}\b"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
)

BANNED_TERMS: tuple[str, ...] = (
    "localhost",
    "127.0.0.1",
    ".sqlite",
    ".db",
    ".gedcom",
    "bearer ",
    "password",
    "private key",
    "real_family",
    "ssn",
)


def _load_presets() -> dict[str, object]:
    assert PRESETS_PATH.is_file(), f"Missing demo presets file at {PRESETS_PATH}"
    data = json.loads(PRESETS_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _collect_strings(node: object) -> list[str]:
    strings: list[str] = []
    if isinstance(node, str):
        strings.append(node)
    elif isinstance(node, list):
        for item in node:
            strings.extend(_collect_strings(item))
    elif isinstance(node, dict):
        for key, value in node.items():
            strings.append(str(key))
            strings.extend(_collect_strings(value))
    return strings


def test_demo_presets_parse_validate_and_are_canonically_sorted() -> None:
    presets = _load_presets()
    assert set(presets.keys()) == {"simple", "tamil"}

    for preset_name in ("simple", "tamil"):
        raw_preset = presets[preset_name]
        assert isinstance(raw_preset, dict)

        raw_people = raw_preset.get("people")
        raw_unions = raw_preset.get("unions")
        assert isinstance(raw_people, list)
        assert isinstance(raw_unions, list)

        raw_person_ids = [p["id"] for p in raw_people]
        raw_union_ids = [u["id"] for u in raw_unions]

        for raw_id in [*raw_person_ids, *raw_union_ids]:
            assert isinstance(raw_id, str)
            assert UUID_V4_RE.match(raw_id), f"{preset_name}: non-canonical UUIDv4 '{raw_id}'"
            assert UUID(raw_id).version == 4

        assert raw_person_ids == sorted(raw_person_ids), f"{preset_name}: people not sorted by id"
        assert raw_union_ids == sorted(raw_union_ids), f"{preset_name}: unions not sorted by id"

        graph = FamilyGraph.model_validate(raw_preset)
        assert graph.schemaVersion == 1
        validate_graph(graph)
        assert compute_warnings(graph) == []

        canonical = canonicalize_graph(graph)
        assert [p.id for p in graph.people] == [p.id for p in canonical.people]
        assert [u.id for u in graph.unions] == [u.id for u in canonical.unions]


def test_simple_preset_shape() -> None:
    presets = _load_presets()
    graph = FamilyGraph.model_validate(presets["simple"])
    assert 6 <= len(graph.people) <= 8
    assert any(u.birthOrderKnown and len(u.childIds) >= 2 for u in graph.unions)
    assert any(p.nativePlace for p in graph.people)
    assert any(p.aliases for p in graph.people)


def test_tamil_preset_contains_required_dravidian_and_edge_case_features() -> None:
    presets = _load_presets()
    graph = FamilyGraph.model_validate(presets["tamil"])

    assert 18 <= len(graph.people) <= 26
    people_by_id: dict[UUID, Person] = {p.id: p for p in graph.people}
    parent_union_of: dict[UUID, Union] = {}
    parents_of: dict[UUID, set[UUID]] = {p.id: set() for p in graph.people}
    unions_by_partner: dict[UUID, list[Union]] = {p.id: [] for p in graph.people}

    for union in graph.unions:
        for pid in union.partnerIds:
            unions_by_partner[pid].append(union)
        for cid in union.childIds:
            parent_union_of[cid] = union
            parents_of[cid].update(union.partnerIds)

    # 1. Placeholder person
    assert any(p.isPlaceholder is True for p in graph.people)

    # 2. Non-empty aliases
    assert any(len(p.aliases) > 0 for p in graph.people)

    # 3. Patronymic initials in displayName
    assert any(PATRONYMIC_INITIAL_RE.match(p.displayName) for p in graph.people)

    # 4. birthOrderKnown=True with non-UUID-sorted childIds
    assert any(
        u.birthOrderKnown
        and len(u.childIds) >= 2
        and [str(cid) for cid in u.childIds] != sorted(str(cid) for cid in u.childIds)
        for u in graph.unions
    )

    # 5. Remarriage (person with ended/divorced/widowed union AND another union)
    has_remarriage = any(
        any(u.unionStatus in ("divorced", "widowed") for u in p_unions)
        and len(p_unions) >= 2
        for p_unions in unions_by_partner.values()
    )
    assert has_remarriage

    # 6. Concurrent active unions for one person
    has_concurrent_active = any(
        sum(1 for u in p_unions if u.unionStatus == "active") >= 2
        for p_unions in unions_by_partner.values()
    )
    assert has_concurrent_active

    # 7. Cross-cousin diamond (children of opposite-gender siblings who share grandparents)
    has_cross_cousin_diamond = False
    for union in graph.unions:
        if len(union.partnerIds) != 2:
            continue
        a_id, b_id = union.partnerIds
        for pa in parents_of[a_id]:
            for pb in parents_of[b_id]:
                if pa == pb:
                    continue
                if (
                    parents_of[pa] & parents_of[pb]
                    and {people_by_id[pa].gender, people_by_id[pb].gender} == {"male", "female"}
                ):
                    has_cross_cousin_diamond = True
                    break
            if has_cross_cousin_diamond:
                break
        if has_cross_cousin_diamond:
            break
    assert has_cross_cousin_diamond

    # 8. Maternal uncle-niece diamond (elder sister's daughter married to younger maternal uncle)
    has_uncle_niece_diamond = False
    for union in graph.unions:
        if len(union.partnerIds) != 2:
            continue
        p1_id, p2_id = union.partnerIds
        for uncle_id, niece_id in ((p1_id, p2_id), (p2_id, p1_id)):
            uncle = people_by_id[uncle_id]
            niece = people_by_id[niece_id]
            if uncle.gender != "male" or niece.gender != "female":
                continue
            uncle_parent_union = parent_union_of.get(uncle_id)
            if uncle_parent_union is None:
                continue
            for parent_id in parents_of[niece_id]:
                mother = people_by_id[parent_id]
                if mother.gender != "female":
                    continue
                if parent_union_of.get(mother.id) == uncle_parent_union:
                    if uncle_parent_union.birthOrderKnown:
                        children = uncle_parent_union.childIds
                        if children.index(mother.id) < children.index(uncle_id):
                            has_uncle_niece_diamond = True
                            break
                    else:
                        has_uncle_niece_diamond = True
                        break
            if has_uncle_niece_diamond:
                break
        if has_uncle_niece_diamond:
            break
    assert has_uncle_niece_diamond


def test_demo_presets_contain_no_secrets_or_banned_terms() -> None:
    raw_text = PRESETS_PATH.read_text(encoding="utf-8")
    for pattern in SECRET_PATTERNS:
        assert not pattern.search(raw_text), (
            f"Demo presets matched forbidden secret pattern: {pattern.pattern}"
        )

    presets = _load_presets()
    for preset_name in ("simple", "tamil"):
        all_strings = _collect_strings(presets[preset_name])
        joined_lower = "\n".join(all_strings).lower()
        for banned in BANNED_TERMS:
            assert banned not in joined_lower, f"{preset_name}: found banned term '{banned}'"


def _load_exporter_module() -> object:
    spec = importlib.util.spec_from_file_location("export_demo_kinship", EXPORT_SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_demo_kinship_json_zero_drift_and_schema() -> None:
    assert KINSHIP_PATH.is_file(), f"Missing precomputed demo kinship file at {KINSHIP_PATH}"
    assert KINSHIP_PATH.stat().st_size < 500_000, (
        f"frontend/src/demo/kinship.json exceeded 500 KB budget: {KINSHIP_PATH.stat().st_size}"
    )

    exporter = _load_exporter_module()
    expected_payload = exporter.build_demo_kinship_payload(PRESETS_PATH)  # type: ignore[attr-defined]
    expected_text = exporter.serialize_demo_kinship(expected_payload)  # type: ignore[attr-defined]

    actual_text = KINSHIP_PATH.read_text(encoding="utf-8")
    assert actual_text == expected_text, (
        "frontend/src/demo/kinship.json drifted from Python solver output; "
        "re-run `uv run --project backend python backend/scripts/export_demo_kinship.py`."
    )

    data = json.loads(actual_text)
    assert data["schemaVersion"] == 1
    assert set(data.keys()) == {"schemaVersion", "labels", "presets"}
    assert set(data["presets"].keys()) == {"simple", "tamil"}

    labels = data["labels"]
    assert isinstance(labels, list) and len(labels) > 0
    for entry in labels:
        assert isinstance(entry, list) and len(entry) == 8
        (
            primary_label,
            romanized,
            tamil_script,
            gloss,
            hop_count,
            affinal_count,
            is_consang,
            fallback,
        ) = entry
        assert isinstance(primary_label, str)
        assert romanized is None or isinstance(romanized, str)
        assert tamil_script is None or isinstance(tamil_script, str)
        assert isinstance(gloss, str)
        assert isinstance(hop_count, int) and not isinstance(hop_count, bool)
        assert isinstance(affinal_count, int) and not isinstance(affinal_count, bool)
        assert isinstance(is_consang, bool)
        assert isinstance(fallback, bool)
        KinshipPathSummary.model_validate(
            {
                "primaryLabel": primary_label,
                "romanized": romanized,
                "tamilScript": tamil_script,
                "englishGloss": gloss,
                "hopCount": hop_count,
                "affinalHopCount": affinal_count,
                "isConsanguineal": is_consang,
                "fallbackApplied": fallback,
                "hops": [],
            }
        )

    presets = _load_presets()
    packs: tuple[LanguagePack, ...] = ("en-generic", "ta-IN")
    for preset_id in ("simple", "tamil"):
        graph = FamilyGraph.model_validate(presets[preset_id])
        person_ids = {str(p.id) for p in graph.people}
        preset_kinship = data["presets"][preset_id]
        assert set(preset_kinship.keys()) == set(packs)

        for pack in packs:
            pack_data = preset_kinship[pack]
            assert set(pack_data.keys()) == person_ids
            for ego in graph.people:
                ego_id = str(ego.id)
                target_map = pack_data[ego_id]
                assert ego_id not in target_map
                primary_paths = solve_primary_paths_from_ego(graph, ego.id)
                assert set(target_map.keys()) == {str(tid) for tid in primary_paths}

                for target_id, indices in target_map.items():
                    assert isinstance(indices, list) and len(indices) >= 1
                    for idx in indices:
                        assert isinstance(idx, int) and 0 <= idx < len(labels)
                    primary_tuple = labels[indices[0]]
                    anchor_label = KinshipAnchorLabel.model_validate(
                        {
                            "primaryLabel": primary_tuple[0],
                            "romanized": primary_tuple[1],
                            "tamilScript": primary_tuple[2],
                            "englishGloss": primary_tuple[3],
                            "hopCount": primary_tuple[4],
                            "isConsanguineal": primary_tuple[6],
                            "fallbackApplied": primary_tuple[7],
                        }
                    )
                    expected_label = format_kinship_path(primary_paths[UUID(target_id)], pack=pack)
                    assert anchor_label.model_dump() == expected_label.model_dump()


def test_demo_kinship_uncle_niece_dual_path_and_no_roundabout_detours() -> None:
    data = json.loads(KINSHIP_PATH.read_text(encoding="utf-8"))
    labels = data["labels"]
    niece_id = "d9ed4d1c-4e13-43a9-b013-c7b8c8410fd3"  # V. Meenakshi
    uncle_id = "c24e20f7-50fd-4cfc-acd3-2cd6fab23196"  # K. Murugan

    ta_indices = data["presets"]["tamil"]["ta-IN"][niece_id][uncle_id]
    assert labels[ta_indices[0]][0] == "Kanavar / கணவர்"
    assert any(labels[idx][0] == "Maama / மாமா" for idx in ta_indices[1:])

    en_indices = data["presets"]["tamil"]["en-generic"][niece_id][uncle_id]
    assert labels[en_indices[0]][0] == "Husband"
    assert any(labels[idx][0] == "Mother's Brother" for idx in en_indices[1:])

    presets = _load_presets()
    for preset_id in ("simple", "tamil"):
        graph = FamilyGraph.model_validate(presets[preset_id])
        for ego in graph.people:
            for target in graph.people:
                if ego.id == target.id:
                    continue
                for path in solve_kinship_paths(graph, ego.id, target.id):
                    edge_seq = [hop.edgeType for hop in path.hops]
                    for idx in range(len(edge_seq) - 1):
                        assert (edge_seq[idx], edge_seq[idx + 1]) != ("sibling", "up"), (
                            f"Roundabout sibling->up detour found in {preset_id}: {edge_seq}"
                        )


def test_demo_kinship_contains_no_secrets_or_banned_terms() -> None:
    raw_text = KINSHIP_PATH.read_text(encoding="utf-8")
    for pattern in SECRET_PATTERNS:
        assert not pattern.search(raw_text), (
            f"Demo kinship matched forbidden secret pattern: {pattern.pattern}"
        )

    data = json.loads(raw_text)
    all_strings = _collect_strings(data)
    joined_lower = "\n".join(all_strings).lower()
    for banned in BANNED_TERMS:
        assert banned not in joined_lower, f"kinship.json: found banned term '{banned}'"


def test_demo_kinship_slice3_extended_tamil_labels_and_suppressions() -> None:
    assert KINSHIP_PATH.stat().st_size < 500_000
    data = json.loads(KINSHIP_PATH.read_text(encoding="utf-8"))
    labels = data["labels"]
    ta = data["presets"]["tamil"]["ta-IN"]

    nilan = "587b1d81-e31b-40f5-9b17-6df6f4d16628"  # K. Nilan
    sundaram = "48772dec-beaa-47c3-8f21-c61adef638bc"  # K. Sundaram
    ilakkiya = "4dd02eb8-8f5a-47a4-96a6-7dcaaaf2ea9e"  # R. Ilakkiya
    aravind = "2fd58f14-1757-435a-a7c2-1eb2db615517"  # R. Aravind
    ponni = "759fec09-a237-4ef1-b5e9-56b9e26256af"  # R. Ponni
    meenakshi = "d9ed4d1c-4e13-43a9-b013-c7b8c8410fd3"  # V. Meenakshi
    kavitha = "8aa14e95-c343-4dd3-a072-2002a98f59c2"  # S. Kavitha
    tamilarasi = "9358dbb9-8d74-4434-98af-df85047f8bc0"  # R. Tamilarasi
    velmurugan = "a3dcb852-bc29-452c-8862-c4b0c3e3d790"  # P. Velmurugan

    # 3-gen direct Kollu labels
    assert labels[ta[nilan][sundaram][0]][0] == "Kollu Thatha / கொள்ளுத் தாத்தா"
    assert labels[ta[sundaram][nilan][0]][0] == "Kollu Peran / கொள்ளுப் பேரன்"

    # Symmetric Orappadi appears in secondary paths (Tier 3 1-affinal beats Tier 4 2-affinal)
    assert any(labels[idx][0] == "Orappadi / ஓரப்படி" for idx in ta[ponni][meenakshi])
    assert any(labels[idx][0] == "Orappadi / ஓரப்படி" for idx in ta[meenakshi][ponni])

    # 4-hop parallel classificatory labels & reverse labels
    assert labels[ta[nilan][ilakkiya][0]][0] == "Athai / அத்தை"
    assert labels[ta[nilan][aravind][0]][0] == "Periyappa / பெரியப்பா"
    assert labels[ta[ilakkiya][nilan][0]][0] == "Marumagan / மருமகன்"
    assert labels[ta[aravind][nilan][0]][0] == "Cousin's Son"
    assert labels[ta[aravind][nilan][0]][7] is True

    # Rule 7 remarriage / co-spouse suppression (S. Kavitha <-> R. Tamilarasi)
    assert tamilarasi not in ta[kavitha]
    assert kavitha not in ta[tamilarasi]

    # Non-mislabeled Wife's Younger Brother's Wife fallback (P. Velmurugan -> S. Kavitha)
    vel_kav = labels[ta[velmurugan][kavitha][0]]
    assert vel_kav[0] == "Wife's Younger Brother's Wife"
    assert vel_kav[7] is True
