# deterministic-evals-and-observability Specification

## Purpose

Defines the isolated deterministic golden evaluation package (`dev.json` and held-out `test.json` across English and Tanglish slices), offline frontier baseline isolation, release gates, and PII-safe LLM/proposal JSONL observability.

## Requirements

### Requirement: Isolated Evaluation Package and Synthetic .json Splits
All evaluation scripts and optional cloud frontier SDK dependencies (`google-genai`, `anthropic`) SHALL live exclusively inside `evals/`, keeping `backend/` cloud-free; datasets SHALL use synthetic `.json` files split strictly into `evals/datasets/dev.json` (`16–20` cases) and held-out `evals/datasets/test.json` (`26–30` cases).

#### Scenario: Refuse cloud baseline execution on non-synthetic files
- **WHEN** the offline frontier CLI runner is invoked with a file path outside `evals/datasets/`
- **THEN** the runner MUST reject the invocation immediately without calling external APIs

### Requirement: 100% Deterministic Multi-Slice Scorer and Release Gates
The eval scorer SHALL grade Stage 1 entity/claim F1, post-retry schema validity, ungrounded hallucinated edges, and Stage 2 compiler recalls deterministically with zero LLM-as-a-Judge across all 10 English and Tanglish slices, meeting held-out `test.json` gates (`100%` valid JSON, `>= 0.75` English F1, `>= 0.65` Tanglish F1, `<= 5%` hallucinations).

#### Scenario: Grade recorded fixture replay offline in CI
- **WHEN** CI runs the deterministic eval test suite with zero GPU and zero external API keys
- **THEN** the scorer and Stage 2 compiler replay tests MUST pass deterministically

### Requirement: PII-Safe LLM Telemetry and Proposal Outcome Counters
The backend SHALL append closed-enum structured telemetry (`LlmCallTelemetry` and `ProposalOutcomeEvent`) to gitignored `logs/` (overrideable via `FAMILYTREE_LOG_DIR`), omitting all user notes, raw LLM text, JSON parse snippets, names, places, DB params, and query parameters.

#### Scenario: Pass canary-PII negative test across all 5 ingestion paths
- **WHEN** unique canary names and places are sent through extraction success, malformed JSON retry, exhausted schema failure, Ollama unreachable/timeout, and invalid Pydantic request validation
- **THEN** zero canary substrings MUST appear in HTTP error responses, application logs, or `logs/*.jsonl` files
