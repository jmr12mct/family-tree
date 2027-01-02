# local-ollama-adapter Specification

## Purpose

Defines the provider-agnostic local LLM adapter, strict loopback-only Ollama URL enforcement, single-GPU VRAM/status checks, single-flight concurrency lock, and single same-model validation retry behavior.

## Requirements

### Requirement: Strict Loopback-Only Local Ollama Boundary
The live web backend SHALL invoke local models solely through a provider-agnostic adapter enforcing loopback-only `FAMILYTREE_OLLAMA_BASE_URL` validation (`127.0.0.1`, `localhost`, or `::1`), HTTP redirects disabled, and zero cloud AI SDKs or credentials in runtime code.

#### Scenario: Reject non-loopback Ollama base URL
- **WHEN** configuration sets `FAMILYTREE_OLLAMA_BASE_URL` to a non-loopback host, non-HTTP scheme, or URL with credentials
- **THEN** validation or invocation MUST fail with `ERR_LOOPBACK_VIOLATION` and make zero outbound network requests

### Requirement: Configurable On-Demand Single-GPU Execution Controls
The Ollama adapter SHALL configure `temperature=0`, capped `num_ctx` (`2048..8192`, default `4096`), capped `num_predict` (`256..2048`, default `2048`), request timeout (`15..120 s`, default `75`), `keep_alive` (`"5m"` default), `think=false`, and structured JSON schema `format`. `_sanitize_ollama_format_schema()` SHALL inject GBNF decoding patterns strictly on the outgoing Ollama `format` schema (`^p[1-9][0-9]*$` on `ExtractedPerson.tempId` and `^(ANCHOR|p[1-9][0-9]*)$` on `ExtractedClaim.subjectRef`/`objectRef`) without mutating Pydantic or OpenAPI contracts.

#### Scenario: Strip residual reasoning tags and enforce schema format
- **WHEN** an Ollama model responds with `<think>...</think>` reasoning text or markdown fences around valid JSON
- **THEN** the adapter MUST strip the wrapper deterministically before validating against the flat extraction schema

#### Scenario: Constrain claim references during Ollama GBNF decoding
- **WHEN** `_sanitize_ollama_format_schema()` prepares `Stage1Extraction.model_json_schema()` for Ollama `format`
- **THEN** it MUST add `pattern="^p[1-9][0-9]*$"` to `ExtractedPerson.tempId` and `pattern="^(ANCHOR|p[1-9][0-9]*)$"` to `ExtractedClaim.subjectRef` and `objectRef` without changing Pydantic validation or OpenAPI output

### Requirement: Manual Daemon Prerequisite and Automated Status/VRAM Check
The backend SHALL never spawn or manage the local Ollama server process and SHALL expose `GET /api/ingestion/status` checking `/api/tags` and `/api/ps` to report availability, missing model tags, optional background warm-up state (`warmingUp: bool = false`), and `WARN_VRAM_OFFLOAD` when `size_vram < size`.

#### Scenario: Report Ollama offline or model missing cleanly
- **WHEN** `GET /api/ingestion/status` runs while Ollama is stopped or the configured model tag is not pulled
- **THEN** the endpoint MUST return HTTP `200` with explicit availability state (`ollamaReachable`, `modelAvailable`, `warmingUp=false`) and actionable pull/start guidance without raising a 500 error

#### Scenario: Surface partial RAM offload warning from /api/ps
- **WHEN** `/api/ps` reports the active model loaded with `size_vram < size`
- **THEN** `GET /api/ingestion/status` MUST set `vramFullyResident=false` and emit `WARN_VRAM_OFFLOAD`

### Requirement: Non-Blocking Background Startup Warm-Up
When `FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP` is enabled (default `true` on server startup, `false` in `create_app()` defaults), FastAPI `lifespan` SHALL start an idempotent background warm-up task that validates the loopback URL, probes `/api/tags` and `/api/ps`, skips preload if unreachable/missing/already loaded, and otherwise holds the single-flight lock to preload local Ollama. It MUST cancel cleanly on shutdown, always clear `warmingUp` in `finally`, and never spawn `ollama serve`.

