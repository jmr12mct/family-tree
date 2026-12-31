from __future__ import annotations

from uuid import uuid4

from familytree.kinship import (
    ALL_KINSHIP_PATTERN_KEYS,
    KINSHIP_PATTERN_BY_KEY,
    REVERSE_KINSHIP_LEXICON,
    extract_tamil_ordinal_modifier,
    format_kinship_path,
    format_kinship_path_summaries,
    format_kinship_paths,
    lookup_relation_term,
    normalize_relation_term,
    prescan_kinship_terms,
)
from familytree.models import (
    EdgeType,
    Gender,
    KinshipHop,
    KinshipPath,
    Seniority,
    SiblingKind,
)


def _hop(
    edge_type: EdgeType,
    target_gender: Gender,
    *,
    seniority: Seniority = "unknown",
    sibling_kind: SiblingKind | None = None,
) -> KinshipHop:
    return KinshipHop(
        edgeType=edge_type,
        targetGender=target_gender,
        seniority=seniority,
        siblingKind=sibling_kind,
        unionStatus="active" if edge_type == "spouse" else None,
        nodeId=uuid4(),
    )


def _path(
    hops: list[KinshipHop],
    *,
    ego_gender: Gender = "male",
    target_gender: Gender | None = None,
    ego_vs_target: Seniority = "unknown",
) -> KinshipPath:
    t_gender = (
        target_gender
        if target_gender is not None
        else (hops[-1].targetGender if hops else "unknown")
    )
    affinal = sum(1 for h in hops if h.edgeType == "spouse")
    return KinshipPath(
        egoId=uuid4(),
        targetId=uuid4(),
        egoGender=ego_gender,
        targetGender=t_gender,
        egoVsTargetSeniority=ego_vs_target,
        hops=hops,
        hopCount=len(hops),
        affinalHopCount=affinal,
        isConsanguineal=(affinal == 0),
    )


def test_direct_and_sibling_rules_en_and_ta() -> None:
    cases = [
        (_path([_hop("up", "male")]), "Appa / அப்பா", "Father", "Father"),
        (_path([_hop("up", "female")]), "Amma / அம்மா", "Mother", "Mother"),
        (_path([_hop("spouse", "male")]), "Kanavar / கணவர்", "Husband", "Husband"),
        (_path([_hop("spouse", "female")]), "Manaivi / மனைவி", "Wife", "Wife"),
        (_path([_hop("down", "male")]), "Magan / மகன்", "Son", "Son"),
        (_path([_hop("down", "female")]), "Magal / மகள்", "Daughter", "Daughter"),
        (
            _path([_hop("sibling", "male", seniority="elder", sibling_kind="full")]),
            "Anna / அண்ணன்",
            "Elder Brother",
            "Elder Brother",
        ),
        (
            _path([_hop("sibling", "male", seniority="younger", sibling_kind="half")]),
            "Thambi / தம்பி",
            "Half-Younger Brother",
            "Half-Younger Brother",
        ),
        (
            _path([_hop("sibling", "female", seniority="elder", sibling_kind="full")]),
            "Akka / அக்கா",
            "Elder Sister",
            "Elder Sister",
        ),
        (
            _path([_hop("sibling", "female", seniority="younger", sibling_kind="half")]),
            "Thangai / தங்கை",
            "Half-Younger Sister",
            "Half-Younger Sister",
        ),
    ]
    for path, ta_expected, en_expected, gloss_expected in cases:
        ta_label = format_kinship_path(path, pack="ta-IN")
        assert ta_label.primaryLabel == ta_expected
        assert ta_label.englishGloss == gloss_expected
        assert ta_label.romanized is not None
        assert ta_label.tamilScript is not None
        assert ta_label.fallbackApplied is False

        en_label = format_kinship_path(path, pack="en-generic")
        assert en_label.primaryLabel == en_expected
        assert en_label.englishGloss == gloss_expected
        assert en_label.romanized is None
        assert en_label.tamilScript is None
        assert en_label.fallbackApplied is False


