## Context

`v2.2.0` Slice 7 (`#69`) executes strictly within the locked owner decisions:
- **D1:** Keep `logs/llm_telemetry.jsonl` and `logs/proposal_outcomes.jsonl` 100% unchanged. Add rotated `logs/otel_genai.jsonl` in `backend/` only using pinned `opentelemetry-api` + `opentelemetry-sdk` (zero OTLP network exporters).
- **D2:** Accept inbound `X-Request-ID` only if it parses as a valid UUID (max length `64`, normalized to lowercase hyphenated UUID); otherwise generate a fresh UUID4. Echo on every response, allow/expose in CORS, log in access/error logs, and pass into `extract_structured()`.
- **D3:** Exact pinned `@playwright/test` in `frontend/package.json`, `frontend/playwright.config.ts`, `frontend/tests/e2e/ingestion-uat.spec.ts` served by `vite preview` (`127.0.0.1:4173`), headless Chromium on both `ubuntu-latest` and `windows-latest`.
- **D4 / D5:** Keep Dependabot `#8` separate and do not close Milestone `#6` or tag `v2.2.0` in this PR.

## Design

### 1. UUID-Only `X-Request-ID` Correlation (`backend/src/familytree/middleware.py`, `main.py`, `llm/`, `routes/ingestion.py`)
- `resolve_request_id(raw_header: str | None) -> str`:
  - Rejects `None`, empty strings, strings longer than `64` chars, strings containing internal whitespace or control chars, or anything failing `uuid.UUID(cleaned)`.
  - Returns `str(UUID(cleaned))` (strictly 36-char lowercase hex + hyphens) on valid UUIDs, else `str(uuid4())`.
- `SecurityAndLoggingMiddleware` stores `request_id` in `scope["state"]["familytree_request_id"]`, sets/replaces `(b"x-request-id", request_id.encode("ascii"))` on every `http.response.start` message (including middleware-originated `403`/`413`/`415`/`422`/`500` responses), and logs `request_id=%s` on `access_logger` and `error_logger`.
- `CORSMiddleware` sets `allow_headers=["Content-Type", "X-Request-ID"]` and `expose_headers=["X-Request-ID"]`.
- `ExtractionModelAdapter.extract_structured(...)` and `OllamaAdapter.extract_structured(...)` accept optional `request_id: str | None = None`; `POST /api/ingestion/extract` forwards `get_scope_request_id(request.scope)` so HTTP header, `ProposalResponse.metrics.requestId`, `llm_telemetry.jsonl`, `proposal_outcomes.jsonl`, `graph_snapshots.request_id`, and OTel `gen_ai.response.id` share a single UUID.

### 2. Local JSONL OpenTelemetry GenAI Recorder (`backend/src/familytree/observability/otel.py`)
- Per-instance `TracerProvider` (`SimpleSpanProcessor` + `LocalJsonlSpanExporter`) and `LoggerProvider` (`SimpleLogRecordProcessor` + `LocalJsonlLogRecordExporter`) — **never** mutating global OTel singletons and **never** creating network clients.
- Shares `TelemetryLogger._append_line(...)` targeting `self.log_dir / "otel_genai.jsonl"` with Windows-safe `os.replace` rotation (`FAMILYTREE_LOG_MAX_BYTES`, `FAMILYTREE_LOG_BACKUP_COUNT`).
- Strict allowlist filtering:
  - `ALLOWED_SPAN_ATTRIBUTES`: `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.id`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `error.type`, `familytree.request_id`, `familytree.prompt_version`, `familytree.schema_valid`, `familytree.retry_triggered`, `familytree.latency_ms`.
  - `ALLOWED_EVAL_EVENT_ATTRIBUTES`: `gen_ai.evaluation.name`, `gen_ai.evaluation.score.label`, `gen_ai.evaluation.score.value`, `gen_ai.response.id`, `familytree.prompt_version`, `familytree.claimed_count`, `familytree.materialized_person_count`, `familytree.materialized_union_count`, `familytree.ambiguity_count`, `familytree.quarantined_count`.
- Span emission (`name = f"chat {model}"`):
  - `gen_ai.operation.name = "chat"`, `gen_ai.provider.name = "ollama"`, `gen_ai.request.model = model`, `gen_ai.response.id = request_id`.
  - Success: `statusCode = "OK"`, `error.type` omitted.
  - Failure (`AdapterCallFailedError`): `statusCode = "ERROR"`, `error.type = metrics.errorType` (closed enum).
  - Pre-adapter `404`/`422`: zero spans emitted.
- Evaluation event emission (`eventName = "gen_ai.evaluation.result"`):
  - Emitted from `TelemetryLogger.record_proposal_outcome(event)`.
  - `gen_ai.evaluation.name = "human_proposal_review"`, `gen_ai.evaluation.score.label = event.outcome`.
  - `gen_ai.evaluation.score.value`: `1.0` for `"approved"`, `0.0` for `"rejected"` / `"undone_after_apply"`, omitted for `"stale_rejected"`.
  - `gen_ai.response.id = event.requestId` when present.
  - `422` apply guards emit zero outcome rows and zero eval events.
- `observability/__init__.py` keeps PEP 562 lazy exports so `python -m familytree.observability.telemetry --json` writes zero bytes to `stderr` (`#95`).
- `lifespan` `finally:` calls `telemetry.shutdown()` to shut down providers cleanly.

### 3. Mocked Playwright CI UAT Suite (`frontend/tests/e2e/ingestion-uat.spec.ts`)
- Exact pinned `@playwright/test` in `frontend/package.json`.
- `frontend/vite.config.ts` restricts Vitest to `src/**/*.test.{ts,tsx}`.
- `frontend/tsconfig.e2e.json` typechecks `playwright.config.ts` and `tests/e2e/**/*.ts` strictly.
- `frontend/eslint.config.js` ignores `playwright-report` / `test-results` and enables `globals.node` for E2E files.
- `frontend/playwright.config.ts` serves built `dist/` via `vite preview --host 127.0.0.1 --port 4173 --strictPort`, Chromium-only, `retries: process.env.CI ? 1 : 0`.
- 5 deterministic `page.route("**/api/**", ...)` tests using synthetic Tamil names (`Anand`, `Kavitha`, `Selvi`, `Murugan`) and strictly `getByRole()` / `getByLabel()` locators, asserting zero console errors and zero page exceptions.
- `.github/workflows/ci.yml` installs Chromium (`--with-deps` on Linux, standard on Windows) and runs `npm run test:e2e` on both OS matrix jobs.
