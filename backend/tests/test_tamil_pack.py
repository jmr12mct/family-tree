from __future__ import annotations

from uuid import uuid4

from familytree.kinship import (
    REVERSE_KINSHIP_LEXICON,
    format_kinship_path,
    format_kinship_path_summaries,
    format_kinship_paths,
    lookup_relation_term,
    normalize_relation_term,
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