def test_gen_plus1_plus2_minus2_cross_and_parallel_rules() -> None:
    # Gen +1 Parallel (blood & spouse)
    assert (
        format_kinship_path(
            _path([_hop("up", "male"), _hop("sibling", "male", seniority="elder")]),
            "ta-IN",
        ).primaryLabel
        == "Periyappa / பெரியப்பா"
    )
    assert (
        format_kinship_path(
            _path(
                [
                    _hop("up", "female"),
                    _hop("sibling", "female", seniority="elder"),
                    _hop("spouse", "male"),
                ]
            ),
            "ta-IN",
        ).primaryLabel
        == "Periyappa / பெரியப்பா"
    )
    assert (
        format_kinship_path(
            _path([_hop("up", "male"), _hop("sibling", "male", seniority="younger")]),
            "ta-IN",
        ).primaryLabel
        == "Chithappa / சித்தப்பா"
    )
    assert (
        format_kinship_path(
            _path([_hop("up", "female"), _hop("sibling", "female", seniority="elder")]),
            "ta-IN",
        ).primaryLabel
        == "Periyamma / பெரியம்மா"
    )
    assert (
        format_kinship_path(
            _path([_hop("up", "female"), _hop("sibling", "female", seniority="younger")]),
            "ta-IN",
        ).primaryLabel
        == "Chithi / சித்தி"
    )
    assert (
        format_kinship_path(
            _path(
                [
                    _hop("up", "male"),
                    _hop("sibling", "male", seniority="younger"),
                    _hop("spouse", "female"),
                ]
            ),
            "en-generic",
        ).primaryLabel
        == "Father's Younger Brother's Wife"
    )

    # Gen +1 Cross (locked Maama / Athai)
    maama_blood = format_kinship_path(
        _path([_hop("up", "female"), _hop("sibling", "male")]), "ta-IN"
    )
    assert maama_blood.primaryLabel == "Maama / மாமா"
    assert maama_blood.englishGloss == "Mother's Brother"

    maama_affinal = format_kinship_path(
        _path([_hop("up", "male"), _hop("sibling", "female"), _hop("spouse", "male")]),
        "ta-IN",
    )
    assert maama_affinal.primaryLabel == "Maama / மாமா"
    assert maama_affinal.englishGloss == "Father's Sister's Husband"

    athai_blood = format_kinship_path(
        _path([_hop("up", "male"), _hop("sibling", "female")]), "ta-IN"
    )
    assert athai_blood.primaryLabel == "Athai / அத்தை"
    assert athai_blood.englishGloss == "Father's Sister"

    athai_affinal = format_kinship_path(
        _path([_hop("up", "female"), _hop("sibling", "male"), _hop("spouse", "female")]),
        "ta-IN",
    )
    assert athai_affinal.primaryLabel == "Athai / அத்தை"
    assert athai_affinal.englishGloss == "Mother's Brother's Wife"

    # Gen +2 & -2
    assert (
        format_kinship_path(_path([_hop("up", "male"), _hop("up", "male")]), "ta-IN").primaryLabel
        == "Thatha / தாத்தா"
    )
    assert (
        format_kinship_path(
            _path([_hop("up", "female"), _hop("up", "female")]), "en-generic"
        ).primaryLabel
        == "Maternal Grandmother"
    )
    assert (
        format_kinship_path(
            _path([_hop("down", "male"), _hop("down", "male")]), "ta-IN"
        ).primaryLabel
        == "Peran / பேரன்"
    )
    assert (
        format_kinship_path(
            _path([_hop("down", "female"), _hop("down", "female")]), "ta-IN"
        ).primaryLabel
        == "Pethi / பேத்தி"
    )


def test_cousins_inlaws_and_gen_minus1_cross_vs_parallel() -> None:
    # Gen 0 Parallel Cousin
    pc = format_kinship_path(
        _path(
            [_hop("up", "male"), _hop("sibling", "male"), _hop("down", "male")],
            ego_vs_target="elder",
        ),
        "ta-IN",
    )
    assert pc.primaryLabel == "Anna / அண்ணன்"
    assert pc.englishGloss == "Father's Brother's Elder Son"
    assert (
        format_kinship_path(
            _path(
                [_hop("up", "male"), _hop("sibling", "male"), _hop("down", "male")],
                ego_vs_target="elder",
            ),
            "en-generic",
        ).primaryLabel
        == "Parallel Cousin (Elder Brother)"
    )

    # Gen 0 Cross-Cousins
    assert (
        format_kinship_path(
            _path([_hop("up", "male"), _hop("sibling", "female"), _hop("down", "female")]),
            "ta-IN",
        ).primaryLabel
        == "Athai Magal / அத்தை மகள்"
    )
    assert (
        format_kinship_path(
            _path([_hop("up", "female"), _hop("sibling", "male"), _hop("down", "male")]),
            "ta-IN",
        ).primaryLabel
        == "Maama Magan / மாமா மகன்"
    )

    # In-laws
    assert (
        format_kinship_path(
            _path([_hop("spouse", "female"), _hop("up", "male")]), "ta-IN"
        ).primaryLabel
        == "Maamanaar / மாமனார்"
    )
    assert (
        format_kinship_path(
            _path([_hop("spouse", "male"), _hop("up", "female")]), "ta-IN"
        ).primaryLabel
        == "Maamiyaar / மாமியார்"
    )
    assert (
        format_kinship_path(
            _path([_hop("sibling", "male", seniority="elder"), _hop("spouse", "female")]),
            "ta-IN",
        ).primaryLabel
        == "Anni / அண்ணி"
    )
    assert (
        format_kinship_path(
            _path([_hop("sibling", "female", seniority="elder"), _hop("spouse", "male")]),
            "ta-IN",
        ).primaryLabel
        == "Machan / மச்சான்"
    )
    assert (
        format_kinship_path(
            _path([_hop("spouse", "female"), _hop("sibling", "male")]), "ta-IN"
        ).primaryLabel
        == "Machan / மச்சான்"
    )
    assert (
        format_kinship_path(
            _path([_hop("spouse", "male"), _hop("sibling", "female")]), "ta-IN"
        ).primaryLabel
        == "Naathanaar / நாத்தனார்"
    )
    assert (
        format_kinship_path(
            _path([_hop("spouse", "female"), _hop("sibling", "female")]), "ta-IN"
        ).primaryLabel
        == "Machini / மச்சினி"
    )
    assert (
        format_kinship_path(
            _path([_hop("down", "female"), _hop("spouse", "male")]), "ta-IN"
        ).primaryLabel
        == "Marumagan / மருமகன்"
    )
    assert (
        format_kinship_path(
            _path([_hop("down", "male"), _hop("spouse", "female")]), "ta-IN"
        ).primaryLabel
        == "Marumagal / மருமகள்"
    )

    # Gen -1 Cross vs Parallel
    cross_nephew = format_kinship_path(
        _path([_hop("sibling", "female"), _hop("down", "male")], ego_gender="male"), "ta-IN"
    )
    assert cross_nephew.primaryLabel == "Marumagan / மருமகன்"
    assert cross_nephew.englishGloss == "Sister's Son"

    parallel_niece = format_kinship_path(
        _path(
            [_hop("sibling", "male", seniority="younger"), _hop("down", "female")],
            ego_gender="male",
        ),
        "ta-IN",
    )
    assert parallel_niece.primaryLabel == "Thambi Magal / தம்பி மகள்"


