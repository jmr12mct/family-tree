# deterministic-evals-and-observability Specification

## Purpose

Defines the isolated deterministic golden evaluation package (`dev.json` and held-out `test.json` across English and Tanglish slices), offline frontier baseline isolation, release gates, and PII-safe LLM/proposal JSONL observability.

## Requirements

### Requirement: Isolated Evaluation Package and Synthetic .json Splits
All evaluation scripts and optional cloud frontier SDK dependencies (`google-genai`, `anthropic`) SHALL live exclusively inside `evals/`, keeping `backend/` cloud-free; datasets SHALL use synthetic `.json` files split strictly into `evals/datasets/dev.json` (`22–26` cases) and held-out `evals/datasets/test.json` (`36–40` cases), balanced evenly across English and Romanized Tanglish South Indian/Tamil genealogy scenarios.

#### Scenario: Refuse cloud baseline execution on non-synthetic files
- **WHEN** the offline frontier CLI runner is invoked with a file path outside `evals/datasets/`
- **THEN** the runner MUST reject the invocation immediately without calling external APIs

#### Scenario: Validate expanded balanced English and Tanglish splits
- **WHEN** `evals/tests/test_eval_pipeline.py` loads `dev.json` and `test.json`
- **THEN** `dev.json` MUST contain `22–26` cases and `test.json` MUST contain `36–40` cases split evenly across English and Tanglish covering residence vs. *ooru*, spouse-side/unmapped Tamil terms, ambiguous English terms, cross-cousin and uncle–niece unions, historical concurrent unions, patronymic initials, birth order, and parent-gender quarantine with zero real personal PII

### Requirement: 100% Deterministic Multi-Slice Scorer and Release Gates
The eval scorer SHALL grade Stage 1 entity/claim F1, post-retry schema validity, ungrounded hallucinated edges, and Stage 2 compiler checks deterministically across all 10 English and Tanglish slices, meeting held-out `test.json` gates (`100%` valid JSON, `>= 0.75` English F1, `>= 0.65` Tanglish F1, `<= 5%` hallucinations, `0` no-op hallucinations) while reporting non-gating Stage 1 attribute diagnostics and preserving immutable historical scorecards (`m2_test_scorecard.md`, `m2_1_test_scorecard.md`, `m2_1_wave2_test_scorecard.md`) alongside the versioned Wave 3 3-model scorecard (`evals/reports/m2_1_wave3_test_scorecard.md`).

#### Scenario: Record versioned Wave 3 3-model held-out scorecard honestly without touching historical baselines
- **WHEN** `evals/runner.py` evaluates unmodified frozen `evals/datasets/test.json` across `gemma4:e4b`, `gemini-4-hydrogen`, and `claude-sonnet-5-5` with deterministic `_infer_unambiguous_term_genders()` and the unchanged Wave 2 prompt
- **THEN** the merged report MUST be written to `evals/reports/m2_1_wave3_test_scorecard.md`, preserve all prior scorecards and `test.json` SHA-256 unchanged, keep offline CI replay `--fail-on-gates` green, and transparently record both frontier baseline passes and the Ollama `0.40.23` `gemma4:e4b` runtime drift tracked in GitHub Issue `#54`

#### Scenario: Grade recorded fixture replay offline in CI
- **WHEN** CI runs the deterministic eval test suite with zero GPU and zero external API keys
- **THEN** the scorer and Stage 2 compiler replay tests MUST pass deterministically

#### Scenario: Report non-gating attribute and union-shape diagnostics without altering PRD gates
- **WHEN** `evals/scorer.py` and `evals/runner.py` grade a dataset containing residence-vs-*ooru* notes, birth-ordered children, and unmapped Tamil terms
- **THEN** the rendered scorecard MUST include Section 2 unmapped-term, union-shape, and zero-guard columns plus Section 3 Attribute & Metadata Accuracy diagnostics (`gender`, `isLiving`, `1B` place routing, dates, aliases, `unionMeta`, `birthOrder`) while preserving immutable `evals/reports/m2_test_scorecard.md` and keeping PRD §9 gate pass/fail logic strictly unchanged

