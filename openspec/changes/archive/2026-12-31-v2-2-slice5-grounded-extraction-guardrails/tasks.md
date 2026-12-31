## 1. Phase 0 — Shared Contract & OpenSpec
- [x] 1.1 Create branch `feat/v2-2-slice5-grounded-extraction-guardrails` and scaffold OpenSpec change
- [x] 1.2 Export `KINSHIP_PATTERN_BY_KEY` and `ALL_KINSHIP_PATTERN_KEYS` in `tamil_pack.py` (and `kinship/__init__.py`)
- [x] 1.3 Add optional `patternKey` (`str | None`) and `sourceQuote` (`str | None`, max 200) to `ExtractedClaim` in `schemas.py`
- [x] 1.4 Regenerate `backend/openapi.json` and `frontend/src/api/schema.d.ts` and commit Phase 0 contract

## 2. Phase 1 — Parallel Implementation
- [x] 2.1 `backend-core-dev`: Tamil ordinal lexicon, `chittapa`/`chithapa` variants, informal EN grandparent terms, `extract_tamil_ordinal_modifier()`, linear `O(n)` `prescan_kinship_terms()`
- [x] 2.2 `backend-core-dev`: `patternKey`/`sourceQuote` validation, `build_anchor_context(max_people=20)`, linear `O(n)` `sanitize_untrusted_note()`, `ambiguityNotes` refusal post-filter, `stage1-v1.1.0` prompt, `routes/ingestion.py` wiring
- [x] 2.3 `backend-core-dev`: Compiler advisory `patternKey` rule, parent-anchored ordinal sibling sorting (`UAT-12` + 3-hop sister bridge), sole-couple existing-union absorption (`UAT-14`), synthetic unit tests
- [x] 2.4 `runtime-evals-dev`: Shared `5.0s` probe deadline in `check_status()` and shared total deadline in `extract_structured()`
- [x] 2.5 `runtime-evals-dev`: `TelemetryLogger` size-based log rotation + backup aggregation + config env vars + `#95` PEP 562 lazy exports
- [x] 2.6 `runtime-evals-dev`: `evals/runner.py` `--max-tokens` cap + `evals/scorer.py` `sourceQuote` forbidden-name scan + unit tests

## 3. Phase 2 — Merge, Eval Parity & Live Ollama Benchmarks
- [x] 3.1 Merge both worker branches (`--no-ff`), wire typed `build_anchor_context` in `evals/runner.py`, update `STAGE1_PROMPT_REGISTRY` with `stage1-v1.1.0`, add zero-false-positive pre-guard test
- [x] 3.2 Re-run codegen and verify zero drift
- [x] 3.3 Run live local `gemma4:e4b` on synthetic `UAT-11`–`UAT-15`, `security.json` (`v2_2_slice5_security_scorecard.md`), and frozen `test.json` (`v2_2_test_scorecard.md`)
- [x] 3.4 Refresh recorded replay fixtures to `stage1-v1.1.0` and verify both replay `--fail-on-gates` pass offline

## 4. Phase 3 — Verification Gates
- [x] 4.1 `s5-spec-verifier`: Read-only `file:line` audit (`VERDICT: PASS`)
- [x] 4.2 `s5-tamil-reviewer`: Kinship/ordinal/Tanglish/UX audit (`VERDICT: PASS`)
- [x] 4.3 `s5-prover`: Live isolated temp-DB proof, repeatability, `#95` clean stderr, rotation, `--max-tokens`, offline recovery, Demo Mode isolation, CDP screenshots (`VERDICT: PASS`)

## 5. Phase 4 — Docs Sync, Archive & Pre-PR Gates
- [x] 5.1 Amend `docs/PRD.md` (`US-203`) and `docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md`
- [x] 5.2 Sync `openspec/specs/`, `openspec/config.yaml`, `README.md`, `docs/AI_ENGINEERING_CASE_STUDY.md`
- [x] 5.3 Archive OpenSpec change and run `openspec validate --specs`
- [x] 5.4 Run full Pre-PR Verification Checklist and report ready for owner PR approval