def test_deterministic_fallbacks_neutral_seniority_and_oov_chains() -> None:
    # Unknown / non_binary gender fallback
    for g in ("unknown", "non_binary"):
        res = format_kinship_path(_path([_hop("up", g)]), "ta-IN")  # type: ignore[arg-type]
        assert res.primaryLabel == "Parent"
        assert res.fallbackApplied is True
        assert res.romanized is None
        assert res.tamilScript is None

    # egoGender unknown on sibling -> down
    sib_child = format_kinship_path(
        _path([_hop("sibling", "female"), _hop("down", "male")], ego_gender="unknown"),
        "ta-IN",
    )
    assert sib_child.primaryLabel == "Sibling's Child"
    assert sib_child.fallbackApplied is True

    # Unknown seniority fallbacks
    unk_bro = format_kinship_path(_path([_hop("sibling", "male", seniority="unknown")]), "ta-IN")
    assert unk_bro.primaryLabel == "Brother (Anna / Thambi)"
    assert unk_bro.fallbackApplied is True

    unk_uncle = format_kinship_path(
        _path([_hop("up", "male"), _hop("sibling", "male", seniority="unknown")]), "ta-IN"
    )
    assert unk_uncle.primaryLabel == "Father's Brother (Periyappa / Chithappa)"
    assert unk_uncle.fallbackApplied is True

    unk_pc = format_kinship_path(
        _path(
            [_hop("up", "female"), _hop("sibling", "female"), _hop("down", "female")],
            ego_vs_target="unknown",
        ),
        "en-generic",
    )
    assert unk_pc.primaryLabel == "Parallel Cousin"
    assert unk_pc.fallbackApplied is True

    # OOV chains: step-mother, step-son, great-aunt, 5-hop chain
    step_mom = format_kinship_path(_path([_hop("up", "male"), _hop("spouse", "female")]), "ta-IN")
    assert step_mom.primaryLabel == "Father's Wife (Step-Mother)"
    assert step_mom.fallbackApplied is True

    step_son = format_kinship_path(_path([_hop("spouse", "female"), _hop("down", "male")]), "ta-IN")
    assert step_son.primaryLabel == "Wife's Son (Step-Son)"
    assert step_son.fallbackApplied is True

    great_aunt = format_kinship_path(
        _path([_hop("up", "female"), _hop("up", "male"), _hop("sibling", "female")]),
        "ta-IN",
    )
    assert great_aunt.primaryLabel == "Mother's Father's Sister (Great-Aunt)"
    assert great_aunt.fallbackApplied is True

    five_hop = format_kinship_path(
        _path(
            [
                _hop("up", "male"),
                _hop("up", "female"),
                _hop("sibling", "male"),
                _hop("down", "female"),
                _hop("down", "male"),
            ]
        ),
        "ta-IN",
    )
    assert five_hop.fallbackApplied is True
    assert five_hop.hopCount == 5
    assert five_hop.primaryLabel == "Father's Mother's Brother's Daughter's Son"


def test_deduplication_shared_across_format_paths_and_summaries() -> None:
    p1 = _path([_hop("up", "male"), _hop("up", "male")])
    p2 = _path([_hop("up", "male"), _hop("up", "male")])
    p3 = _path([_hop("up", "female"), _hop("up", "male")])

    labels = format_kinship_paths([p1, p2, p3], pack="ta-IN")
    summaries = format_kinship_path_summaries([p1, p2, p3], pack="ta-IN")

    # p1 and p2 share ("Thatha / தாத்தா", "Paternal Grandfather"); p3 has Maternal Grandfather gloss
    assert len(labels) == 2
    assert len(summaries) == 2
    assert [s.primaryLabel for s in summaries] == [lbl.primaryLabel for lbl in labels]
    assert [s.englishGloss for s in summaries] == [lbl.englishGloss for lbl in labels]
    assert summaries[0].hops == p1.hops