#### Scenario: Report warmingUp while preload is in progress and clear on completion
- **WHEN** the server starts with warm-up enabled, Ollama is reachable, the configured model is pulled but not yet loaded in `/api/ps`, and the preload request is still in flight
- **THEN** `GET /api/ingestion/status` MUST return HTTP `200` with `ollamaReachable=true`, `modelAvailable=true`, `modelLoaded=false`, `warmingUp=true`, and plain-English warm-up guidance; once preload completes or fails (or the server shuts down), `warmingUp` MUST reset to `false`

#### Scenario: Skip preload when Ollama is offline, model is missing, or already loaded
- **WHEN** warm-up probes `/api/tags` and `/api/ps` and finds Ollama unreachable, the model tag missing, or the model already resident
- **THEN** the adapter MUST NOT issue a preload request and `warmingUp` MUST remain `false`

### Requirement: Warm-Up UI Indicator and Personal-Mode-Only Polling
In Personal Mode only, the frontend SHALL check `GET /api/ingestion/status` on startup and poll every `1.5s` only while `warmingUp=true` (stopping on ready, offline, error, unmount, or Demo Mode). While warming up, `TopBar` SHALL show a `"Warming up..."` badge on the enabled AI Note Import button, and `NoteImportModal` SHALL show `"Warming up..."` guidance, allow typing notes, disable **Extract Proposal** until ready, and auto-poll without requiring Retry.

#### Scenario: Background status probe failure does not disrupt manual editing
- **WHEN** the startup background status check fails or Ollama is offline in Personal Mode
- **THEN** the workspace MUST NOT show a global error banner or block manual tree editing, and polling MUST stop immediately

#### Scenario: Demo Mode performs zero ingestion status calls
- **WHEN** the user is in Demo Mode
- **THEN** the frontend MUST NOT display a `"Warming up..."` badge and MUST make zero `GET /api/ingestion/status` requests

### Requirement: Single-Flight Lock and Same-Model Retry Recovery
The extraction endpoint SHALL serialize GPU calls via a single-flight lock (`max_concurrent=1`, rejecting concurrent calls with `429 ERR_INGESTION_BUSY`), perform at most 1 retry on the same loaded model on JSON/schema errors (`502 ERR_LLM_SCHEMA_FAILED` after retry), and degrade gracefully on unavailability (`503 ERR_OLLAMA_UNAVAILABLE`).

#### Scenario: Recover on second attempt with validation feedback
- **WHEN** Attempt 1 returns invalid JSON or fails schema validation and Attempt 2 (same model, injected sanitized field errors) returns valid schema JSON
- **THEN** extraction MUST succeed with `retryTriggered=true` without swapping VRAM models

#### Scenario: Reject concurrent extraction while GPU call is in flight
- **WHEN** a second `POST /api/ingestion/extract` arrives while an extraction request holds the single-flight lock
- **THEN** the backend MUST immediately return HTTP `429` with `ERR_INGESTION_BUSY`

#### Scenario: Fail cleanly when Ollama is unreachable or retry is exhausted
- **WHEN** Ollama is unreachable/times out OR Attempt 2 still fails schema validation
- **THEN** the backend MUST return HTTP `503 ERR_OLLAMA_UNAVAILABLE` or `502 ERR_LLM_SCHEMA_FAILED` while leaving all stored graph data untouched

### Requirement: Shared Status Probe and Extraction Total Deadlines
`OllamaAdapter.check_status()` SHALL enforce a single shared `5.0s` monotonic deadline across both `/api/tags` and `/api/ps`. `OllamaAdapter.extract_structured()` SHALL enforce a single shared monotonic deadline (`ollama_timeout_seconds`) across Attempt 1 and Retry Attempt 2.

#### Scenario: Status probe does not double-wait across two endpoints
- **WHEN** `/api/tags` consumes most of the `5.0s` budget and `/api/ps` is slow
- **THEN** `check_status()` caps total elapsed time to the shared `5.0s` deadline and returns gracefully with `modelLoaded=False`

#### Scenario: Extraction retry uses remaining deadline budget only
- **WHEN** Attempt 1 fails schema validation after consuming part or all of `ollama_timeout_seconds`
- **THEN** Attempt 2 runs with only the remaining deadline (or fails cleanly with `errorType="timeout"` if exhausted)
