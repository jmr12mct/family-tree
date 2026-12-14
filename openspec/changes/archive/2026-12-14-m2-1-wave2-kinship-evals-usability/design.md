# Design: Milestone 2.1 Wave 2 — QA Fixes, Eval Polish & Usability (`m2-1-wave2-kinship-evals-usability`)

## Context

See `proposal.md` for motivation and GitHub Milestone #4 scope (`#38`–`#42`). All changes preserve the core architecture in `AGENTS.md` §2 and `docs/adr/ADR-001`–`ADR-003`: deterministic kinship/graph logic in Python, compact flat Stage 1 extraction for 4B local models, strict loopback-only security, and zero real PII in Git.

## Goals / Non-Goals

**Goals:**
- Eliminate `sibling -> up` shared-parent detours in the kinship solver while preserving half-sibling non-shared-parent paths (`#38`).
- Preserve parent sibling seniority in dateless parallel-cousin `englishGloss` with short `ta-IN` fallback labels (`#39`).
- Improve Stage 1 extraction of atomic Tamil cross-cousin terms, align `test-35` with conservative Option 3A rules, and publish a refreshed 3-model `m2_1_test_scorecard.md` (`#40`).
- Enable offline read-only Anchor kinship and Relationship Finder in Demo Mode via zero-drift Python-exported `frontend/src/demo/kinship.json` (`#41`).
- Enable 1-command local execution via FastAPI static `frontend/dist/` serving, loopback same-origin defaults, and `scripts/run_local.py` (`#42`).

**Non-Goals:**
- Changing `schemaVersion: 1`, `evals/reports/m2_test_scorecard.md`, or PRD §9 evaluation gates.
- Introducing runtime JS kinship solver duplication (Demo Mode uses precomputed Python output only).
- Spawning or managing an Ollama background daemon from `scripts/run_local.py`.

## Decisions

### 1. Kinship Rule 6: `sibling -> up` Detour Suppression (`#38`)
- **Choice:** Add Rule 6 to `_is_suppressed_detour()` in `backend/src/familytree/kinship/path_solver.py`: suppress any transition where `prev_hop.edgeType == "sibling"` and `edge.edgeType == "up"`.
- **Rationale:** Symmetrical with Rule 1 (`up -> down` to a sibling). A shared parent is already reachable via a direct `up` hop, while a half-sibling's non-shared parent is reached via `up -> spouse` (e.g., `"Father's Wife (Step-Mother)"`). Suppressing all `sibling -> up` transitions eliminates roundabout `Sibling's Father/Mother's ...` paths on married-in `Periyamma`, `Chithi`, `Periyappa`, `Anni`, and `Maama` while keeping true step-parent `up -> spouse` paths and Pareto equivalence intact.
- **Alternative considered:** Post-hoc regex filtering of rendered labels—rejected because it leaks detours into hop-limited `max_paths=8` truncation and violates deterministic solver purity.

### 2. Option A Parallel-Cousin Gloss & Short `ta-IN` Fallbacks (`#39`)
- **Choice:** In `backend/src/familytree/kinship/tamil_pack.py` (3-hop `up -> sibling -> down` parallel-cousin rule `#21`), preserve the parent-sibling seniority (`Elder`/`Younger` from `h1.seniority`) in `englishGloss` for both dateless (`"Father's Elder Brother's Son"`) and dated (`"Father's Elder Brother's Son (Younger)"`) cases (falling back to `"Father's Brother's Elder Son"` when `h1.seniority == "unknown"`), while rendering short `ta-IN` dateless fallback `primaryLabel`s (`"Anna / Thambi"` for male target, `"Akka / Thangai"` for female target) and `"Parallel Cousin"` for `en-generic` with `fallbackApplied=True`.
- **Rationale:** Everyday family historians know whether an uncle/aunt is *Periyappa*/*Chithappa* or *Periyamma*/*Chithi* even when cousin birth dates are missing; preserving parent seniority in the gloss disambiguates branch context while keeping canvas badges concise (`Anna / Thambi`).
- **Alternative considered:** Dropping parent seniority or embedding the full English phrase inside `ta-IN` `primaryLabel`—rejected due to badge truncation on canvas cards and loss of branch context.

### 3. Option B Stage 1 Cross-Cousin Prompt, Normalizers, Option 3A `test-35` & 3-Model Eval Refresh (`#40`)
- **Choice:**
  - **Option B minimal prompt addition:** Add only the 4 atomic Tamil cross-cousin terms (`"athai magal"`, `"athai magan"`, `"maama magal"`, `"maama magan"`) into `_STAGE1_SYSTEM_PROMPT` Rule 5 in `backend/src/familytree/ingestion/schemas.py` (keeping all other prompt wording identical to `main` to preserve 4B stability), and add `dev-25` / `dev-26` synthetic cases to `evals/datasets/dev.json`.
  - **Deterministic `Stage1Extraction` normalizers:** Generalize Case A/B placeholder reuse in `_expand_possessive_chain_claims` (reusing existing matching placeholders before spawning `pbN`) and add `_deduplicate_redundant_claims()` in `Stage1Extraction._validate_refs()` to collapse symmetric/duplicate `spouse_of`, `parent_of`, `sibling_of`, and `kinship_term` claims while preserving incompatible historical remarriages (`divorced` vs. `active`).
  - **Option 3A safety trade-off on `test-35`:** Keep locked held-out `evals/datasets/test.json` completely unmodified (SHA-256 `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`). Models honoring the conservative no-unstated-co-parent rule omit unstated grandfather `parent_of` edges on `test-35` (producing `0.0%` hallucinations on frontier baselines while explaining the 2 remaining FN claims cleanly in scorecard notes).
  - Run `test.json` (`38` cases) across `gemma4:e4b`, offline `gemini-4-hydrogen`, and offline `claude-sonnet-5-5`, writing the refreshed scorecard to `evals/reports/m2_1_wave2_test_scorecard.md` while keeping `evals/reports/m2_test_scorecard.md` and `evals/reports/m2_1_test_scorecard.md` untouched.
