# Tasks

## 1. Wave 1 — Repo Scaffolding, Hygiene Guards & CI Pipeline

- [ ] 1.1 Create `.env.example`, `scripts/check_hygiene.py` (`--staged` and `--tracked` checks for banned extensions/paths, leaked secret patterns, and zero cloud AI SDKs in `backend/`), `.pre-commit-config.yaml`, and unit tests (`scripts/tests/test_check_hygiene.py`); verify `pytest scripts/tests/test_check_hygiene.py` and `python scripts/check_hygiene.py --tracked` pass.
- [ ] 1.2 Scaffold `backend/pyproject.toml` (Python 3.12, `uv`, FastAPI, Pydantic v2, Uvicorn, pytest, httpx, ruff, pyright) and `frontend/package.json` (Node 24, `npm`, React, Vite, strict TypeScript, `d3-dag ^2.0.0`, `openapi-typescript`, Vitest, `@testing-library/react`, ESLint with rules forbidding `dangerouslySetInnerHTML`, `innerHTML`, `localStorage`, and `sessionStorage`); verify `uv sync` and `npm install` succeed cleanly.

## 2. Wave 1 — Domain Schema, Graph Invariant & Merge Engine (US-101, US-102)

- [ ] 2.1 Implement `backend/src/familytree/models.py` (`PartialDate`, `Person`, `Union`, `FamilyGraph`, request/response/warning/error Pydantic v2 models, normalization, `isPlaceholder` defaults, `isLiving`/`deathDate` reconciliation) and `backend/tests/test_schema_and_dates.py`; verify `uv run pytest backend/tests/test_schema_and_dates.py` passes.
- [ ] 2.2 Implement `backend/src/familytree/graph_engine.py` (`compare_partial_dates`, all hard invariants and error codes, permitted Dravidian/collateral topologies, global union pruning, deterministic soft warnings, delete-impact calculators, atomic `mergePeople`) and `backend/tests/test_invariants_and_merge.py` covering every error code, warning code, merge conflict/override path, and permitted topology; verify `uv run pytest backend/tests/test_invariants_and_merge.py` passes.

## 3. Wave 1 — Local SQLite Snapshot Storage, REST API & Security Boundary (US-101, US-102, US-105 backend)

- [ ] 3.1 Implement `backend/src/familytree/storage.py` (`SnapshotStore` with WAL/FULL/`busy_timeout`, `graph_snapshots`, baseline `init` row, `100`-snapshot retention cap, `threading.Lock` + `BEGIN IMMEDIATE`, stack-pop undo) and `backend/tests/test_storage_and_undo.py` verifying restart persistence, retention trimming, multi-step undo, and baseline `409`; verify `uv run pytest backend/tests/test_storage_and_undo.py` passes.
- [ ] 3.2 Implement `backend/src/familytree/config.py`, `errors.py`, `middleware.py`, `routes/{health,graph,people,unions}.py`, and `main.py` (all 14 endpoints, loopback-only host/CORS/Origin CSRF enforcement, `application/json` guard, `256 KiB`/`10 MiB` streaming payload caps, PII-safe error/log scrubbing) plus `backend/tests/test_api_and_security.py` (including canary-PII negative log/error tests and lossless export → wipe → import → undo round-trip); verify `uv run pytest`, `uv run ruff check`, and `uv run pyright` all pass.
- [ ] 3.3 Implement `backend/scripts/export_openapi.py`, generate committed `backend/openapi.json` and `frontend/src/api/schema.d.ts` via `openapi-typescript`, and add typed `frontend/src/api/client.ts`; verify re-running export + codegen yields zero `git diff` and `npm run typecheck` passes.

## 4. Wave 1 — Deterministic Pedigree Layout Engine & CI Workflow (US-103, US-105 CI)

- [ ] 4.1 Implement `frontend/src/layout/types.ts` and `frontend/src/layout/pedigreeLayout.ts` (`computeFamilyLayout` encapsulating `d3-dag ^2.0.0`, canonical sorting, component splitting, `pedigreeLayering`, `pedigreeDecross` preserving `birthOrderKnown` across real and dummy nodes, `coordSimplex`, fixed dimensions, cross-row spouse edges); verify zero direct `d3-dag` imports exist outside `frontend/src/layout/`.
- [ ] 4.2 Implement the 13 canonical layout fixtures (`T1`–`T8` + `B180_scale`) and `frontend/src/layout/__tests__/pedigreeLayout.test.ts` asserting `0` overlaps (`minGutter >= 32 px`), strict `y_parent + height_parent < y_child`, `birthOrderKnown` left-to-right ordering, valid connected edges, and 100% bit-identical output on repeated and shuffled input arrays; verify `npm test` passes.
- [ ] 4.3 Create `.github/workflows/ci.yml` running hygiene guard, backend (`ruff`, `pyright`, `pytest`), OpenAPI→TS drift check, and frontend (`tsc`, `eslint`, `vitest`, `vite build`), and update `README.md` with Wave 1 local setup and test commands; verify every CI command runs and passes locally.

