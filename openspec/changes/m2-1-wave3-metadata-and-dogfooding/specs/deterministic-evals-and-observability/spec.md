## MODIFIED Requirements

### Requirement: 100% Deterministic Multi-Slice Scorer and Release Gates
The eval scorer SHALL grade Stage 1 entity/claim F1, post-retry schema validity, ungrounded hallucinated edges, and Stage 2 compiler checks deterministically across all 10 English and Tanglish slices, meeting held-out `test.json` gates (`100%` valid JSON, `>= 0.75` English F1, `>= 0.65` Tanglish F1, `<= 5%` hallucinations, `0` no-op hallucinations) while reporting non-gating Stage 1 attribute diagnostics and preserving immutable historical scorecards (`m2_test_scorecard.md`, `m2_1_test_scorecard.md`, `m2_1_wave2_test_scorecard.md`) alongside the versioned Wave 3 3-model scorecard (`evals/reports/m2_1_wave3_test_scorecard.md`).

#### Scenario: Record versioned Wave 3 3-model held-out scorecard honestly without touching historical baselines
- **WHEN** `evals/runner.py` evaluates unmodified frozen `evals/datasets/test.json` across `gemma4:e4b`, `gemini-4-hydrogen`, and `claude-sonnet-5-5` with deterministic `_infer_unambiguous_term_genders()` and the unchanged Wave 2 prompt
- **THEN** the merged report MUST be written to `evals/reports/m2_1_wave3_test_scorecard.md`, preserve all prior scorecards and `test.json` SHA-256 unchanged, keep offline CI replay `--fail-on-gates` green, and transparently record both frontier baseline passes and the Ollama `0.40.23` `gemma4:e4b` runtime drift tracked in GitHub Issue `#54`
