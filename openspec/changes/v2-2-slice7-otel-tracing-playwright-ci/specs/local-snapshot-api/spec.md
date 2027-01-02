## ADDED Requirements

### Requirement: UUID-Validated `X-Request-ID` Correlation Header
`SecurityAndLoggingMiddleware` SHALL resolve an `X-Request-ID` correlation identifier for every HTTP request, accepting an inbound `X-Request-ID` header strictly when it parses as a valid UUID (stripped length `<= 64`, no internal whitespace/control characters, normalized to 36-char lowercase hyphenated UUID) and otherwise generating a fresh UUID4. The middleware SHALL echo `X-Request-ID` on every HTTP response (including middleware-originated `403`, `413`, `415`, `422`, and `500` responses), include `request_id=<uuid>` in access and error logs, allow and expose `X-Request-ID` in CORS, and propagate the same UUID into `POST /api/ingestion/extract` so HTTP headers, `ProposalResponse.metrics.requestId`, `llm_telemetry.jsonl`, `proposal_outcomes.jsonl`, `graph_snapshots.request_id`, and OpenTelemetry `gen_ai.response.id` share one correlation ID.

#### Scenario: Echo valid inbound UUID and unify across ingestion audit trail
- **WHEN** a client sends a valid UUID `X-Request-ID` on `POST /api/ingestion/extract`, then applies and undoes the proposal
- **THEN** every HTTP response MUST echo that normalized lowercase UUID in `X-Request-ID`, access logs MUST record that `request_id`, and `ProposalResponse.metrics.requestId`, `llm_telemetry.jsonl`, `proposal_outcomes.jsonl`, `graph_snapshots.request_id`, and `otel_genai.jsonl` `gen_ai.response.id` MUST match it identically

#### Scenario: Replace invalid or canary PII `X-Request-ID` header with fresh UUID4
- **WHEN** a client sends a non-UUID `X-Request-ID` containing canary text (e.g., `CanaryHeaderSecret999`) or control characters
- **THEN** the backend MUST replace it with a freshly generated UUID4 in the echoed response header, logs, and telemetry files with zero occurrence of the canary value

#### Scenario: Echo `X-Request-ID` on middleware errors and expose in CORS
- **WHEN** a request triggers a middleware `403`, `413`, or `415` error or a CORS preflight `OPTIONS` request requesting `X-Request-ID`
- **THEN** the error response MUST include a valid UUID `X-Request-ID` header and CORS MUST allow and expose `X-Request-ID`
