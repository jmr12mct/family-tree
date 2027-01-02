from __future__ import annotations

from typing import Literal
from uuid import UUID, uuid4

from pydantic import ValidationError

from familytree.errors import AppError
from familytree.graph_engine import (
    MutationResult,
    canonicalize_graph,
    compare_partial_dates,
    compute_warnings,
    normalize_and_prune_unions,
    validate_graph,
)
from familytree.ingestion.fuzzy_match import find_fuzzy_matches_and_conflicts
from familytree.ingestion.schemas import (
    AmbiguityCandidate,
    AmbiguityItem,
    ExtractedClaim,
    ExtractedPerson,
    FieldOverwriteItem,
    ProposalDiffSummary,
    ProposalResponse,
    ProposedPersonSummary,
    ProposedUnionSummary,
    QuarantinedClaimItem,
    Stage1Extraction,
    UserResolutions,
)
from familytree.kinship import (
    KINSHIP_PATTERN_BY_KEY,
    REVERSE_KINSHIP_LEXICON,
    KinshipPatternCandidate,
    TamilOrdinalModifier,
    extract_tamil_ordinal_modifier,
    lookup_relation_term,
    normalize_relation_term,
)
from familytree.models import (
    MAX_ALIASES,
    AffectedEntities,
    FamilyGraph,
    Gender,
    PartialDate,
    Person,
    Seniority,
    Union,
    UnionStatus,
    UnionType,
    WarningItem,
    default_placeholder_name,
    normalize_aliases,
)

_ORDINAL_RANK_MAP: dict[TamilOrdinalModifier | None, int] = {
    "periya": 0,
    None: 1,
    "nadu": 2,
    "chinna": 3,
    "kadaisi": 4,
}

_GENERIC_BARE_EN_SIBLING_TERMS: frozenset[str] = frozenset(
    {
        "elder brother",
        "younger brother",
        "elder sister",
        "younger sister",
    }
)


def _extract_claim_ordinal_mod(claim: ExtractedClaim) -> TamilOrdinalModifier | None:
    if claim.claimKind != "kinship_term" or not claim.relationTerm:
        return None
    norm = normalize_relation_term(claim.relationTerm)
    if norm in _GENERIC_BARE_EN_SIBLING_TERMS:
        return None
    return extract_tamil_ordinal_modifier(claim.relationTerm)


def _spouse_placeholder_name(gender: Gender) -> str:
    if gender == "male":
        return "Unknown Husband"
    if gender == "female":
        return "Unknown Wife"
    return "Unknown Spouse"


def _child_placeholder_name(gender: Gender) -> str:
    if gender == "male":
        return "Unknown Son"
    if gender == "female":
        return "Unknown Daughter"
    return "Unknown Child"


def _format_partial_date(d: PartialDate | None) -> str:
    if d is None:
        return ""
    parts: list[str] = []
    if d.year is not None:
        if d.month is not None and d.day is not None:
            parts.append(f"{d.year:04d}-{d.month:02d}-{d.day:02d}")
        elif d.month is not None:
            parts.append(f"{d.year:04d}-{d.month:02d}")
        else:
            parts.append(f"{d.year:04d}")
    if d.dateNote:
        parts.append(d.dateNote)
    text = " ".join(parts) if parts else "partial date"
    return f"c. {text}" if d.circa else text


def _format_scalar_value(field: str, value: object) -> str:
    if value is None:
        return ""
    if field in ("birthDate", "deathDate") and isinstance(value, PartialDate):
        return _format_partial_date(value)
    if field == "isLiving" and isinstance(value, bool):
        return "Living" if value else "Deceased"
    return str(value)


def _build_safe_partial_date(
    year: int | None,
    month: int | None,
    day: int | None,
    circa: bool,
    date_note: str | None,
) -> tuple[PartialDate | None, bool]:
    note_clean = date_note.strip() if isinstance(date_note, str) and date_note.strip() else None
    if year is None and month is None and day is None and note_clean is None:
        return None, bool(circa)
    try:
        pd = PartialDate(year=year, month=month, day=day, circa=circa, dateNote=note_clean)
        return pd, False
    except (ValueError, ValidationError):
        return None, True


def _extract_safe_person_scalars(
    ext: ExtractedPerson,
) -> tuple[PartialDate | None, PartialDate | None, bool | None, list[WarningItem]]:
    warnings: list[WarningItem] = []

    birth_date, bad_birth = _build_safe_partial_date(
        ext.birthYear, ext.birthMonth, ext.birthDay, ext.birthCirca, ext.birthDateNote
    )
    if bad_birth:
        warnings.append(
            WarningItem(
                code="WARN_CLAIM_QUARANTINED",
                message="Invalid birth date on extracted person; birth date was omitted.",
            )
        )

    death_date, bad_death = _build_safe_partial_date(
        ext.deathYear, ext.deathMonth, ext.deathDay, ext.deathCirca, ext.deathDateNote
    )
    if bad_death:
        warnings.append(
            WarningItem(
                code="WARN_CLAIM_QUARANTINED",
                message="Invalid death date on extracted person; death date was omitted.",
            )
        )

    is_living = ext.isLiving
    if death_date is not None and is_living is True:
        is_living = False
        warnings.append(
            WarningItem(
                code="WARN_CLAIM_QUARANTINED",
                message=(
                    "Conflicting living status and death date on extracted person; "
                    "living flag was cleared."
                ),
            )
        )
    elif death_date is not None:
        is_living = False

    if compare_partial_dates(death_date, birth_date) == -1:
        death_date = None
        if ext.isLiving is None:
            is_living = None
        warnings.append(
            WarningItem(
                code="WARN_CLAIM_QUARANTINED",
                message=(
                    "Death date precedes birth date on extracted person; "
                    "death date was omitted."
                ),
            )
        )

    return birth_date, death_date, is_living, warnings


def _safe_merge_aliases(
    raw_aliases: list[str],
    display_name: str,
) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = {display_name.strip().casefold()}
    for item in raw_aliases:
        cleaned = item.strip()
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(cleaned)
        if len(deduped) >= MAX_ALIASES:
            break
    return normalize_aliases(deduped, display_name)


