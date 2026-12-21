# Tasks: Milestone 2.1 Wave 3

- [x] Create GitHub Issues #52 & #53 in Milestone #5 and link to Project #1.
- [x] Create branch `feat/m2-1-wave3-metadata-and-dogfooding` and OpenSpec proposal.
- [x] Update `AGENTS.md` (1-line Tamil genealogy review gate) and `.agents/skills/tamil-genealogy-review/SKILL.md`.
- [x] Obtain **Gate A** (`GATE A APPROVED`) and **Gate B** (`GATE B APPROVED`) from `@tamil-genealogy-reviewer`.
- [x] Integrate deterministic `_infer_unambiguous_term_genders()` + unit tests into main repo (`backend/src/familytree/ingestion/schemas.py`, `backend/tests/test_ingestion_compiler.py`) and retain compact 3-example Wave 2 prompt.
- [x] Diagnose Ollama `0.40.23` (`2026-12-16`) `llama-server.exe` drift, revert temporary `draft_num_predict=0` tweak, and log follow-up Issue #54 on Project #1.
- [x] Run backend checks + write honest 3-model Wave 3 scorecard (`evals/reports/m2_1_wave3_test_scorecard.md`).
- [x] Execute live browser 50-person dogfooding session (`22m 26s`, `< 30 min`) on disposable temp DB and audit JSONL telemetry for zero PII.
- [x] Log all findings as GitHub Issues on Project #1 (`#55`, `#56` bugs; `#57–#59` UX polish backlog); fix `#55` and `#56` with regression tests and verify on 50-person DB.
- [x] Sync canonical specs (`openspec/specs/`), `openspec/config.yaml`, and `README.md`.
- [x] Run full 8-item `sdlc-change-control` Pre-PR Verification Checklist.
- [x] Open PR 2 (`#60`), pass CI (Ubuntu + Windows + CodeQL), squash-merge (`c8ea025`).
- [x] Archive OpenSpec change in PR 3, sync docs, merge, and close Milestone #5.
