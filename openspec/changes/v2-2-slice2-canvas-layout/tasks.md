## Phase 0 — Shared Contract & OpenSpec
- [x] Scaffold `openspec/changes/v2-2-slice2-canvas-layout/` proposal, design, delta specs, and tasks
- [x] Add optional `moveExistingChildren: bool | None = None` to `UnionUpdate` in `backend/src/familytree/models.py`
- [x] Regenerate `backend/openapi.json` and `frontend/src/api/schema.d.ts` and commit Phase 0

## Phase 1 — Parallel Implementation
- [ ] `backend-dev`: Implement `moveExistingChildren` in `graph_engine.py` (`update_union`) + invariant, API, pruning, and 1-click Undo tests
- [ ] `frontend-dev`: Implement `orderLayerWithCoupleUnits` in `pedigreeLayout.ts` + `UAT-05` mutation-repro and topology tests
- [ ] `frontend-dev`: Add `frontend/src/utils/personDisplay.ts`
- [ ] `frontend-dev`: Lower `MIN_CANVAS_SCALE` to `0.05` (`#57`) + unit tests
- [ ] `frontend-dev`: Add collapsible Inspector (`UAT-03`), auto-expand triggers, and `updateUnion` stale-selection fix
- [ ] `frontend-dev`: Add `Link Existing Child` (with move confirmation) and child **Remove** button (`#58`)
- [ ] `frontend-dev`: Replace Relationship Finder native `<select>` with searchable `listbox` picker and add AI Diff Preview duplicate-name `(existing)`/`(new)` tagging (`#59`)
- [ ] `frontend-dev`: Amend `US-103` in `docs/PRD.md`

## Phase 2 — Merge, Drift Check & Full Suite
- [ ] Merge `backend-dev` and `frontend-dev` (`git merge --no-ff`)
- [ ] Run OpenAPI/TS/Demo Kinship codegen + zero-drift check
- [ ] Run hygiene, script tests, backend, evals replay, and frontend suites

## Phase 3 — 3 Independent Gates
- [ ] `spec-verifier`: Line-by-line OpenSpec/PRD/invariant audit (`VERDICT: PASS`)
- [ ] `tamil-reviewer`: 8-topology + Tamil kinship/UX review (`VERDICT: PASS`)
- [ ] `prover`: Live built-app isolated temp-DB proofs + CDP screenshots + Demo 0-call + cleanup (`VERDICT: PASS`)

## Phase 4 — Sync, Archive & Pre-PR Closeout
- [ ] Sync delta specs to `openspec/specs/`, archive change, and run `openspec validate --specs`
- [ ] Sync `README.md`, `openspec/config.yaml`, `docs/AI_ENGINEERING_CASE_STUDY.md` as applicable
- [ ] Run full Pre-PR Verification Checklist and await owner confirmation before push/PR
