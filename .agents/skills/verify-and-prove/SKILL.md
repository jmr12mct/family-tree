---
name: verify-and-prove
description: Verify FamilyTree changes line-by-line against OpenSpec, PRD, and invariants (Spec Verifier) and prove they work end-to-end with live observable runtime evidence on an isolated temp database (Prove It Works). Use during Phase 3 verification gates of any slice or before claiming a fix or feature is complete.
---

# Verify & Prove It Works

Passing unit tests and green builds are necessary, **not sufficient**. Before calling any slice done, run both independent gates below on the merged branch and produce observable evidence.

---

## 1. Spec Verifier Protocol (Read-Only, `gstack`-style)

Do **not** edit files or commit during this gate.

1. Audit `git diff main...HEAD` line-by-line against:
   - Active/canonical OpenSpec specs (`openspec/changes/<change>/` and `openspec/specs/`)
   - `docs/PRD.md` (user stories, release scope, owner sign-off decisions)
   - Linked GitHub Issues
   - `AGENTS.md` invariants: `127.0.0.1` loopback bind, loopback-only Ollama (`follow_redirects=False`, `trust_env=False`), app code (`backend/` and `scripts/run_local.py`) never auto-spawns `ollama serve`, zero cloud SDKs/keys in `backend/`, zero PII in logs or tests (synthetic names only), zero Demo Mode network calls, safe test defaults (e.g., `create_app(..., warmup_on_startup=False)`), and zero OpenAPI / TS / Demo Kinship contract drift.
2. Check **known FamilyTree failure patterns**:
   - **Silent error swallowing in active UI flows:** Distinguish non-blocking background boot probes (swallow silently, never show a global error banner) from active modal/user polling (must surface plain-English error + **Retry** button on failure instead of freezing in a pending state).
   - **Async races & leaked timers:** Verify `modeEpochRef`, sequence refs (`statusSeqRef` / `kinshipSeqRef`), `cancelled` flags, and `clearTimeout` cleanup on unmount, close, or entering Demo Mode.
   - **Lock & timeout bugs:** Verify single-flight `asyncio.Lock` acquisition/release, bounded probe timeouts, `finally` state resets, and exact preload option parity (e.g., matching `options.num_ctx`).
   - **Schema/contract drift:** Check OpenAPI `required` vs. default-valued fields generated into `frontend/src/api/schema.d.ts`, plus `peerDependencies` compatibility after package upgrades.
   - **Doc overclaims:** Ensure `README.md`, scorecards, `.env.example`, and `docs/AI_ENGINEERING_CASE_STUDY.md` never claim a workaround *eliminated* a bug when live evidence showed it is intermittent or partial.
3. **Iron Law:** Return a requirement-by-requirement Markdown table (`Requirement / Source | Status | Evidence (file:line)`). Every **FAIL** MUST cite exact `file:line` plus a concrete trigger or reproduction path — no speculative findings.
4. End with a single verdict line: `VERDICT: PASS` or `VERDICT: FAIL`.

---

## 2. Prove-It-Works Protocol (Live Runtime Evidence, `pstack`-style)

Passing unit tests alone is **NOT** proof. Boot and exercise the real built application end-to-end.

### Non-Negotiable Safety Rules
- **NEVER touch `data/personal/personal.db`.** Always pass an isolated temp SQLite DB (`--db $env:TEMP\familytree-<slice>-proof.db` or `FAMILYTREE_DB_PATH`).
- Use **synthetic names only** (e.g., `Alice`, `Bob`, `R. Karthik`, `"My periyappa Muthu lives in Madurai."`).
- Do **not** edit production source files or commit to git. Put any temporary helper script under `$env:TEMP` and delete it on exit.
- On Windows, start any local server reached by Chrome or temporary local `ollama serve` daemon with `BypassSandbox: true` (the no-auto-spawn rule applies only to app code, not agent test runs), and stop every temporary process/port before finishing.

