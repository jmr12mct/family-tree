# local-snapshot-api Specification

## Purpose

Defines local SQLite WAL append-only snapshot persistence, stack-pop multi-step Undo, the uniform 14-endpoint REST API contract, OpenAPI-to-TypeScript schema parity, loopback-only browser security, and PII-safe logging.

## Requirements

### Requirement: Local SQLite WAL Snapshot Persistence
The backend SHALL persist whole-graph JSON snapshots in gitignored `data/personal/personal.db` (overrideable via `FAMILYTREE_DB_PATH`) using SQLite WAL mode (`synchronous=FULL`, `busy_timeout=5000`), an empty `init` baseline on startup, closed-enum PII-free `action_type` metadata (including `"ingestion_apply"`), and a rolling `100`-snapshot retention cap.

#### Scenario: Initialize fresh database and persist across restarts
- **WHEN** the backend starts against a new database file and commits a person creation
- **THEN** it MUST insert the empty `init` baseline row first, append a `person_create` snapshot, and return the saved person after restarting the store

#### Scenario: Enforce rolling 100-snapshot cap and zero partial writes
- **WHEN** more than `100` valid mutations occur OR a mutation fails validation
- **THEN** the database MUST retain only the most recent `100` snapshots and failed validations MUST create zero new snapshot rows

#### Scenario: Commit confirmed AI ingestion as a single undoable snapshot
- **WHEN** `POST /api/ingestion/apply` commits multiple extracted people and unions
- **THEN** `SnapshotStore` MUST persist exactly one new snapshot row with `action_type="ingestion_apply"` so 1-click Undo reverts the entire batch cleanly

### Requirement: Stack-Pop Multi-Step Undo
The backend SHALL implement `POST /api/graph/undo` (with `application/json` body `{}`) as an atomic stack-pop that deletes the head snapshot and restores the immediately preceding snapshot, supporting consecutive undo steps including undoing JSON imports.

#### Scenario: Undo multiple consecutive mutations
- **WHEN** a user performs three valid mutations and calls `POST /api/graph/undo` twice
- **THEN** each undo MUST pop the current head row and restore the prior snapshot state with `canUndo=true` until only the baseline row remains

#### Scenario: Reject undo at baseline snapshot
- **WHEN** `POST /api/graph/undo` is called with only the baseline snapshot remaining
- **THEN** the API MUST return HTTP `409` with `ERR_NOTHING_TO_UNDO`

### Requirement: Uniform REST API Surface and Envelopes
The API SHALL expose all 14 Milestone 1 endpoints covering health, graph state/undo/export/import, person CRUD/merge/delete-impact, and union CRUD/delete-impact, returning authoritative graph envelopes and standardized errors.

#### Scenario: Expose complete Milestone 1 endpoint surface
- **WHEN** callers invoke `GET /api/health`, `GET /api/graph`, `POST/PATCH/DELETE` and `/delete-impact` on `/api/people` and `/api/unions`, `POST /api/people/merge`, `POST /api/graph/undo`, `GET /api/graph/export`, or `POST /api/graph/import`
- **THEN** every endpoint MUST route cleanly and return its documented HTTP status codes (`200`, `201`, `403`, `404`, `409`, `413`, `415`, or `422`)

#### Scenario: Return uniform mutation envelope with affected IDs
- **WHEN** any mutating endpoint (`POST`, `PATCH`, or `DELETE`) succeeds
- **THEN** the response MUST return `snapshotId`, `canUndo`, canonical `graph`, computed `warnings`, and `affected` (`createdPersonId`, `createdUnionId`, `updatedPersonIds`, `updatedUnionIds`, `deletedPersonIds`, `deletedUnionIds`, `prunedUnionIds`)

#### Scenario: Return 404 on unknown entity identifier
- **WHEN** `PATCH`, `DELETE`, `delete-impact`, or `merge` targets a non-existent UUID
- **THEN** the API MUST return HTTP `404` with `ERR_NOT_FOUND`

### Requirement: OpenAPI-to-TypeScript Type Parity
The backend OpenAPI specification SHALL deterministically generate `frontend/src/api/schema.d.ts` via `openapi-typescript`, maintaining zero schema drift between backend Pydantic models and frontend TypeScript API types across Milestone 1 and Milestone 2/2.1 schemas (`ExtractedClaim`, `UserResolutions`, `ProposedPersonSummary`, `ProposedUnionSummary`, and inline override contracts).

#### Scenario: Regenerate TypeScript schema without drift
- **WHEN** the OpenAPI export and `openapi-typescript` codegen run against the committed backend and frontend
- **THEN** generated `schema.d.ts` MUST match the committed file with zero diff

