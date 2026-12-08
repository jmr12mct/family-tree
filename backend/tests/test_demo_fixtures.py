from __future__ import annotations

import json
import re
from pathlib import Path
from uuid import UUID

from familytree.graph_engine import canonicalize_graph, compute_warnings, validate_graph
from familytree.models import FamilyGraph, Person, Union

REPO_ROOT = Path(__file__).resolve().parents[2]
PRESETS_PATH = REPO_ROOT / "frontend" / "src" / "demo" / "presets.json"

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
