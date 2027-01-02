## MODIFIED Requirements

### Requirement: Configurable On-Demand Single-GPU Execution Controls
The Ollama adapter SHALL configure `temperature=0`, capped `num_ctx` (`2048..8192`, default `4096`), capped `num_predict` (`256..2048`, default `2048`), request timeout (`15..120 s`, default `75`), `keep_alive` (`"5m"` default), `think=false`, and structured JSON schema `format`. `_sanitize_ollama_format_schema()` SHALL inject GBNF decoding patterns strictly on the outgoing Ollama `format` schema (`^p[1-9][0-9]*$` on `ExtractedPerson.tempId` and `^(ANCHOR|p[1-9][0-9]*)$` on `ExtractedClaim.subjectRef`/`objectRef`) without mutating Pydantic or OpenAPI contracts.

#### Scenario: Strip residual reasoning tags and enforce schema format
- **WHEN** an Ollama model responds with `<think>...</think>` reasoning text or markdown fences around valid JSON
- **THEN** the adapter MUST strip the wrapper deterministically before validating against the flat extraction schema

#### Scenario: Constrain claim references during Ollama GBNF decoding
- **WHEN** `_sanitize_ollama_format_schema()` prepares `Stage1Extraction.model_json_schema()` for Ollama `format`
- **THEN** it MUST add `pattern="^p[1-9][0-9]*$"` to `ExtractedPerson.tempId` and `pattern="^(ANCHOR|p[1-9][0-9]*)$"` to `ExtractedClaim.subjectRef` and `objectRef` without changing Pydantic validation or OpenAPI output
