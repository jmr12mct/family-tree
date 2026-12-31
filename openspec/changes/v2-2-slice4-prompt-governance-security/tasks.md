# Tasks: v2.2.0 Slice 4

## Phase 0 — Coordinator Shared Contract
- [ ] Branch `feat/v2-2-slice4-prompt-governance-security` created from `main`
- [ ] OpenSpec change scaffolded and validated
- [ ] Prompt constants, delimiter escaping, strict `requestId`/`promptVersion` contract models updated in `schemas.py`, `ingestion/__init__.py`, and `llm/adapter.py`
- [ ] `backend/openapi.json` and `frontend/src/api/schema.d.ts` regenerated with zero drift

## Phase 1 — Parallel Implementers
- [ ] `backend-dev`: `ollama_adapter.py`, `telemetry.py`, `observability/__init__.py`, `storage.py`, `routes/{__init__,ingestion,graph}.py`, and backend tests
- [ ] `evals-dev`: `scorer.py`, `runner.py`, `security.json`, fixture metadata & `recorded_security_responses.json`, `test_eval_pipeline.py`, and `.github/workflows/ci.yml`
- [ ] `frontend-dev`: `NoteImportModal.tsx` and frontend ingestion tests

## Phase 2 — Merge, Drift Check & Live Local Ollama Security Run
- [ ] Merge worker branches cleanly onto feature branch
- [ ] Re-verify OpenAPI/TS/Demo Kinship zero drift and build `frontend/dist/`
- [ ] Run live local Ollama (`gemma4:e4b`) on `evals/datasets/security.json` and write `evals/reports/v2_2_slice4_security_scorecard.md`

## Phase 3 — Independent Verification Gates
- [ ] `spec-verifier`: `VERDICT: PASS`
- [ ] `prover`: live temp-DB + temp-log-dir + CDP screenshots + Demo isolation + cleanup `VERDICT: PASS`
- [ ] `tamil-reviewer`: synthetic Tanglish & UX plain-English review `VERDICT: PASS`

## Phase 4 — Sync, Archive & Pre-PR Verification
- [ ] Sync delta specs to `openspec/specs/` and archive change
- [ ] Update `README.md` and `docs/AI_ENGINEERING_CASE_STUDY.md`
- [ ] Run full Pre-PR Verification Checklist (hygiene, scripts, backend, evals, `test.json` + `security.json` replay gates, drift, frontend)