def test_reverse_lexicon_and_hint_lookup() -> None:
    assert normalize_relation_term("  Thai-Maama_ ") == "thai maama"
    assert "maama" in REVERSE_KINSHIP_LEXICON
    assert "father in law" in REVERSE_KINSHIP_LEXICON

    assert [c.patternKey for c in lookup_relation_term("thai maama")] == ["mothers_brother"]
    assert [c.patternKey for c in lookup_relation_term("maama", side_hint="maternal")] == [
        "mothers_brother"
    ]
    assert [c.patternKey for c in lookup_relation_term("maama", side_hint="paternal")] == [
        "fathers_sisters_husband"
    ]
    assert [
        c.patternKey
        for c in lookup_relation_term("uncle", side_hint="paternal", seniority_hint="elder")
    ] == ["fathers_elder_brother"]
    assert [
        c.patternKey for c in lookup_relation_term("brother", seniority_hint="elder")
    ] == ["brother"]
    assert len(lookup_relation_term("maami")) >= 2
    assert len(lookup_relation_term("athaan")) >= 2
    assert len(lookup_relation_term("maapillai")) >= 2
    assert len(lookup_relation_term("madhini")) >= 2
    assert lookup_relation_term("nonexistent_term") == []

    # Curly apostrophes and canonical English descriptive possessive phrases
    assert normalize_relation_term("Father’s Brother's Wife") == "father's brother's wife"
    assert [c.patternKey for c in lookup_relation_term("father's elder brother")] == [
        "fathers_elder_brother"
    ]
    assert [c.patternKey for c in lookup_relation_term("mother's brother")] == ["mothers_brother"]
    assert [c.patternKey for c in lookup_relation_term("father’s brother’s wife")] == [
        "fathers_elder_brothers_wife",
        "fathers_younger_brothers_wife",
    ]
    assert [c.patternKey for c in lookup_relation_term("paternal grandfather")] == [
        "paternal_grandfather"
    ]
    assert [c.patternKey for c in lookup_relation_term("maternal grandfather")] == [
        "maternal_grandfather"
    ]
    assert [c.patternKey for c in lookup_relation_term("paternal grandmother")] == [
        "paternal_grandmother"
    ]
    assert [c.patternKey for c in lookup_relation_term("maternal grandmother")] == [
        "maternal_grandmother"
    ]


def test_parallel_cousin_parent_seniority_and_short_ta_fallbacks() -> None:
    # Dateless Father's Elder Brother's Daughter/Son
    feb_d_ta = format_kinship_path(
        _path(
            [
                _hop("up", "male"),
                _hop("sibling", "male", seniority="elder"),
                _hop("down", "female"),
            ],
            ego_vs_target="unknown",
        ),
        "ta-IN",
    )
    assert feb_d_ta.primaryLabel == "Akka / Thangai"
    assert feb_d_ta.englishGloss == "Father's Elder Brother's Daughter"
    assert feb_d_ta.fallbackApplied is True
    assert feb_d_ta.romanized is None
    assert feb_d_ta.tamilScript is None

    feb_d_en = format_kinship_path(
        _path(
            [
                _hop("up", "male"),
                _hop("sibling", "male", seniority="elder"),
                _hop("down", "female"),
            ],
            ego_vs_target="unknown",
        ),
        "en-generic",
    )
    assert feb_d_en.primaryLabel == "Parallel Cousin"
    assert feb_d_en.englishGloss == "Father's Elder Brother's Daughter"
    assert feb_d_en.fallbackApplied is True

    feb_s_ta = format_kinship_path(
        _path(
            [_hop("up", "male"), _hop("sibling", "male", seniority="elder"), _hop("down", "male")],
            ego_vs_target="unknown",
        ),
        "ta-IN",
    )
    assert feb_s_ta.primaryLabel == "Anna / Thambi"
    assert feb_s_ta.englishGloss == "Father's Elder Brother's Son"
    assert feb_s_ta.fallbackApplied is True
    assert feb_s_ta.romanized is None
    assert feb_s_ta.tamilScript is None

    feb_s_en = format_kinship_path(
        _path(
            [_hop("up", "male"), _hop("sibling", "male", seniority="elder"), _hop("down", "male")],
            ego_vs_target="unknown",
        ),
        "en-generic",
    )
    assert feb_s_en.primaryLabel == "Parallel Cousin"
    assert feb_s_en.englishGloss == "Father's Elder Brother's Son"
    assert feb_s_en.fallbackApplied is True

    # Dateless Father's Younger Brother's / Mother's Sister's / unknown h1 seniority
    fyb_s = format_kinship_path(
        _path(
            [
                _hop("up", "male"),
                _hop("sibling", "male", seniority="younger"),
                _hop("down", "male"),
            ],
            ego_vs_target="unknown",
        ),
        "ta-IN",
    )
    assert fyb_s.primaryLabel == "Anna / Thambi"
    assert fyb_s.englishGloss == "Father's Younger Brother's Son"
    assert fyb_s.fallbackApplied is True

    mes_d = format_kinship_path(
        _path(
            [
                _hop("up", "female"),
                _hop("sibling", "female", seniority="elder"),
                _hop("down", "female"),
            ],
            ego_vs_target="unknown",
        ),
        "ta-IN",
    )
    assert mes_d.primaryLabel == "Akka / Thangai"
    assert mes_d.englishGloss == "Mother's Elder Sister's Daughter"
    assert mes_d.fallbackApplied is True

    mys_s = format_kinship_path(
        _path(
            [
                _hop("up", "female"),
                _hop("sibling", "female", seniority="younger"),
                _hop("down", "male"),
            ],
            ego_vs_target="unknown",
        ),
        "ta-IN",
    )
    assert mys_s.primaryLabel == "Anna / Thambi"
    assert mys_s.englishGloss == "Mother's Younger Sister's Son"
    assert mys_s.fallbackApplied is True

    unk_h1 = format_kinship_path(
        _path(
            [
                _hop("up", "male"),
                _hop("sibling", "male", seniority="unknown"),
                _hop("down", "male"),
            ],
            ego_vs_target="unknown",
        ),
        "ta-IN",
    )
    assert unk_h1.primaryLabel == "Anna / Thambi"
    assert unk_h1.englishGloss == "Father's Brother's Son"
    assert unk_h1.fallbackApplied is True

    # Dated parallel cousins (Option A — own birth dates only, preserving parent seniority)
    periyappa_younger_son = format_kinship_path(
        _path(
            [_hop("up", "male"), _hop("sibling", "male", seniority="elder"), _hop("down", "male")],
            ego_vs_target="younger",
        ),
        "ta-IN",
    )
    assert periyappa_younger_son.primaryLabel == "Thambi / தம்பி"
    assert periyappa_younger_son.englishGloss == "Father's Elder Brother's Son (Younger)"
    assert periyappa_younger_son.fallbackApplied is False

    chithappa_elder_daughter = format_kinship_path(
        _path(
            [
                _hop("up", "male"),
                _hop("sibling", "male", seniority="younger"),
                _hop("down", "female"),
            ],
            ego_vs_target="elder",
        ),
        "ta-IN",
    )
    assert chithappa_elder_daughter.primaryLabel == "Akka / அக்கா"
    assert chithappa_elder_daughter.englishGloss == "Father's Younger Brother's Daughter (Elder)"
    assert chithappa_elder_daughter.fallbackApplied is False