- **Rationale:** Minimizes prompt variance on 4B local models while eliminating redundant LLM duplicate-edge hallucinations deterministically in Python.

### 4. Compact Interned Zero-Drift Offline Demo Mode Kinship (`#41`)
- **Choice:**
  - Add `backend/scripts/export_demo_kinship.py` reading `frontend/src/demo/presets.json` and exporting a compact interned `frontend/src/demo/kinship.json` (`226,127` bytes, `< 500 KB` budget):
    - `schemaVersion: 1`
    - `labels`: deduplicated list of `[primaryLabel, romanized, tamilScript, englishGloss, hopCount, affinalHopCount, isConsanguineal, fallbackApplied]` tuples
    - `presets[presetId][pack][egoId][targetId]`: `number[]` (`[primaryIdx, ...secondaryIndices]`), omitting self-pairs and unreachable pairs, with `export_demo_kinship.py` asserting that `solve_primary_paths_from_ego` matches `solve_kinship_paths[0]` for every pair so no duplicate `from` map is needed.
  - Add pytest CI drift guard and `< 500 KB` size check in `backend/tests/test_demo_fixtures.py` plus CI verification in `.github/workflows/ci.yml`.
  - Update `frontend/src/demo/kinship.ts`, `useWorkspace.ts`, `RelationshipFinderModal.tsx`, `TopBar.tsx`, `InspectorPanel.tsx`, `TreeCanvas.tsx`, and `App.tsx` so Demo Mode supports setting/clearing an Anchor Person, toggling `en-generic` / `ta-IN`, displaying canvas kinship badges, and opening the read-only Relationship Finder offline with zero backend `/api/kinship/*` HTTP calls.
- **Rationale:** Avoids both a 4.9 MB un-interned JSON bundle and dual-implementation drift in TypeScript (`AGENTS.md` §2).
- **Alternative considered:** Re-implementing the 8-hop solver and 30-term Tamil pack in TypeScript or storing un-interned per-pair `from`+`between` responses—rejected due to drift risk and bundle bloat.

### 5. FastAPI Static `frontend/dist` Serving, Same-Origin Loopback & `scripts/run_local.py` (`#42`)
- **Choice:**
  - In `backend/src/familytree/config.py`, add `static_dir: Path | None = None` (`FAMILYTREE_STATIC_DIR`) and include the configured loopback server origins (`http://127.0.0.1:<port>` and `http://localhost:<port>`, plus `[::1]` when bound to `::1`) in `default_allowed_origins(host, port)` alongside Vite dev origins (`5173`), while honoring explicit `allowed_origins` / `FAMILYTREE_ALLOWED_ORIGINS` strictly.
  - In `backend/src/familytree/main.py`, when `frontend/dist/` exists (and `index.html` is present) or `static_dir` is set, register a `StarletteHTTPException` 404 fallback for `GET`/`HEAD` (keeping zero static routes in `openapi.json` and zero shadowing of `/api/*` routes): paths starting with `/api` return standardized JSON `404` (`ERR_NOT_FOUND`), static files inside `dist/` resolve safely (`is_relative_to(static_root)`), and SPA routes fall back to `dist/index.html` (`Cache-Control: no-cache`).
  - Add `scripts/run_local.py` as a 1-command launcher that validates loopback host/port, checks `frontend/node_modules` and runs `npm run build` (`shell=False`) when needed, probes `http://127.0.0.1:11434/api/tags` (`1.5s` timeout, proxy-bypassed) **without spawning** `ollama serve`, and launches `uv run --project backend python -m familytree.main`.
- **Rationale:** Eliminates the two-terminal Vite + Uvicorn workflow for everyday personal use while preserving Vite HMR for development and keeping `openapi.json` / `schema.d.ts` identical (`include_in_schema=False` / 404 handler).

## Risks / Trade-offs

- **Precomputed `kinship.json` size & drift** → Both demo presets are small synthetic fixtures (~10–25 people), keeping `kinship.json` compact; a CI pytest drift guard guarantees regeneration whenever presets or `tamil_pack.py`/`path_solver.py` change.
- **SPA catch-all intercepting API 404s or leaking paths** → Explicit `/api` prefix check returns JSON `404 ERR_NOT_FOUND`, static file resolution enforces `resolve().is_relative_to(dist_dir)` against path traversal, and `include_in_schema=False` protects OpenAPI-to-TS parity.
- **Prompt regression on 4B model when adding cross-cousin terms** → Keep prompt additions minimal in Rule 5, validate on `dev.json` first, and verify all PRD §9 gates across all 3 models on locked `test.json`.
