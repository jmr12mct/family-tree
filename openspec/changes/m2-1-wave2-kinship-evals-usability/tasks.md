# Tasks

## 1. Kinship Solver & Tamil Pack QA Fixes (#38, #39)

- [x] 1.1 (**#38**) Add Rule 6 (`sibling -> up` detour suppression) to `_is_suppressed_detour` in `backend/src/familytree/kinship/path_solver.py` while preserving step-parent (`up -> spouse`) and step-child (`spouse -> down`) paths; verify married-in *Periyamma*, *Chithi*, *Periyappa*, *Anni*, *Maama*, and *Step-Mother* resolve directly in `backend/tests/test_kinship_solver.py` and `backend/tests/test_kinship_api.py`.
- [x] 1.2 (**#39**) Update parallel-cousin formatting (`#21`, `up -> sibling -> down`) in `backend/src/familytree/kinship/tamil_pack.py` to preserve parent sibling seniority (`Elder`/`Younger`, e.g., `Father's Elder Brother's Son`) in `englishGloss` and render short `ta-IN` fallback labels (`Anna / Thambi`, `Akka / Thangai`) when cousin birth dates are missing; add unit and API assertions in `backend/tests/test_tamil_pack.py` and `backend/tests/test_kinship_api.py`.

## 2. Stage 1 Cross-Cousin Prompt, Option 3A Alignment & 3-Model Eval Refresh (#40)

- [x] 2.1 (**#40**) Add the 4 atomic Tamil cross-cousin terms (`athai magal`, `athai magan`, `maama magal`, `maama magan`) to `_STAGE1_SYSTEM_PROMPT` Rule 5 in `backend/src/familytree/ingestion/schemas.py`, generalize Case A/B placeholder reuse in `_expand_possessive_chain_claims`, add `_deduplicate_redundant_claims()` preserving distinct remarriages, and add synthetic cases `dev-25` / `dev-26` to `evals/datasets/dev.json`.
- [x] 2.2 (**#40**) Preserve locked held-out `evals/datasets/test.json` (SHA-256 `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`) unmodified, documenting the Option 3A conservative no-unstated-co-parent trade-off on `test-35`, and verify offline CI eval tests and replay pass (`pytest evals/tests`, `runner.py --mode replay --fail-on-gates`).
- [x] 2.3 (**#40**) Run locked `evals/datasets/test.json` (`38` cases) across local `gemma4:e4b` and offline frontier baselines (`gemini-4-hydrogen`, `claude-sonnet-5-5` via `--merge-json`), verify all PRD §9 gates pass, and commit `evals/reports/m2_1_wave2_test_scorecard.md` (keeping `evals/reports/m2_test_scorecard.md` and `evals/reports/m2_1_test_scorecard.md` untouched).

## 3. Zero-Drift Offline Demo Mode Kinship (#41)

- [x] 3.1 (**#41**) Add deterministic Python exporter `backend/scripts/export_demo_kinship.py` generating compact interned `frontend/src/demo/kinship.json` (`226,127` bytes) from `frontend/src/demo/presets.json` using the backend kinship solver + `tamil_pack` for both `en-generic` and `ta-IN`, and add a CI pytest drift guard + `< 500 KB` budget check in `backend/tests/test_demo_fixtures.py`.
- [x] 3.2 (**#41**) Wire `frontend/src/demo/kinship.ts`, `frontend/src/demo/index.ts`, `frontend/src/state/useWorkspace.ts`, `frontend/src/components/kinship/RelationshipFinderModal.tsx`, `frontend/src/components/toolbar/TopBar.tsx`, `frontend/src/components/inspector/InspectorPanel.tsx`, `frontend/src/components/canvas/TreeCanvas.tsx`, and `frontend/src/App.tsx` so Demo Mode supports Anchor selection, `en-generic` / `ta-IN` canvas badges, and the read-only Relationship Finder offline with zero backend `/api/kinship/*` requests; add Vitest coverage verifying zero network calls and parity.

## 4. FastAPI Static `frontend/dist` Serving & 1-Command Launcher (#42)

- [x] 4.1 (**#42**) Update `backend/src/familytree/config.py` so default loopback allowed origins include the backend's own loopback origin (`http://127.0.0.1:<port>`, `http://localhost:<port>`, plus `[::1]` when bound to `::1`) alongside Vite dev origins, preserving explicit override strictness and non-loopback rejection, and update `frontend/src/api/client.ts` for production same-origin `/api/...` resolution.
- [x] 4.2 (**#42**) Update `backend/src/familytree/main.py` to serve built `frontend/dist/` assets and SPA HTML fallback (`include_in_schema=False`, traversal-safe resolution) while keeping unknown `/api/*` routes returning standardized JSON `404 ERR_NOT_FOUND` and zero OpenAPI schema drift; add FastAPI TestClient coverage in `backend/tests/test_api_and_security.py`.
- [x] 4.3 (**#42**) Add 1-command launcher `scripts/run_local.py` that probes local Ollama availability without spawning an Ollama daemon, validates loopback configuration, builds `frontend/dist/` when needed, and serves the built app cleanly; add unit tests in `scripts/tests/test_run_local.py`.

## 5. Verification, PR/CI, Merge & OpenSpec Archive

- [x] 5.1 Run full verification gates: `openspec validate --specs --strict`, `scripts/check_hygiene.py --tracked`, backend `ruff` / `pyright` / `pytest`, OpenAPI→TS and Demo Kinship drift checks, frontend `typecheck` / `lint` / `test` / `build`, and offline `evals` pytest + replay.
- [ ] 5.2 Open PR from `feat/m2-1-wave2-qa-evals-usability` referencing `Closes #38, Closes #39, Closes #40, Closes #41, Closes #42`, verify green CI checks (`ubuntu-latest` and `windows-latest`), Squash & Merge to `main`, and close Milestone #4.
- [ ] 5.3 Sync canonical `openspec/specs/`, archive `m2-1-wave2-kinship-evals-usability` via `openspec archive`, and update `AGENTS.md`, `README.md`, `docs/PRD.md`, and `openspec/config.yaml` in a follow-up PR.