def _path4(
    hops: list[KinshipHop],
    *,
    ego_gender: Gender = "male",
    parent_vs_target: Seniority = "unknown",
) -> KinshipPath:
    return KinshipPath(
        egoId=uuid4(),
        targetId=uuid4(),
        egoGender=ego_gender,
        targetGender=hops[-1].targetGender,
        egoVsTargetSeniority="unknown",
        parentVsTargetSeniority=parent_vs_target,
        hops=hops,
        hopCount=len(hops),
        affinalHopCount=sum(1 for h in hops if h.edgeType == "spouse"),
        isConsanguineal=all(h.edgeType != "spouse" for h in hops),
    )


def test_kollu_sagalai_orappadi_and_neutral_fallbacks() -> None:
    # 3-gen direct Kollu (both ta-IN and en-generic)
    cases = [
        (
            [_hop("up", "male"), _hop("up", "male"), _hop("up", "male")],
            "Kollu Thatha / கொள்ளுத் தாத்தா",
            "Great-Grandfather",
            "Father's Father's Father",
        ),
        (
            [_hop("up", "female"), _hop("up", "male"), _hop("up", "female")],
            "Kollu Paati / கொள்ளுப் பாட்டி",
            "Great-Grandmother",
            "Mother's Father's Mother",
        ),
        (
            [_hop("down", "male"), _hop("down", "female"), _hop("down", "male")],
            "Kollu Peran / கொள்ளுப் பேரன்",
            "Great-Grandson",
            "Son's Daughter's Son",
        ),
        (
            [_hop("down", "female"), _hop("down", "female"), _hop("down", "female")],
            "Kollu Pethi / கொள்ளுப் பேத்தி",
            "Great-Granddaughter",
            "Daughter's Daughter's Daughter",
        ),
    ]
    for hops, ta_exp, en_exp, gloss_exp in cases:
        ta_lbl = format_kinship_path(_path(hops), "ta-IN")
        assert ta_lbl.primaryLabel == ta_exp
        assert ta_lbl.englishGloss == gloss_exp
        assert ta_lbl.fallbackApplied is False

        en_lbl = format_kinship_path(_path(hops), "en-generic")
        assert en_lbl.primaryLabel == en_exp
        assert en_lbl.englishGloss == gloss_exp
        assert en_lbl.fallbackApplied is False

    # Neutral gender fallbacks for Kollu
    neu_up = format_kinship_path(
        _path([_hop("up", "male"), _hop("up", "unknown"), _hop("up", "male")]), "ta-IN"
    )
    assert neu_up.primaryLabel == "Great-Grandparent"
    assert neu_up.englishGloss == "Father's Parent's Father"
    assert neu_up.fallbackApplied is True

    neu_down = format_kinship_path(
        _path([_hop("down", "female"), _hop("down", "non_binary"), _hop("down", "female")]), "ta-IN"
    )
    assert neu_down.primaryLabel == "Great-Grandchild"
    assert neu_down.englishGloss == "Daughter's Child's Daughter"
    assert neu_down.fallbackApplied is True

    # Sagalai / Orappadi symmetric matching & strict guards
    sagalai_path = _path(
        [_hop("spouse", "female"), _hop("sibling", "female"), _hop("spouse", "male")],
        ego_gender="male",
    )
    sag_ta = format_kinship_path(sagalai_path, "ta-IN")
    assert sag_ta.primaryLabel == "Sagalai / சகலை"
    assert sag_ta.englishGloss == "Wife's Sister's Husband"
    assert sag_ta.fallbackApplied is False
    assert (
        format_kinship_path(sagalai_path, "en-generic").primaryLabel
        == "Wife's Sister's Husband"
    )

    orappadi_path = _path(
        [_hop("spouse", "male"), _hop("sibling", "male"), _hop("spouse", "female")],
        ego_gender="female",
    )
    ora_ta = format_kinship_path(orappadi_path, "ta-IN")
    assert ora_ta.primaryLabel == "Orappadi / ஓரப்படி"
    assert ora_ta.englishGloss == "Husband's Brother's Wife"
    assert ora_ta.fallbackApplied is False
    assert (
        format_kinship_path(orappadi_path, "en-generic").primaryLabel
        == "Husband's Brother's Wife"
    )

    # Non-matches fall through to stepped OOV fallback
    wbw_hops = [_hop("spouse", "female"), _hop("sibling", "male"), _hop("spouse", "female")]
    hsh_hops = [_hop("spouse", "male"), _hop("sibling", "female"), _hop("spouse", "male")]
    sag_hops = [_hop("spouse", "female"), _hop("sibling", "female"), _hop("spouse", "male")]
    for bad_path, expected in [
        (_path(wbw_hops, ego_gender="male"), "Wife's Brother's Wife"),
        (_path(hsh_hops, ego_gender="female"), "Husband's Sister's Husband"),
        (_path(sag_hops, ego_gender="unknown"), "Wife's Sister's Husband"),
        (_path(sag_hops, ego_gender="female"), "Wife's Sister's Husband"),
    ]:
        res = format_kinship_path(bad_path, "ta-IN")
        assert res.primaryLabel == expected
        assert res.fallbackApplied is True


