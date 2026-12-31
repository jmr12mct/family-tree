## ADDED Requirements

### Requirement: Shared Status Probe and Extraction Total Deadlines
`OllamaAdapter.check_status()` SHALL enforce a single shared `5.0s` monotonic deadline across both `/api/tags` and `/api/ps`. `OllamaAdapter.extract_structured()` SHALL enforce a single shared monotonic deadline (`ollama_timeout_seconds`) across Attempt 1 and Retry Attempt 2.

#### Scenario: Status probe does not double-wait across two endpoints
- **WHEN** `/api/tags` consumes most of the `5.0s` budget and `/api/ps` is slow
- **THEN** `check_status()` caps total elapsed time to the shared `5.0s` deadline and returns gracefully with `modelLoaded=False`

#### Scenario: Extraction retry uses remaining deadline budget only
- **WHEN** Attempt 1 fails schema validation after consuming part or all of `ollama_timeout_seconds`
- **THEN** Attempt 2 runs with only the remaining deadline (or fails cleanly with `errorType="timeout"` if exhausted)