### Required Evidence
1. **Live Happy-Path Proof:**
   - Start the real built app (`python scripts/run_local.py --db <temp_db> --port 8011 --no-build` after `npm run build`).
   - Capture exact HTTP status codes, JSON payloads, and wall-clock timings proving the end-to-end behavior (e.g., immediate non-blocking `/api/health`, live state transitions on `/api/ingestion/status`, real DB write/Undo snapshot).
2. **Repeatability Rule (No Lucky Single Runs):**
   - For GPU/Ollama, cold-start, or timing-sensitive paths, run **at least 2 consecutive cycles** (e.g., unload → cold reload twice) so intermittent crashes (such as Ollama `0.40.25` `0xc0000409`) cannot hide behind one lucky pass.
2b. **Mandatory Real-LLM Proof Before Pushing (AI / Ingestion / Adapter / Observability Slices):**
   - Mocked unit tests and offline-Ollama (`503`) probes are **not** enough for any change touching prompts, extraction, compiler, adapter, or AI telemetry/OTel tracing.
   - Run **at least 2 consecutive live cycles** against the real configured local Ollama model (`gemma4:e4b`) on an isolated temp DB + temp `FAMILYTREE_LOG_DIR` (start a temporary `ollama serve` daemon with `BypassSandbox: true` if offline, and stop it before finishing; on Windows RTX 5050 + Ollama `0.40.25`, if CUDA hits `0xc0000409`, use the verified crash-free **Vulkan GPU fallback** `OLLAMA_VULKAN=1`, `OLLAMA_LLM_LIBRARY=vulkan`, `OLLAMA_MAX_LOADED_MODELS=1` with KV cache / Flash Attention unset, or CUDA `OLLAMA_FLASH_ATTENTION=0` with KV cache / LLM library unset).
   - Verify real `200 OK` extraction latency/tokens, real DB apply + 1-click Undo, emitted non-PII `logs/*.jsonl` records (including `otel_genai.jsonl`), and `0` PII hits across all log files.
3. **Real Browser UI Screenshots:**
   - Save full-window `1280×900` PNGs under your own `<appData>/brain/<conversation id>/` directory.
   - Swarm workers do **not** have `invoke_subagent` (`browser`), so drive headless Google Chrome over CDP from Node 24 (when running as coordinator or standalone agent, the `browser` subagent works too).
   - Assert **`consoleErrors: []`** and **`pageExceptions: []`**.
   - Flag each key step on its own line in your post:
     `Screenshot: <absolute path> | <caption at most 10 words>`
4. **Mandatory Negative & Demo Mode Isolation Proof:**
   - Exercise at least one failure path (e.g., unused loopback Ollama port `19999`, stale snapshot `409`, or invalid input) and prove graceful plain-English recovery with zero hang and intact manual editing.
   - Switch into **Demo Mode** and prove **0** `/api/` calls fire while in Demo Mode (via `performance.getEntriesByType('resource')` or server request log).
5. **Security / Eval Proof (when in scope):**
   - Dependency changes: exact resolved versions from `frontend/package-lock.json` plus `npm audit --json` counts.
   - AI / eval changes: exact scorecard metrics on frozen synthetic `evals/datasets/test.json` plus `evals/` replay gate `--fail-on-gates` exit `0`.
6. **Cleanup Gate:**
   - Confirm temp DB files and helper scripts under `$env:TEMP\familytree-<slice>-*` are deleted (`TEMP_COUNT=0`).
   - Confirm **0** orphaned listeners remain on temporary test ports (`LISTEN_COUNT=0`).
   - Flag any non-blocking defect, eval gap, or polish quirk observed so the coordinator tracks it in GitHub Issues before slice closeout (never leave fixable findings only in chat).
   - Return a concise table (`Proof Item | Status | Observed Evidence`) and end with `VERDICT: PASS` or `VERDICT: FAIL`.
   - **Present Proof Before Asking to Push:** The coordinator's closeout message to the user MUST include the concrete Proof table (exact HTTP statuses, timings, token/log counts, and negative/Demo Mode checks) plus clickable `file://` links to the verified screenshots—never summarize proof as a single `"PASS"` cell.