def test_four_hop_parallel_classificatory_and_reverse_rules() -> None:
    # Forward parallel classificatory rules
    fwd_cases = [
        (
            "male", "male", "male", "female", "unknown",
            "Athai / அத்தை", "Father's Cousin (Aunt)", False,
        ),
        (
            "female", "female", "female", "male", "unknown",
            "Maama / மாமா", "Mother's Cousin (Uncle)", False,
        ),
        (
            "male", "male", "male", "male", "elder",
            "Periyappa / பெரியப்பா", "Father's Elder Cousin (Uncle)", False,
        ),
        (
            "male", "male", "male", "male", "younger",
            "Chithappa / சித்தப்பா", "Father's Younger Cousin (Uncle)", False,
        ),
        (
            "male", "male", "male", "male", "unknown",
            "Periyappa / Chithappa", "Father's Cousin (Uncle)", True,
        ),
        (
            "female", "female", "female", "female", "elder",
            "Periyamma / பெரியம்மா", "Mother's Elder Cousin (Aunt)", False,
        ),
        (
            "female", "female", "female", "female", "younger",
            "Chithi / சித்தி", "Mother's Younger Cousin (Aunt)", False,
        ),
        (
            "female", "female", "female", "female", "unknown",
            "Periyamma / Chithi", "Mother's Cousin (Aunt)", True,
        ),
    ]
    for g0, g1, g2, g3, pvt, ta_exp, en_exp, fb_exp in fwd_cases:
        p = _path4(
            [_hop("up", g0), _hop("up", g1), _hop("sibling", g2), _hop("down", g3)],  # type: ignore[arg-type]
            parent_vs_target=pvt,  # type: ignore[arg-type]
        )
        ta_lbl = format_kinship_path(p, "ta-IN")
        assert ta_lbl.primaryLabel == ta_exp
        assert ta_lbl.fallbackApplied is fb_exp
        en_lbl = format_kinship_path(p, "en-generic")
        assert en_lbl.primaryLabel == en_exp
        assert en_lbl.fallbackApplied is fb_exp

    # Non-parallel parent's cross-cousin -> OOV fallback
    cross_p = _path4(
        [_hop("up", "male"), _hop("up", "male"), _hop("sibling", "female"), _hop("down", "female")]
    )
    assert format_kinship_path(cross_p, "ta-IN").fallbackApplied is True

    # Reverse rules
    rev_m = format_kinship_path(
        _path4(
            [
                _hop("up", "male"),
                _hop("sibling", "male"),
                _hop("down", "female"),
                _hop("down", "male"),
            ],
            ego_gender="male",
        ),
        "ta-IN",
    )
    assert rev_m.primaryLabel == "Marumagan / மருமகன்"
    assert rev_m.fallbackApplied is False

    rev_f = format_kinship_path(
        _path4(
            [
                _hop("up", "female"),
                _hop("sibling", "female"),
                _hop("down", "male"),
                _hop("down", "female"),
            ],
            ego_gender="female",
        ),
        "ta-IN",
    )
    assert rev_f.primaryLabel == "Marumagal / மருமகள்"
    assert rev_f.fallbackApplied is False

    rev_same_m = format_kinship_path(
        _path4(
            [
                _hop("up", "male"),
                _hop("sibling", "male"),
                _hop("down", "male"),
                _hop("down", "male"),
            ],
            ego_gender="male",
        ),
        "ta-IN",
    )
    assert rev_same_m.primaryLabel == "Cousin's Son"
    assert rev_same_m.fallbackApplied is True

    rev_same_f = format_kinship_path(
        _path4(
            [
                _hop("up", "female"),
                _hop("sibling", "female"),
                _hop("down", "female"),
                _hop("down", "female"),
            ],
            ego_gender="female",
        ),
        "ta-IN",
    )
    assert rev_same_f.primaryLabel == "Cousin's Daughter"
    assert rev_same_f.fallbackApplied is True

    rev_unk_ego = format_kinship_path(
        _path4(
            [
                _hop("up", "male"),
                _hop("sibling", "male"),
                _hop("down", "female"),
                _hop("down", "male"),
            ],
            ego_gender="non_binary",
        ),
        "ta-IN",
    )
    assert rev_unk_ego.primaryLabel == "Cousin's Child"
    assert rev_unk_ego.fallbackApplied is True