### Requirement: Loopback-Only Local Security Boundary
The backend SHALL bind strictly to a loopback host (default `127.0.0.1:8000`), restrict CORS and mutating request `Origin`/`Referer` checks to loopback origins (including same-origin `http://127.0.0.1:<port>` / `http://localhost:<port>` and Vite dev origins by default), require `application/json` on `POST`/`PATCH`, and enforce `256 KiB` CRUD and `10 MiB` import payload caps.

#### Scenario: Reject non-loopback host bind on startup
- **WHEN** the backend server configuration specifies a non-loopback host such as `0.0.0.0`
- **THEN** startup MUST refuse to bind and exit with an error

#### Scenario: Allow loopback same-origin and Vite dev requests while blocking untrusted origins
- **WHEN** a mutating request arrives from `http://127.0.0.1:8000` (same-origin) or `http://localhost:5173` (Vite dev) versus a non-allowlisted origin
- **THEN** loopback allowlisted origins MUST pass CSRF checks while non-allowlisted origins MUST be rejected with HTTP `403 ERR_FORBIDDEN_ORIGIN`

#### Scenario: Enforce Content-Type, Origin CSRF, and payload caps
- **WHEN** a mutating request arrives with non-JSON `Content-Type`, a non-allowlisted `Origin`, or a body exceeding `256 KiB` (or `10 MiB` for import)
- **THEN** the API MUST reject it with HTTP `415 ERR_UNSUPPORTED_MEDIA_TYPE`, `403 ERR_FORBIDDEN_ORIGIN`, or `413 ERR_PAYLOAD_TOO_LARGE` respectively, while permitting headerless local CLI requests

### Requirement: PII-Safe Error Handling and Logging
Validation errors, unhandled exceptions, and HTTP server logs SHALL strip raw Pydantic `input` values, query-parameter values, request/response bodies, and SQLite parameter traces, recording only route path, HTTP status, error code, and latency.

#### Scenario: Scrub canary PII across validation and server errors
- **WHEN** a malformed or invalid payload containing a canary personal name triggers a `422` validation error or an internal error
- **THEN** neither the HTTP error envelope (`{ error: { code, message, details } }`) nor server logs MUST contain the canary personal name

### Requirement: Milestone 2 Kinship and Ingestion API Endpoints
The backend SHALL expose read-only `GET /api/kinship/between` and `GET /api/kinship/from/{egoId}` plus two-stage ingestion endpoints (`GET /api/ingestion/status`, `POST /api/ingestion/extract`, `POST /api/ingestion/recompile`, `POST /api/ingestion/apply`, `POST /api/ingestion/reject`), preserving OpenAPI-to-TypeScript parity.

#### Scenario: Route all 7 Milestone 2 endpoints and preserve OpenAPI parity
- **WHEN** callers invoke the Milestone 2 kinship and ingestion routes and regenerate `frontend/src/api/schema.d.ts` from `backend/openapi.json`
- **THEN** every endpoint MUST enforce standard `application/json`, loopback Origin/CORS, and payload caps, and regenerated TypeScript types MUST produce zero `git diff`

### Requirement: Milestone 2 Error Codes and Warning Codes
The API error and warning contracts SHALL include additive Milestone 2 codes (`ERR_LOOPBACK_VIOLATION`, `ERR_OLLAMA_UNAVAILABLE`, `ERR_LLM_SCHEMA_FAILED`, `ERR_INGESTION_BUSY`, `ERR_STALE_SNAPSHOT`, `ERR_UNRESOLVED_AMBIGUITIES`) and compiler warnings (`WARN_VRAM_OFFLOAD`, `WARN_UNMAPPED_KINSHIP_TERM`, `WARN_INITIAL_CONFLICT`, `WARN_FUZZY_MATCH_CANDIDATE`, `WARN_FIELD_OVERWRITE`, `WARN_CLAIM_QUARANTINED`).

#### Scenario: Surface machine-readable Milestone 2 errors without PII leakage
- **WHEN** an ingestion conflict, stale snapshot, busy GPU lock, or schema retry exhaustion occurs
- **THEN** the backend MUST return the standardized `{ error: { code, message, details } }` envelope with zero raw user notes or model text

### Requirement: Static Frontend Asset Serving and API 404 Isolation
When a built `frontend/dist/` directory exists, the backend SHALL serve static frontend assets and SPA routes directly from FastAPI (`include_in_schema=False`) while returning standardized JSON `404` responses for unknown `/api/*` routes and preserving OpenAPI schema parity.

#### Scenario: Serve built SPA assets and fallback without polluting OpenAPI schema
- **WHEN** `frontend/dist/` is present and a caller requests `/`, static bundle assets, or an unknown non-API route while also inspecting `/openapi.json`
- **THEN** FastAPI MUST serve the built frontend `index.html` / static assets without including static routes in `openapi.json`

