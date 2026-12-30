# Tasks

## 1. Contract & OpenSpec Setup
- [x] 1.1 Create feature branch `feat/v2-2-slice1-runtime-security` from `main`
- [x] 1.2 Author OpenSpec change `v2-2-slice1-runtime-security` (`proposal.md`, `specs/local-ollama-adapter/spec.md`, `design.md`, `tasks.md`)
- [x] 1.3 Add `warmingUp: bool = False` to `OllamaStatusInfo` and regenerate `backend/openapi.json` and `frontend/src/api/schema.d.ts`

## 2. Backend Warm-Up (`#63` / `UAT-02`)
- [x] 2.1 Add `FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP` setting and `.env.example` entry
- [x] 2.2 Implement `start_warmup()`, `cancel_warmup()`, `_run_warmup()`, and `warmingUp` status reporting in `OllamaAdapter`
- [x] 2.3 Wire `warmup_on_startup: bool = False` default in `create_app()` and `settings.ollama_warmup_on_startup` in `run_server()` lifespan
- [x] 2.4 Add unit/API tests covering warm-up in-flight, completion, offline/missing/already-loaded skip, failure/cancel cleanup, and loopback guard

## 3. Frontend Security & Warm-Up UI (`#51`, `#63`)
- [x] 3.1 Upgrade `vitest` (and transitive `@vitest/mocker` / `tinypool`) in `frontend/` to clear all 5 Dependabot alerts (`#51`)
- [x] 3.2 Add Personal-Mode-only `isAiWarmingUp` probe + `1.5s` conditional polling in `useWorkspace.ts` (zero calls in Demo Mode, silent on probe errors)
- [x] 3.3 Render `"Warming up..."` badge on `TopBar` `Import from Notes (AI)` button (enabled) and `"Warming up..."` pill/guidance + auto-polling in `NoteImportModal` with Extract disabled until ready
- [x] 3.4 Add/update frontend unit & integration tests across `Toolbar.test.tsx`, `NoteImportModal.test.tsx`, `useWorkspace.test.ts`, and `App.test.tsx`

## 4. Integration, Ollama `0.40.25` Benchmark (`#54`), Gates & Docs
- [x] 4.1 Merge backend and frontend work and pass OpenAPI / TS / Demo Kinship drift checks
- [x] 4.2 Run forward-only `gemma4:e4b` eval on local Ollama `0.40.25` against frozen `evals/datasets/test.json`, commit `evals/reports/v2_2_slice1_ollama_0_40_25_scorecard.md`, and verify preload payload against `0.40.25`
- [x] 4.3 Pass `spec-verifier` requirement-by-requirement audit
- [x] 4.4 Pass `prover` live runtime proof on isolated temp DB (warm-up transition, negative offline proof, Demo Mode isolation, `#51` lockfile/audit, `#54` scorecard + replay gate)
- [x] 4.5 Pass `tamil-reviewer` family-historian UX & copy review
- [x] 4.6 Sync `openspec/specs/local-ollama-adapter/spec.md`, `README.md`, and `docs/AI_ENGINEERING_CASE_STUDY.md`; pass full Pre-PR Verification Checklist
