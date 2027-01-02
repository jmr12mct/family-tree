# Tasks: `v2.2.0` Slice 6 — Selective Proposal Review & Citations UI (`#68`)

## Phase 0 — Shared Contract & OpenSpec
- [x] Create branch `feat/v2-2-slice6-selective-proposal-review` from clean `main`
- [x] Scaffold and validate OpenSpec change `v2-2-slice6-selective-proposal-review`
- [x] Add `UserResolutions.skippedPersonTempIds` (validated/deduped) and preserve `sourceQuote` in dedup/possessive-chain expansion in `backend/src/familytree/ingestion/schemas.py`
- [x] Regenerate `backend/openapi.json` and `frontend/src/api/schema.d.ts` and commit Phase 0

## Phase 1 — Parallel Implementation
- [ ] **Backend (`backend-dev`):** Update `compiler.py` (`skippedPersonTempIds`, dependent claim cascade, orphaned intermediate placeholder cascade, suppress fuzzy/conflict/quarantine for skipped items, keep A2 no-orphan rule) and `routes/ingestion.py` (0-change `422 ERR_VALIDATION_FAILED` guard); add compiler and API unit tests including partial apply + 1-click Undo
- [ ] **Frontend (`frontend-dev`):** Add `selectionHelpers.ts`; update `NoteImportModal.tsx`, `DiffPreviewPanel.tsx`, and `App.css` per Owner Decisions A1/A2/A3; render XSS-safe plain-text `sourceQuote` on Proposed Relationships, Ambiguities, and Quarantined cards; update and add `NoteImportModal.test.tsx` and `App.test.tsx` tests

## Phase 2 — Merge, Drift Check & Full Checks
- [ ] Merge worker branches onto `feat/v2-2-slice6-selective-proposal-review`
- [ ] Re-run canonical codegen and confirm zero drift on `backend/openapi.json`, `frontend/src/api/schema.d.ts`, `frontend/src/demo/kinship.json`
- [ ] Run hygiene, script tests, backend (`ruff`, `pyright`, `pytest`), evals (`ruff`, `pyright`, `pytest`, replay gates), and frontend (`typecheck`, `lint`, `test`, `build`)

## Phase 3 — Independent Verification Gates
- [ ] `spec-verifier`: line-by-line audit returning `VERDICT: PASS`
- [ ] `prover`: live app on isolated temp DB + 4 CDP screenshots + negative/Demo Mode proofs + cleanup returning `VERDICT: PASS`
- [ ] `tamil-reviewer`: Tamil kinship, plain-English UX copy, and synthetic-data audit returning `VERDICT: PASS`

## Phase 4 — Sync, Archive & Closeout
- [ ] Sync delta spec into `openspec/specs/two-stage-note-ingestion/spec.md`
- [ ] Update `docs/PRD.md` (`US-204`), `openspec/config.yaml`, `README.md`, and `docs/AI_ENGINEERING_CASE_STUDY.md`
- [ ] Archive OpenSpec change and verify `openspec validate --specs`
- [ ] Track any deferred non-blocking findings in GitHub Issues
- [ ] Run final Pre-PR Verification Checklist and commit