def test_extended_reverse_lexicon_aliases() -> None:
    for term in ("sagalai", "sakalai", "co-brother", "wife's sister's husband"):
        assert [c.patternKey for c in lookup_relation_term(term)] == ["wifes_sisters_husband"]
    for term in (
        "orappadi",
        "orakathi",
        "orapadi",
        "oragathi",
        "co-sister",
        "husband's brother's wife",
    ):
        assert [c.patternKey for c in lookup_relation_term(term)] == ["husbands_brothers_wife"]

    assert len(lookup_relation_term("kollu thatha")) == 4
    assert len(lookup_relation_term("kollu thaatha")) == 4
    assert len(lookup_relation_term("great grandfather")) == 4
    assert {c.patternKey for c in lookup_relation_term("paternal great grandfather")} == {
        "fathers_fathers_father",
        "fathers_mothers_father",
    }
    assert {c.patternKey for c in lookup_relation_term("maternal great grandfather")} == {
        "mothers_fathers_father",
        "mothers_mothers_father",
    }
    assert len(lookup_relation_term("kollu paati")) == 4
    assert len(lookup_relation_term("kollu paatti")) == 4
    assert len(lookup_relation_term("great grandmother")) == 4
    assert {c.patternKey for c in lookup_relation_term("paternal great grandmother")} == {
        "fathers_fathers_mother",
        "fathers_mothers_mother",
    }
    assert {c.patternKey for c in lookup_relation_term("maternal great grandmother")} == {
        "mothers_fathers_mother",
        "mothers_mothers_mother",
    }
    assert len(lookup_relation_term("kollu peran")) == 4
    assert len(lookup_relation_term("great grandson")) == 4
    assert len(lookup_relation_term("kollu pethi")) == 4
    assert len(lookup_relation_term("kollu peththi")) == 4
    assert len(lookup_relation_term("great granddaughter")) == 4

    # All 16 exact 3-gen possessive phrases resolve uniquely
    exact_3gen = [
        ("father's father's father", "fathers_fathers_father"),
        ("father's father's mother", "fathers_fathers_mother"),
        ("father's mother's father", "fathers_mothers_father"),
        ("father's mother's mother", "fathers_mothers_mother"),
        ("mother's father's father", "mothers_fathers_father"),
        ("mother's father's mother", "mothers_fathers_mother"),
        ("mother's mother's father", "mothers_mothers_father"),
        ("mother's mother's mother", "mothers_mothers_mother"),
        ("son's son's son", "sons_sons_son"),
        ("son's son's daughter", "sons_sons_daughter"),
        ("son's daughter's son", "sons_daughters_son"),
        ("son's daughter's daughter", "sons_daughters_daughter"),
        ("daughter's son's son", "daughters_sons_son"),
        ("daughter's son's daughter", "daughters_sons_daughter"),
        ("daughter's daughter's son", "daughters_daughters_son"),
        ("daughter's daughter's daughter", "daughters_daughters_daughter"),
    ]
    for phrase, expected_key in exact_3gen:
        assert [c.patternKey for c in lookup_relation_term(phrase)] == [expected_key]


