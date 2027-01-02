## ADDED Requirements

### Requirement: Local JSONL OpenTelemetry `gen_ai.*` Spans and Evaluation Events
The backend SHALL use pinned `opentelemetry-api` and `opentelemetry-sdk` (zero OTLP network exporters, zero global provider mutation) to write allowlisted GenAI telemetry to rotated `logs/otel_genai.jsonl` (inheriting `FAMILYTREE_LOG_DIR`, `FAMILYTREE_LOG_MAX_BYTES`, and `FAMILYTREE_LOG_BACKUP_COUNT`) while keeping `logs/llm_telemetry.jsonl` and `logs/proposal_outcomes.jsonl` unchanged and backward-compatible. `POST /api/ingestion/extract` SHALL emit a `chat <model>` span carrying `gen_ai.operation.name="chat"`, `gen_ai.provider.name="ollama"`, `gen_ai.request.model`, `gen_ai.response.id`, optional token counts, safe FamilyTree counters, and closed-enum `error.type` paired with `statusCode="ERROR"` solely on failure (omitted on `statusCode="OK"`). `TelemetryLogger.record_proposal_outcome()` SHALL emit a `gen_ai.evaluation.result` event carrying `gen_ai.evaluation.name="human_proposal_review"`, `gen_ai.evaluation.score.label`, numeric `gen_ai.evaluation.score.value` (`1.0` for `approved`, `0.0` for `rejected` / `undone_after_apply`, omitted for `stale_rejected`), optional `gen_ai.response.id`, and safe FamilyTree counters. Pre-adapter `404`/`422` errors and `422` apply guards SHALL emit zero spans and zero evaluation events.

#### Scenario: Emit allowlisted GenAI span on extraction success and error
- **WHEN** `POST /api/ingestion/extract` succeeds OR fails with `ollama_unavailable`, `timeout`, `schema_validation`, or `busy`
- **THEN** `logs/otel_genai.jsonl` MUST record one `recordType="span"` line with `gen_ai.operation.name="chat"`, `gen_ai.provider.name="ollama"`, `gen_ai.request.model`, and `gen_ai.response.id`, omitting `error.type` when `statusCode="OK"` and setting closed-enum `error.type` with `statusCode="ERROR"` on failure

#### Scenario: Emit `gen_ai.evaluation.result` events across human proposal outcomes
- **WHEN** proposal outcomes `approved`, `rejected`, `undone_after_apply`, and `stale_rejected` are recorded
- **THEN** `logs/otel_genai.jsonl` MUST record `eventName="gen_ai.evaluation.result"` events with `gen_ai.evaluation.name="human_proposal_review"`, matching `gen_ai.evaluation.score.label`, numeric score `1.0` (`approved`), `0.0` (`rejected` and `undone_after_apply`), or omitted (`stale_rejected`), and `gen_ai.response.id` when known

#### Scenario: Pass extended canary-PII negative test across `otel_genai.jsonl` and `X-Request-ID`
- **WHEN** unique canary names, places, raw LLM text, and invalid canary `X-Request-ID` headers are exercised across all 5 ingestion paths (including rotated backups)
- **THEN** zero canary substrings MUST appear in HTTP responses, access/error logs, or any `logs/*.jsonl` file including `otel_genai.jsonl`

### Requirement: Mocked Playwright Ingestion UI UAT Suite in Dual-OS CI
The frontend SHALL include pinned `@playwright/test` with `frontend/playwright.config.ts` and `frontend/tests/e2e/ingestion-uat.spec.ts` running headless Chromium against `vite preview` (`127.0.0.1:4173`) with deterministic `page.route()` mocks, synthetic Tamil names only, accessible `getByRole()` / `getByLabel()` locators, and zero console/page errors across all 5 ingestion flows (`NoteImportModal` extraction, `DiffPreviewPanel` XSS-safe `sourceQuote` + ambiguity re-compile + selective accept/reject, `Reject All` & partial `Apply Selected`, `409 ERR_STALE_SNAPSHOT`, and 1-click `Undo`). `.github/workflows/ci.yml` SHALL run `npm run test:e2e` on both `ubuntu-latest` and `windows-latest`.

#### Scenario: Verify all 5 mocked ingestion flows deterministically with accessible locators
- **WHEN** `npm run test:e2e` runs inside `frontend/` with zero backend and zero Ollama running
- **THEN** all 5 ingestion UAT flows MUST pass on Chromium with zero console errors, zero page exceptions, and zero live network calls outside `127.0.0.1:4173`