def _compile_internal(
    graph: FamilyGraph,
    extraction: Stage1Extraction,
    resolutions: UserResolutions,
    *,
    base_snapshot_id: int,
) -> tuple[ProposalResponse, MutationResult]:
    existing_people_by_id: dict[UUID, Person] = {p.id: p for p in graph.people}
    existing_unions_by_id: dict[UUID, Union] = {u.id: u for u in graph.unions}

    if (
        resolutions.anchorPersonId is not None
        and resolutions.anchorPersonId not in existing_people_by_id
    ):
        raise AppError("ERR_NOT_FOUND", "Anchor person not found.", 404)

    for target_pid in resolutions.entityLinks.values():
        if target_pid not in existing_people_by_id:
            raise AppError("ERR_NOT_FOUND", "Linked existing person not found.", 404)

    anchor_bound_id: UUID | None = resolutions.anchorPersonId or resolutions.entityLinks.get(
        "ANCHOR"
    )
    explicit_gender_override_temp_ids: set[str] = set()
    extracted_by_id: dict[str, ExtractedPerson] = {}
    for ext_person in extraction.people:
        person_ov = resolutions.personOverrides.get(ext_person.tempId)
        if person_ov is None:
            extracted_by_id[ext_person.tempId] = ext_person
            continue
        updates: dict[str, object] = {}
        if person_ov.gender is not None:
            updates["gender"] = person_ov.gender
            explicit_gender_override_temp_ids.add(ext_person.tempId)
        if person_ov.isLiving is not None:
            if person_ov.isLiving == "living":
                updates["isLiving"] = True
            elif person_ov.isLiving == "deceased":
                updates["isLiving"] = False
            else:
                updates["isLiving"] = None
        extracted_by_id[ext_person.tempId] = (
            ext_person.model_copy(update=updates) if updates else ext_person
        )
    skipped_person_set: set[str] = {
        tid for tid in resolutions.skippedPersonTempIds if tid in extracted_by_id
    }

    linked_temp_ids = {k for k in resolutions.entityLinks if k != "ANCHOR"}
    fuzzy_matches, initial_conflicts, fuzzy_warnings = find_fuzzy_matches_and_conflicts(
        [ext for ext in extracted_by_id.values() if ext.tempId not in skipped_person_set],
        graph.people,
        linked_temp_ids=linked_temp_ids,
    )

    working_people: dict[UUID, Person] = {p.id: p.model_copy(deep=True) for p in graph.people}
    working_unions: dict[UUID, Union] = {u.id: u.model_copy(deep=True) for u in graph.unions}
    materialized_by_temp_id: dict[str, UUID] = {}
    anchor_speaker_id: UUID | None = None
    reused_placeholder_ids: set[UUID] = set()
    temp_id_for_person_id: dict[UUID, str] = {}
    person_origin_key: dict[UUID, str] = {p.id: f"ex:{p.id}" for p in graph.people}
    union_creation_seq: dict[UUID, int] = {}
    next_union_seq = 0
    child_order_hints: dict[UUID, tuple[int | None, Seniority]] = {}
    child_ordinal_mod_hints: dict[UUID, TamilOrdinalModifier] = {}
    sibling_ordinal_hints: dict[
        UUID, dict[UUID, tuple[UUID, Literal["elder", "younger"], int, int]]
    ] = {}
    next_sibling_ordinal_seq = 0

    def _remap_person_id_in_hints(old_id: UUID, new_id: UUID) -> None:
        old_hint = child_order_hints.pop(old_id, None)
        if old_hint is not None:
            _record_child_order_hint(new_id, old_hint[0], old_hint[1])
        old_mod = child_ordinal_mod_hints.pop(old_id, None)
        if old_mod is not None and new_id not in child_ordinal_mod_hints:
            child_ordinal_mod_hints[new_id] = old_mod
        for u_map in sibling_ordinal_hints.values():
            remapped: dict[UUID, tuple[UUID, Literal["elder", "younger"], int, int]] = {}
            for cid, (anc_id, side, rank, seq) in u_map.items():
                new_cid = new_id if cid == old_id else cid
                new_anc = new_id if anc_id == old_id else anc_id
                if new_cid == new_anc:
                    continue
                if new_cid not in remapped or (remapped[new_cid][2] == 1 and rank != 1):
                    remapped[new_cid] = (new_anc, side, rank, seq)
            u_map.clear()
            u_map.update(remapped)

    def _assign_unique_origin_key(person_id: UUID, base_key: str) -> None:
        used = set(person_origin_key.values())
        candidate = base_key
        suffix = 2
        while candidate in used:
            candidate = f"{base_key}:{suffix}"
            suffix += 1
        person_origin_key[person_id] = candidate

    def _register_new_union(union: Union) -> None:
        nonlocal next_union_seq
        next_union_seq += 1
        union_creation_seq[union.id] = next_union_seq
        working_unions[union.id] = union

    def _values_compatible(a: str, b: str) -> bool:
        return a == "unknown" or b == "unknown" or a == b

    def _merge_union_status(a: UnionStatus, b: UnionStatus) -> UnionStatus:
        return a if a != "unknown" else b

    def _merge_union_type(a: UnionType, b: UnionType) -> UnionType:
        return a if a != "unknown" else b

    def _record_child_order_hint(
        child_id: UUID,
        birth_order_index: int | None,
        seniority_hint: Seniority,
        ordinal_mod: TamilOrdinalModifier | None = None,
    ) -> None:
        if ordinal_mod is not None:
            child_ordinal_mod_hints[child_id] = ordinal_mod
        if birth_order_index is None and seniority_hint == "unknown":
            return
        prev_idx, prev_sen = child_order_hints.get(child_id, (None, "unknown"))
        if birth_order_index is not None:
            merged_idx = (
                birth_order_index if prev_idx is None else min(prev_idx, birth_order_index)
            )
        else:
            merged_idx = prev_idx
        merged_sen: Seniority = (
            prev_sen if prev_sen != "unknown" else seniority_hint
        )
        child_order_hints[child_id] = (merged_idx, merged_sen)

    def _sort_union_children(union: Union) -> Union:
        has_birth_index = any(
            child_order_hints.get(cid, (None, "unknown"))[0] is not None
            for cid in union.childIds
        )
        u_sib_hints = sibling_ordinal_hints.get(union.id)
        if u_sib_hints and not has_birth_index:
            child_set = set(union.childIds)
            anchor_counts: dict[UUID, list[int]] = {}
            for cid, (anc_id, _side, _rank, seq) in u_sib_hints.items():
                if cid in child_set and anc_id in child_set and cid != anc_id:
                    entry = anchor_counts.get(anc_id)
                    if entry is None:
                        anchor_counts[anc_id] = [1, seq]
                    else:
                        entry[0] += 1
                        if seq < entry[1]:
                            entry[1] = seq
            if anchor_counts:
                primary_anchor = min(
                    anchor_counts.items(),
                    key=lambda item: (-item[1][0], item[1][1], str(item[0])),
                )[0]
                elder_items: list[tuple[int, int, str, UUID]] = []
                younger_items: list[tuple[int, int, str, UUID]] = []
                anchored_ids: set[UUID] = {primary_anchor}
                for cid in union.childIds:
                    if cid == primary_anchor:
                        continue
                    hint = u_sib_hints.get(cid)
                    if hint is None or hint[0] != primary_anchor:
                        continue
                    _anc, side, ord_rank, seq = hint
                    anchored_ids.add(cid)
                    if side == "elder":
                        elder_items.append((ord_rank, seq, str(cid), cid))
                    else:
                        younger_items.append((ord_rank, seq, str(cid), cid))
                elder_items.sort()
                younger_items.sort()
                other_ids = [cid for cid in union.childIds if cid not in anchored_ids]
                sorted_children = (
                    [item[3] for item in elder_items]
                    + [primary_anchor]
                    + [item[3] for item in younger_items]
                    + other_ids
                )
                birth_order_known = union.birthOrderKnown or len(sorted_children) >= 2
                return union.model_copy(
                    update={
                        "childIds": sorted_children,
                        "birthOrderKnown": birth_order_known,
                    }
                )

        has_explicit_cues = False
        has_child_ordinal = False
        for cid in union.childIds:
            hint = child_order_hints.get(cid)
            if hint is not None and (hint[0] is not None or hint[1] != "unknown"):
                has_explicit_cues = True
            if cid in child_ordinal_mod_hints:
                has_explicit_cues = True
                has_child_ordinal = True
        if not has_explicit_cues:
            return union

        ranked: list[tuple[float, int, UUID]] = []
        any_seniority = False
        for pos, cid in enumerate(union.childIds):
            b_idx, sen = child_order_hints.get(cid, (None, "unknown"))
            ord_mod = child_ordinal_mod_hints.get(cid)
            if b_idx is not None:
                rank = float(b_idx)
            elif not has_birth_index and has_child_ordinal:
                if ord_mod == "periya":
                    rank = 0.0
                elif ord_mod == "nadu":
                    rank = 2.0
                elif ord_mod == "chinna":
                    rank = 3.0
                elif ord_mod == "kadaisi":
                    rank = 4.0
                elif sen == "elder":
                    any_seniority = True
                    rank = 0.5
                elif sen == "younger":
                    any_seniority = True
                    rank = 5.0
                else:
                    rank = 1.0
            else:
                if ord_mod == "periya":
                    rank = 0.2
                elif sen == "elder":
                    any_seniority = True
                    rank = 0.5
                elif ord_mod == "nadu":
                    rank = 50.0
                elif ord_mod == "chinna":
                    rank = 150.0
                elif sen == "younger":
                    any_seniority = True
                    rank = 200.0
                elif ord_mod == "kadaisi":
                    rank = 250.0
                else:
                    rank = 100.0
            ranked.append((rank, pos, cid))

        ranked.sort(key=lambda item: (item[0], item[1]))
        sorted_children = [item[2] for item in ranked]
        birth_order_known = (
            union.birthOrderKnown
            or has_birth_index
            or has_child_ordinal
            or (len(sorted_children) >= 2 and any_seniority)
        )
        return union.model_copy(
            update={"childIds": sorted_children, "birthOrderKnown": birth_order_known}
        )

    field_overwrites: list[FieldOverwriteItem] = []
    overwrite_warnings: list[WarningItem] = []
    scalar_warnings: list[WarningItem] = []
    quarantined_claims: list[QuarantinedClaimItem] = []
    quarantine_warnings: list[WarningItem] = []
    ambiguities: list[AmbiguityItem] = []
    unresolved_ambiguity_count = 0

    def _display_name_for_ref(ref: str) -> str:
        if ref == "ANCHOR":
            if anchor_bound_id is not None:
                return working_people[anchor_bound_id].displayName
            return "Speaker (Self)"
        if ref in materialized_by_temp_id:
            return working_people[materialized_by_temp_id[ref]].displayName
        if ref in resolutions.entityLinks:
            return working_people[resolutions.entityLinks[ref]].displayName
        return extracted_by_id[ref].displayName

    def _effective_gender_for_ref(ref: str) -> Gender:
        if ref == "ANCHOR":
            if anchor_bound_id is not None:
                return working_people[anchor_bound_id].gender
            return "unknown"
        if ref in materialized_by_temp_id:
            return working_people[materialized_by_temp_id[ref]].gender
        ext = extracted_by_id[ref]
        if ext.gender != "unknown":
            return ext.gender
        if ref in resolutions.entityLinks:
            return working_people[resolutions.entityLinks[ref]].gender
        return "unknown"

    def _materialize_extracted_person(ext: ExtractedPerson) -> UUID:
        if ext.tempId in materialized_by_temp_id:
            return materialized_by_temp_id[ext.tempId]

        ext_birth, ext_death, ext_living, s_warns = _extract_safe_person_scalars(ext)
        scalar_warnings.extend(s_warns)

        linked_id = resolutions.entityLinks.get(ext.tempId)
        if linked_id is not None:
            existing = working_people[linked_id]
            temp_id_for_person_id.setdefault(linked_id, ext.tempId)
            new_display = existing.displayName
            updated_is_placeholder = existing.isPlaceholder

            # Validate and sanitize proposed dates/liveness against existing person BEFORE
            # comparing fields or emitting FieldOverwriteItem / WARN_FIELD_OVERWRITE.
            if ext.isPlaceholderHint and not existing.isPlaceholder:
                if (
                    existing.birthDate is None
                    and ext_birth is not None
                    and existing.deathDate is not None
                    and compare_partial_dates(existing.deathDate, ext_birth) == -1
                ):
                    ext_birth = None
                    scalar_warnings.append(
                        WarningItem(
                            code="WARN_CLAIM_QUARANTINED",
                            message=(
                                "Merged birth date follows death date on linked person; "
                                "conflicting birth date was omitted."
                            ),
                            entityIds=[existing.id],
                        )
                    )
                if (
                    existing.deathDate is None
                    and ext_death is not None
                    and existing.birthDate is not None
                    and compare_partial_dates(ext_death, existing.birthDate) == -1
                ):
                    ext_death = None
                    if ext.isLiving is None:
                        ext_living = None
                    scalar_warnings.append(
                        WarningItem(
                            code="WARN_CLAIM_QUARANTINED",
                            message=(
                                "Merged death date precedes birth date on linked person; "
                                "conflicting death date was omitted."
                            ),
                            entityIds=[existing.id],
                        )
                    )
                effective_death_ph = (
                    existing.deathDate if existing.deathDate is not None else ext_death
                )
                if (
                    effective_death_ph is not None
                    and existing.isLiving is None
                    and ext_living is True
                ):
                    ext_living = False
                    scalar_warnings.append(
                        WarningItem(
                            code="WARN_CLAIM_QUARANTINED",
                            message=(
                                "Conflicting living status and death date on linked person; "
                                "living flag was cleared."
                            ),
                            entityIds=[existing.id],
                        )
                    )
            else:
                cand_birth = ext_birth if ext_birth is not None else existing.birthDate
                cand_death = ext_death if ext_death is not None else existing.deathDate
                if compare_partial_dates(cand_death, cand_birth) == -1:
                    if (
                        ext_death is not None
                        and compare_partial_dates(ext_death, cand_birth) == -1
                    ):
                        ext_death = None
                        if ext.isLiving is None:
                            ext_living = None
                        scalar_warnings.append(
                            WarningItem(
                                code="WARN_CLAIM_QUARANTINED",
                                message=(
                                    "Merged death date precedes birth date on linked person; "
                                    "conflicting death date was omitted."
                                ),
                                entityIds=[existing.id],
                            )
                        )
                    elif (
                        ext_birth is not None
                        and compare_partial_dates(cand_death, ext_birth) == -1
                    ):
                        ext_birth = None
                        scalar_warnings.append(
                            WarningItem(
                                code="WARN_CLAIM_QUARANTINED",
                                message=(
                                    "Merged birth date follows death date on linked person; "
                                    "conflicting birth date was omitted."
                                ),
                                entityIds=[existing.id],
                            )
                        )

                effective_death_after_link = (
                    ext_death if ext_death is not None else existing.deathDate
                )
                if effective_death_after_link is not None and ext_living is True:
                    ext_living = False
                    scalar_warnings.append(
                        WarningItem(
                            code="WARN_CLAIM_QUARANTINED",
                            message=(
                                "Conflicting living status and death date on linked person; "
                                "living flag was cleared."
                            ),
                            entityIds=[existing.id],
                        )
                    )

            if ext.isPlaceholderHint and not existing.isPlaceholder:
                # Never overwrite non-placeholder displayName or isPlaceholder from placeholder hint
                new_gender = (
                    ext.gender
                    if existing.gender == "unknown" and ext.gender != "unknown"
                    else existing.gender
                )
                new_birth = existing.birthDate if existing.birthDate is not None else ext_birth
                new_death = existing.deathDate if existing.deathDate is not None else ext_death
                new_living = existing.isLiving if existing.isLiving is not None else ext_living
                new_place = (
                    existing.nativePlace if existing.nativePlace is not None else ext.nativePlace
                )
                new_notes = existing.notes if existing.notes is not None else ext.notes
                new_aliases = _safe_merge_aliases(
                    [*existing.aliases, *ext.aliases], existing.displayName
                )
            elif not ext.isPlaceholderHint and existing.isPlaceholder:
                # Promote placeholder cleanly without overwrite warnings
                reused_placeholder_ids.add(linked_id)
                new_display = ext.displayName
                new_gender = ext.gender if ext.gender != "unknown" else existing.gender
                new_birth = ext_birth if ext_birth is not None else existing.birthDate
                new_death = ext_death if ext_death is not None else existing.deathDate
                new_living = ext_living if ext_living is not None else existing.isLiving
                new_place = (
                    ext.nativePlace if ext.nativePlace is not None else existing.nativePlace
                )
                new_notes = ext.notes if ext.notes is not None else existing.notes
                new_aliases = _safe_merge_aliases(
                    [*existing.aliases, *ext.aliases], new_display
                )
                updated_is_placeholder = False
            else:
                # Standard link update: flag non-empty overwrites
                new_display = existing.displayName
                if not ext.isPlaceholderHint and ext.displayName != existing.displayName:
                    field_overwrites.append(
                        FieldOverwriteItem(
                            personId=existing.id,
                            personDisplayName=existing.displayName,
                            tempId=ext.tempId,
                            field="displayName",
                            existingValue=existing.displayName,
                            proposedValue=ext.displayName,
                        )
                    )
                    overwrite_warnings.append(
                        WarningItem(
                            code="WARN_FIELD_OVERWRITE",
                            message=(
                                "Linking extracted details will overwrite an existing "
                                "non-empty field."
                            ),
                            entityIds=[existing.id],
                            fields=["displayName"],
                        )
                    )
                    new_display = ext.displayName

                new_gender = existing.gender
                if ext.gender != "unknown":
                    if existing.gender != "unknown" and ext.gender != existing.gender:
                        field_overwrites.append(
                            FieldOverwriteItem(
                                personId=existing.id,
                                personDisplayName=existing.displayName,
                                tempId=ext.tempId,
                                field="gender",
                                existingValue=existing.gender,
                                proposedValue=ext.gender,
                            )
                        )
                        overwrite_warnings.append(
                            WarningItem(
                                code="WARN_FIELD_OVERWRITE",
                                message=(
                                    "Linking extracted details will overwrite an existing "
                                    "non-empty field."
                                ),
                                entityIds=[existing.id],
                                fields=["gender"],
                            )
                        )
                    new_gender = ext.gender

                new_birth = existing.birthDate
                if ext_birth is not None:
                    if existing.birthDate is not None and ext_birth != existing.birthDate:
                        field_overwrites.append(
                            FieldOverwriteItem(
                                personId=existing.id,
                                personDisplayName=existing.displayName,
                                tempId=ext.tempId,
                                field="birthDate",
                                existingValue=_format_scalar_value("birthDate", existing.birthDate),
                                proposedValue=_format_scalar_value("birthDate", ext_birth),
                            )
                        )
                        overwrite_warnings.append(
                            WarningItem(
                                code="WARN_FIELD_OVERWRITE",
                                message=(
                                    "Linking extracted details will overwrite an existing "
                                    "non-empty field."
                                ),
                                entityIds=[existing.id],
                                fields=["birthDate"],
                            )
                        )
                    new_birth = ext_birth

                new_death = existing.deathDate
                if ext_death is not None:
                    if existing.deathDate is not None and ext_death != existing.deathDate:
                        field_overwrites.append(
                            FieldOverwriteItem(
                                personId=existing.id,
                                personDisplayName=existing.displayName,
                                tempId=ext.tempId,
                                field="deathDate",
                                existingValue=_format_scalar_value("deathDate", existing.deathDate),
                                proposedValue=_format_scalar_value("deathDate", ext_death),
                            )
                        )
                        overwrite_warnings.append(
                            WarningItem(
                                code="WARN_FIELD_OVERWRITE",
                                message=(
                                    "Linking extracted details will overwrite an existing "
                                    "non-empty field."
                                ),
                                entityIds=[existing.id],
                                fields=["deathDate"],
                            )
                        )
                    new_death = ext_death

                new_living = existing.isLiving
                if ext_living is not None:
                    if existing.isLiving is not None and ext_living != existing.isLiving:
                        field_overwrites.append(
                            FieldOverwriteItem(
                                personId=existing.id,
                                personDisplayName=existing.displayName,
                                tempId=ext.tempId,
                                field="isLiving",
                                existingValue=_format_scalar_value("isLiving", existing.isLiving),
                                proposedValue=_format_scalar_value("isLiving", ext_living),
                            )
                        )
                        overwrite_warnings.append(
                            WarningItem(
                                code="WARN_FIELD_OVERWRITE",
                                message=(
                                    "Linking extracted details will overwrite an existing "
                                    "non-empty field."
                                ),
                                entityIds=[existing.id],
                                fields=["isLiving"],
                            )
                        )
                    new_living = ext_living

                new_place = existing.nativePlace
                if ext.nativePlace is not None:
                    if existing.nativePlace is not None and ext.nativePlace != existing.nativePlace:
                        field_overwrites.append(
                            FieldOverwriteItem(
                                personId=existing.id,
                                personDisplayName=existing.displayName,
                                tempId=ext.tempId,
                                field="nativePlace",
                                existingValue=existing.nativePlace,
                                proposedValue=ext.nativePlace,
                            )
                        )
                        overwrite_warnings.append(
                            WarningItem(
                                code="WARN_FIELD_OVERWRITE",
                                message=(
                                    "Linking extracted details will overwrite an existing "
                                    "non-empty field."
                                ),
                                entityIds=[existing.id],
                                fields=["nativePlace"],
                            )
                        )
                    new_place = ext.nativePlace

                new_notes = existing.notes
                if ext.notes is not None:
                    if existing.notes is not None and ext.notes != existing.notes:
                        field_overwrites.append(
                            FieldOverwriteItem(
                                personId=existing.id,
                                personDisplayName=existing.displayName,
                                tempId=ext.tempId,
                                field="notes",
                                existingValue=existing.notes,
                                proposedValue=ext.notes,
                            )
                        )
                        overwrite_warnings.append(
                            WarningItem(
                                code="WARN_FIELD_OVERWRITE",
                                message=(
                                    "Linking extracted details will overwrite an existing "
                                    "non-empty field."
                                ),
                                entityIds=[existing.id],
                                fields=["notes"],
                            )
                        )
                    new_notes = ext.notes

                new_aliases = _safe_merge_aliases(
                    [*existing.aliases, *ext.aliases], new_display
                )
                updated_is_placeholder = existing.isPlaceholder

            if ext.isPlaceholderHint and not existing.isPlaceholder:
                final_display = existing.displayName
                final_is_placeholder = existing.isPlaceholder
            else:
                final_display = new_display
                final_is_placeholder = updated_is_placeholder

            if new_death is not None and new_living is True:
                new_living = False
                scalar_warnings.append(
                    WarningItem(
                        code="WARN_CLAIM_QUARANTINED",
                        message=(
                            "Conflicting living status and death date on linked person; "
                            "living flag was cleared."
                        ),
                        entityIds=[existing.id],
                    )
                )
            elif new_death is not None:
                new_living = False

            if compare_partial_dates(new_death, new_birth) == -1:
                if existing.deathDate is not None and compare_partial_dates(
                    existing.deathDate, new_birth
                ) != -1:
                    new_death = existing.deathDate
                else:
                    new_death = None
                if new_death is None and existing.isLiving is not None:
                    new_living = existing.isLiving
                scalar_warnings.append(
                    WarningItem(
                        code="WARN_CLAIM_QUARANTINED",
                        message=(
                            "Merged death date precedes birth date on linked person; "
                            "conflicting death date was omitted."
                        ),
                        entityIds=[existing.id],
                    )
                )

            working_people[linked_id] = Person(
                id=existing.id,
                displayName=final_display,
                aliases=new_aliases,
                isPlaceholder=final_is_placeholder,
                gender=new_gender,
                birthDate=new_birth,
                deathDate=new_death,
                isLiving=new_living,
                nativePlace=new_place,
                notes=new_notes,
            )
            materialized_by_temp_id[ext.tempId] = linked_id
            return linked_id

        # Create brand-new Person
        new_id = uuid4()
        new_aliases = _safe_merge_aliases(list(ext.aliases), ext.displayName)
        person = Person(
            id=new_id,
            displayName=ext.displayName,
            aliases=new_aliases,
            isPlaceholder=ext.isPlaceholderHint,
            gender=ext.gender,
            birthDate=ext_birth,
            deathDate=ext_death,
            isLiving=ext_living,
            nativePlace=ext.nativePlace,
            notes=ext.notes,
        )
        working_people[new_id] = person
        materialized_by_temp_id[ext.tempId] = new_id
        temp_id_for_person_id[new_id] = ext.tempId
        person_origin_key[new_id] = f"tmp:{ext.tempId}"
        return new_id

    def _materialize_ref(ref: str) -> UUID:
        nonlocal anchor_speaker_id
        if ref == "ANCHOR":
            if anchor_bound_id is not None:
                return anchor_bound_id
            if anchor_speaker_id is None or anchor_speaker_id not in working_people:
                speaker = Person(
                    id=uuid4(),
                    displayName="Speaker (Self)",
                    isPlaceholder=True,
                    gender="unknown",
                )
                working_people[speaker.id] = speaker
                anchor_speaker_id = speaker.id
                _assign_unique_origin_key(speaker.id, "anchor_speaker")
            return anchor_speaker_id
        return _materialize_extracted_person(extracted_by_id[ref])

    def _find_parent_union(child_id: UUID) -> Union | None:
        for union in sorted(working_unions.values(), key=lambda u: str(u.id)):
            if child_id in union.childIds:
                return union
        return None

    def _person_has_other_unions_or_parents(
        person_id: UUID, *, exclude_union_id: UUID | None
    ) -> bool:
        for uid, union in working_unions.items():
            if uid == exclude_union_id:
                continue
            if person_id in union.partnerIds or person_id in union.childIds:
                return True
        return False

    def _is_compatible_placeholder_slot(slot: Person, incoming: Person) -> bool:
        if not slot.isPlaceholder:
            return False
        if slot.gender == "unknown":
            return True
        if incoming.gender in ("male", "female") and slot.gender == incoming.gender:
            return True
        return False

    def _promote_placeholder_in_place(placeholder_id: UUID, source_id: UUID) -> UUID:
        src = working_people[source_id]
        placeholder = working_people[placeholder_id]
        merged_aliases = _safe_merge_aliases(
            [*placeholder.aliases, *src.aliases], src.displayName
        )
        working_people[placeholder_id] = Person(
            id=placeholder_id,
            displayName=src.displayName,
            aliases=merged_aliases,
            isPlaceholder=src.isPlaceholder,
            gender=src.gender if src.gender != "unknown" else placeholder.gender,
            birthDate=src.birthDate if src.birthDate is not None else placeholder.birthDate,
            deathDate=src.deathDate if src.deathDate is not None else placeholder.deathDate,
            isLiving=src.isLiving if src.isLiving is not None else placeholder.isLiving,
            nativePlace=src.nativePlace if src.nativePlace is not None else placeholder.nativePlace,
            notes=src.notes if src.notes is not None else placeholder.notes,
        )
        if (
            placeholder_id in existing_people_by_id
            and not working_people[placeholder_id].isPlaceholder
        ):
            reused_placeholder_ids.add(placeholder_id)
        for tid, mapped_uid in list(materialized_by_temp_id.items()):
            if mapped_uid == source_id:
                materialized_by_temp_id[tid] = placeholder_id
        if source_id in temp_id_for_person_id and placeholder_id not in temp_id_for_person_id:
            temp_id_for_person_id[placeholder_id] = temp_id_for_person_id.pop(source_id)
        src_origin = person_origin_key.pop(source_id, None)
        if placeholder_id not in existing_people_by_id and src_origin is not None:
            person_origin_key[placeholder_id] = src_origin
        _remap_person_id_in_hints(source_id, placeholder_id)
        working_people.pop(source_id, None)
        return placeholder_id

    def _attach_parent(
        parent_id: UUID,
        child_id: UUID,
        *,
        union_status: UnionStatus = "unknown",
        union_type: UnionType = "unknown",
        birth_order_index: int | None = None,
        child_seniority: Seniority = "unknown",
        child_ordinal_mod: TamilOrdinalModifier | None = None,
    ) -> None:
        prev_b_idx, _ = child_order_hints.get(child_id, (None, "unknown"))
        if (
            birth_order_index is not None
            and prev_b_idx is not None
            and birth_order_index != prev_b_idx
        ):
            raise AppError(
                "ERR_VALIDATION_FAILED",
                (
                    "Conflicting birth-order positions for the same child; "
                    "parent and child may be reversed."
                ),
                422,
            )
        _record_child_order_hint(
            child_id,
            birth_order_index,
            child_seniority,
            ordinal_mod=child_ordinal_mod,
        )
        parent_union = _find_parent_union(child_id)
        if parent_union is None:
            new_u = _sort_union_children(
                Union(
                    id=uuid4(),
                    partnerIds=[parent_id],
                    childIds=[child_id],
                    unionType=union_type,
                    unionStatus=union_status,
                )
            )
            _register_new_union(new_u)
            return

        if parent_id in parent_union.partnerIds:
            updates: dict[str, object] = {}
            if union_status != "unknown" and parent_union.unionStatus == "unknown":
                updates["unionStatus"] = union_status
            if union_type != "unknown" and parent_union.unionType == "unknown":
                updates["unionType"] = union_type
            updated = parent_union.model_copy(update=updates) if updates else parent_union
            working_unions[parent_union.id] = _sort_union_children(updated)
            return

        incoming = working_people[parent_id]
        # Check if an existing partner slot in parent_union is a compatible placeholder
        can_absorb_parent = (
            parent_id not in existing_people_by_id
            and parent_id != anchor_speaker_id
            and not _person_has_other_unions_or_parents(parent_id, exclude_union_id=None)
        )
        for idx, slot_id in enumerate(parent_union.partnerIds):
            slot = working_people[slot_id]
            if not _is_compatible_placeholder_slot(slot, incoming):
                continue
            if can_absorb_parent:
                _promote_placeholder_in_place(slot_id, parent_id)
                current_u = working_unions[parent_union.id]
                updates = {}
                if union_status != "unknown" and current_u.unionStatus == "unknown":
                    updates["unionStatus"] = union_status
                if union_type != "unknown" and current_u.unionType == "unknown":
                    updates["unionType"] = union_type
                updated = current_u.model_copy(update=updates) if updates else current_u
                working_unions[parent_union.id] = _sort_union_children(updated)
                return
            if (
                slot_id not in existing_people_by_id
                and slot_id != anchor_speaker_id
            ):
                # Redirect fresh temporary placeholder slot_id -> parent_id across unions
                if not _person_has_other_unions_or_parents(
                    slot_id, exclude_union_id=parent_union.id
                ):
                    new_partners = list(parent_union.partnerIds)
                    new_partners[idx] = parent_id
                    new_status = (
                        union_status
                        if union_status != "unknown" and parent_union.unionStatus == "unknown"
                        else parent_union.unionStatus
                    )
                    new_type = (
                        union_type
                        if union_type != "unknown" and parent_union.unionType == "unknown"
                        else parent_union.unionType
                    )
                    working_unions[parent_union.id] = _sort_union_children(
                        parent_union.model_copy(
                            update={
                                "partnerIds": new_partners,
                                "unionType": new_type,
                                "unionStatus": new_status,
                            }
                        )
                    )
                    _remap_person_id_in_hints(slot_id, parent_id)
                    person_origin_key.pop(slot_id, None)
                    working_people.pop(slot_id, None)
                    return

                # slot_id has other unions (e.g., grandparent links from an earlier hop);
                # verify no parent-union conflict before redirecting slot_id -> parent_id
                slot_as_child_u = _find_parent_union(slot_id)
                parent_as_child_u = _find_parent_union(parent_id)
                if (
                    slot_as_child_u is not None
                    and parent_as_child_u is not None
                    and slot_as_child_u.id != parent_as_child_u.id
                ):
                    continue
                for uid, u in list(working_unions.items()):
                    if slot_id not in u.partnerIds and slot_id not in u.childIds:
                        continue
                    rewired_partners: list[UUID] = []
                    for pid in u.partnerIds:
                        mapped = parent_id if pid == slot_id else pid
                        if mapped not in rewired_partners:
                            rewired_partners.append(mapped)
                    rewired_children: list[UUID] = []
                    for cid in u.childIds:
                        mapped = parent_id if cid == slot_id else cid
                        if mapped not in rewired_children:
                            rewired_children.append(mapped)
                    if len(rewired_partners) == 0 or len(rewired_partners) > 2:
                        raise AppError(
                            "ERR_INVALID_PARTNER_COUNT",
                            "Each union must have 1 or 2 partners.",
                            422,
                        )
                    new_u_status = (
                        union_status
                        if uid == parent_union.id
                        and union_status != "unknown"
                        and u.unionStatus == "unknown"
                        else u.unionStatus
                    )
                    new_u_type = (
                        union_type
                        if uid == parent_union.id
                        and union_type != "unknown"
                        and u.unionType == "unknown"
                        else u.unionType
                    )
                    working_unions[uid] = _sort_union_children(
                        u.model_copy(
                            update={
                                "partnerIds": rewired_partners,
                                "childIds": rewired_children,
                                "unionType": new_u_type,
                                "unionStatus": new_u_status,
                            }
                        )
                    )
                for tid, mapped_uid in list(materialized_by_temp_id.items()):
                    if mapped_uid == slot_id:
                        materialized_by_temp_id[tid] = parent_id
                _remap_person_id_in_hints(slot_id, parent_id)
                person_origin_key.pop(slot_id, None)
                working_people.pop(slot_id, None)
                return

        if len(parent_union.partnerIds) == 1:
            new_partners = [*parent_union.partnerIds, parent_id]
            new_status = (
                union_status
                if union_status != "unknown" and parent_union.unionStatus == "unknown"
                else parent_union.unionStatus
            )
            new_type = (
                union_type
                if union_type != "unknown" and parent_union.unionType == "unknown"
                else parent_union.unionType
            )
            working_unions[parent_union.id] = _sort_union_children(
                parent_union.model_copy(
                    update={
                        "partnerIds": new_partners,
                        "unionType": new_type,
                        "unionStatus": new_status,
                    }
                )
            )
            return

        raise AppError(
            "ERR_MULTIPLE_PARENT_UNIONS",
            "A person can appear as a child in at most one parent union in v1.",
            422,
        )

    def _link_spouses(
        a_id: UUID,
        b_id: UUID,
        *,
        union_status: UnionStatus = "unknown",
        union_type: UnionType = "unknown",
    ) -> None:
        if a_id == b_id:
            raise AppError("ERR_SELF_PARTNER", "A person cannot be partnered with themselves.", 422)
        pair = {a_id, b_id}
        ordered_unions = sorted(
            working_unions.values(),
            key=lambda u: (
                0 if u.id in existing_unions_by_id else 1,
                str(u.id) if u.id in existing_unions_by_id else "",
                union_creation_seq.get(u.id, 0),
            ),
        )
        for union in ordered_unions:
            if set(union.partnerIds) == pair:
                if not _values_compatible(union.unionStatus, union_status):
                    continue
                if not _values_compatible(union.unionType, union_type):
                    continue
                updates: dict[str, object] = {}
                if union_status != "unknown" and union.unionStatus == "unknown":
                    updates["unionStatus"] = union_status
                if union_type != "unknown" and union.unionType == "unknown":
                    updates["unionType"] = union_type
                if updates:
                    working_unions[union.id] = union.model_copy(update=updates)
                return
        new_u = Union(
            id=uuid4(),
            partnerIds=[a_id, b_id],
            unionType=union_type,
            unionStatus=union_status,
        )
        _register_new_union(new_u)

    def _coalesce_compatible_unions(*, absorb_solo_into_existing: bool = False) -> None:
        # Pass 1: Coalesce duplicate 2-partner unions sharing the same couple first
        # so solo absorption accurately sees whether a newly created couple is childless.
        groups: dict[frozenset[UUID], list[Union]] = {}
        for union in working_unions.values():
            if len(union.partnerIds) != 2:
                if union.childIds:
                    working_unions[union.id] = _sort_union_children(union)
                continue
            key = frozenset(union.partnerIds)
            groups.setdefault(key, []).append(union)

        for group in groups.values():
            group.sort(
                key=lambda u: (
                    0 if u.id in existing_unions_by_id else 1,
                    str(u.id) if u.id in existing_unions_by_id else "",
                    union_creation_seq.get(u.id, 0),
                )
            )
            if len(group) == 1:
                only = group[0]
                working_unions[only.id] = _sort_union_children(only)
                continue

            kept_list: list[Union] = []
            for incoming in group:
                merged_idx: int | None = None
                for idx, kept in enumerate(kept_list):
                    if kept.id in existing_unions_by_id and incoming.id in existing_unions_by_id:
                        continue
                    if not _values_compatible(kept.unionStatus, incoming.unionStatus):
                        continue
                    if not _values_compatible(kept.unionType, incoming.unionType):
                        continue
                    merged_idx = idx
                    break

                if merged_idx is None:
                    sorted_inc = _sort_union_children(incoming)
                    kept_list.append(sorted_inc)
                    working_unions[sorted_inc.id] = sorted_inc
                    continue

                kept = kept_list[merged_idx]
                merged_children = list(kept.childIds)
                for cid in incoming.childIds:
                    if cid not in merged_children:
                        merged_children.append(cid)
                inc_sib_hints = sibling_ordinal_hints.pop(incoming.id, None)
                if inc_sib_hints:
                    dest_hints = sibling_ordinal_hints.setdefault(kept.id, {})
                    for cid, h_val in inc_sib_hints.items():
                        if cid not in dest_hints or (dest_hints[cid][2] == 1 and h_val[2] != 1):
                            dest_hints[cid] = h_val
                merged = _sort_union_children(
                    kept.model_copy(
                        update={
                            "childIds": merged_children,
                            "unionStatus": _merge_union_status(
                                kept.unionStatus, incoming.unionStatus
                            ),
                            "unionType": _merge_union_type(kept.unionType, incoming.unionType),
                            "birthOrderKnown": kept.birthOrderKnown or incoming.birthOrderKnown,
                            "startDate": (
                                kept.startDate if kept.startDate is not None else incoming.startDate
                            ),
                            "endDate": (
                                kept.endDate if kept.endDate is not None else incoming.endDate
                            ),
                            "notes": kept.notes if kept.notes is not None else incoming.notes,
                        }
                    )
                )
                kept_list[merged_idx] = merged
                working_unions[kept.id] = merged
                working_unions.pop(incoming.id, None)
                union_creation_seq.pop(incoming.id, None)

        if not absorb_solo_into_existing:
            return

        # Pass 2: Absorb newly created 1-partner child unions into a parent's sole
        # compatible active/unknown 2-partner union (existing UAT-14 rule or newly
        # created childless couple).
        existing_unions_for_partner: dict[UUID, list[Union]] = {}
        for ex_u in existing_unions_by_id.values():
            for pid in ex_u.partnerIds:
                existing_unions_for_partner.setdefault(pid, []).append(ex_u)

        new_two_partner_people: set[UUID] = set()
        new_childless_couple_ids: set[UUID] = set()
        all_two_partner_unions_for_partner: dict[UUID, list[Union]] = {}
        for u in working_unions.values():
            if len(u.partnerIds) != 2:
                continue
            for pid in u.partnerIds:
                all_two_partner_unions_for_partner.setdefault(pid, []).append(u)
            if u.id not in existing_unions_by_id:
                new_two_partner_people.update(u.partnerIds)
                if len(u.childIds) == 0:
                    new_childless_couple_ids.add(u.id)

        solo_ids = [
            uid
            for uid, u in sorted(
                working_unions.items(),
                key=lambda item: union_creation_seq.get(item[0], 0),
            )
            if uid not in existing_unions_by_id
            and len(u.partnerIds) == 1
            and len(u.childIds) >= 1
        ]
        for solo_id in solo_ids:
            solo = working_unions.get(solo_id)
            if solo is None or len(solo.partnerIds) != 1:
                continue
            parent_id = solo.partnerIds[0]
            ex_list = existing_unions_for_partner.get(parent_id, [])
            target: Union | None = None
            if (
                parent_id in existing_people_by_id
                and len(ex_list) == 1
                and parent_id not in new_two_partner_people
            ):
                candidate_t = working_unions.get(ex_list[0].id)
                if candidate_t is not None and len(candidate_t.partnerIds) == 2:
                    target = candidate_t
            elif len(ex_list) == 0:
                partner_two_unions = all_two_partner_unions_for_partner.get(parent_id, [])
                if len(partner_two_unions) == 1:
                    candidate_t = working_unions.get(partner_two_unions[0].id)
                    if (
                        candidate_t is not None
                        and candidate_t.id in new_childless_couple_ids
                    ):
                        target = candidate_t

            if target is None:
                continue
            if target.unionStatus not in ("active", "unknown"):
                continue
            if not _values_compatible(target.unionStatus, solo.unionStatus):
                continue
            if not _values_compatible(target.unionType, solo.unionType):
                continue
            if any(cid in target.partnerIds for cid in solo.childIds):
                continue

            merged_children = list(target.childIds)
            for cid in solo.childIds:
                if cid not in merged_children:
                    merged_children.append(cid)
            solo_sib_hints = sibling_ordinal_hints.pop(solo.id, None)
            if solo_sib_hints:
                dest_hints = sibling_ordinal_hints.setdefault(target.id, {})
                for cid, h_val in solo_sib_hints.items():
                    if cid not in dest_hints or (dest_hints[cid][2] == 1 and h_val[2] != 1):
                        dest_hints[cid] = h_val
            working_unions[target.id] = _sort_union_children(
                target.model_copy(
                    update={
                        "childIds": merged_children,
                        "unionStatus": _merge_union_status(
                            target.unionStatus, solo.unionStatus
                        ),
                        "unionType": _merge_union_type(target.unionType, solo.unionType),
                        "birthOrderKnown": target.birthOrderKnown or solo.birthOrderKnown,
                        "startDate": (
                            target.startDate
                            if target.startDate is not None
                            else solo.startDate
                        ),
                        "endDate": (
                            target.endDate if target.endDate is not None else solo.endDate
                        ),
                        "notes": target.notes if target.notes is not None else solo.notes,
                    }
                )
            )
            working_unions.pop(solo.id, None)
            union_creation_seq.pop(solo.id, None)

        # Pass 3: Coalesce remaining compatible newly created 1-partner child unions
        # that share the same single parent.
        solo_groups: dict[UUID, list[Union]] = {}
        for uid, u in sorted(
            working_unions.items(),
            key=lambda item: union_creation_seq.get(item[0], 0),
        ):
            if (
                uid not in existing_unions_by_id
                and len(u.partnerIds) == 1
                and len(u.childIds) >= 1
            ):
                solo_groups.setdefault(u.partnerIds[0], []).append(u)

        for solo_group in solo_groups.values():
            if len(solo_group) < 2:
                continue
            kept_solos: list[Union] = []
            for incoming in solo_group:
                merged_idx = None
                for idx, kept in enumerate(kept_solos):
                    if not _values_compatible(kept.unionStatus, incoming.unionStatus):
                        continue
                    if not _values_compatible(kept.unionType, incoming.unionType):
                        continue
                    merged_idx = idx
                    break
                if merged_idx is None:
                    sorted_inc = _sort_union_children(incoming)
                    kept_solos.append(sorted_inc)
                    working_unions[sorted_inc.id] = sorted_inc
                    continue
                kept = kept_solos[merged_idx]
                merged_children = list(kept.childIds)
                for cid in incoming.childIds:
                    if cid not in merged_children:
                        merged_children.append(cid)
                inc_sib_hints = sibling_ordinal_hints.pop(incoming.id, None)
                if inc_sib_hints:
                    dest_hints = sibling_ordinal_hints.setdefault(kept.id, {})
                    for cid, h_val in inc_sib_hints.items():
                        if cid not in dest_hints or (dest_hints[cid][2] == 1 and h_val[2] != 1):
                            dest_hints[cid] = h_val
                merged = _sort_union_children(
                    kept.model_copy(
                        update={
                            "childIds": merged_children,
                            "unionStatus": _merge_union_status(
                                kept.unionStatus, incoming.unionStatus
                            ),
                            "unionType": _merge_union_type(kept.unionType, incoming.unionType),
                            "birthOrderKnown": kept.birthOrderKnown or incoming.birthOrderKnown,
                            "startDate": (
                                kept.startDate if kept.startDate is not None else incoming.startDate
                            ),
                            "endDate": (
                                kept.endDate if kept.endDate is not None else incoming.endDate
                            ),
                            "notes": kept.notes if kept.notes is not None else incoming.notes,
                        }
                    )
                )
                kept_solos[merged_idx] = merged
                working_unions[kept.id] = merged
                working_unions.pop(incoming.id, None)
                union_creation_seq.pop(incoming.id, None)

    def _link_siblings(
        anchor_sib_id: UUID,
        other_sib_id: UUID,
        *,
        seniority_of_other: Seniority,
        ordinal_mod: TamilOrdinalModifier | None = None,
        record_ordinal: bool = False,
    ) -> None:
        nonlocal next_sibling_ordinal_seq
        if anchor_sib_id == other_sib_id:
            return
        u_anchor = _find_parent_union(anchor_sib_id)
        u_other = _find_parent_union(other_sib_id)
        if u_anchor is not None and u_other is not None and u_anchor.id != u_other.id:
            raise AppError(
                "ERR_MULTIPLE_PARENT_UNIONS",
                "A person can appear as a child in at most one parent union in v1.",
                422,
            )
        parent_union = u_anchor if u_anchor is not None else u_other
        if parent_union is None:
            unknown_parent = Person(
                id=uuid4(),
                displayName=default_placeholder_name("unknown"),
                isPlaceholder=True,
                gender="unknown",
            )
            working_people[unknown_parent.id] = unknown_parent
            a_key = person_origin_key.get(anchor_sib_id, str(anchor_sib_id))
            o_key = person_origin_key.get(other_sib_id, str(other_sib_id))
            left_k, right_k = (a_key, o_key) if a_key <= o_key else (o_key, a_key)
            _assign_unique_origin_key(unknown_parent.id, f"ph:sib_parent:{left_k}+{right_k}")
            parent_union = Union(
                id=uuid4(),
                partnerIds=[unknown_parent.id],
                childIds=[anchor_sib_id],
                unionStatus="unknown",
            )
            _register_new_union(parent_union)

        child_ids = list(parent_union.childIds)
        if anchor_sib_id not in child_ids:
            child_ids.append(anchor_sib_id)

        birth_order_known = parent_union.birthOrderKnown
        if seniority_of_other == "elder":
            if other_sib_id in child_ids:
                child_ids.remove(other_sib_id)
            anchor_idx = child_ids.index(anchor_sib_id)
            child_ids.insert(anchor_idx, other_sib_id)
            birth_order_known = True
        elif seniority_of_other == "younger":
            if other_sib_id in child_ids:
                child_ids.remove(other_sib_id)
            anchor_idx = child_ids.index(anchor_sib_id)
            child_ids.insert(anchor_idx + 1, other_sib_id)
            birth_order_known = True
        else:
            if other_sib_id not in child_ids:
                child_ids.append(other_sib_id)

        if record_ordinal and seniority_of_other in ("elder", "younger"):
            ord_rank = _ORDINAL_RANK_MAP[ordinal_mod]
            u_map = sibling_ordinal_hints.setdefault(parent_union.id, {})
            existing_entry = u_map.get(other_sib_id)
            if existing_entry is None or existing_entry[2] == 1 or ord_rank != 1:
                next_sibling_ordinal_seq += 1
                u_map[other_sib_id] = (
                    anchor_sib_id,
                    seniority_of_other,
                    ord_rank,
                    next_sibling_ordinal_seq,
                )

        updated_union = parent_union.model_copy(
            update={"childIds": child_ids, "birthOrderKnown": birth_order_known}
        )
        working_unions[parent_union.id] = _sort_union_children(updated_union)

    def _resolve_or_create_up_bridge(curr_id: UUID, hop_gender: Gender) -> UUID:
        parent_union = _find_parent_union(curr_id)
        if parent_union is not None:
            if hop_gender in ("male", "female"):
                for pid in parent_union.partnerIds:
                    if working_people[pid].gender == hop_gender:
                        if working_people[pid].isPlaceholder and pid in existing_people_by_id:
                            reused_placeholder_ids.add(pid)
                        return pid
                for pid in parent_union.partnerIds:
                    p = working_people[pid]
                    if p.isPlaceholder and p.gender == "unknown":
                        new_name = (
                            default_placeholder_name(hop_gender)
                            if p.displayName == "Unknown Parent"
                            else p.displayName
                        )
                        working_people[pid] = p.model_copy(
                            update={"gender": hop_gender, "displayName": new_name}
                        )
                        if pid in existing_people_by_id:
                            reused_placeholder_ids.add(pid)
                        return pid
                if len(parent_union.partnerIds) >= 2 and any(
                    working_people[pid].gender == "unknown" for pid in parent_union.partnerIds
                ):
                    raise AppError(
                        "ERR_VALIDATION_FAILED",
                        (
                            "Cannot match paternal or maternal parent because an existing "
                            "parent's gender is unknown; set Father/Mother gender first."
                        ),
                        422,
                    )
            elif parent_union.partnerIds:
                pid = parent_union.partnerIds[0]
                if working_people[pid].isPlaceholder and pid in existing_people_by_id:
                    reused_placeholder_ids.add(pid)
                return pid

        new_parent = Person(
            id=uuid4(),
            displayName=default_placeholder_name(hop_gender),
            isPlaceholder=True,
            gender=hop_gender,
        )
        working_people[new_parent.id] = new_parent
        curr_origin = person_origin_key.get(curr_id, str(curr_id))
        _assign_unique_origin_key(new_parent.id, f"ph:up:{curr_origin}:{hop_gender}:unknown")
        _attach_parent(new_parent.id, curr_id)
        return new_parent.id

    def _resolve_or_create_spouse_bridge(curr_id: UUID, hop_gender: Gender) -> UUID:
        for union in sorted(working_unions.values(), key=lambda u: str(u.id)):
            if curr_id in union.partnerIds and len(union.partnerIds) == 2:
                other_id = (
                    union.partnerIds[1] if union.partnerIds[0] == curr_id else union.partnerIds[0]
                )
                other = working_people[other_id]
                if hop_gender == "unknown" or other.gender == hop_gender:
                    if other.isPlaceholder and other_id in existing_people_by_id:
                        reused_placeholder_ids.add(other_id)
                    return other_id
                if other.isPlaceholder and other.gender == "unknown":
                    working_people[other_id] = other.model_copy(
                        update={
                            "gender": hop_gender,
                            "displayName": _spouse_placeholder_name(hop_gender),
                        }
                    )
                    if other_id in existing_people_by_id:
                        reused_placeholder_ids.add(other_id)
                    return other_id

        new_spouse = Person(
            id=uuid4(),
            displayName=_spouse_placeholder_name(hop_gender),
            isPlaceholder=True,
            gender=hop_gender,
        )
        working_people[new_spouse.id] = new_spouse
        curr_origin = person_origin_key.get(curr_id, str(curr_id))
        _assign_unique_origin_key(new_spouse.id, f"ph:spouse:{curr_origin}:{hop_gender}:unknown")
        _link_spouses(curr_id, new_spouse.id)
        return new_spouse.id

    def _resolve_or_create_sibling_bridge(
        curr_id: UUID,
        hop_gender: Gender,
        hop_seniority: Seniority,
        *,
        ordinal_mod: TamilOrdinalModifier | None = None,
    ) -> UUID:
        parent_union = _find_parent_union(curr_id)
        desired_rank = _ORDINAL_RANK_MAP[ordinal_mod]
        if parent_union is not None:
            u_sib_hints = sibling_ordinal_hints.get(parent_union.id, {})
            for cid in parent_union.childIds:
                if cid == curr_id:
                    continue
                sib = working_people[cid]
                if not sib.isPlaceholder:
                    continue
                if hop_gender in ("male", "female") and sib.gender not in (hop_gender, "unknown"):
                    continue
                if hop_seniority in ("elder", "younger") and parent_union.birthOrderKnown:
                    curr_idx = parent_union.childIds.index(curr_id)
                    sib_idx = parent_union.childIds.index(cid)
                    if hop_seniority == "elder" and sib_idx > curr_idx:
                        continue
                    if hop_seniority == "younger" and sib_idx < curr_idx:
                        continue
                existing_ord = u_sib_hints.get(cid)
                if (
                    existing_ord is not None
                    and hop_seniority in ("elder", "younger")
                    and existing_ord[2] != desired_rank
                ):
                    continue
                if hop_gender in ("male", "female") and sib.gender == "unknown":
                    working_people[cid] = sib.model_copy(update={"gender": hop_gender})
                if cid in existing_people_by_id:
                    reused_placeholder_ids.add(cid)
                if hop_seniority in ("elder", "younger"):
                    _link_siblings(
                        curr_id,
                        cid,
                        seniority_of_other=hop_seniority,
                        ordinal_mod=ordinal_mod,
                        record_ordinal=True,
                    )
                return cid

        new_sib = Person(
            id=uuid4(),
            displayName="Unknown Sibling",
            isPlaceholder=True,
            gender=hop_gender,
        )
        working_people[new_sib.id] = new_sib
        curr_origin = person_origin_key.get(curr_id, str(curr_id))
        _assign_unique_origin_key(
            new_sib.id, f"ph:sibling:{curr_origin}:{hop_gender}:{hop_seniority}"
        )
        _link_siblings(
            curr_id,
            new_sib.id,
            seniority_of_other=hop_seniority,
            ordinal_mod=ordinal_mod,
            record_ordinal=(hop_seniority in ("elder", "younger")),
        )
        return new_sib.id

    def _resolve_or_create_down_bridge(curr_id: UUID, hop_gender: Gender) -> UUID:
        for union in sorted(working_unions.values(), key=lambda u: str(u.id)):
            if curr_id not in union.partnerIds:
                continue
            for cid in union.childIds:
                child = working_people[cid]
                if not child.isPlaceholder:
                    continue
                if hop_gender in ("male", "female") and child.gender not in (
                    hop_gender,
                    "unknown",
                ):
                    continue
                if hop_gender in ("male", "female") and child.gender == "unknown":
                    working_people[cid] = child.model_copy(
                        update={
                            "gender": hop_gender,
                            "displayName": _child_placeholder_name(hop_gender),
                        }
                    )
                if cid in existing_people_by_id:
                    reused_placeholder_ids.add(cid)
                return cid

        new_child = Person(
            id=uuid4(),
            displayName=_child_placeholder_name(hop_gender),
            isPlaceholder=True,
            gender=hop_gender,
        )
        working_people[new_child.id] = new_child
        curr_origin = person_origin_key.get(curr_id, str(curr_id))
        _assign_unique_origin_key(new_child.id, f"ph:down:{curr_origin}:{hop_gender}:unknown")
        _attach_parent(curr_id, new_child.id)
        return new_child.id

    dependent_skipped_claim_ids: set[str] = {
        c.claimId
        for c in extraction.claims
        if c.subjectRef in skipped_person_set or c.objectRef in skipped_person_set
    }
    effective_skipped_claims: set[str] = set(resolutions.skippedClaimIds) | (
        dependent_skipped_claim_ids
    )

    # Orphaned intermediate placeholder cascade (fixed-point loop):
    # prune unlinked bridge placeholders when all downstream claims are skipped.
    unlinked_placeholders = [
        ext
        for ext in extracted_by_id.values()
        if ext.isPlaceholderHint and ext.tempId not in resolutions.entityLinks
    ]
    cascade_changed = True
    while cascade_changed:
        cascade_changed = False
        for ext in unlinked_placeholders:
            bridge_claims = [
                c
                for c in extraction.claims
                if c.claimKind == "kinship_term" and c.subjectRef == ext.tempId
            ]
            if not bridge_claims:
                continue
            bridge_claim_ids = {c.claimId for c in bridge_claims}
            downstream_claims = [
                c
                for c in extraction.claims
                if c.claimId not in bridge_claim_ids
                and (c.subjectRef == ext.tempId or c.objectRef == ext.tempId)
            ]
            if downstream_claims and all(
                c.claimId in effective_skipped_claims for c in downstream_claims
            ):
                for bc in bridge_claims:
                    if bc.claimId not in effective_skipped_claims:
                        effective_skipped_claims.add(bc.claimId)
                        cascade_changed = True
            elif downstream_claims and all(
                bc.claimId in effective_skipped_claims for bc in bridge_claims
            ):
                for dc in downstream_claims:
                    if dc.claimId not in effective_skipped_claims:
                        effective_skipped_claims.add(dc.claimId)
                        cascade_changed = True

    # Identify unlinked placeholder nodes whose kinship_term claims were ALL skipped.
    kinship_claims_by_placeholder: dict[str, list[str]] = {}
    for c in extraction.claims:
        if c.claimKind != "kinship_term":
            continue
        for ref in (c.subjectRef, c.objectRef):
            if ref == "ANCHOR" or ref in resolutions.entityLinks:
                continue
            ext_ref = extracted_by_id.get(ref)
            if ext_ref is not None and ext_ref.isPlaceholderHint:
                kinship_claims_by_placeholder.setdefault(ref, []).append(c.claimId)
    skipped_placeholder_ids: set[str] = {
        tid
        for tid, cids in kinship_claims_by_placeholder.items()
        if all(cid in effective_skipped_claims for cid in cids)
    }

    referenced_temp_ids: set[str] = set()
    for claim in extraction.claims:
        if claim.subjectRef != "ANCHOR":
            referenced_temp_ids.add(claim.subjectRef)
        if claim.objectRef != "ANCHOR":
            referenced_temp_ids.add(claim.objectRef)

        chosen_candidate: KinshipPatternCandidate | None = None
        if claim.claimKind == "kinship_term":
            term = claim.relationTerm or ""
            norm_term = normalize_relation_term(term)
            subject_gender = _effective_gender_for_ref(claim.subjectRef)
            if norm_term not in REVERSE_KINSHIP_LEXICON:
                if claim.claimId in effective_skipped_claims:
                    continue
                advisory = (
                    KINSHIP_PATTERN_BY_KEY.get(claim.patternKey)
                    if claim.patternKey is not None
                    else None
                )
                if advisory is not None:
                    gender_ok = (
                        subject_gender not in ("male", "female")
                        or advisory.targetGender == subject_gender
                    )
                    side_ok = claim.sideHint == "unknown" or advisory.side == claim.sideHint
                    if gender_ok and side_ok:
                        chosen_candidate = advisory
                    else:
                        quarantined_claims.append(
                            QuarantinedClaimItem(
                                claimId=claim.claimId,
                                reasonCode="WARN_CLAIM_QUARANTINED",
                                reason=(
                                    "Advisory patternKey conflicts with extracted person "
                                    "attributes."
                                ),
                                warningCode="WARN_CLAIM_QUARANTINED",
                            )
                        )
                        quarantine_warnings.append(
                            WarningItem(
                                code="WARN_CLAIM_QUARANTINED",
                                message=(
                                    "Claim could not be applied due to conflicting relationship "
                                    "hints."
                                ),
                            )
                        )
                        continue
                else:
                    quarantined_claims.append(
                        QuarantinedClaimItem(
                            claimId=claim.claimId,
                            reasonCode="WARN_UNMAPPED_KINSHIP_TERM",
                            reason="Kinship term is not in the supported vocabulary.",
                            warningCode="WARN_UNMAPPED_KINSHIP_TERM",
                        )
                    )
                    quarantine_warnings.append(
                        WarningItem(
                            code="WARN_UNMAPPED_KINSHIP_TERM",
                            message="A kinship term could not be mapped to a known tree pattern.",
                        )
                    )
                    continue
            else:
                candidates = lookup_relation_term(
                    term,
                    side_hint=claim.sideHint,
                    seniority_hint=claim.seniorityHint,
                    target_gender=subject_gender,
                )
                if not candidates and claim.sideHint != "unknown":
                    candidates = lookup_relation_term(
                        term,
                        side_hint="unknown",
                        seniority_hint=claim.seniorityHint,
                        target_gender=subject_gender,
                    )

                if not candidates:
                    if claim.claimId in effective_skipped_claims:
                        continue
                    quarantined_claims.append(
                        QuarantinedClaimItem(
                            claimId=claim.claimId,
                            reasonCode="WARN_CLAIM_QUARANTINED",
                            reason="Kinship term conflicts with extracted person attributes.",
                            warningCode="WARN_CLAIM_QUARANTINED",
                        )
                    )
                    quarantine_warnings.append(
                        WarningItem(
                            code="WARN_CLAIM_QUARANTINED",
                            message=(
                                "Claim could not be applied due to conflicting relationship hints."
                            ),
                        )
                    )
                    continue

                if len(candidates) > 1:
                    valid_keys = {c.patternKey for c in candidates}
                    raw_selected = resolutions.termChoices.get(claim.claimId)
                    selected_key = raw_selected if raw_selected in valid_keys else None
                    is_skipped = claim.claimId in effective_skipped_claims
                    resolved = is_skipped or (selected_key is not None)
                    ambiguities.append(
                        AmbiguityItem(
                            claimId=claim.claimId,
                            relationTerm=term,
                            subjectRef=claim.subjectRef,
                            subjectName=_display_name_for_ref(claim.subjectRef),
                            objectRef=claim.objectRef,
                            objectName=_display_name_for_ref(claim.objectRef),
                            candidates=[
                                AmbiguityCandidate(
                                    patternKey=c.patternKey,
                                    englishLabel=c.englishLabel,
                                    taLabel=c.taLabel,
                                    side=c.side,
                                    seniority=c.seniority,
                                    targetGender=c.targetGender,
                                )
                                for c in candidates
                            ],
                            selectedPatternKey=selected_key,
                            isSkipped=is_skipped,
                            resolved=resolved,
                        )
                    )
                    if not resolved:
                        unresolved_ambiguity_count += 1
                        continue
                    if is_skipped:
                        continue
                    assert selected_key is not None
                    chosen_candidate = next(c for c in candidates if c.patternKey == selected_key)
                else:
                    if claim.claimId in effective_skipped_claims:
                        continue
                    chosen_candidate = candidates[0]
        else:
            if claim.claimId in effective_skipped_claims:
                continue
            if (
                claim.subjectRef in skipped_placeholder_ids
                or claim.objectRef in skipped_placeholder_ids
            ):
                continue

        # Pre-claim snapshot boundary for lazy materialization + quarantine rollback
        snap_people = {k: v.model_copy(deep=True) for k, v in working_people.items()}
        snap_unions = {k: v.model_copy(deep=True) for k, v in working_unions.items()}
        snap_materialized = dict(materialized_by_temp_id)
        snap_anchor_speaker = anchor_speaker_id
        snap_reused = set(reused_placeholder_ids)
        snap_temp_map = dict(temp_id_for_person_id)
        snap_origin_key = dict(person_origin_key)
        snap_union_seq = dict(union_creation_seq)
        snap_next_union_seq = next_union_seq
        snap_child_order = dict(child_order_hints)
        snap_child_ordinal_mod = dict(child_ordinal_mod_hints)
        snap_sibling_ordinal = {uid: dict(m) for uid, m in sibling_ordinal_hints.items()}
        snap_next_sib_ord_seq = next_sibling_ordinal_seq
        snap_overwrites_len = len(field_overwrites)
        snap_overwrite_warns_len = len(overwrite_warnings)
        snap_scalar_warns_len = len(scalar_warnings)

        try:
            object_id = _materialize_ref(claim.objectRef)
            subject_id = _materialize_ref(claim.subjectRef)

            if subject_id == object_id:
                raise AppError(
                    "ERR_VALIDATION_FAILED",
                    "Claim cannot link a person to themselves.",
                    422,
                )

            if claim.claimKind == "direct":
                if claim.directRelation == "parent_of":
                    _attach_parent(
                        subject_id,
                        object_id,
                        union_status=claim.unionStatus,
                        union_type=claim.unionType,
                        birth_order_index=claim.birthOrderIndex,
                        child_seniority=claim.seniorityHint,
                    )
                elif claim.directRelation == "spouse_of":
                    _link_spouses(
                        subject_id,
                        object_id,
                        union_status=claim.unionStatus,
                        union_type=claim.unionType,
                    )
                elif claim.directRelation == "sibling_of":
                    _link_siblings(
                        object_id,
                        subject_id,
                        seniority_of_other=claim.seniorityHint,
                    )
            else:
                assert chosen_candidate is not None
                subj_person = working_people[subject_id]
                if (
                    subj_person.gender == "unknown"
                    and chosen_candidate.targetGender in ("male", "female")
                    and claim.subjectRef not in explicit_gender_override_temp_ids
                ):
                    working_people[subject_id] = subj_person.model_copy(
                        update={"gender": chosen_candidate.targetGender}
                    )

                eff_kinship_union_type = claim.unionType
                norm_kinship = normalize_relation_term(claim.relationTerm or "")
                claim_ordinal_mod = _extract_claim_ordinal_mod(claim)
                curr_id = object_id
                hops = chosen_candidate.hops
                for idx, (edge_type, hop_gender, hop_seniority) in enumerate(hops):
                    is_last = idx == len(hops) - 1
                    if is_last:
                        if edge_type == "up":
                            _attach_parent(
                                subject_id,
                                curr_id,
                                union_status=claim.unionStatus,
                                union_type=eff_kinship_union_type,
                            )
                        elif edge_type == "down":
                            _attach_parent(
                                curr_id,
                                subject_id,
                                union_status=claim.unionStatus,
                                union_type=eff_kinship_union_type,
                                birth_order_index=claim.birthOrderIndex,
                                child_seniority=claim.seniorityHint,
                                child_ordinal_mod=claim_ordinal_mod,
                            )
                        elif edge_type == "spouse":
                            spouse_u_type = (
                                "marriage"
                                if eff_kinship_union_type == "unknown"
                                and norm_kinship in ("husband", "kanavar", "wife", "manaivi")
                                else eff_kinship_union_type
                            )
                            _link_spouses(
                                curr_id,
                                subject_id,
                                union_status=claim.unionStatus,
                                union_type=spouse_u_type,
                            )
                        elif edge_type == "sibling":
                            eff_sen: Seniority = (
                                hop_seniority
                                if hop_seniority != "unknown"
                                else claim.seniorityHint
                            )
                            _link_siblings(
                                curr_id,
                                subject_id,
                                seniority_of_other=eff_sen,
                                ordinal_mod=claim_ordinal_mod,
                                record_ordinal=(eff_sen in ("elder", "younger")),
                            )
                        curr_id = subject_id
                    else:
                        if edge_type == "up":
                            curr_id = _resolve_or_create_up_bridge(curr_id, hop_gender)
                        elif edge_type == "spouse":
                            curr_id = _resolve_or_create_spouse_bridge(curr_id, hop_gender)
                        elif edge_type == "sibling":
                            curr_id = _resolve_or_create_sibling_bridge(
                                curr_id,
                                hop_gender,
                                hop_seniority,
                                ordinal_mod=claim_ordinal_mod,
                            )
                        elif edge_type == "down":
                            curr_id = _resolve_or_create_down_bridge(curr_id, hop_gender)

            _coalesce_compatible_unions()
            candidate_graph = FamilyGraph(
                schemaVersion=1,
                people=list(working_people.values()),
                unions=list(working_unions.values()),
            )
            normalized_graph, _, _ = normalize_and_prune_unions(candidate_graph)
            validate_graph(normalized_graph)
        except AppError as exc:
            working_people = snap_people
            working_unions = snap_unions
            materialized_by_temp_id = snap_materialized
            anchor_speaker_id = snap_anchor_speaker
            reused_placeholder_ids = snap_reused
            temp_id_for_person_id = snap_temp_map
            person_origin_key = snap_origin_key
            union_creation_seq = snap_union_seq
            next_union_seq = snap_next_union_seq
            child_order_hints = snap_child_order
            child_ordinal_mod_hints = snap_child_ordinal_mod
            sibling_ordinal_hints = snap_sibling_ordinal
            next_sibling_ordinal_seq = snap_next_sib_ord_seq
            del field_overwrites[snap_overwrites_len:]
            del overwrite_warnings[snap_overwrite_warns_len:]
            del scalar_warnings[snap_scalar_warns_len:]

            quarantined_claims.append(
                QuarantinedClaimItem(
                    claimId=claim.claimId,
                    reasonCode=exc.code,
                    reason=exc.message,
                    warningCode="WARN_CLAIM_QUARANTINED",
                )
            )
            quarantine_warnings.append(
                WarningItem(
                    code="WARN_CLAIM_QUARANTINED",
                    message=(
                        "Claim was quarantined because it violated family tree integrity rules."
                    ),
                )
            )

    # Materialize standalone unclaimed people (0 claims), or explicitly linked people
    for ext in extracted_by_id.values():
        if ext.tempId in skipped_person_set:
            continue
        if ext.tempId in referenced_temp_ids:
            continue
        if ext.isPlaceholderHint and ext.tempId not in resolutions.entityLinks:
            continue
        _materialize_extracted_person(ext)

    _coalesce_compatible_unions(absorb_solo_into_existing=True)

    union_key_by_id: dict[UUID, str] = {}
    new_unions_by_base_key: dict[str, list[Union]] = {}
    for union in working_unions.values():
        if union.id in existing_unions_by_id:
            union_key_by_id[union.id] = f"existing:{union.id}"
        else:
            partner_origins = sorted(
                person_origin_key.get(pid, f"uid:{pid}") for pid in union.partnerIds
            )
            base_key = f"new:{'+'.join(partner_origins)}"
            new_unions_by_base_key.setdefault(base_key, []).append(union)

    for base_key, u_list in new_unions_by_base_key.items():
        if len(u_list) == 1:
            union_key_by_id[u_list[0].id] = base_key
        else:
            u_list.sort(
                key=lambda u: (
                    u.unionStatus,
                    u.unionType,
                    tuple(
                        sorted(person_origin_key.get(cid, f"uid:{cid}") for cid in u.childIds)
                    ),
                    union_creation_seq.get(u.id, 0),
                )
            )
            for idx, u in enumerate(u_list, start=1):
                union_key_by_id[u.id] = f"{base_key}:{idx}"

    for uid, union in list(working_unions.items()):
        u_key = union_key_by_id.get(uid)
        if u_key is None:
            continue
        union_ov = resolutions.unionOverrides.get(u_key)
        if union_ov is None:
            continue
        updates = {}
        if union_ov.unionType is not None:
            updates["unionType"] = union_ov.unionType
        if union_ov.unionStatus is not None:
            updates["unionStatus"] = union_ov.unionStatus
        if updates:
            working_unions[uid] = union.model_copy(update=updates)

    final_candidate = FamilyGraph(
        schemaVersion=1,
        people=list(working_people.values()),
        unions=list(working_unions.values()),
    )
    final_graph, pruned_ids, prune_warnings = normalize_and_prune_unions(final_candidate)
    final_graph = canonicalize_graph(final_graph)
    validate_graph(final_graph)

    final_people_by_id = {p.id: p for p in final_graph.people}

    proposed_people: list[ProposedPersonSummary] = []
    new_people_count = 0
    updated_people_count = 0
    reused_placeholder_count = 0
    created_person_ids: list[UUID] = []
    updated_person_ids: list[UUID] = []

    for person in final_graph.people:
        old_person = existing_people_by_id.get(person.id)
        if old_person is None:
            new_people_count += 1
            created_person_ids.append(person.id)
            proposed_people.append(
                ProposedPersonSummary(
                    tempId=temp_id_for_person_id.get(person.id),
                    personId=person.id,
                    displayName=person.displayName,
                    gender=person.gender,
                    isLiving=person.isLiving,
                    isPlaceholder=person.isPlaceholder,
                    action="create",
                )
            )
        elif person.id in reused_placeholder_ids or (
            old_person.isPlaceholder and not person.isPlaceholder
        ):
            reused_placeholder_count += 1
            updated_person_ids.append(person.id)
            proposed_people.append(
                ProposedPersonSummary(
                    tempId=temp_id_for_person_id.get(person.id),
                    personId=person.id,
                    displayName=person.displayName,
                    gender=person.gender,
                    isLiving=person.isLiving,
                    isPlaceholder=person.isPlaceholder,
                    action="reuse_placeholder",
                )
            )
        elif person != old_person:
            updated_people_count += 1
            updated_person_ids.append(person.id)
            proposed_people.append(
                ProposedPersonSummary(
                    tempId=temp_id_for_person_id.get(person.id),
                    personId=person.id,
                    displayName=person.displayName,
                    gender=person.gender,
                    isLiving=person.isLiving,
                    isPlaceholder=person.isPlaceholder,
                    action="update",
                )
            )
        elif person.id == anchor_bound_id:
            proposed_people.append(
                ProposedPersonSummary(
                    tempId=temp_id_for_person_id.get(person.id),
                    personId=person.id,
                    displayName=person.displayName,
                    gender=person.gender,
                    isLiving=person.isLiving,
                    isPlaceholder=person.isPlaceholder,
                    action="anchor",
                )
            )

    proposed_unions: list[ProposedUnionSummary] = []
    new_unions_count = 0
    updated_unions_count = 0
    created_union_ids: list[UUID] = []
    updated_union_ids: list[UUID] = []

    for union in final_graph.unions:
        old_union = existing_unions_by_id.get(union.id)
        action: Literal["create", "update"] | None = None
        if old_union is None:
            new_unions_count += 1
            created_union_ids.append(union.id)
            action = "create"
        elif union != old_union:
            updated_unions_count += 1
            updated_union_ids.append(union.id)
            action = "update"

        if action is not None:
            proposed_unions.append(
                ProposedUnionSummary(
                    unionId=union.id,
                    unionKey=union_key_by_id.get(union.id, f"existing:{union.id}"),
                    partnerIds=list(union.partnerIds),
                    partnerNames=[final_people_by_id[pid].displayName for pid in union.partnerIds],
                    childIds=list(union.childIds),
                    childNames=[final_people_by_id[cid].displayName for cid in union.childIds],
                    unionType=union.unionType,
                    unionStatus=union.unionStatus,
                    birthOrderKnown=union.birthOrderKnown,
                    action=action,
                )
            )

    all_warnings: list[WarningItem] = [
        *compute_warnings(final_graph),
        *prune_warnings,
        *fuzzy_warnings,
        *overwrite_warnings,
        *scalar_warnings,
        *quarantine_warnings,
    ]

    proposal = ProposalResponse(
        baseSnapshotId=base_snapshot_id,
        extraction=extraction,
        anchorPersonId=anchor_bound_id,
        ambiguities=ambiguities,
        unresolvedAmbiguityCount=unresolved_ambiguity_count,
        fuzzyMatches=fuzzy_matches,
        initialConflicts=initial_conflicts,
        fieldOverwrites=field_overwrites,
        quarantinedClaims=quarantined_claims,
        warnings=all_warnings,
        diff=ProposalDiffSummary(
            newPeopleCount=new_people_count,
            updatedPeopleCount=updated_people_count,
            reusedPlaceholderCount=reused_placeholder_count,
            newUnionsCount=new_unions_count,
            updatedUnionsCount=updated_unions_count,
            people=proposed_people,
            unions=proposed_unions,
        ),
        proposedGraph=final_graph,
        metrics=None,
    )

    affected = AffectedEntities(
        createdPersonId=created_person_ids[0] if len(created_person_ids) == 1 else None,
        createdUnionId=created_union_ids[0] if len(created_union_ids) == 1 else None,
        updatedPersonIds=updated_person_ids,
        updatedUnionIds=updated_union_ids,
        prunedUnionIds=pruned_ids,
    )
    mutation_result = MutationResult(
        graph=final_graph,
        warnings=all_warnings,
        affected=affected,
    )
    return proposal, mutation_result


def compile_ingestion_proposal(
    graph: FamilyGraph,
    extraction: Stage1Extraction,
    resolutions: UserResolutions | None = None,
    *,
    base_snapshot_id: int = 0,
) -> ProposalResponse:
    proposal, _ = _compile_internal(
        graph,
        extraction,
        resolutions if resolutions is not None else UserResolutions(),
        base_snapshot_id=base_snapshot_id,
    )
    return proposal


def compile_for_apply(
    graph: FamilyGraph,
    extraction: Stage1Extraction,
    resolutions: UserResolutions | None = None,
    *,
    base_snapshot_id: int = 0,
) -> tuple[ProposalResponse, MutationResult]:
    return _compile_internal(
        graph,
        extraction,
        resolutions if resolutions is not None else UserResolutions(),
        base_snapshot_id=base_snapshot_id,
    )
