from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from familytree.models import (
    EdgeType,
    Gender,
    KinshipHop,
    KinshipPath,
    KinshipPathSummary,
    LanguagePack,
    ResolvedKinshipLabel,
    Seniority,
)

SideHint = Literal["paternal", "maternal", "affinal", "direct", "unknown"]
QuerySideHint = Literal["paternal", "maternal", "unknown"]
TamilOrdinalModifier = Literal["periya", "nadu", "chinna", "kadaisi"]

_TAMIL_ORDINAL_PREFIX_MAP: dict[str, TamilOrdinalModifier] = {
    "periya": "periya",
    "elder": "periya",
    "eldest": "periya",
    "oldest": "periya",
    "nadu": "nadu",
    "middle": "nadu",
    "chinna": "chinna",
    "younger": "chinna",
    "kadaisi": "kadaisi",
    "youngest": "kadaisi",
}


class PrescannedKinshipMatch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    surfacePhrase: str
    normalizedTerm: str
    patternKeys: tuple[str, ...]


class KinshipPatternCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    patternKey: str
    englishLabel: str
    taLabel: str
    side: SideHint
    seniority: Seniority
    targetGender: Gender
    hops: tuple[tuple[EdgeType, Gender, Seniority], ...]


def normalize_relation_term(raw: str) -> str:
    cleaned = raw.replace("’", "'").replace("‘", "'")
    return re.sub(r"[\s_-]+", " ", cleaned).strip().lower()


def _is_binary_gender(gender: Gender) -> bool:
    return gender in ("male", "female")


def _make_canonical(
    *,
    pack: LanguagePack,
    romanized: str,
    tamil_script: str,
    en_primary: str,
    english_gloss: str,
    hop_count: int,
    is_consanguineal: bool,
) -> ResolvedKinshipLabel:
    if pack == "ta-IN":
        return ResolvedKinshipLabel(
            primaryLabel=f"{romanized} / {tamil_script}",
            romanized=romanized,
            tamilScript=tamil_script,
            englishGloss=english_gloss,
            hopCount=hop_count,
            isConsanguineal=is_consanguineal,
            fallbackApplied=False,
        )
    return ResolvedKinshipLabel(
        primaryLabel=en_primary,
        romanized=None,
        tamilScript=None,
        englishGloss=english_gloss,
        hopCount=hop_count,
        isConsanguineal=is_consanguineal,
        fallbackApplied=False,
    )


def _make_fallback(
    *,
    primary_label: str,
    english_gloss: str,
    hop_count: int,
    is_consanguineal: bool,
) -> ResolvedKinshipLabel:
    return ResolvedKinshipLabel(
        primaryLabel=primary_label,
        romanized=None,
        tamilScript=None,
        englishGloss=english_gloss,
        hopCount=hop_count,
        isConsanguineal=is_consanguineal,
        fallbackApplied=True,
    )


def _hop_possessive_word(hop: KinshipHop) -> str:
    if hop.edgeType == "up":
        if hop.targetGender == "male":
            return "Father"
        if hop.targetGender == "female":
            return "Mother"
        return "Parent"
    if hop.edgeType == "down":
        if hop.targetGender == "male":
            return "Son"
        if hop.targetGender == "female":
            return "Daughter"
        return "Child"
    if hop.edgeType == "spouse":
        if hop.targetGender == "male":
            return "Husband"
        if hop.targetGender == "female":
            return "Wife"
        return "Spouse"
    # sibling
    half_prefix = "Half-" if hop.siblingKind == "half" else ""
    sen_prefix = (
        "Elder "
        if hop.seniority == "elder"
        else ("Younger " if hop.seniority == "younger" else "")
    )
    if hop.targetGender == "male":
        role = "Brother"
    elif hop.targetGender == "female":
        role = "Sister"
    else:
        role = "Sibling"
    return f"{half_prefix}{sen_prefix}{role}"


def _build_stepped_oov_label(hops: list[KinshipHop]) -> str:
    if not hops:
        return "Self"
    chain = "'s ".join(_hop_possessive_word(h) for h in hops)
    edge_sig = tuple(h.edgeType for h in hops)
    last_gender = hops[-1].targetGender

    if edge_sig == ("up", "spouse"):
        if last_gender == "male":
            return f"{chain} (Step-Father)"
        if last_gender == "female":
            return f"{chain} (Step-Mother)"
        return f"{chain} (Step-Parent)"

    if edge_sig == ("spouse", "down"):
        if last_gender == "male":
            return f"{chain} (Step-Son)"
        if last_gender == "female":
            return f"{chain} (Step-Daughter)"
        return f"{chain} (Step-Child)"

    if len(hops) >= 3 and all(et == "up" for et in edge_sig):
        greats = "Great-" * (len(hops) - 2)
        base = (
            "Grandfather"
            if last_gender == "male"
            else ("Grandmother" if last_gender == "female" else "Grandparent")
        )
        return f"{chain} ({greats}{base})"

    if len(hops) >= 3 and all(et == "down" for et in edge_sig):
        greats = "Great-" * (len(hops) - 2)
        base = (
            "Grandson"
            if last_gender == "male"
            else ("Granddaughter" if last_gender == "female" else "Grandchild")
        )
        return f"{chain} ({greats}{base})"

    if edge_sig == ("up", "up", "sibling"):
        if last_gender == "male":
            return f"{chain} (Great-Uncle)"
        if last_gender == "female":
            return f"{chain} (Great-Aunt)"

    if edge_sig == ("sibling", "down", "down"):
        if last_gender == "male":
            return f"{chain} (Great-Nephew)"
        if last_gender == "female":
            return f"{chain} (Great-Niece)"

    return chain


def _format_gender_neutral_category(hops: list[KinshipHop]) -> str:
    edge_sig = tuple(h.edgeType for h in hops)
    if edge_sig == ("up",):
        return "Parent"
    if edge_sig == ("down",):
        return "Child"
    if edge_sig == ("spouse",):
        return "Spouse"
    if edge_sig == ("sibling",):
        h0 = hops[0]
        half_prefix = "Half-" if h0.siblingKind == "half" else ""
        if h0.seniority == "elder":
            return f"{half_prefix}Elder Sibling"
        if h0.seniority == "younger":
            return f"{half_prefix}Younger Sibling"
        return f"{half_prefix}Sibling"
    if edge_sig == ("up", "sibling"):
        h1 = hops[1]
        if h1.seniority == "elder":
            return "Parent's Elder Sibling"
        if h1.seniority == "younger":
            return "Parent's Younger Sibling"
        return "Parent's Sibling"
    if edge_sig == ("up", "up"):
        return "Grandparent"
    if edge_sig == ("down", "down"):
        return "Grandchild"
    if edge_sig == ("spouse", "up"):
        return "Parent-in-Law"
    if edge_sig == ("down", "spouse"):
        return "Child-in-Law"
    if edge_sig == ("spouse", "sibling"):
        return "Spouse's Sibling"
    if edge_sig == ("sibling", "spouse"):
        return "Sibling's Spouse"
    if edge_sig == ("sibling", "down"):
        return "Sibling's Child"
    return _build_stepped_oov_label(hops)


