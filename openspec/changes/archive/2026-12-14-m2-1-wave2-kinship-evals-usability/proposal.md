# Proposal: Milestone 2.1 Wave 2 — Manual QA Kinship Fixes, Eval Polish & Usability (`m2-1-wave2-kinship-evals-usability`)

## Why

Manual QA of Milestone 2.1 Wave 1 uncovered two kinship solver/label defects (roundabout `sibling -> up` detours on married-in *Periyamma*/*Chithi*/*Anni* paths and parallel-cousin fallback labels dropping parent seniority), alongside three high-value usability and evaluation improvements: Stage 1 Tamil cross-cousin extraction with a refreshed 3-model `m2_1_test_scorecard.md`, offline read-only Demo Mode kinship exploration, and a 1-command local launcher serving the built frontend directly from FastAPI.

## What Changes

- **Suppress `sibling -> up` co-parent detours (#38, PRD `US-201`):** Add Rule 6 detour suppression when a `sibling` hop is followed by an `up` hop to a parent already in `parents_of[prev_node_id]`, while preserving valid half-sibling paths to non-shared parents so married-in *Periyamma*, *Chithi*, and *Anni* resolve cleanly without roundabout `Sibling's Father/Mother's ...` paths.
- **Parallel-cousin parent seniority & short `ta-IN` fallback labels (#39, PRD `US-201`):** Preserve the parent's sibling seniority (`Elder`/`Younger`) in the parallel-cousin `englishGloss` (Option A) and render short `ta-IN` fallback primary labels (`Anna / Thambi` or `Akka / Thangai`) when cousin birth dates or seniority are unknown.
- **Tamil cross-cousin prompt, Option 3A `test-35` alignment & 3-model eval refresh (#40, PRD `US-203`, `US-205`):** Add atomic Tamil cross-cousin terms (`maama magan`, `maama magal`, `athai magan`, `athai magal`) to `_STAGE1_SYSTEM_PROMPT`, align `test-35` (and recorded replay fixtures) with Option 3A conservative no-co-parent-guess behavior, tune `gemma4:e4b` headroom on `dev.json`, and refresh `evals/reports/m2_1_test_scorecard.md` across `gemma4:e4b`, `gemini-4-hydrogen`, and `claude-sonnet-5-5` (keeping historical `evals/reports/m2_test_scorecard.md` immutable).
- **Zero-drift offline Demo Mode kinship (#41, PRD `US-106`, `US-201`):** Export precomputed kinship data (`frontend/src/demo/kinship.json`) deterministically from Python using `presets.json` and the backend kinship engine (enforced by a CI drift check), and enable Anchor selection, `en-generic`/`ta-IN` kinship labels, and the read-only Relationship Finder in Demo Mode with zero backend requests or `personal.db` access.
- **FastAPI static `frontend/dist` serving, loopback same-origin & 1-command launcher (#42, PRD `US-101`, PRD §6):** Serve built `frontend/dist/` from FastAPI (`include_in_schema=False`, SPA HTML fallback for non-API routes, explicit JSON `404` on `/api/*`), include the server's own loopback origins (`127.0.0.1:<port>` / `localhost:<port>`) in the default origin allowlist, and add `scripts/run_local.py` probing Ollama reachability without spawning an Ollama daemon.

## Capabilities

### New Capabilities

*(None — all changes refine existing canonical capabilities.)*

### Modified Capabilities

- `kinship-and-tamil-pack`: Suppress `sibling -> up` shared-parent detours (Rule 6) and update dateless parallel-cousin fallback formatting to preserve parent seniority in `englishGloss` with short `ta-IN` (`Anna / Thambi`, `Akka / Thangai`) labels.
- `two-stage-note-ingestion`: Add explicit Tamil cross-cousin terms to Stage 1 extraction prompt guidance and align multi-spouse parent inference with conservative no-co-parent-guess expectations.
- `synthetic-demo-mode`: Support offline read-only Anchor kinship labeling and Relationship Finder exploration backed by precomputed zero-drift demo kinship data.
- `local-snapshot-api`: Serve built static frontend assets from FastAPI on loopback same-origin defaults while keeping `/api/*` errors JSON-formatted and excluded from OpenAPI schema drift.

## Impact

- **Backend:** `backend/src/familytree/kinship/{path_solver.py,tamil_pack.py}`, `backend/src/familytree/ingestion/schemas.py`, `backend/src/familytree/{config.py,main.py}`, and backend unit/API/drift tests.
- **Frontend:** `frontend/src/demo/{kinship.json,kinship.ts,index.ts}`, `frontend/src/state/useWorkspace.ts`, `frontend/src/components/modals/RelationshipFinderModal.tsx`, `frontend/src/App.tsx`, and Vitest specs.
- **Evals & Scripts:** `evals/datasets/test.json`, `evals/fixtures/recorded_stage1_responses.json`, `evals/reports/m2_1_test_scorecard.md`, `scripts/export_demo_kinship.py` (or export script), and `scripts/run_local.py`.
- **Tracking:** GitHub Milestone #4 (`Milestone 2.1 Wave 2: QA Fixes, Eval Polish & Usability`), Issues `#38`–`#42` on GitHub Project #1.
