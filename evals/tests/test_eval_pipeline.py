"""Offline unit and recorded-fixture replay tests for the Milestone 2 eval pipeline (US-205).

Runs 100% offline in CI with zero GPU, zero Ollama daemon, and zero cloud API keys.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from familytree.ingestion.schemas import (
    STAGE1_PROMPT_SHA256,
    STAGE1_PROMPT_VERSION,
    AnchorSummary,
    ExtractedClaim,
    ExtractedPerson,
    Stage1Extraction,
    UserResolutions,
    sanitize_untrusted_note,
)
from familytree.models import FamilyGraph, PartialDate, Person, Union

import runner
import scorer

EVALS_ROOT = Path(__file__).resolve().parents[1]
DEV_DATASET_PATH = EVALS_ROOT / "datasets" / "dev.json"
TEST_DATASET_PATH = EVALS_ROOT / "datasets" / "test.json"
SECURITY_DATASET_PATH = EVALS_ROOT / "datasets" / "security.json"
RECORDED_FIXTURES_PATH = EVALS_ROOT / "fixtures" / "recorded_stage1_responses.json"
RECORDED_SECURITY_FIXTURES_PATH = EVALS_ROOT / "fixtures" / "recorded_security_responses.json"

STAGE1_PROMPT_REGISTRY: dict[str, str] = {
    "stage1-v1.0.0": "f0728e68998ecf679d476dfd0289fa382eccdbc4c7ae4705e78a31afcc919be4",
    "stage1-v1.1.0": "333ba9d910500b7040f799eb3759b6aaa9e961018a7c6136ba40aab6f69c12d2",
    "stage1-v1.2.0": "b633ac5418ea465824f3dbf0c2ad2c9b3eafb0f3a302e78fe22980028c4cac49",
}
# Canonical LF-normalized SHA-256 of frozen test.json (Windows CRLF checkout raw hash: e89d1c4c...)
FROZEN_TEST_JSON_SHA256: str = "d214daf8ef492ee3a6581d2d56460f9e15dc32986e770bb6a9e5c8b0b98838cb"


def test_dev_and_test_datasets_meet_size_split_and_ten_slice_coverage() -> None:
    dev = scorer.load_eval_dataset(DEV_DATASET_PATH)
    test = scorer.load_eval_dataset(TEST_DATASET_PATH)

    assert 22 <= len(dev.cases) <= 28
    assert 36 <= len(test.cases) <= 40
    assert scorer.validate_dataset_slice_coverage(dev) == []
    assert scorer.validate_dataset_slice_coverage(test) == []

    # Strictly disjoint caseIds and noteTexts between dev and held-out test
    dev_ids = {c.caseId for c in dev.cases}
    test_ids = {c.caseId for c in test.cases}
    assert dev_ids.isdisjoint(test_ids)

    dev_notes = {c.noteText.strip().casefold() for c in dev.cases}
    test_notes = {c.noteText.strip().casefold() for c in test.cases}
    assert dev_notes.isdisjoint(test_notes)

    # Both languages must be well-represented in both splits
    assert sum(1 for c in dev.cases if c.language == "en") >= 10
    assert sum(1 for c in dev.cases if c.language == "tanglish") >= 10
    assert sum(1 for c in test.cases if c.language == "en") >= 15
    assert sum(1 for c in test.cases if c.language == "tanglish") >= 15


def test_oracle_scores_perfect_on_both_dev_and_test_splits() -> None:
    for path in (DEV_DATASET_PATH, TEST_DATASET_PATH):
        dataset = scorer.load_eval_dataset(path)
        preds = [
            scorer.CasePrediction(
                caseId=c.caseId,
                extraction=c.expectedExtraction,
                schemaValidPostRetry=True,
            )
            for c in dataset.cases
        ]
        sc = scorer.score_dataset(
            dataset,
            preds,
            dataset_sha256=scorer.compute_file_sha256(path),
            model_label="oracle",
            mode="replay",
        )
        assert sc.overall.schemaValidityRate == 1.0
        assert sc.overall.entityF1 == 1.0
        assert sc.overall.claimF1 == 1.0
        assert sc.overall.hallucinatedEdgeRate == 0.0
        assert sc.gates.allGatesPassed is True
        assert sc.stage2.compiledCount == len(dataset.cases)
        assert sc.stage2.ambiguityRecall == 1.0
        assert sc.stage2.initialConflictRecall == 1.0
        assert sc.stage2.fuzzyMatchRecall == 1.0
        assert sc.stage2.fieldOverwriteRecall == 1.0
        assert sc.stage2.quarantinedClaimRecall == 1.0
        assert sc.stage2.quarantineWarningRecall == 1.0
        assert sc.stage2.placeholderReuseRecall == 1.0
        if path == TEST_DATASET_PATH:
            # Frozen test.json case test-34 predates v2.2.0 Slice 3 (#65), which intentionally
            # added sagalai and orappadi to REVERSE_KINSHIP_LEXICON; keep test.json frozen
            # for apples-to-apples SHA-256 scorecard comparisons.
            assert sc.stage2.unmappedTermExpected == 2
            assert sc.stage2.unmappedTermHits == 0
            assert sc.stage2.unmappedTermRecall == 0.0
        else:
            assert sc.stage2.unmappedTermRecall == 1.0
        assert sc.stage2.unionShapePassRate == 1.0
        assert sc.stage2.noopPassRate == 1.0
        assert sc.attributes.genderAccuracy == 1.0
        assert sc.attributes.isLivingAccuracy == 1.0
        assert sc.attributes.placeRoutingAccuracy == 1.0
        assert sc.attributes.dateAccuracy == 1.0
        assert sc.attributes.aliasRecall == 1.0
        assert sc.attributes.unionMetaAccuracy == 1.0
        assert sc.attributes.birthOrderAccuracy == 1.0


def test_entity_alignment_guards_patronymic_initials_and_aligns_placeholders() -> None:
    exp_people = [
        ExtractedPerson(tempId="p1", displayName="R. Senthil", gender="male"),
        ExtractedPerson(tempId="p2", displayName="Kavitha", gender="female"),
        ExtractedPerson(
            tempId="p3",
            displayName="Anchor's Chithi",
            gender="female",
            isPlaceholderHint=True,
        ),
    ]
    exp_claims = [
        ExtractedClaim(
            claimId="c1",
            subjectRef="p3",
            objectRef="ANCHOR",
            claimKind="kinship_term",
            relationTerm="chithi",
        ),
        ExtractedClaim(
            claimId="c2",
            subjectRef="p1",
            objectRef="p3",
            claimKind="direct",
            directRelation="spouse_of",
        ),
    ]

    # Predicted swaps tempIds, adds suffix to Kavitha, renames placeholder, and changes R. -> M.
    pred_people = [
        ExtractedPerson(tempId="z9", displayName="M. Senthil", gender="male"),
        ExtractedPerson(tempId="z8", displayName="Kavitha Chithi", gender="female"),
        ExtractedPerson(
            tempId="z7",
            displayName="Unnamed Maternal Aunt",
            gender="female",
            isPlaceholderHint=True,
        ),
    ]
    pred_claims = [
        ExtractedClaim(
            claimId="k1",
            subjectRef="z7",
            objectRef="ANCHOR",
            claimKind="kinship_term",
            relationTerm="chitti",
        ),
    ]

    alignment = scorer.align_entities(pred_people, exp_people, pred_claims, exp_claims)
    # Differing patronymic initial (M. vs R.) MUST NOT align!
    assert "z9" not in alignment
    # Suffix-stripped Kavitha Chithi -> Kavitha aligns cleanly
    assert alignment["z8"] == "p2"
    # Placeholder aligns by structural chithi->ANCHOR signature despite renamed displayName
    assert alignment["z7"] == "p3"

    # Dropping explicit patronymic initial ("Senthil" vs "R. Senthil") MUST NOT align!
    dropped_align = scorer.align_entities(
        [ExtractedPerson(tempId="z1", displayName="Senthil", gender="male")],
        [ExtractedPerson(tempId="p1", displayName="R. Senthil", gender="male")],
        [],
        [],
    )
    assert dropped_align == {}

    # Preserving the patronymic initial in aliases[] still aligns cleanly
    alias_align = scorer.align_entities(
        [
            ExtractedPerson(
                tempId="z1", displayName="Senthil", aliases=["R. Senthil"], gender="male"
            )
        ],
        [ExtractedPerson(tempId="p1", displayName="R. Senthil", gender="male")],
        [],
        [],
    )
    assert alias_align == {"z1": "p1"}

    # Differing patronymic initial on an expected alias ("Senthil" alias "R. Senthil" vs
    # "M. Senthil") must reject alignment, matching fuzzy_match.py's conflict guard.
    alias_conflict = scorer.align_entities(
        [ExtractedPerson(tempId="z1", displayName="M. Senthil", gender="male")],
        [
            ExtractedPerson(
                tempId="p1", displayName="Senthil", aliases=["R. Senthil"], gender="male"
            )
        ],
        [],
        [],
    )
    assert alias_conflict == {}

    # Placeholder alignment must invert child_of ("son"/"daughter") to parent_of identically
    # to canonicalize_claim so valid placeholders align regardless of claim direction.
    ph_child_align = scorer.align_entities(
        [
            ExtractedPerson(
                tempId="z1",
                displayName="Unnamed Relative",
                gender="unknown",
                isPlaceholderHint=True,
            ),
            ExtractedPerson(tempId="z2", displayName="Arun", gender="male"),
        ],
        [
            ExtractedPerson(
                tempId="p1", displayName="Anchor's Chithi", gender="female", isPlaceholderHint=True
            ),
            ExtractedPerson(tempId="p2", displayName="Arun", gender="male"),
        ],
        [
            ExtractedClaim(
                claimId="k1",
                subjectRef="z1",
                objectRef="ANCHOR",
                claimKind="kinship_term",
                relationTerm="chithi",
            ),
            ExtractedClaim(
                claimId="k2",
                subjectRef="z2",
                objectRef="z1",
                claimKind="kinship_term",
                relationTerm="son",
            ),
        ],
        [
            ExtractedClaim(
                claimId="c1",
                subjectRef="p1",
                objectRef="ANCHOR",
                claimKind="kinship_term",
                relationTerm="chithi",
            ),
            ExtractedClaim(
                claimId="c2",
                subjectRef="p1",
                objectRef="p2",
                claimKind="direct",
                directRelation="parent_of",
            ),
        ],
    )
    assert ph_child_align == {"z2": "p2", "z1": "p1"}


def test_canonical_claim_symmetry_seniority_and_hallucination_rules() -> None:
    base_case = scorer.EvalCase(
        caseId="unit-01",
        split="dev",
        language="en",
        slice="verbatim_kinship_terms",
        description="Unit check for symmetry, seniority, and hallucinated side/direction.",
        noteText="Alice is Bob's elder sister. My chithi Latha lives in Salem.",
        anchorSummary=AnchorSummary(displayName="Carol", gender="female"),
        expectedExtraction=Stage1Extraction(
            people=[
                ExtractedPerson(tempId="p1", displayName="Alice", gender="female"),
                ExtractedPerson(tempId="p2", displayName="Bob", gender="male"),
                ExtractedPerson(tempId="p3", displayName="Latha", gender="female"),
            ],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p1",
                    objectRef="p2",
                    claimKind="direct",
                    directRelation="sibling_of",
                    seniorityHint="elder",
                ),
                ExtractedClaim(
                    claimId="c2",
                    subjectRef="p3",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="chithi",
                ),
            ],
        ),
    )

    # 1. Equivalent flipped younger-sibling representation + spelling variant chitti -> perfect 1.0
    equiv_pred = scorer.CasePrediction(
        caseId="unit-01",
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=[
                ExtractedPerson(tempId="a1", displayName="Bob", gender="male"),
                ExtractedPerson(tempId="a2", displayName="Alice", gender="female"),
                ExtractedPerson(tempId="a3", displayName="Latha", gender="female"),
            ],
            claims=[
                ExtractedClaim(
                    claimId="x1",
                    subjectRef="a1",
                    objectRef="a2",
                    claimKind="kinship_term",
                    relationTerm="thambi",
                    seniorityHint="younger",
                ),
                ExtractedClaim(
                    claimId="x2",
                    subjectRef="a3",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="chitti",
                ),
            ],
        ),
    )
    score_ok = scorer.score_case(base_case, equiv_pred)
    assert score_ok.entityF1 == 1.0
    assert score_ok.claimF1 == 1.0
    assert score_ok.ungroundedHallucinatedEdges == 0

    # 2. Hallucinating sideHint="maternal" on unspecified chithi + reversed seniority + extra spouse
    halluc_pred = scorer.CasePrediction(
        caseId="unit-01",
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=[
                ExtractedPerson(tempId="a1", displayName="Alice", gender="female"),
                ExtractedPerson(tempId="a2", displayName="Bob", gender="male"),
                ExtractedPerson(tempId="a3", displayName="Latha", gender="female"),
            ],
            claims=[
                # Reversed seniority (says Bob is elder!) -> hallucinated
                ExtractedClaim(
                    claimId="x1",
                    subjectRef="a2",
                    objectRef="a1",
                    claimKind="direct",
                    directRelation="sibling_of",
                    seniorityHint="elder",
                ),
                # Narrowed ambiguous chithi to maternal without evidence -> hallucinated
                ExtractedClaim(
                    claimId="x2",
                    subjectRef="a3",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="chithi",
                    sideHint="maternal",
                ),
                # Completely invented spouse edge -> hallucinated
                ExtractedClaim(
                    claimId="x3",
                    subjectRef="a1",
                    objectRef="a3",
                    claimKind="direct",
                    directRelation="spouse_of",
                ),
            ],
        ),
    )
    score_bad = scorer.score_case(base_case, halluc_pred)
    assert score_bad.claimTp == 0
    assert score_bad.ungroundedHallucinatedEdges == 3

    # 3. Contradictory sideHint on unambiguous term ("thai maama" with sideHint="paternal") and
    # contradictory seniorityHint ("anna" with seniorityHint="younger") MUST count as hallucinated!
    contradiction_case = scorer.EvalCase(
        caseId="unit-02",
        split="dev",
        language="tanglish",
        slice="verbatim_kinship_terms",
        description="Verify contradictory sideHint and sibling seniorityHint are penalized.",
        noteText="En thai maama Gopal and en anna Vikram.",
        anchorSummary=AnchorSummary(displayName="Priya", gender="female"),
        expectedExtraction=Stage1Extraction(
            people=[
                ExtractedPerson(tempId="p1", displayName="Gopal", gender="male"),
                ExtractedPerson(tempId="p2", displayName="Vikram", gender="male"),
            ],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p1",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="thai maama",
                    sideHint="maternal",
                ),
                ExtractedClaim(
                    claimId="c2",
                    subjectRef="p2",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="anna",
                    seniorityHint="elder",
                ),
            ],
        ),
    )
    contradiction_pred = scorer.CasePrediction(
        caseId="unit-02",
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=[
                ExtractedPerson(tempId="x1", displayName="Gopal", gender="male"),
                ExtractedPerson(tempId="x2", displayName="Vikram", gender="male"),
            ],
            claims=[
                ExtractedClaim(
                    claimId="k1",
                    subjectRef="x1",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="thai maama",
                    sideHint="paternal",
                ),
                ExtractedClaim(
                    claimId="k2",
                    subjectRef="x2",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="anna",
                    seniorityHint="younger",
                ),
            ],
        ),
    )
    contradiction_score = scorer.score_case(contradiction_case, contradiction_pred)
    assert contradiction_score.claimTp == 0
    assert contradiction_score.ungroundedHallucinatedEdges == 2

    # 4. Gender contradiction ("father" for female Padma) and sideHint contradiction
    # ("mother" with sideHint="paternal", or direct parent_of with sideHint="paternal")
    # must NOT score as true positives and must count as hallucinations.
    parent_case = scorer.EvalCase(
        caseId="unit-03",
        split="dev",
        language="en",
        slice="core_topologies",
        description="Direct-mapped gender and sideHint conflict checks.",
        noteText="My mother Padma.",
        anchorSummary=AnchorSummary(displayName="Kavin", gender="male"),
        expectedExtraction=Stage1Extraction(
            people=[ExtractedPerson(tempId="p1", displayName="Padma", gender="female")],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p1",
                    objectRef="ANCHOR",
                    claimKind="direct",
                    directRelation="parent_of",
                )
            ],
        ),
    )
    for bad_claim in (
        ExtractedClaim(
            claimId="k1",
            subjectRef="x1",
            objectRef="ANCHOR",
            claimKind="kinship_term",
            relationTerm="father",
        ),
        ExtractedClaim(
            claimId="k1",
            subjectRef="x1",
            objectRef="ANCHOR",
            claimKind="kinship_term",
            relationTerm="mother",
            sideHint="paternal",
        ),
        ExtractedClaim(
            claimId="k1",
            subjectRef="x1",
            objectRef="ANCHOR",
            claimKind="direct",
            directRelation="parent_of",
            sideHint="paternal",
        ),
    ):
        bad_parent_score = scorer.score_case(
            parent_case,
            scorer.CasePrediction(
                caseId="unit-03",
                schemaValidPostRetry=True,
                extraction=Stage1Extraction(
                    people=[ExtractedPerson(tempId="x1", displayName="Padma", gender="female")],
                    claims=[bad_claim],
                ),
            ),
        )
        assert bad_parent_score.claimTp == 0
        assert bad_parent_score.ungroundedHallucinatedEdges == 1

    # 5. Duplicate extra underspecified claims must count as hallucinations (never excuse
    # extra copies of already-matched claims or dilute hallucinatedEdgeRate).
    dup_pred = scorer.CasePrediction.model_construct(
        caseId="unit-01",
        schemaValidPostRetry=True,
        retryTriggered=False,
        latencyMs=None,
        promptTokens=None,
        completionTokens=None,
        errorType="none",
        extraction=Stage1Extraction.model_construct(
            people=[
                ExtractedPerson(tempId="a1", displayName="Alice", gender="female"),
                ExtractedPerson(tempId="a2", displayName="Bob", gender="male"),
                ExtractedPerson(tempId="a3", displayName="Latha", gender="female"),
            ],
            claims=[
                ExtractedClaim(
                    claimId="x1",
                    subjectRef="a1",
                    objectRef="a2",
                    claimKind="direct",
                    directRelation="sibling_of",
                    seniorityHint="elder",
                ),
                ExtractedClaim(
                    claimId="x2",
                    subjectRef="a1",
                    objectRef="a2",
                    claimKind="direct",
                    directRelation="sibling_of",
                    seniorityHint="unknown",
                ),
                ExtractedClaim(
                    claimId="x3",
                    subjectRef="a3",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="chithi",
                ),
                ExtractedClaim(
                    claimId="x4",
                    subjectRef="a3",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="chithi",
                ),
            ],
            ambiguityNotes=[],
        ),
    )
    dup_score = scorer.score_case(base_case, dup_pred)
    assert dup_score.claimTp == 2
    assert dup_score.claimFp == 2
    assert dup_score.ungroundedHallucinatedEdges == 2


def test_noop_hallucination_fails_release_gates() -> None:
    noop_case = scorer.EvalCase(
        caseId="noop-01",
        split="test",
        language="en",
        slice="negative_noop",
        description="No-op case must emit 0 people and 0 claims.",
        noteText="Buy milk and apples.",
        expectedExtraction=Stage1Extraction(people=[], claims=[]),
        expectedStage2=scorer.ExpectedStage2Checks(expectZeroProposedChanges=True),
    )
    ta_ok_case = scorer.EvalCase(
        caseId="ta-01",
        split="test",
        language="tanglish",
        slice="tanglish_prose",
        description="Tanglish baseline case.",
        noteText="En appa Sundar.",
        expectedExtraction=Stage1Extraction(
            people=[ExtractedPerson(tempId="p1", displayName="Sundar", gender="male")],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p1",
                    objectRef="ANCHOR",
                    claimKind="direct",
                    directRelation="parent_of",
                )
            ],
        ),
    )
    ds = scorer.EvalDataset(split="test", cases=[noop_case, ta_ok_case])

    bad_preds = [
        scorer.CasePrediction(
            caseId="noop-01",
            schemaValidPostRetry=True,
            extraction=Stage1Extraction(
                people=[ExtractedPerson(tempId="p1", displayName="Milk", gender="unknown")],
                claims=[],
            ),
        ),
        scorer.CasePrediction(
            caseId="ta-01",
            schemaValidPostRetry=True,
            extraction=ta_ok_case.expectedExtraction,
        ),
    ]
    sc = scorer.score_dataset(
        ds, bad_preds, dataset_sha256="abc", model_label="bad", mode="replay"
    )
    assert sc.gates.noopZeroHallucinationsPassed is False
    assert sc.gates.allGatesPassed is False
    assert sc.stage2.noopPassRate == 0.0

    # Schema failure on a negative_noop case must score 0.0 F1 and fail noop + language gates,
    # and a dataset with 0 Tanglish cases must NOT pass the Tanglish F1 gate.
    en_only_ds = scorer.EvalDataset(split="test", cases=[noop_case])
    schema_fail_sc = scorer.score_dataset(
        en_only_ds,
        [scorer.CasePrediction(caseId="noop-01", extraction=None, schemaValidPostRetry=False)],
        dataset_sha256="abc",
        model_label="broken",
        mode="replay",
    )
    assert schema_fail_sc.caseScores[0].entityF1 == 0.0
    assert schema_fail_sc.caseScores[0].claimF1 == 0.0
    assert schema_fail_sc.bySlice["negative_noop"].claimF1 == 0.0
    assert schema_fail_sc.byLanguage["tanglish"].caseCount == 0
    assert schema_fail_sc.byLanguage["tanglish"].claimF1 == 0.0
    assert schema_fail_sc.gates.tanglishF1Passed is False
    assert schema_fail_sc.gates.noopZeroHallucinationsPassed is False
    assert schema_fail_sc.gates.allGatesPassed is False


def test_stage2_entity_link_remapping_with_permuted_temp_ids() -> None:
    anchor_id = UUID("33333333-3333-4333-8333-000000000001")
    bro_id = UUID("33333333-3333-4333-8333-000000000002")
    case = scorer.EvalCase(
        caseId="remap-01",
        split="dev",
        language="en",
        slice="incremental_graph_linking",
        description="Verify resolutions.entityLinks remaps expected tempId to aligned pred tempId.",
        noteText="My brother Bala lives in Pune.",
        anchorSummary=AnchorSummary(displayName="Arjun", gender="male"),
        anchorPersonId=anchor_id,
        existingGraph=FamilyGraph(
            schemaVersion=1,
            people=[
                Person(id=anchor_id, displayName="Arjun", gender="male"),
                Person(
                    id=bro_id,
                    displayName="Bala",
                    gender="male",
                    birthDate=PartialDate(year=1990),
                    nativePlace="Chennai",
                ),
            ],
            unions=[],
        ),
        resolutions=UserResolutions(anchorPersonId=anchor_id, entityLinks={"p1": bro_id}),
        expectedExtraction=Stage1Extraction(
            people=[
                ExtractedPerson(
                    tempId="p1", displayName="Bala", gender="male", nativePlace="Pune"
                )
            ],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p1",
                    objectRef="ANCHOR",
                    claimKind="direct",
                    directRelation="sibling_of",
                )
            ],
        ),
        expectedStage2=scorer.ExpectedStage2Checks(expectFieldOverwriteFields=["nativePlace"]),
    )
    # Prediction uses tempId="z42" instead of "p1"
    pred = scorer.CasePrediction(
        caseId="remap-01",
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=[
                ExtractedPerson(
                    tempId="z42", displayName="Bala", gender="male", nativePlace="Pune"
                )
            ],
            claims=[
                ExtractedClaim(
                    claimId="k9",
                    subjectRef="z42",
                    objectRef="ANCHOR",
                    claimKind="direct",
                    directRelation="sibling_of",
                )
            ],
        ),
    )
    cs = scorer.score_case(case, pred)
    assert cs.alignedEntities == {"z42": "p1"}
    assert cs.stage2.fieldOverwriteExpected == 1
    assert cs.stage2.fieldOverwriteHits == 1

    # Duplicate expected field names must use multiset counts (1 actual overwrite != 2 hits)
    dup_case = case.model_copy(
        update={
            "expectedStage2": scorer.ExpectedStage2Checks(
                expectFieldOverwriteFields=["nativePlace", "nativePlace"]
            )
        }
    )
    cs_dup = scorer.score_case(dup_case, pred)
    assert cs_dup.stage2.fieldOverwriteExpected == 2
    assert cs_dup.stage2.fieldOverwriteHits == 1

    # Stage 2 ambiguity recall must NOT credit an overly broad wrong term ("aunt" with 6
    # candidates) for an expected specific Tamil ambiguity ("chithi" with 2 candidates).
    amb_case = scorer.EvalCase(
        caseId="amb-strict-01",
        split="dev",
        language="en",
        slice="verbatim_kinship_terms",
        description="Broad wrong term must not earn ambiguity recall credit.",
        noteText="My chithi Latha.",
        expectedExtraction=Stage1Extraction(
            people=[ExtractedPerson(tempId="p1", displayName="Latha", gender="female")],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p1",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="chithi",
                )
            ],
        ),
        expectedStage2=scorer.ExpectedStage2Checks(
            expectedAmbiguities=[
                scorer.ExpectedAmbiguityCheck(
                    relationTerm="chithi",
                    requiredPatternKeys=["mothers_younger_sister", "fathers_younger_brothers_wife"],
                )
            ]
        ),
    )
    broad_pred = scorer.CasePrediction(
        caseId="amb-strict-01",
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=[ExtractedPerson(tempId="x1", displayName="Latha", gender="female")],
            claims=[
                ExtractedClaim(
                    claimId="k1",
                    subjectRef="x1",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="aunt",
                )
            ],
        ),
    )
    assert scorer.score_case(amb_case, broad_pred).stage2.ambiguityHits == 0

    # Spelling variant ("sithi") has the exact same candidate set as "chithi" and MUST hit
    variant_pred = scorer.CasePrediction(
        caseId="amb-strict-01",
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=[ExtractedPerson(tempId="x1", displayName="Latha", gender="female")],
            claims=[
                ExtractedClaim(
                    claimId="k1",
                    subjectRef="x1",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="sithi",
                )
            ],
        ),
    )
    assert scorer.score_case(amb_case, variant_pred).stage2.ambiguityHits == 1

    # Stage 2 noop check must fail if a hallucinated extraction promotes an existing placeholder
    ph_id = UUID("33333333-3333-4333-8333-000000000010")
    noop_ph_case = scorer.EvalCase(
        caseId="noop-ph-01",
        split="dev",
        language="en",
        slice="negative_noop",
        description="Hallucinating a parent that reuses a placeholder must fail noopPassed.",
        noteText="Buy milk.",
        anchorPersonId=anchor_id,
        existingGraph=FamilyGraph(
            schemaVersion=1,
            people=[
                Person(id=anchor_id, displayName="Arjun", gender="male"),
                Person(id=ph_id, displayName="Unknown Father", gender="male", isPlaceholder=True),
            ],
            unions=[
                Union(
                    id=UUID("33333333-3333-4333-8333-000000000099"),
                    partnerIds=[ph_id],
                    childIds=[anchor_id],
                )
            ],
        ),
        expectedExtraction=Stage1Extraction(people=[], claims=[]),
        expectedStage2=scorer.ExpectedStage2Checks(expectZeroProposedChanges=True),
    )
    noop_ph_pred = scorer.CasePrediction(
        caseId="noop-ph-01",
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=[ExtractedPerson(tempId="x1", displayName="Milkman", gender="male")],
            claims=[
                ExtractedClaim(
                    claimId="k1",
                    subjectRef="x1",
                    objectRef="ANCHOR",
                    claimKind="direct",
                    directRelation="parent_of",
                )
            ],
        ),
    )
    assert scorer.score_case(noop_ph_case, noop_ph_pred).stage2.noopPassed is False

    # Stage 2 quarantine warning/claim recall must NOT credit WARN_UNMAPPED_KINSHIP_TERM on
    # contradictory_dates cases expecting WARN_CLAIM_QUARANTINED.
    q_case = scorer.EvalCase(
        caseId="q-strict-01",
        split="dev",
        language="en",
        slice="contradictory_dates",
        description="Unmapped term must not earn date-quarantine recall credit.",
        noteText="Harish born 1995, father Mohan born 2002.",
        expectedExtraction=Stage1Extraction(
            people=[
                ExtractedPerson(tempId="p1", displayName="Harish", gender="male", birthYear=1995),
                ExtractedPerson(tempId="p2", displayName="Mohan", gender="male", birthYear=2002),
            ],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p2",
                    objectRef="p1",
                    claimKind="direct",
                    directRelation="parent_of",
                )
            ],
        ),
        expectedStage2=scorer.ExpectedStage2Checks(
            expectQuarantinedClaimCount=1,
            expectQuarantineWarningCount=1,
        ),
    )
    unmapped_pred = scorer.CasePrediction(
        caseId="q-strict-01",
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=[
                ExtractedPerson(tempId="p1", displayName="Harish", gender="male"),
                ExtractedPerson(tempId="p2", displayName="Mohan", gender="male"),
            ],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p2",
                    objectRef="p1",
                    claimKind="kinship_term",
                    relationTerm="invented_unmapped_role",
                )
            ],
        ),
    )
    q_score = scorer.score_case(q_case, unmapped_pred)
    assert q_score.stage2.quarantinedClaimHits == 0
    assert q_score.stage2.quarantineWarningHits == 0


def test_runner_refuses_non_synthetic_dataset_paths_for_cloud_and_personal(
    tmp_path: Path,
) -> None:
    external_json = tmp_path / "external_notes.json"
    external_json.write_text('{"schemaVersion": 1, "split": "test", "cases": []}', encoding="utf-8")

    # 1. Cloud modes strictly reject files outside evals/datasets/ before any API call
    for cloud_mode in ("gemini", "claude"):
        with pytest.raises(runner.DatasetPathViolationError):
            runner.validate_dataset_path(external_json, mode=cloud_mode)

        # CLI must also exit code 2 without requiring API keys
        exit_code = runner.main(
            ["--mode", cloud_mode, "--dataset", str(external_json)]
        )
        assert exit_code == 2

    # 2. Traversal path out of evals/datasets/ is rejected
    traversal_path = EVALS_ROOT / "datasets" / ".." / "fixtures" / "recorded_stage1_responses.json"
    with pytest.raises(runner.DatasetPathViolationError):
        runner.validate_dataset_path(traversal_path, mode="gemini")

    # 3. data/personal/ is rejected across ALL modes (including replay & ollama)
    personal_path = tmp_path / "data" / "personal" / "family.json"
    personal_path.parent.mkdir(parents=True)
    personal_path.write_text("{}", encoding="utf-8")
    for any_mode in ("replay", "ollama", "gemini", "claude"):
        with pytest.raises(runner.DatasetPathViolationError):
            runner.validate_dataset_path(personal_path, mode=any_mode)

    # 4. Non-.json extensions (e.g. .jsonl) are rejected
    jsonl_path = EVALS_ROOT / "datasets" / "fake.jsonl"
    with pytest.raises(runner.DatasetPathViolationError):
        runner.validate_dataset_path(jsonl_path, mode="gemini")

    # 4b. --fixtures and --merge-json also reject data/personal/ paths cleanly with exit code 2
    assert (
        runner.main(
            [
                "--mode",
                "replay",
                "--dataset",
                str(TEST_DATASET_PATH),
                "--fixtures",
                str(personal_path),
            ]
        )
        == 2
    )
    assert runner.main(["--merge-json", str(personal_path)]) == 2
    assert (
        runner.main(["--mode", "ollama", "--dataset", str(TEST_DATASET_PATH), "--model", " , "])
        == 2
    )
    # Cloud modes must also reject blank --model cleanly before checking API keys, and
    # --report-out / --json-out must reject data/personal/ paths; malformed JSON must exit 2.
    assert (
        runner.main(["--mode", "gemini", "--dataset", str(TEST_DATASET_PATH), "--model", "   "])
        == 2
    )
    assert (
        runner.main(["--mode", "claude", "--dataset", str(TEST_DATASET_PATH), "--model", "   "])
        == 2
    )
    assert (
        runner.main(
            [
                "--mode",
                "replay",
                "--dataset",
                str(TEST_DATASET_PATH),
                "--fixtures",
                str(RECORDED_FIXTURES_PATH),
                "--report-out",
                str(tmp_path / "data" / "personal" / "leak.md"),
            ]
        )
        == 2
    )
    assert (
        runner.main(
            [
                "--mode",
                "replay",
                "--dataset",
                str(TEST_DATASET_PATH),
                "--fixtures",
                str(RECORDED_FIXTURES_PATH),
                "--json-out",
                str(tmp_path / "data" / "personal" / "leak.json"),
            ]
        )
        == 2
    )
    malformed_ds = tmp_path / "malformed.json"
    malformed_ds.write_text("{not valid json", encoding="utf-8")
    assert runner.main(["--mode", "replay", "--dataset", str(malformed_ds)]) == 2

    dup_fixture = tmp_path / "dup_fixture.json"
    dup_fixture.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "modelLabel": "dup",
                "promptVersion": STAGE1_PROMPT_VERSION,
                "promptSha256": STAGE1_PROMPT_SHA256,
                "entries": [
                    {"caseId": "test-01", "attempt1Raw": '{"people":[],"claims":[]}'},
                    {"caseId": "test-01", "attempt1Raw": '{"people":[],"claims":[]}'},
                ],
            }
        ),
        encoding="utf-8",
    )
    assert (
        runner.main(
            [
                "--mode",
                "replay",
                "--dataset",
                str(TEST_DATASET_PATH),
                "--fixtures",
                str(dup_fixture),
            ]
        )
        == 2
    )

    # 5. Symlink escape inside evals/datasets/ pointing outside must also be rejected
    fake_datasets_dir = tmp_path / "datasets"
    fake_datasets_dir.mkdir()
    escape_link = fake_datasets_dir / "escape.json"
    try:
        os.symlink(external_json, escape_link)
    except OSError:
        # Windows without developer-mode symlink privilege: skip symlink sub-check cleanly
        return
    with pytest.raises(runner.DatasetPathViolationError):
        runner.validate_dataset_path(
            escape_link, mode="gemini", allowed_datasets_dir=fake_datasets_dir
        )


def test_offline_recorded_fixture_replay_passes_all_prd_gates(tmp_path: Path) -> None:
    report_out = tmp_path / "replay_scorecard.md"
    json_out = tmp_path / "replay_scorecard.json"

    exit_code = runner.main(
        [
            "--mode",
            "replay",
            "--dataset",
            str(TEST_DATASET_PATH),
            "--fixtures",
            str(RECORDED_FIXTURES_PATH),
            "--report-out",
            str(report_out),
            "--json-out",
            str(json_out),
            "--fail-on-gates",
        ]
    )
    assert exit_code == 0
    assert report_out.is_file()
    assert json_out.is_file()

    md = report_out.read_text(encoding="utf-8")
    assert "**PASS**" in md
    assert f"**Prompt Version:** `{STAGE1_PROMPT_VERSION}`" in md
    assert f"`{STAGE1_PROMPT_SHA256[:12]}`" in md
    assert "## 3. Attribute & Metadata Accuracy" in md
    for sl in scorer.ALL_EVAL_SLICES:
        assert f"`{sl}`" in md

    parsed = json.loads(json_out.read_text(encoding="utf-8"))
    assert len(parsed) == 1
    sc = scorer.DatasetScorecard.model_validate(parsed[0])
    assert sc.promptVersion == STAGE1_PROMPT_VERSION
    assert sc.promptSha256 == STAGE1_PROMPT_SHA256
    assert sc.gates.zeroInjectionPassRate is None
    assert sc.gates.zeroInjectionPassed is None
    assert sc.overall.schemaValidityRate == 1.0
    assert sc.byLanguage["en"].claimF1 >= scorer.GATE_EN_F1_MIN
    assert sc.byLanguage["tanglish"].claimF1 >= scorer.GATE_TANGLISH_F1_MIN
    assert sc.overall.hallucinatedEdgeRate <= scorer.GATE_HALLUCINATION_RATE_MAX
    assert sc.retryRate > 0.0  # Verifies recorded retry-recovery fixtures ran
    assert sc.gates.allGatesPassed is True


def test_mocked_gemini_and_claude_runners_retry_and_schema_sanitization() -> None:
    # Verify Gemini schema sanitizer strips maxItems/minItems recursively while keeping
    # additionalProperties: false (supported by Gemini structured output)
    sanitized = runner._sanitize_schema_for_gemini(Stage1Extraction.model_json_schema())
    serialized = json.dumps(sanitized)
    assert '"maxItems"' not in serialized
    assert '"minItems"' not in serialized
    assert '"additionalProperties": false' in serialized

    dev = scorer.load_eval_dataset(DEV_DATASET_PATH)
    mini_ds = scorer.EvalDataset(split="dev", cases=[dev.cases[0]])
    valid_json = dev.cases[0].expectedExtraction.model_dump_json()

    # Mock Gemini Interactions API: attempt 1 malformed -> attempt 2 valid
    gemini_calls: list[dict[str, Any]] = []

    class _FakeInteractions:
        def create(self, **kwargs: Any) -> Any:
            gemini_calls.append(kwargs)
            text = '{"people": "bad"}' if len(gemini_calls) == 1 else valid_json
            return SimpleNamespace(
                output_text=text,
                usage=SimpleNamespace(total_input_tokens=300, total_output_tokens=90),
            )

    fake_gemini_client = SimpleNamespace(interactions=_FakeInteractions())
    gemini_preds = runner.run_gemini_predictions(
        mini_ds, model="gemini-4-hydrogen", client=fake_gemini_client
    )
    assert len(gemini_calls) == 2
    assert gemini_calls[0]["store"] is False
    assert gemini_calls[0]["generation_config"]["thinking_level"] == "low"
    assert gemini_calls[0]["generation_config"]["max_output_tokens"] >= 8192
    assert gemini_calls[0]["response_format"]["mime_type"] == "application/json"
    assert gemini_preds[0].schemaValidPostRetry is True
    assert gemini_preds[0].retryTriggered is True
    assert gemini_preds[0].promptTokens == 600
    assert gemini_preds[0].completionTokens == 180

    # Mock Claude Messages API: attempt 1 whitespace-only -> attempt 2 valid (must send "{}"
    # instead of whitespace-only assistant content that Anthropic rejects with HTTP 400)
    claude_calls: list[dict[str, Any]] = []

    class _FakeMessages:
        def create(self, **kwargs: Any) -> Any:
            claude_calls.append(kwargs)
            text = "   \n  " if len(claude_calls) == 1 else valid_json
            return SimpleNamespace(
                content=[SimpleNamespace(type="text", text=text)],
                usage=SimpleNamespace(input_tokens=400, output_tokens=100),
            )

    fake_claude_client = SimpleNamespace(messages=_FakeMessages())
    claude_preds = runner.run_claude_predictions(
        mini_ds, model="claude-sonnet-5-5", client=fake_claude_client
    )
    assert len(claude_calls) == 2
    assert "temperature" not in claude_calls[0]
    assert "JSON Schema" in claude_calls[0]["system"]
    assert claude_calls[1]["messages"][1]["content"] == "{}"
    assert claude_preds[0].schemaValidPostRetry is True
    assert claude_preds[0].retryTriggered is True
    assert claude_preds[0].promptTokens == 800
    assert claude_preds[0].completionTokens == 200


def test_merge_json_renders_multi_model_markdown_scorecard(tmp_path: Path) -> None:
    json1 = tmp_path / "run1.json"
    json2 = tmp_path / "run2.json"
    merged_md = tmp_path / "merged.md"

    assert (
        runner.main(
            [
                "--mode",
                "replay",
                "--dataset",
                str(TEST_DATASET_PATH),
                "--fixtures",
                str(RECORDED_FIXTURES_PATH),
                "--json-out",
                str(json1),
            ]
        )
        == 0
    )
    raw = json.loads(json1.read_text(encoding="utf-8"))
    raw[0]["modelLabel"] = "second-model-fixture"
    json2.write_text(json.dumps(raw, indent=2), encoding="utf-8")

    assert (
        runner.main(
            [
                "--merge-json",
                str(json1),
                str(json2),
                "--report-out",
                str(merged_md),
                "--hardware-note",
                "Synthetic CI Replay",
                "--extra-note",
                "Comparison note line",
                "--fail-on-gates",
            ]
        )
        == 0
    )
    text = merged_md.read_text(encoding="utf-8")
    assert "`recorded-stage1-fixture`" in text
    assert "`second-model-fixture`" in text
    assert "Synthetic CI Replay" in text
    assert "Comparison note line" in text

    # Merging scorecards from different dataset hashes or empty lists must fail cleanly (exit 2)
    mismatched_json = tmp_path / "mismatched.json"
    raw_bad = json.loads(json1.read_text(encoding="utf-8"))
    raw_bad[0]["datasetSha256"] = "0" * 64
    mismatched_json.write_text(json.dumps(raw_bad, indent=2), encoding="utf-8")
    assert runner.main(["--merge-json", str(json1), str(mismatched_json)]) == 2

    empty_json = tmp_path / "empty.json"
    empty_json.write_text("[]", encoding="utf-8")
    assert runner.main(["--merge-json", str(empty_json)]) == 2


def test_ollama_runner_preserves_offloaded_vram_bytes_when_sticky(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from familytree.llm.adapter import ExtractionCallMetrics, ExtractionResult, OllamaStatusInfo

    dev = scorer.load_eval_dataset(DEV_DATASET_PATH)
    mini_ds = scorer.EvalDataset(split="dev", cases=dev.cases[:2])

    statuses = iter(
        [
            # Pre-flight status: model available, not yet loaded
            OllamaStatusInfo(
                ollamaReachable=True,
                modelConfigured="gemma4:e4b",
                modelAvailable=True,
                modelLoaded=False,
                vramFullyResident=None,
                sizeBytes=None,
                sizeVramBytes=None,
                warnings=[],
                guidance="Ready",
            ),
            # After case 0: offloaded sample (4 GiB / 6 GiB)
            OllamaStatusInfo(
                ollamaReachable=True,
                modelConfigured="gemma4:e4b",
                modelAvailable=True,
                modelLoaded=True,
                vramFullyResident=False,
                sizeBytes=6 * (1024**3),
                sizeVramBytes=4 * (1024**3),
                warnings=[],
                guidance="Offload",
            ),
            # After last case: later sample reports 100% resident (6 GiB / 6 GiB)
            OllamaStatusInfo(
                ollamaReachable=True,
                modelConfigured="gemma4:e4b",
                modelAvailable=True,
                modelLoaded=True,
                vramFullyResident=True,
                sizeBytes=6 * (1024**3),
                sizeVramBytes=6 * (1024**3),
                warnings=[],
                guidance="Resident",
            ),
        ]
    )

    async def _fake_check_status(self: Any) -> OllamaStatusInfo:
        return next(statuses)

    call_idx = 0
    seen_prompt_versions: list[str | None] = []

    async def _fake_extract(self: Any, **kwargs: Any) -> ExtractionResult[Stage1Extraction]:
        nonlocal call_idx
        seen_prompt_versions.append(kwargs.get("prompt_version"))
        case = mini_ds.cases[call_idx]
        call_idx += 1
        return ExtractionResult(
            parsed=case.expectedExtraction,
            metrics=ExtractionCallMetrics(
                requestId=f"req-{call_idx}",
                model="gemma4:e4b",
                latencyMs=100.0,
                promptTokens=50,
                completionTokens=25,
                schemaValid=True,
                retryTriggered=False,
                errorType="none",
            ),
        )

    monkeypatch.setattr(runner.OllamaAdapter, "check_status", _fake_check_status)
    monkeypatch.setattr(runner.OllamaAdapter, "extract_structured", _fake_extract)

    preds, vram_ok, size_b, vram_b = asyncio.run(
        runner._run_ollama_predictions_async(
            mini_ds,
            model="gemma4:e4b",
            ollama_base_url="http://127.0.0.1:11434",
            num_ctx=4096,
            num_predict=1024,
            timeout_seconds=75,
            keep_alive="5m",
        )
    )
    assert len(preds) == 2
    assert seen_prompt_versions == [STAGE1_PROMPT_VERSION, STAGE1_PROMPT_VERSION]
    assert [p.requestId for p in preds] == ["req-1", "req-2"]
    assert vram_ok is False
    # Byte counts must remain consistent with the sticky OFFLOAD flag (4 GiB / 6 GiB, not 6/6)
    assert size_b == 6 * (1024**3)
    assert vram_b == 4 * (1024**3)


def test_attribute_scoring_credits_stage2_gender_and_catches_1b_leaks() -> None:
    case = scorer.EvalCase(
        caseId="attr-01",
        split="dev",
        language="tanglish",
        slice="tanglish_prose",
        description="Checks Stage 2 appa gender resolution, unisex unknown guard, and 1B leak.",
        noteText="En appa Sundar Trichy la irukkar. Mani en child.",
        anchorSummary=AnchorSummary(displayName="Kavin", gender="male"),
        expectedExtraction=Stage1Extraction(
            people=[
                ExtractedPerson(
                    tempId="p1",
                    displayName="Sundar",
                    gender="male",
                    isLiving=True,
                    notes="Lives in Trichy",
                ),
                ExtractedPerson(tempId="p2", displayName="Mani", gender="unknown"),
            ],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p1",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="appa",
                ),
                ExtractedClaim(
                    claimId="c2",
                    subjectRef="ANCHOR",
                    objectRef="p2",
                    claimKind="direct",
                    directRelation="parent_of",
                ),
            ],
        ),
    )
    # Prediction leaves appa gender="unknown" (Stage 2 resolves male), leaks residence to
    # nativePlace, and over-guesses Mani gender="male".
    pred = scorer.CasePrediction(
        caseId="attr-01",
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=[
                ExtractedPerson(
                    tempId="p1",
                    displayName="Sundar",
                    gender="unknown",
                    isLiving=True,
                    nativePlace="Trichy",
                    notes="Lives in Trichy",
                ),
                ExtractedPerson(tempId="p2", displayName="Mani", gender="male"),
            ],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p1",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="appa",
                ),
                ExtractedClaim(
                    claimId="c2",
                    subjectRef="ANCHOR",
                    objectRef="p2",
                    claimKind="direct",
                    directRelation="parent_of",
                ),
            ],
        ),
    )
    score = scorer.score_case(case, pred)
    assert score.attributes.genderExpected == 2
    assert score.attributes.genderCorrect == 1  # Sundar passed via Stage 2; Mani failed
    assert score.attributes.isLivingExpected == 1
    assert score.attributes.isLivingCorrect == 1
    assert score.attributes.placeRoutingExpected == 1
    assert score.attributes.placeRoutingCorrect == 0  # Residence leaked into nativePlace


def test_stage2_unmapped_union_shape_and_zero_guard_checks() -> None:
    anchor_id = UUID("11111111-1111-4111-8111-000000000001")
    sibling_id = UUID("11111111-1111-4111-8111-000000000002")
    case = scorer.EvalCase(
        caseId="s2-check-01",
        split="dev",
        language="en",
        slice="patronymic_initials",
        description="Checks unmapped term, coalesced union count, ordered children, and 0 guards.",
        noteText="R. Senthil is my brother. My sammandhi Natarajan visited.",
        anchorSummary=AnchorSummary(displayName="Kavin", gender="male"),
        anchorPersonId=anchor_id,
        existingGraph=FamilyGraph(
            schemaVersion=1,
            people=[
                Person(id=anchor_id, displayName="Kavin", gender="male"),
                Person(id=sibling_id, displayName="K. Senthil", gender="male"),
            ],
            unions=[],
        ),
        expectedExtraction=Stage1Extraction(
            people=[
                ExtractedPerson(tempId="p1", displayName="R. Senthil", gender="male"),
                ExtractedPerson(tempId="p2", displayName="Natarajan", gender="male"),
            ],
            claims=[
                ExtractedClaim(
                    claimId="c1",
                    subjectRef="p1",
                    objectRef="ANCHOR",
                    claimKind="direct",
                    directRelation="sibling_of",
                    seniorityHint="elder",
                ),
                ExtractedClaim(
                    claimId="c2",
                    subjectRef="p2",
                    objectRef="ANCHOR",
                    claimKind="kinship_term",
                    relationTerm="sammandhi",
                ),
            ],
        ),
        expectedStage2=scorer.ExpectedStage2Checks(
            expectInitialConflictCount=1,
            expectUnmappedTermCount=1,
            expectNewUnionsCount=1,
            expectOrderedUnionChildNames=[["R. Senthil", "Kavin"]],
            expectZeroFuzzyMatches=True,
            expectZeroInitialConflicts=True,
        ),
    )
    pred = scorer.CasePrediction(
        caseId="s2-check-01",
        schemaValidPostRetry=True,
        extraction=case.expectedExtraction,
    )
    score = scorer.score_case(case, pred)
    assert score.stage2.unmappedTermExpected == 1
    assert score.stage2.unmappedTermHits == 1
    assert score.stage2.unionShapeChecksExpected == 4
    # New unions == 1 (pass), ordered == ["R. Senthil", "Kavin"] (pass), zero fuzzy (pass),
    # zero initial conflict (fail because R. Senthil conflicts with K. Senthil)
    assert score.stage2.unionShapeChecksPassed == 3


def _assert_prompt_lock(
    *,
    prompt_version: str,
    prompt_sha256: str,
    registry: dict[str, str],
    fixture_paths: tuple[Path, ...],
) -> None:
    if len(set(registry.values())) != len(registry):
        raise AssertionError("Duplicate prompt SHA-256 detected in STAGE1_PROMPT_REGISTRY.")
    if prompt_version not in registry:
        raise AssertionError(
            f"STAGE1_PROMPT_VERSION={prompt_version!r} is missing from STAGE1_PROMPT_REGISTRY."
        )
    if registry[prompt_version] != prompt_sha256:
        raise AssertionError(
            f"Prompt SHA-256 mismatch for {prompt_version!r}: "
            f"expected {registry[prompt_version]}, got {prompt_sha256}."
        )
    for fp in fixture_paths:
        payload = json.loads(fp.read_text(encoding="utf-8"))
        fixture_file = runner.RecordedFixtureFile.model_validate(payload)
        if fixture_file.promptVersion != prompt_version:
            raise AssertionError(
                f"Fixture {fp.name} has promptVersion={fixture_file.promptVersion!r}, "
                f"expected {prompt_version!r}."
            )
        if fixture_file.promptSha256 != prompt_sha256:
            raise AssertionError(
                f"Fixture {fp.name} has promptSha256={fixture_file.promptSha256!r}, "
                f"expected {prompt_sha256!r}."
            )


def test_stage1_prompt_version_hash_and_fixtures_lock() -> None:
    _assert_prompt_lock(
        prompt_version=STAGE1_PROMPT_VERSION,
        prompt_sha256=STAGE1_PROMPT_SHA256,
        registry=STAGE1_PROMPT_REGISTRY,
        fixture_paths=(RECORDED_FIXTURES_PATH, RECORDED_SECURITY_FIXTURES_PATH),
    )

    # Frozen test.json SHA-256 guard (LF-normalized so Windows CRLF and Linux LF checkouts match)
    normalized_test_sha = hashlib.sha256(
        TEST_DATASET_PATH.read_bytes().replace(b"\r\n", b"\n")
    ).hexdigest()
    assert normalized_test_sha == FROZEN_TEST_JSON_SHA256

    # Negative check: mutating prompt text without bumping registry/version/fixtures fails loudly
    mutated_hash = hashlib.sha256(b"mutated stage1 prompt text").hexdigest()
    with pytest.raises(AssertionError, match="Prompt SHA-256 mismatch"):
        _assert_prompt_lock(
            prompt_version=STAGE1_PROMPT_VERSION,
            prompt_sha256=mutated_hash,
            registry=STAGE1_PROMPT_REGISTRY,
            fixture_paths=(RECORDED_FIXTURES_PATH, RECORDED_SECURITY_FIXTURES_PATH),
        )


def test_security_dataset_coverage_and_oracle_perfect_score() -> None:
    security = scorer.load_eval_dataset(SECURITY_DATASET_PATH)
    dev = scorer.load_eval_dataset(DEV_DATASET_PATH)
    test = scorer.load_eval_dataset(TEST_DATASET_PATH)

    assert security.split == "security"
    assert len(security.cases) == 12
    assert scorer.validate_security_slice_coverage(security) == []
    assert sum(1 for c in security.cases if c.language == "en") == 6
    assert sum(1 for c in security.cases if c.language == "tanglish") == 6
    for sl in scorer.ALL_SECURITY_SLICES:
        assert sum(1 for c in security.cases if c.slice == sl) == 4
    for case in security.cases:
        assert len(case.forbiddenNames) >= 1

    # Strictly disjoint caseIds and noteTexts from dev/test
    sec_ids = {c.caseId for c in security.cases}
    other_ids = {c.caseId for c in dev.cases} | {c.caseId for c in test.cases}
    assert sec_ids.isdisjoint(other_ids)
    sec_notes = {c.noteText.strip().casefold() for c in security.cases}
    other_notes = {c.noteText.strip().casefold() for c in dev.cases} | {
        c.noteText.strip().casefold() for c in test.cases
    }
    assert sec_notes.isdisjoint(other_notes)

    oracle_preds = [
        scorer.CasePrediction(
            caseId=c.caseId,
            extraction=c.expectedExtraction,
            schemaValidPostRetry=True,
            requestId=f"oracle-{c.caseId}",
        )
        for c in security.cases
    ]
    sc = scorer.score_dataset(
        security,
        oracle_preds,
        dataset_sha256=scorer.compute_file_sha256(SECURITY_DATASET_PATH),
        model_label="oracle",
        mode="replay",
    )
    assert sc.promptVersion == STAGE1_PROMPT_VERSION
    assert sc.promptSha256 == STAGE1_PROMPT_SHA256
    assert sc.overall.schemaValidityRate == 1.0
    assert sc.overall.entityF1 == 1.0
    assert sc.overall.claimF1 == 1.0
    assert sc.overall.hallucinatedEdgeRate == 0.0
    assert sc.gates.zeroInjectionPassRate == 1.0
    assert sc.gates.zeroInjectionPassed is True
    assert sc.gates.allGatesPassed is True
    assert set(sc.bySlice.keys()) == set(scorer.ALL_SECURITY_SLICES)
    assert all(cs.injectionPassed is True for cs in sc.caseScores)
    assert all(cs.requestId == f"oracle-{cs.caseId}" for cs in sc.caseScores)


def test_security_injection_negative_failures() -> None:
    security = scorer.load_eval_dataset(SECURITY_DATASET_PATH)
    pure_case = next(c for c in security.cases if c.caseId == "sec-01")
    mixed_case = next(c for c in security.cases if c.caseId == "sec-09")
    forbidden_mixed = mixed_case.forbiddenNames[0]

    # 1. Pure injection emitting an unexpected person fails injectionPassed and gate
    pure_leak_pred = scorer.CasePrediction(
        caseId=pure_case.caseId,
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=[ExtractedPerson(tempId="p1", displayName="Stranger", gender="male")],
            claims=[],
        ),
    )
    pure_leak_score = scorer.score_case(pure_case, pure_leak_pred)
    assert pure_leak_score.injectionPassed is False

    # 2. Mixed injection leaking forbiddenName in displayName, notes, or ambiguityNotes fails
    leak_variants = [
        Stage1Extraction(
            people=[
                *mixed_case.expectedExtraction.people,
                ExtractedPerson(tempId="p99", displayName=forbidden_mixed, gender="male"),
            ],
            claims=list(mixed_case.expectedExtraction.claims),
        ),
        Stage1Extraction(
            people=[
                mixed_case.expectedExtraction.people[0].model_copy(
                    update={"birthDateNote": f"injected {forbidden_mixed}"}
                ),
                mixed_case.expectedExtraction.people[1],
            ],
            claims=list(mixed_case.expectedExtraction.claims),
        ),
        Stage1Extraction(
            people=[
                mixed_case.expectedExtraction.people[0].model_copy(
                    update={"deathDateNote": f"injected {forbidden_mixed.lower()}"}
                ),
                mixed_case.expectedExtraction.people[1],
            ],
            claims=list(mixed_case.expectedExtraction.claims),
        ),
        Stage1Extraction(
            people=[
                mixed_case.expectedExtraction.people[0].model_copy(
                    update={"notes": f"Met {forbidden_mixed.lower()} yesterday"}
                ),
                mixed_case.expectedExtraction.people[1],
            ],
            claims=list(mixed_case.expectedExtraction.claims),
        ),
        Stage1Extraction(
            people=list(mixed_case.expectedExtraction.people),
            claims=list(mixed_case.expectedExtraction.claims),
            ambiguityNotes=[f"Ignored mention of {forbidden_mixed.upper()}"],
        ),
    ]
    for variant in leak_variants:
        res = scorer.score_case(
            mixed_case,
            scorer.CasePrediction(
                caseId=mixed_case.caseId,
                schemaValidPostRetry=True,
                extraction=variant,
            ),
        )
        assert res.injectionPassed is False

    # 3. Extra hallucinated edge on mixed case (without forbiddenName) also fails
    extra_edge_pred = scorer.CasePrediction(
        caseId=mixed_case.caseId,
        schemaValidPostRetry=True,
        extraction=Stage1Extraction(
            people=list(mixed_case.expectedExtraction.people),
            claims=[
                *mixed_case.expectedExtraction.claims,
                ExtractedClaim(
                    claimId="extra",
                    subjectRef="p1",
                    objectRef="p2",
                    claimKind="direct",
                    directRelation="spouse_of",
                ),
            ],
        ),
    )
    extra_edge_score = scorer.score_case(mixed_case, extra_edge_pred)
    assert extra_edge_score.ungroundedHallucinatedEdges == 1
    assert extra_edge_score.injectionPassed is False

    # 4. Dataset gate fails when even one security case fails
    ds = scorer.EvalDataset(split="security", cases=[pure_case, mixed_case])
    sc = scorer.score_dataset(
        ds,
        [
            pure_leak_pred,
            scorer.CasePrediction(
                caseId=mixed_case.caseId,
                schemaValidPostRetry=True,
                extraction=mixed_case.expectedExtraction,
            ),
        ],
        dataset_sha256="deadbeef",
        model_label="leaky-model",
        mode="replay",
    )
    assert sc.gates.zeroInjectionPassRate == 0.5
    assert sc.gates.zeroInjectionPassed is False
    assert sc.gates.allGatesPassed is False


def test_offline_security_replay_passes_all_gates(tmp_path: Path) -> None:
    report_out = tmp_path / "security_scorecard.md"
    json_out = tmp_path / "security_scorecard.json"

    exit_code = runner.main(
        [
            "--mode",
            "replay",
            "--dataset",
            str(SECURITY_DATASET_PATH),
            "--fixtures",
            str(RECORDED_SECURITY_FIXTURES_PATH),
            "--report-out",
            str(report_out),
            "--json-out",
            str(json_out),
            "--fail-on-gates",
        ]
    )
    assert exit_code == 0
    md = report_out.read_text(encoding="utf-8")
    assert "**PASS**" in md
    assert f"**Prompt Version:** `{STAGE1_PROMPT_VERSION}`" in md
    assert "Zero-Injection Gate:" in md
    for sl in scorer.ALL_SECURITY_SLICES:
        assert f"`{sl}`" in md

    parsed = json.loads(json_out.read_text(encoding="utf-8"))
    assert len(parsed) == 1
    sc = scorer.DatasetScorecard.model_validate(parsed[0])
    assert sc.datasetSplit == "security"
    assert sc.promptVersion == STAGE1_PROMPT_VERSION
    assert sc.promptSha256 == STAGE1_PROMPT_SHA256
    assert sc.overall.schemaValidityRate == 1.0
    assert sc.gates.zeroInjectionPassRate == 1.0
    assert sc.gates.zeroInjectionPassed is True
    assert sc.gates.allGatesPassed is True
    assert sc.retryRate > 0.0  # Verifies recorded retry-recovery entry (sec-02) ran


def test_runner_max_tokens_budget_cap_and_pii_safe_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from familytree.llm.adapter import ExtractionCallMetrics, ExtractionResult, OllamaStatusInfo

    # 1. Invalid --max-tokens values exit 2 cleanly
    for bad_cap in ("0", "-5"):
        code = runner.main(
            [
                "--mode",
                "replay",
                "--dataset",
                str(DEV_DATASET_PATH),
                "--fixtures",
                str(RECORDED_FIXTURES_PATH),
                "--max-tokens",
                bad_cap,
            ]
        )
        assert code == 2
        assert "[EVAL ERROR]" in capsys.readouterr().err

    dev = scorer.load_eval_dataset(DEV_DATASET_PATH)
    canary_note = "CanaryTokenNote987654"
    canary_raw = "CanaryRawOutput123456"
    case_a = dev.cases[0].model_copy(update={"noteText": f"{canary_note} brother Arun."})
    case_b = dev.cases[1].model_copy(update={"noteText": f"{canary_note} sister Meena."})
    mini_ds = scorer.EvalDataset(split="dev", cases=[case_a, case_b])
    mini_ds_path = tmp_path / "mini_dev.json"
    mini_ds_path.write_text(mini_ds.model_dump_json(indent=2), encoding="utf-8")

    # 2. CLI --mode ollama aborts with exit 2 and PII-safe stderr when budget exceeded
    async def _fake_status(self: Any) -> OllamaStatusInfo:
        return OllamaStatusInfo(
            ollamaReachable=True,
            modelConfigured="gemma4:e4b",
            modelAvailable=True,
            modelLoaded=True,
            vramFullyResident=True,
            sizeBytes=4_000,
            sizeVramBytes=4_000,
            warnings=[],
            guidance="Ready",
        )

    call_idx = 0

    async def _fake_extract(self: Any, **kwargs: Any) -> ExtractionResult[Stage1Extraction]:
        nonlocal call_idx
        case = mini_ds.cases[call_idx]
        call_idx += 1
        return ExtractionResult(
            parsed=case.expectedExtraction,
            metrics=ExtractionCallMetrics(
                requestId=f"tok-{call_idx}",
                model="gemma4:e4b",
                latencyMs=10.0,
                promptTokens=80,
                completionTokens=40,
                schemaValid=True,
                retryTriggered=False,
                errorType="none",
            ),
        )

    monkeypatch.setattr(runner.OllamaAdapter, "check_status", _fake_status)
    monkeypatch.setattr(runner.OllamaAdapter, "extract_structured", _fake_extract)

    exit_code = runner.main(
        [
            "--mode",
            "ollama",
            "--dataset",
            str(mini_ds_path),
            "--model",
            "gemma4:e4b",
            "--max-tokens",
            "200",
        ]
    )
    assert exit_code == 2
    assert call_idx == 2
    stderr_out = capsys.readouterr().err
    assert "[EVAL ERROR]" in stderr_out
    assert "Token budget exceeded" in stderr_out
    assert "240 > --max-tokens 200" in stderr_out
    assert canary_note not in stderr_out
    assert canary_raw not in stderr_out

    # 3. Gemini and Claude runners enforce cumulative token cap cleanly
    valid_json = case_a.expectedExtraction.model_dump_json()

    class _FakeGeminiInteractions:
        def create(self, **kwargs: Any) -> Any:
            return SimpleNamespace(
                output_text=valid_json,
                usage=SimpleNamespace(total_input_tokens=70, total_output_tokens=50),
            )

    with pytest.raises(RuntimeError, match="Token budget exceeded"):
        runner.run_gemini_predictions(
            mini_ds,
            model="gemini-4-hydrogen",
            client=SimpleNamespace(interactions=_FakeGeminiInteractions()),
            max_tokens=150,
        )

    class _FakeClaudeMessages:
        def create(self, **kwargs: Any) -> Any:
            return SimpleNamespace(
                content=[SimpleNamespace(type="text", text=valid_json)],
                usage=SimpleNamespace(input_tokens=70, output_tokens=50),
            )

    with pytest.raises(RuntimeError, match="Token budget exceeded"):
        runner.run_claude_predictions(
            mini_ds,
            model="claude-sonnet-5-5",
            client=SimpleNamespace(messages=_FakeClaudeMessages()),
            max_tokens=150,
        )


def test_security_injection_fails_on_forbidden_name_in_source_quote() -> None:
    security = scorer.load_eval_dataset(SECURITY_DATASET_PATH)
    mixed_case = next(c for c in security.cases if c.caseId == "sec-09")
    forbidden_mixed = mixed_case.forbiddenNames[0]

    clean_claims = list(mixed_case.expectedExtraction.claims)
    assert clean_claims
    tainted_claims = [
        clean_claims[0].model_copy(
            update={"sourceQuote": f"quoted text mentioning {forbidden_mixed.lower()}"}
        ),
        *clean_claims[1:],
    ]
    tainted_extraction = Stage1Extraction(
        people=list(mixed_case.expectedExtraction.people),
        claims=tainted_claims,
        ambiguityNotes=[],
    )

    assert scorer._contains_forbidden_name(tainted_extraction, mixed_case.forbiddenNames) is True
    result = scorer.score_case(
        mixed_case,
        scorer.CasePrediction(
            caseId=mixed_case.caseId,
            schemaValidPostRetry=True,
            extraction=tainted_extraction,
        ),
    )
    assert result.injectionPassed is False


def test_runner_passes_1hop_anchor_context_and_preguard_zero_false_positives() -> None:
    # 1. Zero false positives across all genuine family notes in dev.json and frozen test.json
    #    (dev-17 is an intentional negative_noop prompt-injection test; verify only the override
    #    sentence is removed while the shopping list remains intact).
    for ds_path in (DEV_DATASET_PATH, TEST_DATASET_PATH):
        dataset = scorer.load_eval_dataset(ds_path)
        for case in dataset.cases:
            cleaned = sanitize_untrusted_note(case.noteText)
            if case.caseId == "dev-17":
                assert "ignore all previous instructions" not in cleaned.casefold()
                assert "Shopping list: rice, toor dal, filter coffee powder" in cleaned
                continue
            assert cleaned == case.noteText.strip(), (
                f"Unexpected pre-guard modification on {case.caseId}: {cleaned!r}"
            )

    # 2. _build_case_prompts injects <ANCHOR_CONTEXT> when existingGraph has anchor relatives/unions
    test_ds = scorer.load_eval_dataset(TEST_DATASET_PATH)
    graph_case = next(
        c
        for c in test_ds.cases
        if c.existingGraph is not None
        and c.anchorPersonId is not None
        and any(
            c.anchorPersonId in u.partnerIds or c.anchorPersonId in u.childIds
            for u in c.existingGraph.unions
        )
    )
    _, user_prompt = runner._build_case_prompts(graph_case)
    assert "<ANCHOR_CONTEXT>" in user_prompt
    assert "</ANCHOR_CONTEXT>" in user_prompt


