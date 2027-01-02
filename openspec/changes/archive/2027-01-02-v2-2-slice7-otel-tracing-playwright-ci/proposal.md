## Why

Completes `v2.2.0` Slice 7 (GitHub Issue `#69`) — the final code slice before the Dependabot `#8` security chore PR and the owner's 15-minute manual UAT check for `v2.2.0`:

1. FamilyTree already writes PII-safe counter logs (`logs/llm_telemetry.jsonl` and `logs/proposal_outcomes.jsonl`), but lacks standardized OpenTelemetry GenAI semantic spans (`gen_ai.*`), evaluation events (`gen_ai.evaluation.result`), and unified UUID `X-Request-ID` HTTP-to-snapshot-to-trace correlation.
2. Core ingestion UI flows (`NoteImportModal`, `DiffPreviewPanel` with `sourceQuote` and selective accept/reject, `Reject All` / partial `Apply Selected`, `409 ERR_STALE_SNAPSHOT`, and 1-click `Undo`) currently have Vitest unit coverage only — no automated browser E2E suite runs in CI across `ubuntu-latest` and `windows-latest`.

## What Changes

- **UUID-only `X-Request-ID` correlation (`local-snapshot-api`):** `SecurityAndLoggingMiddleware` validates inbound `X-Request-ID` strictly as a UUID (max length `64`, normalized to lowercase hyphenated UUID); missing or invalid values (including PII, arbitrary tokens, or CRLF) are replaced with a fresh UUID4. Echoes `X-Request-ID` on every HTTP response (including middleware errors), allows/exposes `X-Request-ID` in CORS, logs `request_id=...` in access/error logs, and passes it into `OllamaAdapter.extract_structured(...)` so HTTP, `ProposalResponse.metrics.requestId`, `llm_telemetry.jsonl`, `proposal_outcomes.jsonl`, `graph_snapshots.request_id`, and OTel `gen_ai.response.id` share one ID.
- **Local JSONL OpenTelemetry `gen_ai.*` observability (`deterministic-evals-and-observability`):** Add pinned `opentelemetry-api` + `opentelemetry-sdk` to `backend/pyproject.toml` (zero OTLP network exporters; `evals/` untouched). Keep `llm_telemetry.jsonl` and `proposal_outcomes.jsonl` 100% unchanged and backward-compatible. Add rotated `logs/otel_genai.jsonl` driven by per-instance `TracerProvider` and `LoggerProvider` with strict attribute allowlists emitting `gen_ai.*` inference spans on `/api/ingestion/extract` and `gen_ai.evaluation.result` events on human proposal outcomes (`approved=1.0`, `rejected=0.0`, `undone_after_apply=0.0`, `stale_rejected`=label only).
- **Extended Canary-PII negative proof:** Scan `logs/otel_genai.jsonl` (including rotated backups) and inject invalid canary `X-Request-ID` headers to assert zero PII leakage.
- **Mocked Playwright CI UAT suite (`deterministic-evals-and-observability`):** Add exact pinned `@playwright/test` to `frontend/package.json` (`devDependencies`), `frontend/playwright.config.ts`, `frontend/tsconfig.e2e.json`, and `frontend/tests/e2e/ingestion-uat.spec.ts` using deterministic `page.route()` mocks and accessible `getByRole()`/`getByLabel()` locators against `vite preview` (`127.0.0.1:4173`). Wire headless Chromium execution into `.github/workflows/ci.yml` on both `ubuntu-latest` and `windows-latest`.

## Capabilities

### Modified Capabilities
- `local-snapshot-api`: Add UUID-validated `X-Request-ID` propagation, response header echo, CORS allow/expose headers, and access-log correlation.
- `deterministic-evals-and-observability`: Add local JSONL OpenTelemetry `gen_ai.*` inference spans and `gen_ai.evaluation.result` events (with canary-PII negative coverage and rotation), plus mocked Playwright UI UAT suite wired into dual-OS CI.

## Non-Goals (Scope Freeze)
- No remote OTLP exporters, hosted observability, or cloud SDKs in `backend/`.
- No OpenTelemetry dependency added to `evals/` (backend only per owner decision D1).
- No changes to Dependabot alert `#8` (separate quick security chore PR before tagging `v2.2.0`).
- No Milestone `#6` closeout or `v2.2.0` git tag in this PR (awaits Dependabot `#8` PR + owner's 15-min manual UAT on `main`).
