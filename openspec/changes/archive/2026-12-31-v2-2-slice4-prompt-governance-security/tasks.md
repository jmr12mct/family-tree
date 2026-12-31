# Tasks: v2.2.0 Slice 4

## Phase 0 — Coordinator Shared Contract
- [x] Branch `feat/v2-2-slice4-prompt-governance-security` created from `main`
- [x] OpenSpec change scaffolded and validated
- [x] Prompt constants, delimiter escaping, strict `requestId`/`promptVersion` contract models updated in `schemas.py`, `ingestion/__init__.py`, and `llm/adapter.py`
- [x] `backend/openapi.json` and `frontend/src/api/schema.d.ts` regenerated with zero drift

## Phase 1 — Parallel Implementers
- [x] `backend-dev`: `ollama_adapter.py`, `telemetry.py`, `observability/__init__.py`, `storage.py`, `routes/{__init__,ingestion,graph}.py`, and backend tests
- [x] `evals-dev`: `scorer.py`, `runner.py`, `security.json`, fixture metadata & `recorded_security_responses.json`, `test_eval_pipeline.py`, and `.github/workflows/ci.yml`
- [x] `frontend-dev`: `NoteImportModal.tsx` and frontend ingestion tests

## Phase 2 — Merge, Drift Check & Live Local Ollama Security Run
- [x] Merge worker branches cleanly onto feature branch
- [x] Re-verify OpenAPI/TS/Demo Kinship zero drift and build `frontend/dist/`
- [x] Run live local Ollama (`gemma4:e4b`) on `evals/datasets/security.json` and write honest warm baseline `evals/reports/v2_2_slice4_security_scorecard.md` (`stage1-v1.0.0`, `66.7%` / `8/12`; hardening deferred to Slice 5 `#67`)

## Phase 3 — Independent Verification Gates
- [x] `spec-verifier`: `VERDICT: PASS` (after `forbiddenNames` date-note fix)
- [x] `prover`: live temp-DB + temp-log-dir + CDP screenshots + Demo isolation + cleanup `VERDICT: PASS`
- [x] `tamil-reviewer`: synthetic Tanglish & UX plain-English review `VERDICT: PASS` (after `sec-10` gender fix)

## Phase 4 — Sync, Archive & Pre-PR Verification
- [x] Sync delta specs to `openspec/specs/` and archive change
- [x] Update `README.md` and `docs/AI_ENGINEERING_CASE_STUDY.md`
- [x] Run full Pre-PR Verification Checklist (hygiene, scripts, backend, evals, `test.json` + `security.json` replay gates, drift, frontend)