def format_kinship_path(
    path: KinshipPath,
    pack: LanguagePack = "ta-IN",
) -> ResolvedKinshipLabel:
    hops = path.hops
    n = len(hops)
    hop_count = path.hopCount
    is_consang = path.isConsanguineal

    if n == 0:
        return _make_fallback(
            primary_label="Self",
            english_gloss="Self",
            hop_count=hop_count,
            is_consanguineal=is_consang,
        )

    # Gender-neutral fallback whenever any hop target has non_binary/unknown gender
    if any(not _is_binary_gender(h.targetGender) for h in hops):
        edge_sig = tuple(h.edgeType for h in hops)
        if edge_sig == ("up", "up", "up"):
            chain = "'s ".join(_hop_possessive_word(h) for h in hops)
            return _make_fallback(
                primary_label="Great-Grandparent",
                english_gloss=chain,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )
        if edge_sig == ("down", "down", "down"):
            chain = "'s ".join(_hop_possessive_word(h) for h in hops)
            return _make_fallback(
                primary_label="Great-Grandchild",
                english_gloss=chain,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )
        neutral = _format_gender_neutral_category(hops)
        return _make_fallback(
            primary_label=neutral,
            english_gloss=neutral,
            hop_count=hop_count,
            is_consanguineal=is_consang,
        )

    # 1-hop rules (#1..#10)
    if n == 1:
        h0 = hops[0]
        if h0.edgeType == "up":
            if h0.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Appa",
                    tamil_script="அப்பா",
                    en_primary="Father",
                    english_gloss="Father",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_canonical(
                pack=pack,
                romanized="Amma",
                tamil_script="அம்மா",
                en_primary="Mother",
                english_gloss="Mother",
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        if h0.edgeType == "spouse":
            if h0.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Kanavar",
                    tamil_script="கணவர்",
                    en_primary="Husband",
                    english_gloss="Husband",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_canonical(
                pack=pack,
                romanized="Manaivi",
                tamil_script="மனைவி",
                en_primary="Wife",
                english_gloss="Wife",
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        if h0.edgeType == "down":
            if h0.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Magan",
                    tamil_script="மகன்",
                    en_primary="Son",
                    english_gloss="Son",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_canonical(
                pack=pack,
                romanized="Magal",
                tamil_script="மகள்",
                en_primary="Daughter",
                english_gloss="Daughter",
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # sibling
        half_prefix = "Half-" if h0.siblingKind == "half" else ""
        if h0.targetGender == "male":
            if h0.seniority == "elder":
                gloss = f"{half_prefix}Elder Brother"
                return _make_canonical(
                    pack=pack,
                    romanized="Anna",
                    tamil_script="அண்ணன்",
                    en_primary=gloss,
                    english_gloss=gloss,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            if h0.seniority == "younger":
                gloss = f"{half_prefix}Younger Brother"
                return _make_canonical(
                    pack=pack,
                    romanized="Thambi",
                    tamil_script="தம்பி",
                    en_primary=gloss,
                    english_gloss=gloss,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            gloss = f"{half_prefix}Brother"
            return _make_fallback(
                primary_label=f"{gloss} (Anna / Thambi)" if pack == "ta-IN" else gloss,
                english_gloss=gloss,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # female sibling
        if h0.seniority == "elder":
            gloss = f"{half_prefix}Elder Sister"
            return _make_canonical(
                pack=pack,
                romanized="Akka",
                tamil_script="அக்கா",
                en_primary=gloss,
                english_gloss=gloss,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )
        if h0.seniority == "younger":
            gloss = f"{half_prefix}Younger Sister"
            return _make_canonical(
                pack=pack,
                romanized="Thangai",
                tamil_script="தங்கை",
                en_primary=gloss,
                english_gloss=gloss,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )
        gloss = f"{half_prefix}Sister"
        return _make_fallback(
            primary_label=f"{gloss} (Akka / Thangai)" if pack == "ta-IN" else gloss,
            english_gloss=gloss,
            hop_count=hop_count,
            is_consanguineal=is_consang,
        )

    # 2-hop rules
    if n == 2:
        h0, h1 = hops[0], hops[1]
        e0, e1 = h0.edgeType, h1.edgeType

        # #11-#16 Gen +1 Parallel & Cross (2-hop)
        if (e0, e1) == ("up", "sibling"):
            if h0.targetGender == "male" and h1.targetGender == "male":
                if h1.seniority == "elder":
                    return _make_canonical(
                        pack=pack,
                        romanized="Periyappa",
                        tamil_script="பெரியப்பா",
                        en_primary="Father's Elder Brother",
                        english_gloss="Father's Elder Brother",
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                if h1.seniority == "younger":
                    return _make_canonical(
                        pack=pack,
                        romanized="Chithappa",
                        tamil_script="சித்தப்பா",
                        en_primary="Father's Younger Brother",
                        english_gloss="Father's Younger Brother",
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                return _make_fallback(
                    primary_label=(
                        "Father's Brother (Periyappa / Chithappa)"
                        if pack == "ta-IN"
                        else "Father's Brother"
                    ),
                    english_gloss="Father's Brother",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

            if h0.targetGender == "female" and h1.targetGender == "female":
                if h1.seniority == "elder":
                    return _make_canonical(
                        pack=pack,
                        romanized="Periyamma",
                        tamil_script="பெரியம்மா",
                        en_primary="Mother's Elder Sister",
                        english_gloss="Mother's Elder Sister",
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                if h1.seniority == "younger":
                    return _make_canonical(
                        pack=pack,
                        romanized="Chithi",
                        tamil_script="சித்தி",
                        en_primary="Mother's Younger Sister",
                        english_gloss="Mother's Younger Sister",
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                return _make_fallback(
                    primary_label=(
                        "Mother's Sister (Periyamma / Chithi)"
                        if pack == "ta-IN"
                        else "Mother's Sister"
                    ),
                    english_gloss="Mother's Sister",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

            if h0.targetGender == "female" and h1.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Maama",
                    tamil_script="மாமா",
                    en_primary="Mother's Brother",
                    english_gloss="Mother's Brother",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

            # h0 male, h1 female
            return _make_canonical(
                pack=pack,
                romanized="Athai",
                tamil_script="அத்தை",
                en_primary="Father's Sister",
                english_gloss="Father's Sister",
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # #17-#18 Gen +2
        if (e0, e1) == ("up", "up"):
            side = "Paternal" if h0.targetGender == "male" else "Maternal"
            if h1.targetGender == "male":
                gloss = f"{side} Grandfather"
                return _make_canonical(
                    pack=pack,
                    romanized="Thatha",
                    tamil_script="தாத்தா",
                    en_primary=gloss,
                    english_gloss=gloss,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            gloss = f"{side} Grandmother"
            return _make_canonical(
                pack=pack,
                romanized="Paati",
                tamil_script="பாட்டி",
                en_primary=gloss,
                english_gloss=gloss,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # #19-#20 Gen -2
        if (e0, e1) == ("down", "down"):
            via = "Son" if h0.targetGender == "male" else "Daughter"
            if h1.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Peran",
                    tamil_script="பேரன்",
                    en_primary="Grandson",
                    english_gloss=f"{via}'s Son",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_canonical(
                pack=pack,
                romanized="Pethi",
                tamil_script="பேத்தி",
                en_primary="Granddaughter",
                english_gloss=f"{via}'s Daughter",
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # #26-#27 Gen +1 In-Law
        if (e0, e1) == ("spouse", "up"):
            if h1.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Maamanaar",
                    tamil_script="மாமனார்",
                    en_primary="Father-in-Law",
                    english_gloss="Father-in-Law",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_canonical(
                pack=pack,
                romanized="Maamiyaar",
                tamil_script="மாமியார்",
                en_primary="Mother-in-Law",
                english_gloss="Mother-in-Law",
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # #28-#29 Gen 0 In-Law (sibling -> spouse)
        if (e0, e1) == ("sibling", "spouse"):
            if h0.targetGender == "male" and h1.targetGender == "female":
                if h0.seniority == "elder":
                    gloss = "Elder Brother's Wife"
                elif h0.seniority == "younger":
                    gloss = "Younger Brother's Wife"
                else:
                    gloss = "Brother's Wife"
                return _make_canonical(
                    pack=pack,
                    romanized="Anni",
                    tamil_script="அண்ணி",
                    en_primary="Brother's Wife",
                    english_gloss=gloss,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            if h0.targetGender == "female" and h1.targetGender == "male":
                if h0.seniority == "elder":
                    gloss = "Elder Sister's Husband"
                elif h0.seniority == "younger":
                    gloss = "Younger Sister's Husband"
                else:
                    gloss = "Sister's Husband"
                return _make_canonical(
                    pack=pack,
                    romanized="Machan",
                    tamil_script="மச்சான்",
                    en_primary="Brother-in-Law",
                    english_gloss=gloss,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

        # #29-#31 Gen 0 In-Law (spouse -> sibling)
        if (e0, e1) == ("spouse", "sibling"):
            if h1.targetGender == "male":
                gloss = "Husband's Brother" if h0.targetGender == "male" else "Wife's Brother"
                return _make_canonical(
                    pack=pack,
                    romanized="Machan",
                    tamil_script="மச்சான்",
                    en_primary="Brother-in-Law",
                    english_gloss=gloss,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            if h0.targetGender == "male" and h1.targetGender == "female":
                return _make_canonical(
                    pack=pack,
                    romanized="Naathanaar",
                    tamil_script="நாத்தனார்",
                    en_primary="Husband's Sister",
                    english_gloss="Husband's Sister",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            if h0.targetGender == "female" and h1.targetGender == "female":
                return _make_canonical(
                    pack=pack,
                    romanized="Machini",
                    tamil_script="மச்சினி",
                    en_primary="Wife's Sister",
                    english_gloss="Wife's Sister",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

        # #32 Gen -1 In-Law
        if (e0, e1) == ("down", "spouse"):
            if h1.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Marumagan",
                    tamil_script="மருமகன்",
                    en_primary="Son-in-Law",
                    english_gloss="Son-in-Law",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_canonical(
                pack=pack,
                romanized="Marumagal",
                tamil_script="மருமகள்",
                en_primary="Daughter-in-Law",
                english_gloss="Daughter-in-Law",
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # #33-#34 Gen -1 Cross / Parallel (sibling -> down)
        if (e0, e1) == ("sibling", "down"):
            if not _is_binary_gender(path.egoGender):
                return _make_fallback(
                    primary_label="Sibling's Child",
                    english_gloss="Sibling's Child",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            sib_word = "Brother" if h0.targetGender == "male" else "Sister"
            child_word = "Son" if h1.targetGender == "male" else "Daughter"
            if path.egoGender != h0.targetGender:
                # #33 Cross-Nephew / Cross-Niece
                gloss = f"{sib_word}'s {child_word}"
                if h1.targetGender == "male":
                    return _make_canonical(
                        pack=pack,
                        romanized="Marumagan",
                        tamil_script="மருமகன்",
                        en_primary="Cross-Nephew",
                        english_gloss=gloss,
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                return _make_canonical(
                    pack=pack,
                    romanized="Marumagal",
                    tamil_script="மருமகள்",
                    en_primary="Cross-Niece",
                    english_gloss=gloss,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            # #34 Parallel Nephew / Niece
            if h0.seniority in ("elder", "younger"):
                if h0.targetGender == "male":
                    ta_prefix, ta_script_prefix = (
                        ("Anna", "அண்ணன்")
                        if h0.seniority == "elder"
                        else ("Thambi", "தம்பி")
                    )
                else:
                    ta_prefix, ta_script_prefix = (
                        ("Akka", "அக்கா")
                        if h0.seniority == "elder"
                        else ("Thangai", "தங்கை")
                    )
                ta_child, ta_script_child = (
                    ("Magan", "மகன்") if h1.targetGender == "male" else ("Magal", "மகள்")
                )
                sen_en = "Elder" if h0.seniority == "elder" else "Younger"
                gloss = f"{sen_en} {sib_word}'s {child_word}"
                return _make_canonical(
                    pack=pack,
                    romanized=f"{ta_prefix} {ta_child}",
                    tamil_script=f"{ta_script_prefix} {ta_script_child}",
                    en_primary=gloss,
                    english_gloss=gloss,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

            ta_child = "Magan" if h1.targetGender == "male" else "Magal"
            ta_hint = (
                f"Anna {ta_child} / Thambi {ta_child}"
                if h0.targetGender == "male"
                else f"Akka {ta_child} / Thangai {ta_child}"
            )
            gloss = f"{sib_word}'s {child_word}"
            return _make_fallback(
                primary_label=f"{gloss} ({ta_hint})" if pack == "ta-IN" else gloss,
                english_gloss=gloss,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

    # 3-hop rules
    if n == 3:
        h0, h1, h2 = hops[0], hops[1], hops[2]
        e0, e1, e2 = h0.edgeType, h1.edgeType, h2.edgeType

        # #11-#16 Gen +1 Aunt/Uncle by marriage: up -> sibling -> spouse
        if (e0, e1, e2) == ("up", "sibling", "spouse"):
            if (
                h0.targetGender == "female"
                and h1.targetGender == "female"
                and h2.targetGender == "male"
            ):
                if h1.seniority == "elder":
                    return _make_canonical(
                        pack=pack,
                        romanized="Periyappa",
                        tamil_script="பெரியப்பா",
                        en_primary="Mother's Elder Sister's Husband",
                        english_gloss="Mother's Elder Sister's Husband",
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                if h1.seniority == "younger":
                    return _make_canonical(
                        pack=pack,
                        romanized="Chithappa",
                        tamil_script="சித்தப்பா",
                        en_primary="Mother's Younger Sister's Husband",
                        english_gloss="Mother's Younger Sister's Husband",
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                return _make_fallback(
                    primary_label=(
                        "Mother's Sister's Husband (Periyappa / Chithappa)"
                        if pack == "ta-IN"
                        else "Mother's Sister's Husband"
                    ),
                    english_gloss="Mother's Sister's Husband",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

            if (
                h0.targetGender == "male"
                and h1.targetGender == "male"
                and h2.targetGender == "female"
            ):
                if h1.seniority == "elder":
                    return _make_canonical(
                        pack=pack,
                        romanized="Periyamma",
                        tamil_script="பெரியம்மா",
                        en_primary="Father's Elder Brother's Wife",
                        english_gloss="Father's Elder Brother's Wife",
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                if h1.seniority == "younger":
                    return _make_canonical(
                        pack=pack,
                        romanized="Chithi",
                        tamil_script="சித்தி",
                        en_primary="Father's Younger Brother's Wife",
                        english_gloss="Father's Younger Brother's Wife",
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                return _make_fallback(
                    primary_label=(
                        "Father's Brother's Wife (Periyamma / Chithi)"
                        if pack == "ta-IN"
                        else "Father's Brother's Wife"
                    ),
                    english_gloss="Father's Brother's Wife",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

            if (
                h0.targetGender == "male"
                and h1.targetGender == "female"
                and h2.targetGender == "male"
            ):
                return _make_canonical(
                    pack=pack,
                    romanized="Maama",
                    tamil_script="மாமா",
                    en_primary="Father's Sister's Husband",
                    english_gloss="Father's Sister's Husband",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

            if (
                h0.targetGender == "female"
                and h1.targetGender == "male"
                and h2.targetGender == "female"
            ):
                return _make_canonical(
                    pack=pack,
                    romanized="Athai",
                    tamil_script="அத்தை",
                    en_primary="Mother's Brother's Wife",
                    english_gloss="Mother's Brother's Wife",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

        # #21-#25 Gen 0 Parallel & Cross Cousins: up -> sibling -> down
        if (e0, e1, e2) == ("up", "sibling", "down"):
            parent_word = "Father" if h0.targetGender == "male" else "Mother"
            sib_word = "Brother" if h1.targetGender == "male" else "Sister"
            child_word = "Son" if h2.targetGender == "male" else "Daughter"

            if h0.targetGender == h1.targetGender:
                # #21 Parallel Cousin
                sib_sen_prefix = (
                    "Elder "
                    if h1.seniority == "elder"
                    else ("Younger " if h1.seniority == "younger" else "")
                )
                if path.egoVsTargetSeniority in ("elder", "younger"):
                    sen_word = "Elder" if path.egoVsTargetSeniority == "elder" else "Younger"
                    if h1.seniority in ("elder", "younger"):
                        gloss = (
                            f"{parent_word}'s {sib_sen_prefix}{sib_word}'s "
                            f"{child_word} ({sen_word})"
                        )
                    else:
                        gloss = f"{parent_word}'s {sib_word}'s {sen_word} {child_word}"
                    if h2.targetGender == "male":
                        if path.egoVsTargetSeniority == "elder":
                            return _make_canonical(
                                pack=pack,
                                romanized="Anna",
                                tamil_script="அண்ணன்",
                                en_primary="Parallel Cousin (Elder Brother)",
                                english_gloss=gloss,
                                hop_count=hop_count,
                                is_consanguineal=is_consang,
                            )
                        return _make_canonical(
                            pack=pack,
                            romanized="Thambi",
                            tamil_script="தம்பி",
                            en_primary="Parallel Cousin (Younger Brother)",
                            english_gloss=gloss,
                            hop_count=hop_count,
                            is_consanguineal=is_consang,
                        )
                    if path.egoVsTargetSeniority == "elder":
                        return _make_canonical(
                            pack=pack,
                            romanized="Akka",
                            tamil_script="அக்கா",
                            en_primary="Parallel Cousin (Elder Sister)",
                            english_gloss=gloss,
                            hop_count=hop_count,
                            is_consanguineal=is_consang,
                        )
                    return _make_canonical(
                        pack=pack,
                        romanized="Thangai",
                        tamil_script="தங்கை",
                        en_primary="Parallel Cousin (Younger Sister)",
                        english_gloss=gloss,
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )

                base_gloss = f"{parent_word}'s {sib_sen_prefix}{sib_word}'s {child_word}"
                short_ta = "Anna / Thambi" if h2.targetGender == "male" else "Akka / Thangai"
                return _make_fallback(
                    primary_label=short_ta if pack == "ta-IN" else "Parallel Cousin",
                    english_gloss=base_gloss,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

            # #22-#25 Cross-Cousins
            if h0.targetGender == "male" and h1.targetGender == "female":
                if h2.targetGender == "male":
                    return _make_canonical(
                        pack=pack,
                        romanized="Athai Magan",
                        tamil_script="அத்தை மகன்",
                        en_primary="Cross-Cousin (Father's Sister's Son)",
                        english_gloss="Father's Sister's Son",
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                return _make_canonical(
                    pack=pack,
                    romanized="Athai Magal",
                    tamil_script="அத்தை மகள்",
                    en_primary="Cross-Cousin (Father's Sister's Daughter)",
                    english_gloss="Father's Sister's Daughter",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

            # h0 female, h1 male
            if h2.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Maama Magan",
                    tamil_script="மாமா மகன்",
                    en_primary="Cross-Cousin (Mother's Brother's Son)",
                    english_gloss="Mother's Brother's Son",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_canonical(
                pack=pack,
                romanized="Maama Magal",
                tamil_script="மாமா மகள்",
                en_primary="Cross-Cousin (Mother's Brother's Daughter)",
                english_gloss="Mother's Brother's Daughter",
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # 3-gen direct ancestors (Kollu Thatha / Kollu Paati): up -> up -> up
        if (e0, e1, e2) == ("up", "up", "up"):
            chain = "'s ".join(_hop_possessive_word(h) for h in hops)
            if h2.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Kollu Thatha",
                    tamil_script="கொள்ளுத் தாத்தா",
                    en_primary="Great-Grandfather",
                    english_gloss=chain,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_canonical(
                pack=pack,
                romanized="Kollu Paati",
                tamil_script="கொள்ளுப் பாட்டி",
                en_primary="Great-Grandmother",
                english_gloss=chain,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # 3-gen direct descendants (Kollu Peran / Kollu Pethi): down -> down -> down
        if (e0, e1, e2) == ("down", "down", "down"):
            chain = "'s ".join(_hop_possessive_word(h) for h in hops)
            if h2.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Kollu Peran",
                    tamil_script="கொள்ளுப் பேரன்",
                    en_primary="Great-Grandson",
                    english_gloss=chain,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_canonical(
                pack=pack,
                romanized="Kollu Pethi",
                tamil_script="கொள்ளுப் பேத்தி",
                en_primary="Great-Granddaughter",
                english_gloss=chain,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # Symmetric 2-affinal co-siblings-in-law (Sagalai / Orappadi)
        if (e0, e1, e2) == ("spouse", "sibling", "spouse"):
            if (
                path.egoGender == "male"
                and h0.targetGender == "female"
                and h1.targetGender == "female"
                and h2.targetGender == "male"
            ):
                return _make_canonical(
                    pack=pack,
                    romanized="Sagalai",
                    tamil_script="சகலை",
                    en_primary="Wife's Sister's Husband",
                    english_gloss="Wife's Sister's Husband",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            if (
                path.egoGender == "female"
                and h0.targetGender == "male"
                and h1.targetGender == "male"
                and h2.targetGender == "female"
            ):
                return _make_canonical(
                    pack=pack,
                    romanized="Orappadi",
                    tamil_script="ஓரப்படி",
                    en_primary="Husband's Brother's Wife",
                    english_gloss="Husband's Brother's Wife",
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )

    # 4-hop rules (parent's parallel cousins & reverse)
    if n == 4:
        h0, h1, h2, h3 = hops[0], hops[1], hops[2], hops[3]
        e0, e1, e2, e3 = h0.edgeType, h1.edgeType, h2.edgeType, h3.edgeType

        # Forward classificatory aunts/uncles: up -> up -> sibling -> down (parallel only)
        if (e0, e1, e2, e3) == ("up", "up", "sibling", "down") and (
            h1.targetGender == h2.targetGender
        ):
            chain = "'s ".join(_hop_possessive_word(h) for h in hops)
            if h0.targetGender == "male" and h3.targetGender == "female":
                return _make_canonical(
                    pack=pack,
                    romanized="Athai",
                    tamil_script="அத்தை",
                    en_primary="Father's Cousin (Aunt)",
                    english_gloss=chain,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            if h0.targetGender == "female" and h3.targetGender == "male":
                return _make_canonical(
                    pack=pack,
                    romanized="Maama",
                    tamil_script="மாமா",
                    en_primary="Mother's Cousin (Uncle)",
                    english_gloss=chain,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            if h0.targetGender == "male" and h3.targetGender == "male":
                if path.parentVsTargetSeniority == "elder":
                    return _make_canonical(
                        pack=pack,
                        romanized="Periyappa",
                        tamil_script="பெரியப்பா",
                        en_primary="Father's Elder Cousin (Uncle)",
                        english_gloss=chain,
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                if path.parentVsTargetSeniority == "younger":
                    return _make_canonical(
                        pack=pack,
                        romanized="Chithappa",
                        tamil_script="சித்தப்பா",
                        en_primary="Father's Younger Cousin (Uncle)",
                        english_gloss=chain,
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                return _make_fallback(
                    primary_label=(
                        "Periyappa / Chithappa"
                        if pack == "ta-IN"
                        else "Father's Cousin (Uncle)"
                    ),
                    english_gloss=chain,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            # h0 female, h3 female
            if path.parentVsTargetSeniority == "elder":
                return _make_canonical(
                    pack=pack,
                    romanized="Periyamma",
                    tamil_script="பெரியம்மா",
                    en_primary="Mother's Elder Cousin (Aunt)",
                    english_gloss=chain,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            if path.parentVsTargetSeniority == "younger":
                return _make_canonical(
                    pack=pack,
                    romanized="Chithi",
                    tamil_script="சித்தி",
                    en_primary="Mother's Younger Cousin (Aunt)",
                    english_gloss=chain,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_fallback(
                primary_label=(
                    "Periyamma / Chithi" if pack == "ta-IN" else "Mother's Cousin (Aunt)"
                ),
                english_gloss=chain,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

        # Reverse of parent's parallel cousin: up -> sibling -> down -> down (parallel only)
        if (e0, e1, e2, e3) == ("up", "sibling", "down", "down") and (
            h0.targetGender == h1.targetGender
        ):
            chain = "'s ".join(_hop_possessive_word(h) for h in hops)
            if not _is_binary_gender(path.egoGender):
                return _make_fallback(
                    primary_label="Cousin's Child",
                    english_gloss=chain,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            if path.egoGender != h2.targetGender:
                if h3.targetGender == "male":
                    return _make_canonical(
                        pack=pack,
                        romanized="Marumagan",
                        tamil_script="மருமகன்",
                        en_primary="Cousin's Son",
                        english_gloss=chain,
                        hop_count=hop_count,
                        is_consanguineal=is_consang,
                    )
                return _make_canonical(
                    pack=pack,
                    romanized="Marumagal",
                    tamil_script="மருமகள்",
                    en_primary="Cousin's Daughter",
                    english_gloss=chain,
                    hop_count=hop_count,
                    is_consanguineal=is_consang,
                )
            return _make_fallback(
                primary_label="Cousin's Son" if h3.targetGender == "male" else "Cousin's Daughter",
                english_gloss=chain,
                hop_count=hop_count,
                is_consanguineal=is_consang,
            )

    # Out-of-vocabulary 2..8 hop deterministic fallback
    oov_label = _build_stepped_oov_label(hops)
    return _make_fallback(
        primary_label=oov_label,
        english_gloss=oov_label,
        hop_count=hop_count,
        is_consanguineal=is_consang,
    )


def _deduplicate_formatted(
    paths: Sequence[KinshipPath],
    pack: LanguagePack,
) -> list[tuple[KinshipPath, ResolvedKinshipLabel]]:
    seen_keys: set[tuple[str, str]] = set()
    deduped: list[tuple[KinshipPath, ResolvedKinshipLabel]] = []
    for path in paths:
        label = format_kinship_path(path, pack=pack)
        key = (label.primaryLabel, label.englishGloss)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append((path, label))
    return deduped


def format_kinship_paths(
    paths: Sequence[KinshipPath],
    pack: LanguagePack = "ta-IN",
) -> list[ResolvedKinshipLabel]:
    return [label for _, label in _deduplicate_formatted(paths, pack)]


def format_kinship_path_summaries(
    paths: Sequence[KinshipPath],
    pack: LanguagePack = "ta-IN",
) -> list[KinshipPathSummary]:
    return [
        KinshipPathSummary(
            primaryLabel=label.primaryLabel,
            romanized=label.romanized,
            tamilScript=label.tamilScript,
            englishGloss=label.englishGloss,
            hopCount=label.hopCount,
            affinalHopCount=path.affinalHopCount,
            isConsanguineal=label.isConsanguineal,
            fallbackApplied=label.fallbackApplied,
            hops=list(path.hops),
        )
        for path, label in _deduplicate_formatted(paths, pack)
    ]


# ---------------------------------------------------------------------------
# Shared Reverse Synonym Lexicon (reused by Stage 2 Ingestion Compiler)
# ---------------------------------------------------------------------------

_C_FATHER = KinshipPatternCandidate(
    patternKey="father",
    englishLabel="Father",
    taLabel="Appa / அப்பா",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(("up", "male", "unknown"),),
)
_C_MOTHER = KinshipPatternCandidate(
    patternKey="mother",
    englishLabel="Mother",
    taLabel="Amma / அம்மா",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(("up", "female", "unknown"),),
)
_C_HUSBAND = KinshipPatternCandidate(
    patternKey="husband",
    englishLabel="Husband",
    taLabel="Kanavar / கணவர்",
    side="affinal",
    seniority="unknown",
    targetGender="male",
    hops=(("spouse", "male", "unknown"),),
)
_C_WIFE = KinshipPatternCandidate(
    patternKey="wife",
    englishLabel="Wife",
    taLabel="Manaivi / மனைவி",
    side="affinal",
    seniority="unknown",
    targetGender="female",
    hops=(("spouse", "female", "unknown"),),
)
_C_SON = KinshipPatternCandidate(
    patternKey="son",
    englishLabel="Son",
    taLabel="Magan / மகன்",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(("down", "male", "unknown"),),
)
_C_DAUGHTER = KinshipPatternCandidate(
    patternKey="daughter",
    englishLabel="Daughter",
    taLabel="Magal / மகள்",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(("down", "female", "unknown"),),
)
_C_ELDER_BROTHER = KinshipPatternCandidate(
    patternKey="elder_brother",
    englishLabel="Elder Brother",
    taLabel="Anna / அண்ணன்",
    side="direct",
    seniority="elder",
    targetGender="male",
    hops=(("sibling", "male", "elder"),),
)
_C_YOUNGER_BROTHER = KinshipPatternCandidate(
    patternKey="younger_brother",
    englishLabel="Younger Brother",
    taLabel="Thambi / தம்பி",
    side="direct",
    seniority="younger",
    targetGender="male",
    hops=(("sibling", "male", "younger"),),
)
_C_BROTHER = KinshipPatternCandidate(
    patternKey="brother",
    englishLabel="Brother",
    taLabel="Brother (Anna / Thambi)",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(("sibling", "male", "unknown"),),
)
_C_ELDER_SISTER = KinshipPatternCandidate(
    patternKey="elder_sister",
    englishLabel="Elder Sister",
    taLabel="Akka / அக்கா",
    side="direct",
    seniority="elder",
    targetGender="female",
    hops=(("sibling", "female", "elder"),),
)
_C_YOUNGER_SISTER = KinshipPatternCandidate(
    patternKey="younger_sister",
    englishLabel="Younger Sister",
    taLabel="Thangai / தங்கை",
    side="direct",
    seniority="younger",
    targetGender="female",
    hops=(("sibling", "female", "younger"),),
)
_C_SISTER = KinshipPatternCandidate(
    patternKey="sister",
    englishLabel="Sister",
    taLabel="Sister (Akka / Thangai)",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(("sibling", "female", "unknown"),),
)

_C_FATHER_ELDER_BROTHER = KinshipPatternCandidate(
    patternKey="fathers_elder_brother",
    englishLabel="Father's Elder Brother",
    taLabel="Periyappa / பெரியப்பா",
    side="paternal",
    seniority="elder",
    targetGender="male",
    hops=(("up", "male", "unknown"), ("sibling", "male", "elder")),
)
_C_MOTHER_ELDER_SISTER_HUSBAND = KinshipPatternCandidate(
    patternKey="mothers_elder_sisters_husband",
    englishLabel="Mother's Elder Sister's Husband",
    taLabel="Periyappa / பெரியப்பா",
    side="maternal",
    seniority="elder",
    targetGender="male",
    hops=(
        ("up", "female", "unknown"),
        ("sibling", "female", "elder"),
        ("spouse", "male", "unknown"),
    ),
)
_C_FATHER_YOUNGER_BROTHER = KinshipPatternCandidate(
    patternKey="fathers_younger_brother",
    englishLabel="Father's Younger Brother",
    taLabel="Chithappa / சித்தப்பா",
    side="paternal",
    seniority="younger",
    targetGender="male",
    hops=(("up", "male", "unknown"), ("sibling", "male", "younger")),
)
_C_MOTHER_YOUNGER_SISTER_HUSBAND = KinshipPatternCandidate(
    patternKey="mothers_younger_sisters_husband",
    englishLabel="Mother's Younger Sister's Husband",
    taLabel="Chithappa / சித்தப்பா",
    side="maternal",
    seniority="younger",
    targetGender="male",
    hops=(
        ("up", "female", "unknown"),
        ("sibling", "female", "younger"),
        ("spouse", "male", "unknown"),
    ),
)
_C_MOTHER_ELDER_SISTER = KinshipPatternCandidate(
    patternKey="mothers_elder_sister",
    englishLabel="Mother's Elder Sister",
    taLabel="Periyamma / பெரியம்மா",
    side="maternal",
    seniority="elder",
    targetGender="female",
    hops=(("up", "female", "unknown"), ("sibling", "female", "elder")),
)
_C_FATHER_ELDER_BROTHER_WIFE = KinshipPatternCandidate(
    patternKey="fathers_elder_brothers_wife",
    englishLabel="Father's Elder Brother's Wife",
    taLabel="Periyamma / பெரியம்மா",
    side="paternal",
    seniority="elder",
    targetGender="female",
    hops=(
        ("up", "male", "unknown"),
        ("sibling", "male", "elder"),
        ("spouse", "female", "unknown"),
    ),
)
_C_MOTHER_YOUNGER_SISTER = KinshipPatternCandidate(
    patternKey="mothers_younger_sister",
    englishLabel="Mother's Younger Sister",
    taLabel="Chithi / சித்தி",
    side="maternal",
    seniority="younger",
    targetGender="female",
    hops=(("up", "female", "unknown"), ("sibling", "female", "younger")),
)
_C_FATHER_YOUNGER_BROTHER_WIFE = KinshipPatternCandidate(
    patternKey="fathers_younger_brothers_wife",
    englishLabel="Father's Younger Brother's Wife",
    taLabel="Chithi / சித்தி",
    side="paternal",
    seniority="younger",
    targetGender="female",
    hops=(
        ("up", "male", "unknown"),
        ("sibling", "male", "younger"),
        ("spouse", "female", "unknown"),
    ),
)

_C_MOTHER_BROTHER = KinshipPatternCandidate(
    patternKey="mothers_brother",
    englishLabel="Mother's Brother",
    taLabel="Maama / மாமா",
    side="maternal",
    seniority="unknown",
    targetGender="male",
    hops=(("up", "female", "unknown"), ("sibling", "male", "unknown")),
)
_C_FATHER_SISTER_HUSBAND = KinshipPatternCandidate(
    patternKey="fathers_sisters_husband",
    englishLabel="Father's Sister's Husband",
    taLabel="Maama / மாமா",
    side="paternal",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("up", "male", "unknown"),
        ("sibling", "female", "unknown"),
        ("spouse", "male", "unknown"),
    ),
)
_C_FATHER_SISTER = KinshipPatternCandidate(
    patternKey="fathers_sister",
    englishLabel="Father's Sister",
    taLabel="Athai / அத்தை",
    side="paternal",
    seniority="unknown",
    targetGender="female",
    hops=(("up", "male", "unknown"), ("sibling", "female", "unknown")),
)
_C_MOTHER_BROTHER_WIFE = KinshipPatternCandidate(
    patternKey="mothers_brothers_wife",
    englishLabel="Mother's Brother's Wife",
    taLabel="Athai / அத்தை",
    side="maternal",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("up", "female", "unknown"),
        ("sibling", "male", "unknown"),
        ("spouse", "female", "unknown"),
    ),
)

_C_PATERNAL_GRANDFATHER = KinshipPatternCandidate(
    patternKey="paternal_grandfather",
    englishLabel="Paternal Grandfather",
    taLabel="Thatha / தாத்தா",
    side="paternal",
    seniority="unknown",
    targetGender="male",
    hops=(("up", "male", "unknown"), ("up", "male", "unknown")),
)
_C_MATERNAL_GRANDFATHER = KinshipPatternCandidate(
    patternKey="maternal_grandfather",
    englishLabel="Maternal Grandfather",
    taLabel="Thatha / தாத்தா",
    side="maternal",
    seniority="unknown",
    targetGender="male",
    hops=(("up", "female", "unknown"), ("up", "male", "unknown")),
)
_C_PATERNAL_GRANDMOTHER = KinshipPatternCandidate(
    patternKey="paternal_grandmother",
    englishLabel="Paternal Grandmother",
    taLabel="Paati / பாட்டி",
    side="paternal",
    seniority="unknown",
    targetGender="female",
    hops=(("up", "male", "unknown"), ("up", "female", "unknown")),
)
_C_MATERNAL_GRANDMOTHER = KinshipPatternCandidate(
    patternKey="maternal_grandmother",
    englishLabel="Maternal Grandmother",
    taLabel="Paati / பாட்டி",
    side="maternal",
    seniority="unknown",
    targetGender="female",
    hops=(("up", "female", "unknown"), ("up", "female", "unknown")),
)
_C_SONS_SON = KinshipPatternCandidate(
    patternKey="sons_son",
    englishLabel="Son's Son (Grandson)",
    taLabel="Peran / பேரன்",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(("down", "male", "unknown"), ("down", "male", "unknown")),
)
_C_DAUGHTERS_SON = KinshipPatternCandidate(
    patternKey="daughters_son",
    englishLabel="Daughter's Son (Grandson)",
    taLabel="Peran / பேரன்",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(("down", "female", "unknown"), ("down", "male", "unknown")),
)
_C_SONS_DAUGHTER = KinshipPatternCandidate(
    patternKey="sons_daughter",
    englishLabel="Son's Daughter (Granddaughter)",
    taLabel="Pethi / பேத்தி",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(("down", "male", "unknown"), ("down", "female", "unknown")),
)
_C_DAUGHTERS_DAUGHTER = KinshipPatternCandidate(
    patternKey="daughters_daughter",
    englishLabel="Daughter's Daughter (Granddaughter)",
    taLabel="Pethi / பேத்தி",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(("down", "female", "unknown"), ("down", "female", "unknown")),
)

_C_ATHAI_MAGAN = KinshipPatternCandidate(
    patternKey="fathers_sisters_son",
    englishLabel="Father's Sister's Son",
    taLabel="Athai Magan / அத்தை மகன்",
    side="paternal",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("up", "male", "unknown"),
        ("sibling", "female", "unknown"),
        ("down", "male", "unknown"),
    ),
)
_C_ATHAI_MAGAL = KinshipPatternCandidate(
    patternKey="fathers_sisters_daughter",
    englishLabel="Father's Sister's Daughter",
    taLabel="Athai Magal / அத்தை மகள்",
    side="paternal",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("up", "male", "unknown"),
        ("sibling", "female", "unknown"),
        ("down", "female", "unknown"),
    ),
)
_C_MAAMA_MAGAN = KinshipPatternCandidate(
    patternKey="mothers_brothers_son",
    englishLabel="Mother's Brother's Son",
    taLabel="Maama Magan / மாமா மகன்",
    side="maternal",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("up", "female", "unknown"),
        ("sibling", "male", "unknown"),
        ("down", "male", "unknown"),
    ),
)
_C_MAAMA_MAGAL = KinshipPatternCandidate(
    patternKey="mothers_brothers_daughter",
    englishLabel="Mother's Brother's Daughter",
    taLabel="Maama Magal / மாமா மகள்",
    side="maternal",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("up", "female", "unknown"),
        ("sibling", "male", "unknown"),
        ("down", "female", "unknown"),
    ),
)
_C_PATERNAL_PARALLEL_SON = KinshipPatternCandidate(
    patternKey="fathers_brothers_son",
    englishLabel="Father's Brother's Son",
    taLabel="Father's Brother's Son (Anna / Thambi)",
    side="paternal",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("up", "male", "unknown"),
        ("sibling", "male", "unknown"),
        ("down", "male", "unknown"),
    ),
)
_C_PATERNAL_PARALLEL_DAUGHTER = KinshipPatternCandidate(
    patternKey="fathers_brothers_daughter",
    englishLabel="Father's Brother's Daughter",
    taLabel="Father's Brother's Daughter (Akka / Thangai)",
    side="paternal",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("up", "male", "unknown"),
        ("sibling", "male", "unknown"),
        ("down", "female", "unknown"),
    ),
)
_C_MATERNAL_PARALLEL_SON = KinshipPatternCandidate(
    patternKey="mothers_sisters_son",
    englishLabel="Mother's Sister's Son",
    taLabel="Mother's Sister's Son (Anna / Thambi)",
    side="maternal",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("up", "female", "unknown"),
        ("sibling", "female", "unknown"),
        ("down", "male", "unknown"),
    ),
)
_C_MATERNAL_PARALLEL_DAUGHTER = KinshipPatternCandidate(
    patternKey="mothers_sisters_daughter",
    englishLabel="Mother's Sister's Daughter",
    taLabel="Mother's Sister's Daughter (Akka / Thangai)",
    side="maternal",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("up", "female", "unknown"),
        ("sibling", "female", "unknown"),
        ("down", "female", "unknown"),
    ),
)

_C_FATHER_IN_LAW = KinshipPatternCandidate(
    patternKey="father_in_law",
    englishLabel="Father-in-Law",
    taLabel="Maamanaar / மாமனார்",
    side="affinal",
    seniority="unknown",
    targetGender="male",
    hops=(("spouse", "unknown", "unknown"), ("up", "male", "unknown")),
)
_C_MOTHER_IN_LAW = KinshipPatternCandidate(
    patternKey="mother_in_law",
    englishLabel="Mother-in-Law",
    taLabel="Maamiyaar / மாமியார்",
    side="affinal",
    seniority="unknown",
    targetGender="female",
    hops=(("spouse", "unknown", "unknown"), ("up", "female", "unknown")),
)
_C_BROTHERS_WIFE = KinshipPatternCandidate(
    patternKey="brothers_wife",
    englishLabel="Brother's Wife",
    taLabel="Anni / அண்ணி",
    side="affinal",
    seniority="unknown",
    targetGender="female",
    hops=(("sibling", "male", "unknown"), ("spouse", "female", "unknown")),
)
_C_SISTERS_HUSBAND = KinshipPatternCandidate(
    patternKey="sisters_husband",
    englishLabel="Sister's Husband",
    taLabel="Machan / மச்சான்",
    side="affinal",
    seniority="unknown",
    targetGender="male",
    hops=(("sibling", "female", "unknown"), ("spouse", "male", "unknown")),
)
_C_SPOUSES_BROTHER = KinshipPatternCandidate(
    patternKey="spouses_brother",
    englishLabel="Spouse's Brother",
    taLabel="Machan / மச்சான்",
    side="affinal",
    seniority="unknown",
    targetGender="male",
    hops=(("spouse", "unknown", "unknown"), ("sibling", "male", "unknown")),
)
_C_HUSBANDS_SISTER = KinshipPatternCandidate(
    patternKey="husbands_sister",
    englishLabel="Husband's Sister",
    taLabel="Naathanaar / நாத்தனார்",
    side="affinal",
    seniority="unknown",
    targetGender="female",
    hops=(("spouse", "male", "unknown"), ("sibling", "female", "unknown")),
)
_C_WIFES_SISTER = KinshipPatternCandidate(
    patternKey="wifes_sister",
    englishLabel="Wife's Sister",
    taLabel="Machini / மச்சினி",
    side="affinal",
    seniority="unknown",
    targetGender="female",
    hops=(("spouse", "female", "unknown"), ("sibling", "female", "unknown")),
)
_C_SON_IN_LAW = KinshipPatternCandidate(
    patternKey="son_in_law",
    englishLabel="Son-in-Law",
    taLabel="Marumagan / மருமகன்",
    side="affinal",
    seniority="unknown",
    targetGender="male",
    hops=(("down", "unknown", "unknown"), ("spouse", "male", "unknown")),
)
_C_DAUGHTER_IN_LAW = KinshipPatternCandidate(
    patternKey="daughter_in_law",
    englishLabel="Daughter-in-Law",
    taLabel="Marumagal / மருமகள்",
    side="affinal",
    seniority="unknown",
    targetGender="female",
    hops=(("down", "unknown", "unknown"), ("spouse", "female", "unknown")),
)
_C_NEPHEW_SISTERS_SON = KinshipPatternCandidate(
    patternKey="sisters_son",
    englishLabel="Sister's Son",
    taLabel="Marumagan / மருமகன்",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(("sibling", "female", "unknown"), ("down", "male", "unknown")),
)
_C_NEPHEW_BROTHERS_SON = KinshipPatternCandidate(
    patternKey="brothers_son",
    englishLabel="Brother's Son",
    taLabel="Marumagan / மருமகன்",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(("sibling", "male", "unknown"), ("down", "male", "unknown")),
)
_C_NIECE_SISTERS_DAUGHTER = KinshipPatternCandidate(
    patternKey="sisters_daughter",
    englishLabel="Sister's Daughter",
    taLabel="Marumagal / மருமகள்",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(("sibling", "female", "unknown"), ("down", "female", "unknown")),
)
_C_NIECE_BROTHERS_DAUGHTER = KinshipPatternCandidate(
    patternKey="brothers_daughter",
    englishLabel="Brother's Daughter",
    taLabel="Marumagal / மருமகள்",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(("sibling", "male", "unknown"), ("down", "female", "unknown")),
)

_C_WIFES_SISTERS_HUSBAND = KinshipPatternCandidate(
    patternKey="wifes_sisters_husband",
    englishLabel="Wife's Sister's Husband",
    taLabel="Sagalai / சகலை",
    side="affinal",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("spouse", "female", "unknown"),
        ("sibling", "female", "unknown"),
        ("spouse", "male", "unknown"),
    ),
)
_C_HUSBANDS_BROTHERS_WIFE = KinshipPatternCandidate(
    patternKey="husbands_brothers_wife",
    englishLabel="Husband's Brother's Wife",
    taLabel="Orappadi / ஓரப்படி",
    side="affinal",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("spouse", "male", "unknown"),
        ("sibling", "male", "unknown"),
        ("spouse", "female", "unknown"),
    ),
)

_C_FATHERS_FATHERS_FATHER = KinshipPatternCandidate(
    patternKey="fathers_fathers_father",
    englishLabel="Father's Father's Father",
    taLabel="Kollu Thatha / கொள்ளுத் தாத்தா",
    side="paternal",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("up", "male", "unknown"),
        ("up", "male", "unknown"),
        ("up", "male", "unknown"),
    ),
)
_C_FATHERS_FATHERS_MOTHER = KinshipPatternCandidate(
    patternKey="fathers_fathers_mother",
    englishLabel="Father's Father's Mother",
    taLabel="Kollu Paati / கொள்ளுப் பாட்டி",
    side="paternal",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("up", "male", "unknown"),
        ("up", "male", "unknown"),
        ("up", "female", "unknown"),
    ),
)
_C_FATHERS_MOTHERS_FATHER = KinshipPatternCandidate(
    patternKey="fathers_mothers_father",
    englishLabel="Father's Mother's Father",
    taLabel="Kollu Thatha / கொள்ளுத் தாத்தா",
    side="paternal",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("up", "male", "unknown"),
        ("up", "female", "unknown"),
        ("up", "male", "unknown"),
    ),
)
_C_FATHERS_MOTHERS_MOTHER = KinshipPatternCandidate(
    patternKey="fathers_mothers_mother",
    englishLabel="Father's Mother's Mother",
    taLabel="Kollu Paati / கொள்ளுப் பாட்டி",
    side="paternal",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("up", "male", "unknown"),
        ("up", "female", "unknown"),
        ("up", "female", "unknown"),
    ),
)
_C_MOTHERS_FATHERS_FATHER = KinshipPatternCandidate(
    patternKey="mothers_fathers_father",
    englishLabel="Mother's Father's Father",
    taLabel="Kollu Thatha / கொள்ளுத் தாத்தா",
    side="maternal",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("up", "female", "unknown"),
        ("up", "male", "unknown"),
        ("up", "male", "unknown"),
    ),
)
_C_MOTHERS_FATHERS_MOTHER = KinshipPatternCandidate(
    patternKey="mothers_fathers_mother",
    englishLabel="Mother's Father's Mother",
    taLabel="Kollu Paati / கொள்ளுப் பாட்டி",
    side="maternal",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("up", "female", "unknown"),
        ("up", "male", "unknown"),
        ("up", "female", "unknown"),
    ),
)
_C_MOTHERS_MOTHERS_FATHER = KinshipPatternCandidate(
    patternKey="mothers_mothers_father",
    englishLabel="Mother's Mother's Father",
    taLabel="Kollu Thatha / கொள்ளுத் தாத்தா",
    side="maternal",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("up", "female", "unknown"),
        ("up", "female", "unknown"),
        ("up", "male", "unknown"),
    ),
)
_C_MOTHERS_MOTHERS_MOTHER = KinshipPatternCandidate(
    patternKey="mothers_mothers_mother",
    englishLabel="Mother's Mother's Mother",
    taLabel="Kollu Paati / கொள்ளுப் பாட்டி",
    side="maternal",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("up", "female", "unknown"),
        ("up", "female", "unknown"),
        ("up", "female", "unknown"),
    ),
)

_C_SONS_SONS_SON = KinshipPatternCandidate(
    patternKey="sons_sons_son",
    englishLabel="Son's Son's Son",
    taLabel="Kollu Peran / கொள்ளுப் பேரன்",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("down", "male", "unknown"),
        ("down", "male", "unknown"),
        ("down", "male", "unknown"),
    ),
)
_C_SONS_SONS_DAUGHTER = KinshipPatternCandidate(
    patternKey="sons_sons_daughter",
    englishLabel="Son's Son's Daughter",
    taLabel="Kollu Pethi / கொள்ளுப் பேத்தி",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("down", "male", "unknown"),
        ("down", "male", "unknown"),
        ("down", "female", "unknown"),
    ),
)
_C_SONS_DAUGHTERS_SON = KinshipPatternCandidate(
    patternKey="sons_daughters_son",
    englishLabel="Son's Daughter's Son",
    taLabel="Kollu Peran / கொள்ளுப் பேரன்",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("down", "male", "unknown"),
        ("down", "female", "unknown"),
        ("down", "male", "unknown"),
    ),
)
_C_SONS_DAUGHTERS_DAUGHTER = KinshipPatternCandidate(
    patternKey="sons_daughters_daughter",
    englishLabel="Son's Daughter's Daughter",
    taLabel="Kollu Pethi / கொள்ளுப் பேத்தி",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("down", "male", "unknown"),
        ("down", "female", "unknown"),
        ("down", "female", "unknown"),
    ),
)
_C_DAUGHTERS_SONS_SON = KinshipPatternCandidate(
    patternKey="daughters_sons_son",
    englishLabel="Daughter's Son's Son",
    taLabel="Kollu Peran / கொள்ளுப் பேரன்",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("down", "female", "unknown"),
        ("down", "male", "unknown"),
        ("down", "male", "unknown"),
    ),
)
_C_DAUGHTERS_SONS_DAUGHTER = KinshipPatternCandidate(
    patternKey="daughters_sons_daughter",
    englishLabel="Daughter's Son's Daughter",
    taLabel="Kollu Pethi / கொள்ளுப் பேத்தி",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("down", "female", "unknown"),
        ("down", "male", "unknown"),
        ("down", "female", "unknown"),
    ),
)
_C_DAUGHTERS_DAUGHTERS_SON = KinshipPatternCandidate(
    patternKey="daughters_daughters_son",
    englishLabel="Daughter's Daughter's Son",
    taLabel="Kollu Peran / கொள்ளுப் பேரன்",
    side="direct",
    seniority="unknown",
    targetGender="male",
    hops=(
        ("down", "female", "unknown"),
        ("down", "female", "unknown"),
        ("down", "male", "unknown"),
    ),
)
_C_DAUGHTERS_DAUGHTERS_DAUGHTER = KinshipPatternCandidate(
    patternKey="daughters_daughters_daughter",
    englishLabel="Daughter's Daughter's Daughter",
    taLabel="Kollu Pethi / கொள்ளுப் பேத்தி",
    side="direct",
    seniority="unknown",
    targetGender="female",
    hops=(
        ("down", "female", "unknown"),
        ("down", "female", "unknown"),
        ("down", "female", "unknown"),
    ),
)

_RAW_REVERSE_LEXICON: dict[str, tuple[KinshipPatternCandidate, ...]] = {
    "appa": (_C_FATHER,),
    "apa": (_C_FATHER,),
    "father": (_C_FATHER,),
    "amma": (_C_MOTHER,),
    "ama": (_C_MOTHER,),
    "mother": (_C_MOTHER,),
    "kanavar": (_C_HUSBAND,),
    "husband": (_C_HUSBAND,),
    "manaivi": (_C_WIFE,),
    "wife": (_C_WIFE,),
    "magan": (_C_SON,),
    "son": (_C_SON,),
    "magal": (_C_DAUGHTER,),
    "daughter": (_C_DAUGHTER,),
    "anna": (_C_ELDER_BROTHER,),
    "annan": (_C_ELDER_BROTHER,),
    "elder brother": (_C_ELDER_BROTHER,),
    "thambi": (_C_YOUNGER_BROTHER,),
    "tambi": (_C_YOUNGER_BROTHER,),
    "younger brother": (_C_YOUNGER_BROTHER,),
    "brother": (_C_BROTHER,),
    "akka": (_C_ELDER_SISTER,),
    "aka": (_C_ELDER_SISTER,),
    "elder sister": (_C_ELDER_SISTER,),
    "thangai": (_C_YOUNGER_SISTER,),
    "thangachi": (_C_YOUNGER_SISTER,),
    "tangai": (_C_YOUNGER_SISTER,),
    "tangachi": (_C_YOUNGER_SISTER,),
    "younger sister": (_C_YOUNGER_SISTER,),
    "sister": (_C_SISTER,),
    "periyappa": (_C_FATHER_ELDER_BROTHER, _C_MOTHER_ELDER_SISTER_HUSBAND),
    "periyapa": (_C_FATHER_ELDER_BROTHER, _C_MOTHER_ELDER_SISTER_HUSBAND),
    "periappa": (_C_FATHER_ELDER_BROTHER, _C_MOTHER_ELDER_SISTER_HUSBAND),
    "chithappa": (_C_FATHER_YOUNGER_BROTHER, _C_MOTHER_YOUNGER_SISTER_HUSBAND),
    "chithapa": (_C_FATHER_YOUNGER_BROTHER, _C_MOTHER_YOUNGER_SISTER_HUSBAND),
    "chitappa": (_C_FATHER_YOUNGER_BROTHER, _C_MOTHER_YOUNGER_SISTER_HUSBAND),
    "chittappa": (_C_FATHER_YOUNGER_BROTHER, _C_MOTHER_YOUNGER_SISTER_HUSBAND),
    "chittapa": (_C_FATHER_YOUNGER_BROTHER, _C_MOTHER_YOUNGER_SISTER_HUSBAND),
    "sithappa": (_C_FATHER_YOUNGER_BROTHER, _C_MOTHER_YOUNGER_SISTER_HUSBAND),
    "sitappa": (_C_FATHER_YOUNGER_BROTHER, _C_MOTHER_YOUNGER_SISTER_HUSBAND),
    "periyamma": (_C_MOTHER_ELDER_SISTER, _C_FATHER_ELDER_BROTHER_WIFE),
    "periyama": (_C_MOTHER_ELDER_SISTER, _C_FATHER_ELDER_BROTHER_WIFE),
    "chithi": (_C_MOTHER_YOUNGER_SISTER, _C_FATHER_YOUNGER_BROTHER_WIFE),
    "chitti": (_C_MOTHER_YOUNGER_SISTER, _C_FATHER_YOUNGER_BROTHER_WIFE),
    "sithi": (_C_MOTHER_YOUNGER_SISTER, _C_FATHER_YOUNGER_BROTHER_WIFE),
    "sitti": (_C_MOTHER_YOUNGER_SISTER, _C_FATHER_YOUNGER_BROTHER_WIFE),
    "maama": (_C_MOTHER_BROTHER, _C_FATHER_SISTER_HUSBAND, _C_FATHER_IN_LAW),
    "mama": (_C_MOTHER_BROTHER, _C_FATHER_SISTER_HUSBAND, _C_FATHER_IN_LAW),
    "maman": (_C_MOTHER_BROTHER, _C_FATHER_SISTER_HUSBAND, _C_FATHER_IN_LAW),
    "maaman": (_C_MOTHER_BROTHER, _C_FATHER_SISTER_HUSBAND, _C_FATHER_IN_LAW),
    "thai maama": (_C_MOTHER_BROTHER,),
    "thaimaama": (_C_MOTHER_BROTHER,),
    "thai mama": (_C_MOTHER_BROTHER,),
    "maami": (_C_MOTHER_BROTHER_WIFE, _C_FATHER_SISTER),
    "mami": (_C_MOTHER_BROTHER_WIFE, _C_FATHER_SISTER),
    "athai": (_C_FATHER_SISTER, _C_MOTHER_BROTHER_WIFE),
    "aththai": (_C_FATHER_SISTER, _C_MOTHER_BROTHER_WIFE),
    "uncle": (
        _C_FATHER_ELDER_BROTHER,
        _C_FATHER_YOUNGER_BROTHER,
        _C_MOTHER_BROTHER,
        _C_FATHER_SISTER_HUSBAND,
        _C_MOTHER_ELDER_SISTER_HUSBAND,
        _C_MOTHER_YOUNGER_SISTER_HUSBAND,
    ),
    "aunt": (
        _C_FATHER_SISTER,
        _C_MOTHER_ELDER_SISTER,
        _C_MOTHER_YOUNGER_SISTER,
        _C_MOTHER_BROTHER_WIFE,
        _C_FATHER_ELDER_BROTHER_WIFE,
        _C_FATHER_YOUNGER_BROTHER_WIFE,
    ),
    "aunty": (
        _C_FATHER_SISTER,
        _C_MOTHER_ELDER_SISTER,
        _C_MOTHER_YOUNGER_SISTER,
        _C_MOTHER_BROTHER_WIFE,
        _C_FATHER_ELDER_BROTHER_WIFE,
        _C_FATHER_YOUNGER_BROTHER_WIFE,
    ),
    "thatha": (_C_PATERNAL_GRANDFATHER, _C_MATERNAL_GRANDFATHER),
    "thaatha": (_C_PATERNAL_GRANDFATHER, _C_MATERNAL_GRANDFATHER),
    "thathaa": (_C_PATERNAL_GRANDFATHER, _C_MATERNAL_GRANDFATHER),
    "grandfather": (_C_PATERNAL_GRANDFATHER, _C_MATERNAL_GRANDFATHER),
    "paternal grandfather": (_C_PATERNAL_GRANDFATHER,),
    "maternal grandfather": (_C_MATERNAL_GRANDFATHER,),
    "paati": (_C_PATERNAL_GRANDMOTHER, _C_MATERNAL_GRANDMOTHER),
    "paatti": (_C_PATERNAL_GRANDMOTHER, _C_MATERNAL_GRANDMOTHER),
    "pati": (_C_PATERNAL_GRANDMOTHER, _C_MATERNAL_GRANDMOTHER),
    "grandmother": (_C_PATERNAL_GRANDMOTHER, _C_MATERNAL_GRANDMOTHER),
    "paternal grandmother": (_C_PATERNAL_GRANDMOTHER,),
    "maternal grandmother": (_C_MATERNAL_GRANDMOTHER,),
    "peran": (_C_SONS_SON, _C_DAUGHTERS_SON),
    "grandson": (_C_SONS_SON, _C_DAUGHTERS_SON),
    "pethi": (_C_SONS_DAUGHTER, _C_DAUGHTERS_DAUGHTER),
    "peththi": (_C_SONS_DAUGHTER, _C_DAUGHTERS_DAUGHTER),
    "granddaughter": (_C_SONS_DAUGHTER, _C_DAUGHTERS_DAUGHTER),
    "athai magan": (_C_ATHAI_MAGAN,),
    "aththai magan": (_C_ATHAI_MAGAN,),
    "athai magal": (_C_ATHAI_MAGAL,),
    "aththai magal": (_C_ATHAI_MAGAL,),
    "maama magan": (_C_MAAMA_MAGAN,),
    "mama magan": (_C_MAAMA_MAGAN,),
    "maman magan": (_C_MAAMA_MAGAN,),
    "maama magal": (_C_MAAMA_MAGAL,),
    "mama magal": (_C_MAAMA_MAGAL,),
    "maman magal": (_C_MAAMA_MAGAL,),
    "cousin": (
        _C_ATHAI_MAGAN,
        _C_ATHAI_MAGAL,
        _C_MAAMA_MAGAN,
        _C_MAAMA_MAGAL,
        _C_PATERNAL_PARALLEL_SON,
        _C_PATERNAL_PARALLEL_DAUGHTER,
        _C_MATERNAL_PARALLEL_SON,
        _C_MATERNAL_PARALLEL_DAUGHTER,
    ),
    "maamanaar": (_C_FATHER_IN_LAW,),
    "mamanar": (_C_FATHER_IN_LAW,),
    "mamaanaar": (_C_FATHER_IN_LAW,),
    "father in law": (_C_FATHER_IN_LAW,),
    "maamiyaar": (_C_MOTHER_IN_LAW,),
    "mamiyar": (_C_MOTHER_IN_LAW,),
    "maamiyar": (_C_MOTHER_IN_LAW,),
    "mother in law": (_C_MOTHER_IN_LAW,),
    "anni": (_C_BROTHERS_WIFE,),
    "madhini": (_C_BROTHERS_WIFE, _C_WIFES_SISTER),
    "sister in law": (_C_BROTHERS_WIFE, _C_HUSBANDS_SISTER, _C_WIFES_SISTER),
    "machan": (_C_SISTERS_HUSBAND, _C_SPOUSES_BROTHER),
    "machaan": (_C_SISTERS_HUSBAND, _C_SPOUSES_BROTHER),
    "macha": (_C_SISTERS_HUSBAND, _C_SPOUSES_BROTHER),
    "athaan": (_C_SISTERS_HUSBAND, _C_ATHAI_MAGAN, _C_MAAMA_MAGAN),
    "athan": (_C_SISTERS_HUSBAND, _C_ATHAI_MAGAN, _C_MAAMA_MAGAN),
    "maapillai": (_C_SON_IN_LAW, _C_SISTERS_HUSBAND),
    "mapillai": (_C_SON_IN_LAW, _C_SISTERS_HUSBAND),
    "brother in law": (_C_SISTERS_HUSBAND, _C_SPOUSES_BROTHER),
    "naathanaar": (_C_HUSBANDS_SISTER,),
    "nathanar": (_C_HUSBANDS_SISTER,),
    "naathanar": (_C_HUSBANDS_SISTER,),
    "machini": (_C_WIFES_SISTER,),
    "machinichi": (_C_WIFES_SISTER,),
    "marumagan": (_C_SON_IN_LAW, _C_NEPHEW_SISTERS_SON, _C_NEPHEW_BROTHERS_SON),
    "son in law": (_C_SON_IN_LAW,),
    "nephew": (_C_NEPHEW_BROTHERS_SON, _C_NEPHEW_SISTERS_SON),
    "marumagal": (_C_DAUGHTER_IN_LAW, _C_NIECE_SISTERS_DAUGHTER, _C_NIECE_BROTHERS_DAUGHTER),
    "daughter in law": (_C_DAUGHTER_IN_LAW,),
    "niece": (_C_NIECE_BROTHERS_DAUGHTER, _C_NIECE_SISTERS_DAUGHTER),
    # Canonical English descriptive possessive chains (reuse existing parent/spouse bridges)
    "father's elder brother": (_C_FATHER_ELDER_BROTHER,),
    "father's younger brother": (_C_FATHER_YOUNGER_BROTHER,),
    "father's brother": (_C_FATHER_ELDER_BROTHER, _C_FATHER_YOUNGER_BROTHER),
    "mother's elder sister": (_C_MOTHER_ELDER_SISTER,),
    "mother's younger sister": (_C_MOTHER_YOUNGER_SISTER,),
    "mother's sister": (_C_MOTHER_ELDER_SISTER, _C_MOTHER_YOUNGER_SISTER),
    "mother's brother": (_C_MOTHER_BROTHER,),
    "father's sister": (_C_FATHER_SISTER,),
    "father's elder brother's wife": (_C_FATHER_ELDER_BROTHER_WIFE,),
    "father's younger brother's wife": (_C_FATHER_YOUNGER_BROTHER_WIFE,),
    "father's brother's wife": (_C_FATHER_ELDER_BROTHER_WIFE, _C_FATHER_YOUNGER_BROTHER_WIFE),
    "mother's elder sister's husband": (_C_MOTHER_ELDER_SISTER_HUSBAND,),
    "mother's younger sister's husband": (_C_MOTHER_YOUNGER_SISTER_HUSBAND,),
    "mother's sister's husband": (
        _C_MOTHER_ELDER_SISTER_HUSBAND,
        _C_MOTHER_YOUNGER_SISTER_HUSBAND,
    ),
    "father's sister's husband": (_C_FATHER_SISTER_HUSBAND,),
    "mother's brother's wife": (_C_MOTHER_BROTHER_WIFE,),
    "father's father": (_C_PATERNAL_GRANDFATHER,),
    "dad's father": (_C_PATERNAL_GRANDFATHER,),
    "mother's father": (_C_MATERNAL_GRANDFATHER,),
    "mom's father": (_C_MATERNAL_GRANDFATHER,),
    "father's mother": (_C_PATERNAL_GRANDMOTHER,),
    "dad's mother": (_C_PATERNAL_GRANDMOTHER,),
    "mother's mother": (_C_MATERNAL_GRANDMOTHER,),
    "mom's mother": (_C_MATERNAL_GRANDMOTHER,),
    "son's son": (_C_SONS_SON,),
    "daughter's son": (_C_DAUGHTERS_SON,),
    "son's daughter": (_C_SONS_DAUGHTER,),
    "daughter's daughter": (_C_DAUGHTERS_DAUGHTER,),
    "brother's wife": (_C_BROTHERS_WIFE,),
    "sister's husband": (_C_SISTERS_HUSBAND,),
    "spouse's brother": (_C_SPOUSES_BROTHER,),
    "wife's brother": (_C_SPOUSES_BROTHER,),
    "husband's brother": (_C_SPOUSES_BROTHER,),
    "husband's sister": (_C_HUSBANDS_SISTER,),
    "wife's sister": (_C_WIFES_SISTER,),
    "sister's son": (_C_NEPHEW_SISTERS_SON,),
    "brother's son": (_C_NEPHEW_BROTHERS_SON,),
    "sister's daughter": (_C_NIECE_SISTERS_DAUGHTER,),
    "brother's daughter": (_C_NIECE_BROTHERS_DAUGHTER,),
    "father's sister's son": (_C_ATHAI_MAGAN,),
    "father's sister's daughter": (_C_ATHAI_MAGAL,),
    "mother's brother's son": (_C_MAAMA_MAGAN,),
    "mother's brother's daughter": (_C_MAAMA_MAGAL,),
    "father's brother's son": (_C_PATERNAL_PARALLEL_SON,),
    "father's brother's daughter": (_C_PATERNAL_PARALLEL_DAUGHTER,),
    "mother's sister's son": (_C_MATERNAL_PARALLEL_SON,),
    "mother's sister's daughter": (_C_MATERNAL_PARALLEL_DAUGHTER,),
    # Symmetric 2-affinal co-siblings-in-law (Sagalai / Orappadi)
    "sagalai": (_C_WIFES_SISTERS_HUSBAND,),
    "sakalai": (_C_WIFES_SISTERS_HUSBAND,),
    "co brother": (_C_WIFES_SISTERS_HUSBAND,),
    "wife's sister's husband": (_C_WIFES_SISTERS_HUSBAND,),
    "orappadi": (_C_HUSBANDS_BROTHERS_WIFE,),
    "orakathi": (_C_HUSBANDS_BROTHERS_WIFE,),
    "orapadi": (_C_HUSBANDS_BROTHERS_WIFE,),
    "oragathi": (_C_HUSBANDS_BROTHERS_WIFE,),
    "co sister": (_C_HUSBANDS_BROTHERS_WIFE,),
    "husband's brother's wife": (_C_HUSBANDS_BROTHERS_WIFE,),
    # 3-gen direct Kollu ancestors / descendants
    "kollu thatha": (
        _C_FATHERS_FATHERS_FATHER,
        _C_FATHERS_MOTHERS_FATHER,
        _C_MOTHERS_FATHERS_FATHER,
        _C_MOTHERS_MOTHERS_FATHER,
    ),
    "kollu thaatha": (
        _C_FATHERS_FATHERS_FATHER,
        _C_FATHERS_MOTHERS_FATHER,
        _C_MOTHERS_FATHERS_FATHER,
        _C_MOTHERS_MOTHERS_FATHER,
    ),
    "great grandfather": (
        _C_FATHERS_FATHERS_FATHER,
        _C_FATHERS_MOTHERS_FATHER,
        _C_MOTHERS_FATHERS_FATHER,
        _C_MOTHERS_MOTHERS_FATHER,
    ),
    "paternal great grandfather": (
        _C_FATHERS_FATHERS_FATHER,
        _C_FATHERS_MOTHERS_FATHER,
    ),
    "maternal great grandfather": (
        _C_MOTHERS_FATHERS_FATHER,
        _C_MOTHERS_MOTHERS_FATHER,
    ),
    "kollu paati": (
        _C_FATHERS_FATHERS_MOTHER,
        _C_FATHERS_MOTHERS_MOTHER,
        _C_MOTHERS_FATHERS_MOTHER,
        _C_MOTHERS_MOTHERS_MOTHER,
    ),
    "kollu paatti": (
        _C_FATHERS_FATHERS_MOTHER,
        _C_FATHERS_MOTHERS_MOTHER,
        _C_MOTHERS_FATHERS_MOTHER,
        _C_MOTHERS_MOTHERS_MOTHER,
    ),
    "great grandmother": (
        _C_FATHERS_FATHERS_MOTHER,
        _C_FATHERS_MOTHERS_MOTHER,
        _C_MOTHERS_FATHERS_MOTHER,
        _C_MOTHERS_MOTHERS_MOTHER,
    ),
    "paternal great grandmother": (
        _C_FATHERS_FATHERS_MOTHER,
        _C_FATHERS_MOTHERS_MOTHER,
    ),
    "maternal great grandmother": (
        _C_MOTHERS_FATHERS_MOTHER,
        _C_MOTHERS_MOTHERS_MOTHER,
    ),
    "kollu peran": (
        _C_SONS_SONS_SON,
        _C_SONS_DAUGHTERS_SON,
        _C_DAUGHTERS_SONS_SON,
        _C_DAUGHTERS_DAUGHTERS_SON,
    ),
    "great grandson": (
        _C_SONS_SONS_SON,
        _C_SONS_DAUGHTERS_SON,
        _C_DAUGHTERS_SONS_SON,
        _C_DAUGHTERS_DAUGHTERS_SON,
    ),
    "kollu pethi": (
        _C_SONS_SONS_DAUGHTER,
        _C_SONS_DAUGHTERS_DAUGHTER,
        _C_DAUGHTERS_SONS_DAUGHTER,
        _C_DAUGHTERS_DAUGHTERS_DAUGHTER,
    ),
    "kollu peththi": (
        _C_SONS_SONS_DAUGHTER,
        _C_SONS_DAUGHTERS_DAUGHTER,
        _C_DAUGHTERS_SONS_DAUGHTER,
        _C_DAUGHTERS_DAUGHTERS_DAUGHTER,
    ),
    "great granddaughter": (
        _C_SONS_SONS_DAUGHTER,
        _C_SONS_DAUGHTERS_DAUGHTER,
        _C_DAUGHTERS_SONS_DAUGHTER,
        _C_DAUGHTERS_DAUGHTERS_DAUGHTER,
    ),
    "father's father's father": (_C_FATHERS_FATHERS_FATHER,),
    "father's father's mother": (_C_FATHERS_FATHERS_MOTHER,),
    "father's mother's father": (_C_FATHERS_MOTHERS_FATHER,),
    "father's mother's mother": (_C_FATHERS_MOTHERS_MOTHER,),
    "mother's father's father": (_C_MOTHERS_FATHERS_FATHER,),
    "mother's father's mother": (_C_MOTHERS_FATHERS_MOTHER,),
    "mother's mother's father": (_C_MOTHERS_MOTHERS_FATHER,),
    "mother's mother's mother": (_C_MOTHERS_MOTHERS_MOTHER,),
    "son's son's son": (_C_SONS_SONS_SON,),
    "son's son's daughter": (_C_SONS_SONS_DAUGHTER,),
    "son's daughter's son": (_C_SONS_DAUGHTERS_SON,),
    "son's daughter's daughter": (_C_SONS_DAUGHTERS_DAUGHTER,),
    "daughter's son's son": (_C_DAUGHTERS_SONS_SON,),
    "daughter's son's daughter": (_C_DAUGHTERS_SONS_DAUGHTER,),
    "daughter's daughter's son": (_C_DAUGHTERS_DAUGHTERS_SON,),
    "daughter's daughter's daughter": (_C_DAUGHTERS_DAUGHTERS_DAUGHTER,),
}

_ORDINAL_MODIFIER_WORDS: tuple[str, ...] = (
    "periya",
    "elder",
    "nadu",
    "middle",
    "chinna",
    "younger",
    "kadaisi",
    "youngest",
)

_ORDINAL_BASE_TERMS: tuple[str, ...] = (
    # Aunts and uncles (preserve both paternal & maternal candidates when side is unstated)
    "chittapa",
    "chithapa",
    "chithappa",
    "chitappa",
    "chittappa",
    "sithappa",
    "chithi",
    "chitti",
    "sithi",
    "periyappa",
    "periyapa",
    "periappa",
    "periyamma",
    "periyama",
    # Direct siblings and children
    "anna",
    "annan",
    "akka",
    "aka",
    "thambi",
    "tambi",
    "thangai",
    "thangachi",
    "magan",
    "magal",
)

REVERSE_KINSHIP_LEXICON: dict[str, tuple[KinshipPatternCandidate, ...]] = {
    normalize_relation_term(key): candidates for key, candidates in _RAW_REVERSE_LEXICON.items()
}

for _mod in _ORDINAL_MODIFIER_WORDS:
    for _base in _ORDINAL_BASE_TERMS:
        _base_norm = normalize_relation_term(_base)
        _combined = f"{_mod} {_base_norm}"
        if _combined not in REVERSE_KINSHIP_LEXICON and _base_norm in REVERSE_KINSHIP_LEXICON:
            REVERSE_KINSHIP_LEXICON[_combined] = REVERSE_KINSHIP_LEXICON[_base_norm]

KINSHIP_PATTERN_BY_KEY: dict[str, KinshipPatternCandidate] = {
    candidate.patternKey: candidate
    for candidates in REVERSE_KINSHIP_LEXICON.values()
    for candidate in candidates
}

ALL_KINSHIP_PATTERN_KEYS: frozenset[str] = frozenset(KINSHIP_PATTERN_BY_KEY.keys())

_LEXICON_BY_FIRST_TOKEN: dict[str, list[tuple[tuple[str, ...], str]]] = {}
for _lex_key in REVERSE_KINSHIP_LEXICON:
    _parts = tuple(_lex_key.split())
    if _parts:
        _LEXICON_BY_FIRST_TOKEN.setdefault(_parts[0], []).append((_parts, _lex_key))
for _bucket in _LEXICON_BY_FIRST_TOKEN.values():
    _bucket.sort(key=lambda item: (-len(item[0]), item[1]))


def extract_tamil_ordinal_modifier(term: str) -> TamilOrdinalModifier | None:
    """Extract canonical Tamil birth-order ordinal modifier in linear O(n) time."""
    tokens = normalize_relation_term(term).split()
    if len(tokens) < 2:
        return None
    return _TAMIL_ORDINAL_PREFIX_MAP.get(tokens[0])


def _tokenize_note_linear(text: str) -> list[tuple[str, int, int]]:
    """Single-pass O(n) tokenizer preserving internal apostrophes (e.g. dad's)."""
    tokens: list[tuple[str, int, int]] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch.isalnum():
            start = i
            chars: list[str] = [ch.lower()]
            i += 1
            while i < n:
                cur = text[i]
                if cur in ("’", "‘"):
                    cur_norm = "'"
                else:
                    cur_norm = cur
                if cur_norm.isalnum() or cur_norm == "'":
                    chars.append(cur_norm.lower())
                    i += 1
                else:
                    break
            end = i
            while chars and chars[-1] == "'":
                chars.pop()
                end -= 1
            if chars:
                tokens.append(("".join(chars), start, end))
        else:
            i += 1
    return tokens


_BASIC_DIRECT_PRESCAN_EXCLUDE: frozenset[str] = frozenset(
    {"father", "mother", "son", "daughter", "husband", "wife", "brother", "sister"}
)


def prescan_kinship_terms(
    note_text: str, *, include_basic_direct: bool = True
) -> list[PrescannedKinshipMatch]:
    """Linear O(n) token-indexed longest-phrase kinship lexicon pre-scan."""
    if not note_text:
        return []
    tokens = _tokenize_note_linear(note_text)
    if not tokens:
        return []

    matches: list[PrescannedKinshipMatch] = []
    seen_terms: set[str] = set()
    num_tokens = len(tokens)
    idx = 0

    while idx < num_tokens:
        tok = tokens[idx][0]
        matched_len = 0
        matched_key: str | None = None
        matched_end_char = tokens[idx][2]

        bucket = _LEXICON_BY_FIRST_TOKEN.get(tok)
        if bucket is not None:
            for phrase_tokens, lex_key in bucket:
                p_len = len(phrase_tokens)
                if idx + p_len > num_tokens:
                    continue
                is_match = True
                for offset in range(1, p_len):
                    if tokens[idx + offset][0] != phrase_tokens[offset]:
                        is_match = False
                        break
                if is_match:
                    matched_len = p_len
                    matched_key = lex_key
                    matched_end_char = tokens[idx + p_len - 1][2]
                    break

        if matched_key is None and len(tok) > 2 and tok.endswith("'s"):
            stem = tok[:-2]
            stem_bucket = _LEXICON_BY_FIRST_TOKEN.get(stem)
            if stem_bucket is not None:
                for phrase_tokens, lex_key in stem_bucket:
                    if len(phrase_tokens) == 1:
                        matched_len = 1
                        matched_key = lex_key
                        matched_end_char = tokens[idx][2] - 2
                        break

        if matched_key is not None:
            if matched_key not in seen_terms and (
                include_basic_direct or matched_key not in _BASIC_DIRECT_PRESCAN_EXCLUDE
            ):
                seen_terms.add(matched_key)
                candidates = REVERSE_KINSHIP_LEXICON[matched_key]
                keys = tuple(dict.fromkeys(c.patternKey for c in candidates))
                surface = note_text[tokens[idx][1] : matched_end_char]
                matches.append(
                    PrescannedKinshipMatch(
                        surfacePhrase=surface,
                        normalizedTerm=matched_key,
                        patternKeys=keys,
                    )
                )
            idx += matched_len
        else:
            idx += 1

    return matches


def lookup_relation_term(
    term: str,
    *,
    side_hint: QuerySideHint = "unknown",
    seniority_hint: Seniority = "unknown",
    target_gender: Gender = "unknown",
) -> list[KinshipPatternCandidate]:
    normalized = normalize_relation_term(term)
    candidates = list(REVERSE_KINSHIP_LEXICON.get(normalized, ()))
    if not candidates:
        return []

    if _is_binary_gender(target_gender):
        candidates = [c for c in candidates if c.targetGender == target_gender]

    if side_hint != "unknown":
        candidates = [c for c in candidates if c.side == side_hint]

    if seniority_hint != "unknown":
        exact_seniority = [c for c in candidates if c.seniority == seniority_hint]
        if exact_seniority:
            candidates = exact_seniority
        else:
            candidates = [c for c in candidates if c.seniority == "unknown"]

    return candidates
