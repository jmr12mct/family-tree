# Tasks: Milestone 2.1 Wave 3

- [x] Create GitHub Issues #52 & #53 in Milestone #5 and link to Project #1.
- [x] Create branch `feat/m2-1-wave3-metadata-and-dogfooding` and OpenSpec proposal.
- [ ] Update `AGENTS.md` (1-line Tamil genealogy review gate) and `.agents/skills/tamil-genealogy-review/SKILL.md`.
- [ ] Implement `_infer_unambiguous_term_genders()` in `backend/src/familytree/ingestion/schemas.py` + unit tests in `backend/tests/test_ingestion_compiler.py`.
- [ ] Run backend checks + offline replay gate before prompt tuning.
- [ ] Baseline `gemma4:e4b` on `evals/datasets/dev.json` and tune `_STAGE1_SYSTEM_PROMPT` strictly on `dev.json`.
- [ ] Obtain **Gate A** (`GATE A APPROVED`) from `@tamil-genealogy-reviewer`.
- [ ] Run one-shot 3-model held-out evaluation on frozen `evals/datasets/test.json` and write `evals/reports/m2_1_wave3_test_scorecard.md`.
- [ ] Verify non-regression vs. Wave 2 and integrate `eval-tuner` edits into feature branch.
- [ ] Draft 50-person synthetic Tamil tree blueprint + expected `ta-IN` relationship matrix.
- [ ] Obtain **Gate B** (`GATE B APPROVED`) from `@tamil-genealogy-reviewer`.
- [ ] Execute live browser 50-person dogfooding session (`< 30 min`) on disposable temp DB and audit JSONL telemetry for zero PII.
- [ ] Log all findings as GitHub Issues on Project #1; fix functional bugs with regression tests and re-verify live; compile Owner 5-Minute Self-Test Checklist.
- [ ] Sync canonical specs (`openspec/specs/`), `openspec/config.yaml`, and `README.md`.
- [ ] Run full 8-item `sdlc-change-control` Pre-PR Verification Checklist.
- [ ] Open PR 2, pass CI (Ubuntu + Windows + CodeQL), squash-merge.
- [ ] Archive OpenSpec change in PR 3, sync docs, merge, and close Milestone #5.