## 5. Wave 2 — Workspace State, Interactive Tree Canvas & Search (US-104)

- [ ] 5.1 Implement `frontend/src/state/useWorkspace.ts` (personal workspace API sync, `canUndo`, warning state, error handling, Demo Mode state switch) and `frontend/src/components/TopBar.tsx` + `WarningsBar.tsx` (client-side `displayName` + `aliases[]` autocomplete search with jump-to-focus, 1-Click Undo button, collapsible clickable warnings) plus Vitest/Testing Library tests covering search ranking, alias matching, undo state, and warning focus; verify `npm test` passes.
- [ ] 5.2 Implement `frontend/src/components/TreeCanvas.tsx` (smooth pan/zoom/fit-to-screen/focus-on-node SVG viewport, fixed `180x76` Person cards with ellipsis truncation, compact `150x52` placeholder cards, `16x16` union hubs, orthogonal/bezier and cross-row spouse edges, empty-state onboarding CTA) plus component tests; verify `npm test` and `npm run lint` pass with zero raw HTML/SVG interpolation.

## 6. Wave 2 — Person & Union Inspector, Quick Actions, Merge & Delete Confirmations (US-104, US-102 UX)

- [ ] 6.1 Implement `frontend/src/components/PartialDateInput.tsx` and Person/Union Inspector forms inside `frontend/src/components/InspectorPanel.tsx` (3-choice `Living`/`Deceased`/`Unknown` liveness control, `aliases[]`, `nativePlace` (*Ooru*), `notes`, multi-union selector, `birthOrderKnown` toggle, Move Up/Down `childIds` reordering) plus tests covering liveness transitions and birth-order reordering; verify `npm test` passes.
- [ ] 6.2 Implement contextual Quick Actions (`Add Spouse/Partner`, `Add Child`, `Add Parents` with placeholder toggle, `Add Sibling`) with automatic Undo rollback if step 2 fails validation, placeholder promotion flow, searchable `Merge Duplicate` conflict/override modal, and live `/delete-impact` confirmation modals for Person and Union deletion, plus component tests for each flow; verify `npm test` passes.

## 7. Wave 2 — JSON Backup Export/Import UI & In-Memory Synthetic Demo Mode (US-105 UI, US-106)

- [ ] 7.1 Implement `frontend/src/components/BackupModals.tsx` wired to `TopBar.tsx` (Export JSON download via `GET /api/graph/export`, Import JSON file upload + explicit full-replace confirmation dialog + structured `422`/`413` error display + 1-click Undo compatibility) plus tests verifying cancel, validation error display, and confirmed replace; verify `npm test` passes.
- [ ] 7.2 Implement `frontend/src/demo/fixtures.ts` (Simple Family and Tamil Multi-Generation Topology synthetic presets covering aliases, patronymic initials, ordered siblings, remarriage, concurrent unions, placeholders, cross-cousin and maternal uncle-niece diamonds, zero real village/deity proxies) and `frontend/src/components/DemoBanner.tsx` (one-click switcher, persistent `"DEMO MODE"` banner, preset toggle, read-only edit guards, client-side sample JSON export, exit to personal workspace), plus frontend tests asserting zero backend fetch calls in Demo Mode and `backend/tests/test_demo_fixtures.py` validating both presets against `validate_graph()`; verify `npm test` and `uv run pytest` pass.

## 8. Wave 2 — Full-Stack Integration, Release Gate QA & Documentation (US-101–US-106)

- [ ] 8.1 Execute end-to-end local verification against FastAPI (`127.0.0.1:8000`) and Vite frontend (`127.0.0.1:5173`): verify empty personal boot, Demo Mode isolation (`personal.db` untouched), adding/editing/reordering/merging/deleting a multi-generation Tamil topology, soft warning alerts, 1-click multi-step Undo, lossless JSON export → wipe → import → Undo, and complete CI suite (`check_hygiene.py`, `pytest`, `ruff`, `pyright`, OpenAPI drift, `tsc`, `eslint`, `vitest`, `vite build`).
- [ ] 8.2 Finalize `README.md` with the complete Milestone 1 runbook (dev startup, backup/import, demo mode, local pre-commit installation, and test commands) and verify every documented command executes cleanly on Windows.

## Workflow follow-up

- Execute Wave 1 and Wave 2 via short-lived feature branches and Pull Requests against `main` (`feat/m1-wave1-backend-layout-ci`, `feat/m1-wave2-canvas-inspector-demo`).
- Run `openspec archive m1-core-tree-mvp` once all Milestone 1 release gates pass and Wave 2 is merged to `main`.
