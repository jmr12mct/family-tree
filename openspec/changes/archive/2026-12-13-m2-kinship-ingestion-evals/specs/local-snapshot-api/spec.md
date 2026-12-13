# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
