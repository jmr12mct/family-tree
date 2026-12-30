# Design

## Context

`scripts/run_local.py` already opens the browser as soon as FastAPI accepts TCP connections on the configured loopback port without blocking on Ollama. Running warm-up inside FastAPI's `lifespan` via `OllamaAdapter` covers both `run_local.py` and two-terminal dev mode (`python -m familytree.main` + Vite).

## Decisions

1. **Additive API contract (`warmingUp: bool = False`):**
   - Added to `OllamaStatusInfo` (`backend/src/familytree/llm/adapter.py`), which `IngestionStatusResponse` inherits.
   - Regenerated via `export_openapi.py` and `openapi-typescript` so backend and frontend stay zero-drift.

2. **Safe opt-in for unit tests (`warmup_on_startup: bool = False` on `create_app`):**
   - `Settings.ollama_warmup_on_startup` defaults to `True` (configurable via `FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP`).
   - `run_server()` passes `warmup_on_startup=settings.ollama_warmup_on_startup` to `create_app()`.
   - Existing unit tests calling `create_app()` never trigger outbound requests to local Ollama.

3. **Adapter warm-up lifecycle:**
   - Track `_warmup_task: asyncio.Task[None] | None` and `_warming_up: bool`.
   - `start_warmup()` is idempotent (no-op if a task is already active) and schedules `_run_warmup()` via `asyncio.create_task`.
   - `_run_warmup()` validates loopback URL, checks `/api/tags` and `/api/ps` with a short `3.0s` timeout (`follow_redirects=False`, `trust_env=False`), exits early if unreachable, model missing, or already loaded, otherwise sets `_warming_up = True`, acquires `self._lock`, and sends a zero-generation preload (`POST /api/chat` with `messages: []` and `keep_alive`; verified live against Ollama `0.40.25`, switching to `POST /api/generate` with `prompt: ""` if `0.40.25` rejects empty `messages`).
   - `try ... finally` always resets `_warming_up = False`; `cancel_warmup()` cancels and awaits the task cleanly during shutdown.
   - `check_status()` returns `warmingUp = self._warming_up and model_available and not model_loaded`, with plain-English guidance while warming up.
   - Note: `ExtractionModelAdapter` protocol keeps existing signature compatibility for test doubles by adding optional/default or checking `OllamaAdapter` methods cleanly.

4. **Frontend polling & Demo Mode isolation:**
   - `useWorkspace` tracks `isAiWarmingUp: boolean` (default `false`).
   - On mount in Personal Mode (guarded by `modeEpochRef` and `modeRef.current === "personal"`), perform a best-effort `client.getIngestionStatus()`. Poll every `1500ms` **only** while `warmingUp === true`. Never populate `errorMessage` if this background probe fails. Stop immediately when `warmingUp` is `false`, on error, on unmount, or when entering Demo Mode.
   - `TopBar` accepts optional `isAiWarmingUp?: boolean` and displays `<span className="ft-btn-badge is-warming">Warming up...</span>` inside the `Import from Notes (AI)` button when `!isDemoMode && isAiWarmingUp`, keeping the button enabled.
   - `NoteImportModal` displays `<span className="ft-status-pill is-warming">Warming up...</span>` + plain-English guidance, disables **Extract Proposal** while `isWarmingUp`, and runs a quiet `1500ms` auto-poll effect (without flashing `statusLoading`) while `isOpen && !isDemoMode && isWarmingUp`.

5. **Security & Runtime Benchmark (`#51`, `#54`):**
   - Upgrade `vitest` from `^3.1.3` to `5.1.2` (compatible with `vite ^6.4.0` and Node 24) and refresh `frontend/package-lock.json` so `vitest` and `@vitest/mocker` are patched and `tinypool` is removed, clearing all 5 Dependabot alerts.
   - Benchmark `gemma4:e4b` on Ollama `0.40.25` (forward-only, never downgrade) using frozen `evals/datasets/test.json`, saving `evals/reports/v2_2_slice1_ollama_0_40_25_scorecard.md`.

## Non-Goals

- Never auto-spawn `ollama serve`.
- Never downgrade or pin an older Ollama version.
- Never add cloud SDKs to `backend/`.
- Never modify `evals/datasets/test.json` or historical scorecards.
- Never touch `data/personal/personal.db` during testing or live proof.
