# Proposal

## Why

`v2.2.0` Slice 1 closes three security and local AI runtime gaps identified during dogfooding and automated audits (`#63`, `#51`, `#54`):
1. Cold local Ollama causes a noticeable wait on the first AI note extraction (`UAT-02`, `#63`). Warming the configured model in the background on server startup lets the browser open immediately while surfacing a clear `"Warming up..."` indicator until ready.
2. Five frontend Dependabot alerts (`#51`) affect dev-only test packages (`vitest`, `@vitest/mocker`, `tinypool`) in `frontend/package-lock.json`.
3. Local Ollama auto-updated to `0.40.25` after `0.40.23` introduced hallucination drift on `gemma4:e4b` (`#54`). Per owner policy (forward-only Ollama, never downgrade), we need a reproducible re-benchmark on `0.40.25` against frozen `evals/datasets/test.json`.

## What Changes

- **Background Ollama warm-up (`#63` / `UAT-02`):**
  - Add `FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP` (default `true` in `run_server()`, `false` in `create_app()` defaults so unit tests never contact a live daemon).
  - Add additive camelCase `warmingUp: bool = False` to `OllamaStatusInfo` / `IngestionStatusResponse` returned by `GET /api/ingestion/status`.
  - Run a non-blocking, idempotent background preload task inside FastAPI `lifespan` (never spawning `ollama serve`), cancelling cleanly on shutdown and clearing `warmingUp` in `finally`.
  - Show a `"Warming up..."` badge on the TopBar `Import from Notes (AI)` button (keeping it enabled so users can open the modal and start typing immediately) and a `"Warming up..."` status pill + plain-English guidance inside `NoteImportModal` with **Extract Proposal** disabled until ready and `1.5s` auto-polling while warming up (zero backend calls in Demo Mode).
- **Frontend security dependency upgrade (`#51`):**
  - Upgrade `vitest` (and transitive `@vitest/mocker` / `tinypool`) to patched versions resolving all 5 Dependabot alerts while keeping `npm run typecheck`, `lint`, `test`, and `build` green.
- **Forward-only Ollama `0.40.25` re-benchmark (`#54`):**
  - Run deterministic evals (`gemma4:e4b`) on frozen synthetic `evals/datasets/test.json` using local Ollama `0.40.25` with the documented 8 GB VRAM flags, commit a new versioned scorecard under `evals/reports/`, and sync `README.md` and `docs/AI_ENGINEERING_CASE_STUDY.md`.

## Capabilities

### New Capabilities
- *(none)*

### Modified Capabilities
- `local-ollama-adapter`: Add non-blocking startup warm-up lifecycle, additive `warmingUp: bool` field on `GET /api/ingestion/status`, and plain-English warm-up UX/polling rules (Personal Mode only; Demo Mode remains zero-network).

## Impact

- **Backend:** `config.py`, `llm/adapter.py`, `llm/ollama_adapter.py`, `main.py`, `.env.example`, `backend/openapi.json` (regenerated), and backend/script tests.
- **Frontend:** `package.json`, `package-lock.json`, `src/api/schema.d.ts` (regenerated), `src/state/useWorkspace.ts`, `src/App.tsx`, `src/App.css`, `src/components/toolbar/TopBar.tsx`, `src/components/ingestion/NoteImportModal.tsx`, and frontend tests.
- **Evals & Docs:** New scorecard `evals/reports/v2_2_slice1_ollama_0_40_25_scorecard.md`, `README.md`, `docs/AI_ENGINEERING_CASE_STUDY.md`.
- **Privacy & Invariants:** Strict `127.0.0.1` loopback bind, loopback-only Ollama, never auto-spawns `ollama serve`, zero cloud SDKs in `backend/`, zero PII in logs, Demo Mode zero-network isolation preserved.
