from __future__ import annotations

import difflib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from familytree.ingestion.schemas import (
    ExtractedPerson,
    FuzzyMatchCandidate,
    InitialConflictItem,
)
from familytree.models import Person, WarningItem

FUZZY_SIMILARITY_THRESHOLD: float = 0.84

KINSHIP_HONORIFIC_SUFFIXES: frozenset[str] = frozenset(
    {
        "anna",
        "annan",
        "akka",
        "thambi",
        "tambi",
        "thangai",
        "thangachi",
        "mama",
        "maama",
        "maman",
        "maami",
        "mami",
        "athai",
        "aththai",
        "chithi",
        "chitti",
        "periyamma",
        "periyappa",
        "periyapa",
        "chithappa",
        "chitappa",
        "thatha",
        "thaatha",
        "paati",
        "paatti",
        "uncle",
        "aunt",
        "aunty",
        "ji",
        "sir",
        "madam",
        "garu",
        "avargal",
    }
)

_NON_WORD_RE = re.compile(r"[\W_]+")


@dataclass(frozen=True)
class NormalizedNameParts:
    initials: tuple[str, ...]
    base_name: str
    tokens: tuple[str, ...]


def extract_initials_and_base_name(raw_name: str) -> NormalizedNameParts:
    cleaned = _NON_WORD_RE.sub(" ", raw_name).strip().casefold()
    if not cleaned:
        return NormalizedNameParts(initials=(), base_name="", tokens=())

    tokens = [tok for tok in cleaned.split() if tok]
    if not tokens:
        return NormalizedNameParts(initials=(), base_name="", tokens=())

    leading_initials: list[str] = []
    while len(tokens) > 1 and len(tokens[0]) == 1 and tokens[0].isalpha():
        leading_initials.append(tokens.pop(0))

    trailing_initials: list[str] = []
    while len(tokens) > 1 and len(tokens[-1]) == 1 and tokens[-1].isalpha():
        trailing_initials.insert(0, tokens.pop())

    while (
        len(tokens) > 1
        and tokens[-1] in KINSHIP_HONORIFIC_SUFFIXES
        and any(tok not in KINSHIP_HONORIFIC_SUFFIXES for tok in tokens[:-1])
    ):
        tokens.pop()

    base_name = " ".join(tokens)
    initials = tuple(leading_initials + trailing_initials)
    return NormalizedNameParts(
        initials=initials,
        base_name=base_name,
        tokens=tuple(tokens),
    )


def find_fuzzy_matches_and_conflicts(
    extracted_people: Sequence[ExtractedPerson],
    existing_people: Sequence[Person],
    *,
    linked_temp_ids: set[str] | frozenset[str] | None = None,
) -> tuple[list[FuzzyMatchCandidate], list[InitialConflictItem], list[WarningItem]]:
    linked = linked_temp_ids or set()
    fuzzy_matches: list[FuzzyMatchCandidate] = []
    initial_conflicts: list[InitialConflictItem] = []
    warnings: list[WarningItem] = []

    existing_parts_cache: list[
        tuple[Person, list[tuple[Literal["displayName", "alias"], str, NormalizedNameParts]]]
    ] = []
    for cand in existing_people:
        if cand.isPlaceholder:
            continue
        entries: list[tuple[Literal["displayName", "alias"], str, NormalizedNameParts]] = [
            ("displayName", cand.displayName, extract_initials_and_base_name(cand.displayName))
        ]
        for alias in cand.aliases:
            entries.append(("alias", alias, extract_initials_and_base_name(alias)))
        existing_parts_cache.append((cand, entries))

    for ext in extracted_people:
        if ext.isPlaceholderHint or ext.tempId in linked:
            continue
        ext_parts = extract_initials_and_base_name(ext.displayName)
        if not ext_parts.base_name:
            continue

        for cand, cand_entries in existing_parts_cache:
            conflict_found: tuple[NormalizedNameParts, float] | None = None
            best_match: tuple[float, int, Literal["displayName", "alias"]] | None = None

            for via, _raw_label, cand_parts in cand_entries:
                if not cand_parts.base_name:
                    continue
                ratio = difflib.SequenceMatcher(
                    None, ext_parts.base_name, cand_parts.base_name
                ).ratio()
                if ratio < FUZZY_SIMILARITY_THRESHOLD:
                    continue

                if (
                    ext_parts.initials
                    and cand_parts.initials
                    and ext_parts.initials != cand_parts.initials
                ):
                    if conflict_found is None or ratio > conflict_found[1]:
                        conflict_found = (cand_parts, ratio)
                    continue

                via_priority = 1 if via == "displayName" else 0
                score_key = (round(ratio, 4), via_priority, via)
                if best_match is None or (score_key[0], score_key[1]) > (
                    best_match[0],
                    best_match[1],
                ):
                    best_match = score_key

            if conflict_found is not None:
                cand_parts, _ = conflict_found
                initial_conflicts.append(
                    InitialConflictItem(
                        tempId=ext.tempId,
                        extractedName=ext.displayName,
                        existingPersonId=cand.id,
                        existingDisplayName=cand.displayName,
                        extractedInitials=[i.upper() for i in ext_parts.initials],
                        existingInitials=[i.upper() for i in cand_parts.initials],
                        reason=(
                            "Differing patronymic initials prevent automatic match suggestion."
                        ),
                    )
                )
                warnings.append(
                    WarningItem(
                        code="WARN_INITIAL_CONFLICT",
                        message=(
                            "Patronymic initials differ from an existing person with a "
                            "similar name."
                        ),
                        entityIds=[cand.id],
                    )
                )
            elif best_match is not None:
                similarity_val, _prio, matched_via = best_match
                fuzzy_matches.append(
                    FuzzyMatchCandidate(
                        tempId=ext.tempId,
                        extractedName=ext.displayName,
                        candidatePersonId=cand.id,
                        candidateDisplayName=cand.displayName,
                        similarity=similarity_val,
                        matchedVia=matched_via,
                    )
                )
                warnings.append(
                    WarningItem(
                        code="WARN_FUZZY_MATCH_CANDIDATE",
                        message=(
                            "Extracted person closely matches an existing person in the tree."
                        ),
                        entityIds=[cand.id],
                    )
                )

    fuzzy_matches.sort(key=lambda m: (-m.similarity, m.tempId, str(m.candidatePersonId)))
    initial_conflicts.sort(key=lambda c: (c.tempId, str(c.existingPersonId)))
    dedup_warnings: list[WarningItem] = []
    seen_warn_keys: set[tuple[str, tuple[UUID, ...]]] = set()
    for w in warnings:
        key = (w.code, tuple(w.entityIds))
        if key not in seen_warn_keys:
            seen_warn_keys.add(key)
            dedup_warnings.append(w)

    return fuzzy_matches, initial_conflicts, dedup_warnings