#### Scenario: Keep unknown API routes returning JSON 404
- **WHEN** `frontend/dist/` is present and a caller requests an unknown `/api/...` route such as `GET /api/nonexistent`
- **THEN** the backend MUST return HTTP `404` with a JSON error payload rather than serving the SPA `index.html`

### Requirement: Optional moveExistingChildren Flag on Union PATCH
`PATCH /api/unions/{unionId}` SHALL accept an optional `moveExistingChildren` boolean field (default `false`, omitted from OpenAPI `required`) and commit any resulting target update, source detachment, and solo-union pruning as a single atomic SQLite snapshot so one call to `POST /api/graph/undo` reverts the entire move cleanly.

#### Scenario: Undo atomic child move in one click
- **WHEN** a caller executes `PATCH /api/unions/{targetId}` with `moveExistingChildren=true` detaching a child from (and pruning) a solo source union, then calls `POST /api/graph/undo` once
- **THEN** the single undo step MUST restore both the target union and the pruned source union to their exact prior state

### Requirement: Snapshot Audit Columns and Idempotent Legacy Migration
`graph_snapshots` SHALL include nullable `request_id TEXT` and `prompt_version TEXT` columns populated on `ingestion_apply` mutations. `SnapshotStore.initialize()` SHALL idempotently inspect `PRAGMA table_info(graph_snapshots)` and add missing `request_id` or `prompt_version` columns to existing pre-Slice-4 SQLite databases without losing existing snapshots.

#### Scenario: Migrate existing 5-column snapshot database cleanly
- **WHEN** `SnapshotStore` opens an existing SQLite database created without `request_id` or `prompt_version`
- **THEN** it MUST preserve all existing snapshot rows intact and add nullable `request_id` and `prompt_version` columns idempotently

### Requirement: Pre-Delete Undo Hook for Ingestion Apply Telemetry
`SnapshotStore.undo()` SHALL read the head snapshot's `(id, action_type, request_id, prompt_version)` inside the write transaction and invoke an optional `on_before_delete` callback **before** deleting that row. `POST /api/graph/undo` SHALL record a `ProposalOutcomeEvent` with `outcome="undone_after_apply"` and the popped snapshot's `request_id` / `prompt_version` strictly when `action_type == "ingestion_apply"`.

#### Scenario: Emit undone_after_apply before snapshot deletion
- **WHEN** a user applies an AI ingestion batch with `requestId` and `promptVersion` and immediately calls `POST /api/graph/undo`
- **THEN** `proposal_outcomes.jsonl` MUST record `outcome="undone_after_apply"` carrying the exact same `requestId` and `promptVersion` before the snapshot row is deleted, whereas undoing a manual edit or calling undo at baseline (`409`) MUST emit zero `undone_after_apply` events

### Requirement: UUID-Validated `X-Request-ID` Correlation Header
`SecurityAndLoggingMiddleware` SHALL accept inbound `X-Request-ID` strictly when it parses as a valid UUID (`<= 64` chars, no internal whitespace/control chars, normalized lowercase) and otherwise generate a fresh UUID4. It SHALL echo `X-Request-ID` on every response, expose/allow it in CORS, log `request_id=<uuid>`, and unify it with ingestion `requestId` and OTel `gen_ai.response.id`.

#### Scenario: Echo valid inbound UUID and unify across ingestion audit trail
- **WHEN** a client sends a valid UUID `X-Request-ID` on `POST /api/ingestion/extract`, then applies and undoes the proposal
- **THEN** every HTTP response MUST echo that normalized lowercase UUID in `X-Request-ID`, access logs MUST record that `request_id`, and `ProposalResponse.metrics.requestId`, `llm_telemetry.jsonl`, `proposal_outcomes.jsonl`, `graph_snapshots.request_id`, and `otel_genai.jsonl` `gen_ai.response.id` MUST match it identically

#### Scenario: Replace invalid or canary PII `X-Request-ID` header with fresh UUID4
- **WHEN** a client sends a non-UUID `X-Request-ID` containing canary text (e.g., `CanaryHeaderSecret999`) or control characters
- **THEN** the backend MUST replace it with a freshly generated UUID4 in the echoed response header, logs, and telemetry files with zero occurrence of the canary value

#### Scenario: Echo `X-Request-ID` on middleware errors and expose in CORS
- **WHEN** a request triggers a middleware `403`, `413`, or `415` error or a CORS preflight `OPTIONS` request requesting `X-Request-ID`
- **THEN** the error response MUST include a valid UUID `X-Request-ID` header and CORS MUST allow and expose `X-Request-ID`