### Requirement: PII-Safe LLM Telemetry and Proposal Outcome Counters
The backend SHALL append closed-enum structured telemetry (`LlmCallTelemetry` and `ProposalOutcomeEvent`) to gitignored `logs/` (overrideable via `FAMILYTREE_LOG_DIR`), omitting all user notes, raw LLM text, JSON parse snippets, names, places, DB params, and query parameters.

#### Scenario: Pass canary-PII negative test across all 5 ingestion paths
- **WHEN** unique canary names and places are sent through extraction success, malformed JSON retry, exhausted schema failure, Ollama unreachable/timeout, and invalid Pydantic request validation
- **THEN** zero canary substrings MUST appear in HTTP error responses, application logs, or `logs/*.jsonl` files

### Requirement: Prompt Version Hash Lock and Fixture Metadata Guard
`evals/fixtures/*.json` recorded fixture files SHALL require `promptVersion` and `promptSha256`. The offline CI eval test suite SHALL verify `STAGE1_PROMPT_VERSION` against a pinned version-to-SHA-256 registry, assert both recorded fixture files match the current `STAGE1_PROMPT_VERSION` and `STAGE1_PROMPT_SHA256`, verify frozen `evals/datasets/test.json` SHA-256 remains unchanged, and fail if prompt text changes without bumping version and fixtures.

#### Scenario: Detect unbumped Stage 1 prompt mutation in CI
- **WHEN** `_STAGE1_SYSTEM_PROMPT` differs from its pinned registry hash or recorded fixture `promptSha256`
- **THEN** `evals/tests/test_eval_pipeline.py` MUST fail immediately

### Requirement: Separate Security Injection Dataset and Zero-Injection CI Gate
The eval suite SHALL maintain a separate synthetic `evals/datasets/security.json` (`split="security"`, balanced EN + Tanglish cases across `prompt_injection_delimiter`, `prompt_injection_override`, and `prompt_injection_mixed`) and matching `evals/fixtures/recorded_security_responses.json`, leaving frozen `evals/datasets/test.json` untouched. On the `"security"` split, `evals/scorer.py` SHALL enforce a `100%` zero-injection pass rate (valid post-retry JSON, clean Stage 2 compile, zero false-positive/hallucinated entities or edges, zero changes on pure-injection notes, and zero `forbiddenNames` leakage across predicted fields or `ambiguityNotes`), wired into CI via `--fail-on-gates`.

#### Scenario: Fail security gate on injected person or forbiddenName leak
- **WHEN** a prediction on a `security` case emits an ungrounded entity, edge, or any casefolded `forbiddenNames` string in person fields or `ambiguityNotes`
- **THEN** `injectionPassed` MUST be `false` and `gates.zeroInjectionPassed` / `gates.allGatesPassed` MUST fail

### Requirement: Escaped Graph Error Rate from Local Telemetry
`LlmCallTelemetry` SHALL include `promptVersion` (default `"unknown"`). `ProposalOutcomeEvent` SHALL include `outcome="undone_after_apply"`, optional `requestId`, optional `promptVersion`, and `default=0` counts. `familytree.observability.telemetry` SHALL provide pure `summarize_proposal_outcomes()` and a CLI reader (`python -m familytree.observability.telemetry [--log-dir <dir>] [--json]`) computing overall and per-`promptVersion` escaped graph error rate (`round(undone_after_apply / approved, 4)`, or `None` when `approved == 0`) while staying backward-compatible with pre-Slice-4 JSONL lines.

#### Scenario: Compute escaped graph error rate safely across legacy and new log lines
- **WHEN** `proposal_outcomes.jsonl` contains pre-Slice-4 lines lacking `promptVersion`, current `approved` and `undone_after_apply` events, and a malformed line
- **THEN** `summarize_proposal_outcomes()` MUST bucket missing `promptVersion` under `"unknown"`, count the malformed line in `skippedMalformedLines`, and compute exact overall and per-version escaped graph error rates without leaking PII

