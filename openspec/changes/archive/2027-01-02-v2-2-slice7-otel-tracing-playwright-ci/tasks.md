## 1. Phase 0 — Setup & Dependencies
- [x] Branch `feat/v2-2-slice7-otel-tracing-playwright-ci` from `main`
- [x] Scaffold and validate OpenSpec change `v2-2-slice7-otel-tracing-playwright-ci`
- [x] Pin exact `opentelemetry-api` and `opentelemetry-sdk` in `backend/pyproject.toml` + `backend/uv.lock`
- [x] Pin exact `@playwright/test` in `frontend/package.json` + `frontend/package-lock.json` and install Chromium
- [x] Add `playwright-report/` and `test-results/` to `.gitignore`

## 2. Phase 1A — Backend (`backend-dev`)
- [x] Add UUID-only `resolve_request_id` / `get_scope_request_id`, echo `X-Request-ID` header, log `request_id` in `middleware.py`
- [x] Allow/expose `X-Request-ID` in CORS and call `telemetry.shutdown()` in `main.py`
- [x] Propagate optional `request_id` in `adapter.py` and `ollama_adapter.py`
- [x] Create `backend/src/familytree/observability/otel.py` with per-instance `TracerProvider` / `LoggerProvider` and allowlisted local JSONL exporters
- [x] Wire `otel_genai.jsonl`, `trace_genai_extraction`, `gen_ai.evaluation.result`, and `shutdown()` in `telemetry.py` while keeping PEP 562 lazy exports in `__init__.py`
- [x] Wrap `extract_structured` in `routes/ingestion.py` with `trace_genai_extraction`
- [x] Add unit/integration tests for `X-Request-ID`, OTel spans/events, rotation, clean-stderr CLI, and extended Canary-PII negative suite

## 3. Phase 1B — Frontend & CI (`frontend-dev`)
- [x] Update `frontend/package.json`, `vite.config.ts`, `eslint.config.js`, and add `tsconfig.e2e.json`
- [x] Add `frontend/playwright.config.ts`
- [x] Add `frontend/tests/e2e/ingestion-uat.spec.ts` covering all 5 mocked flows with synthetic names and accessible locators
- [x] Wire Playwright Chromium install + `npm run test:e2e` into `.github/workflows/ci.yml` on `ubuntu-latest` and `windows-latest`

## 4. Phase 2–4 — Verify, Prove, Sync & Archive
- [x] Merge parallel branches and pass all hygiene/backend/evals/drift/frontend/E2E checks
- [x] Pass `spec-verifier`, `prover` (incl. live `X-Request-ID`/OTel proof + Runbook §6 negative mutation proof + Demo Mode + CDP screenshot), and `tamil-reviewer`
- [x] Sync `openspec/specs/`, `docs/PRD.md`, `docs/adr/ADR-003`, `docs/PLAYWRIGHT_UAT_RUNBOOK.md`, `AGENTS.md`, `README.md`, `openspec/config.yaml`, `docs/AI_ENGINEERING_CASE_STUDY.md`
- [x] Archive OpenSpec change and verify `openspec validate --specs`
- [ ] Confirm clean shutdown and ask owner confirmation before push/PR