def test_slice5_bare_chittapa_informal_grandparents_and_ordinals() -> None:
    expected_chithappa = [c.patternKey for c in lookup_relation_term("chithappa")]
    assert expected_chithappa == [
        "fathers_younger_brother",
        "mothers_younger_sisters_husband",
    ]
    for spelling in ("chittapa", "chithapa", "chittappa", "chitappa", "sithappa"):
        assert [c.patternKey for c in lookup_relation_term(spelling)] == expected_chithappa

    assert [c.patternKey for c in lookup_relation_term("dad's mother")] == [
        "paternal_grandmother"
    ]
    assert [c.patternKey for c in lookup_relation_term("dad's father")] == [
        "paternal_grandfather"
    ]
    assert [c.patternKey for c in lookup_relation_term("mom's mother")] == [
        "maternal_grandmother"
    ]
    assert [c.patternKey for c in lookup_relation_term("mom's father")] == [
        "maternal_grandfather"
    ]

    # Ordinal aunt/uncle phrases retain BOTH paternal & maternal candidates when side is unknown
    for term in (
        "periya chittapa",
        "nadu chittapa",
        "chinna chittapa",
        "kadaisi chittapa",
        "elder chittapa",
        "middle chittapa",
        "younger chittapa",
        "youngest chittapa",
    ):
        assert [c.patternKey for c in lookup_relation_term(term)] == expected_chithappa

    expected_chithi = [
        "mothers_younger_sister",
        "fathers_younger_brothers_wife",
    ]
    for term in ("nadu chithi", "kadaisi chithi", "middle chithi", "youngest chithi"):
        assert [c.patternKey for c in lookup_relation_term(term)] == expected_chithi

    assert [c.patternKey for c in lookup_relation_term("periya periyappa")] == [
        "fathers_elder_brother",
        "mothers_elder_sisters_husband",
    ]
    assert [c.patternKey for c in lookup_relation_term("middle periyamma")] == [
        "mothers_elder_sister",
        "fathers_elder_brothers_wife",
    ]

    # Direct sibling and child ordinal forms
    assert [c.patternKey for c in lookup_relation_term("periya anna")] == ["elder_brother"]
    assert [c.patternKey for c in lookup_relation_term("nadu anna")] == ["elder_brother"]
    assert [c.patternKey for c in lookup_relation_term("chinna anna")] == ["elder_brother"]
    assert [c.patternKey for c in lookup_relation_term("kadaisi thambi")] == ["younger_brother"]
    assert [c.patternKey for c in lookup_relation_term("periya akka")] == ["elder_sister"]
    assert [c.patternKey for c in lookup_relation_term("kadaisi thangachi")] == ["younger_sister"]
    assert [c.patternKey for c in lookup_relation_term("periya magan")] == ["son"]
    assert [c.patternKey for c in lookup_relation_term("kadaisi magal")] == ["daughter"]

    assert ALL_KINSHIP_PATTERN_KEYS == frozenset(KINSHIP_PATTERN_BY_KEY.keys())


def test_slice5_ordinal_extractor_and_linear_prescan() -> None:
    import time

    assert extract_tamil_ordinal_modifier("periya anna") == "periya"
    assert extract_tamil_ordinal_modifier("elder chittapa") == "periya"
    assert extract_tamil_ordinal_modifier("nadu chittapa") == "nadu"
    assert extract_tamil_ordinal_modifier("middle chithi") == "nadu"
    assert extract_tamil_ordinal_modifier("chinna thambi") == "chinna"
    assert extract_tamil_ordinal_modifier("younger periyappa") == "chinna"
    assert extract_tamil_ordinal_modifier("kadaisi magal") == "kadaisi"
    assert extract_tamil_ordinal_modifier("youngest chithi") == "kadaisi"
    assert extract_tamil_ordinal_modifier("chittapa") is None
    assert extract_tamil_ordinal_modifier("periyappa") is None
    assert extract_tamil_ordinal_modifier("anna") is None

    matches = prescan_kinship_terms(
        "My nadu chittapa Ramesh and mom's mother Lakshmi met my chithi's husband."
    )
    terms = [m.normalizedTerm for m in matches]
    assert "nadu chittapa" in terms
    assert "chittapa" not in terms  # longest-phrase wins
    assert "mom's mother" in terms
    assert "chithi" in terms  # possessive stem matched
    assert "husband" in terms

    nadu_match = next(m for m in matches if m.normalizedTerm == "nadu chittapa")
    assert nadu_match.patternKeys == (
        "fathers_younger_brother",
        "mothers_younger_sisters_husband",
    )

    mom_mom = next(m for m in matches if m.normalizedTerm == "mom's mother")
    assert mom_mom.patternKeys == ("maternal_grandmother",)

    t0 = time.perf_counter()
    assert prescan_kinship_terms("a" * 50_000) == []
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.05

    # include_basic_direct=False omits bare EN direct nouns while keeping multi-word/Tamil terms
    filtered = prescan_kinship_terms(
        "My son Arun, daughter Priya, father Raj, dad's mother Kamala, nadu chittapa Velu, "
        "periya magan Senthil, uncle Ravi, and cousin Meena.",
        include_basic_direct=False,
    )
    filtered_terms = [m.normalizedTerm for m in filtered]
    for omitted in ("son", "daughter", "father", "mother", "husband", "wife", "brother", "sister"):
        assert omitted not in filtered_terms
    for kept in ("dad's mother", "nadu chittapa", "periya magan", "uncle", "cousin"):
        assert kept in filtered_terms
