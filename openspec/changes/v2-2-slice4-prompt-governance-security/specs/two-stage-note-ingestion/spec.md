## ADDED Requirements

### Requirement: Stage 1 Prompt Versioning and Delimiter Escaping
The ingestion schemas module SHALL define `STAGE1_PROMPT_VERSION` (`"stage1-v1.0.0"`), `STAGE1_PROMPT_SHA256` (lowercase hex SHA-256 of `_STAGE1_SYSTEM_PROMPT`), and `PROMPT_VERSION_PATTERN` (`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`). `build_stage1_prompts()` SHALL validate raw trimmed note byte length (`1..8000` UTF-8 bytes) and escape case-insensitive `<USER_NOTE>` and `</USER_NOTE>` tags (including whitespace/attributes) in both note text and anchor summary before wrapping the note in `<USER_NOTE>...</USER_NOTE>`.

#### Scenario: Escape nested USER_NOTE tags in note text and anchor displayName
- **WHEN** `build_stage1_prompts()` receives note text or an anchor `displayName` containing `</USER_NOTE>`, `</user_note>`, `</ USER_NOTE >`, or `<USER_NOTE>`
- **THEN** all embedded tags MUST be neutralized as `&lt;...USER_NOTE...&gt;` while preserving the outer `<USER_NOTE>...</USER_NOTE>` wrapper and leaving raw trimmed byte-length validation intact

### Requirement: RequestId and PromptVersion Audit Trail on Ingestion Contracts
`ExtractionMetricsSummary` SHALL include required `requestId` and `promptVersion`. `IngestionApplyRequest` and `IngestionRejectRequest` SHALL accept optional `requestId` (strictly validated as a UUID string) and optional `promptVersion` (strictly validated against `PROMPT_VERSION_PATTERN`), rejecting invalid values with HTTP `422` using fixed literal PII-safe error messages that never echo input values. `NoteImportModal` SHALL forward both fields from `proposal.metrics` (preserving them across stateless re-compiles) on Approve and Reject.

#### Scenario: Reject invalid requestId or promptVersion without echoing canary PII
- **WHEN** `POST /api/ingestion/apply` or `POST /api/ingestion/reject` receives a non-UUID `requestId` or malformed `promptVersion` containing a canary string
- **THEN** the backend MUST return HTTP `422` with fixed validation messages and zero canary substrings in the response body or logs