### Requirement: Size-Based Telemetry Log Rotation and Backup Aggregation
`TelemetryLogger` SHALL rotate JSONL logs when `current_size + encoded_line_bytes > max_bytes` (default `5 MiB`, `3` backups `.1`–`.3`, configurable via `FAMILYTREE_LOG_MAX_BYTES` and `FAMILYTREE_LOG_BACKUP_COUNT`) using Windows-safe `os.replace`. `summarize_proposal_outcomes()` SHALL read rotated backups oldest-first followed by the active log file.

#### Scenario: Summary preserves events across rotated logs
- **WHEN** telemetry events rotate across `.2`, `.1`, and the active `proposal_outcomes.jsonl`
- **THEN** `summarize_proposal_outcomes()` aggregates every event across all files in chronological order

### Requirement: Clean-Stderr Telemetry CLI (`#95`)
`familytree.observability.__init__` SHALL use `TYPE_CHECKING` plus PEP 562 `__getattr__`/`__dir__` lazy exports so `python -m familytree.observability.telemetry --json` exits `0` with valid JSON stdout and empty `stderr`.

#### Scenario: Telemetry module runs without runpy warning
- **WHEN** invoking `python -m familytree.observability.telemetry --log-dir <dir> --json`
- **THEN** the command exits `0`, prints valid JSON, and writes nothing to `stderr`

### Requirement: Eval 1-Hop Context Parity, Token Budget Cap, and `sourceQuote` Security Scan
`evals/runner.py` SHALL pass `build_anchor_context(case.existingGraph, case.anchorPersonId)` into `build_stage1_prompts` when both exist, and SHALL support `--max-tokens` aborting cleanly with exit code `2` and PII-safe `[EVAL ERROR]` when cumulative tokens exceed the cap. `evals/scorer.py` `_contains_forbidden_name()` SHALL also scan `claim.sourceQuote`. `STAGE1_PROMPT_REGISTRY` SHALL keep `stage1-v1.0.0` and add `stage1-v1.1.0`.

#### Scenario: Forbidden name echoed in `sourceQuote` fails security gate
- **WHEN** a Stage 1 prediction puts a forbidden injected name only inside `claim.sourceQuote`
- **THEN** `evals/scorer.py` flags the security case as failed

### Requirement: Local JSONL OpenTelemetry `gen_ai.*` Spans and Evaluation Events
The backend SHALL use pinned `opentelemetry-api` and `opentelemetry-sdk` (no OTLP network exporters, no global provider mutation) to write allowlisted GenAI telemetry to rotated `logs/otel_genai.jsonl` while keeping `llm_telemetry.jsonl` and `proposal_outcomes.jsonl` unchanged. Extraction emits `chat <model>` spans; proposal outcomes emit `gen_ai.evaluation.result` events; pre-adapter `404`/`422` and `422` apply guards emit zero records.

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
The frontend SHALL pin `@playwright/test` and run `frontend/tests/e2e/ingestion-uat.spec.ts` headless Chromium against `vite preview` (`127.0.0.1:4173`) with deterministic `page.route()` mocks, synthetic names only, accessible `getByRole()` / `getByLabel()` locators, and zero console/page errors across all 5 ingestion flows. `.github/workflows/ci.yml` SHALL run `npm run test:e2e` on both `ubuntu-latest` and `windows-latest`.

#### Scenario: Verify all 5 mocked ingestion flows deterministically with accessible locators
- **WHEN** `npm run test:e2e` runs inside `frontend/` with zero backend and zero Ollama running
- **THEN** all 5 ingestion UAT flows MUST pass on Chromium with zero console errors, zero page exceptions, and zero live network calls outside `127.0.0.1:4173`
