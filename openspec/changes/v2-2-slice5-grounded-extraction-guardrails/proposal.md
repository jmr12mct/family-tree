## Why

Real-world family notes revealed five gaps (`UAT-11`–`UAT-15`) plus four live `gemma4:e4b` prompt-injection failures (`sec-03`, `sec-09`, `sec-10`, `sec-12`, baseline `8/12` `66.7%`) and an unverified `#54` forward-only Ollama hallucination gate. Users write Romanized Tanglish ordinal birth-order modifiers (`nadu chittapa`, `kadaisi chittapa`, `periya anna`), add multiple children to an existing married couple across consecutive notes (`UAT-14`), mix genuine family facts with noisy or adversarial text, and expect strict runtime deadlines, log rotation, and clean CLI output (`#95`).

## What Changes

- **Tamil Lexicon & Ordinal Birth Order (`UAT-11`, `UAT-12`):** Add missing bare spellings (`chittapa`, `chithapa`), informal English grandparent phrases (`dad's mother`/`father`, `mom's mother`/`father`), and Tamil/English ordinal modifiers (`periya`/`elder`, `nadu`/`middle`, `chinna`/`younger`, `kadaisi`/`youngest`) for aunts/uncles (`chittapa`, `chithi`, `periyappa`, `periyamma`) plus direct siblings/children (`anna`, `akka`, `thambi`, `thangai`, `magan`, `magal`). Keep unstated-side `chittapa`/`chithi`/`periyappa`/`periyamma` ambiguous (2-option side picker). Export `ALL_KINSHIP_PATTERN_KEYS`, `KINSHIP_PATTERN_BY_KEY`, `extract_tamil_ordinal_modifier()`, and linear `O(n)` `prescan_kinship_terms()`.
- **Advisory `patternKey`, `sourceQuote` & 1-Hop Context (`US-203`, `UAT-14`):** Add optional `patternKey` (validated as `str | None` in Pydantic, not a JSON Schema enum, to keep llama.cpp GBNF grammar compilation fast) and optional `sourceQuote` (`<= 200` chars) to `ExtractedClaim`. Inject pre-scanned candidate `patternKey`s (`<KINSHIP_CANDIDATES>`) and bounded 1-hop anchor context (`<ANCHOR_CONTEXT>`, capped at `20` people, all names delimiter-escaped) into Stage 1 prompts. In Stage 2, keep `patternKey` strictly advisory on ambiguous terms and allow sole-couple existing-union absorption for `UAT-14` while preserving remarriage/divorced isolation and `single_ext`.
- **Parent-Anchored Ordinal Sorting (`UAT-12`):** Track per-union sibling ordinal metadata anchored around the reference sibling (`[periyappa...] < Parent < [elder/bare chittapa, nadu chittapa, chinna chittapa, kadaisi chittapa]`), independent of claim arrival order, including 3-hop `chithi` sister bridges.
- **3-Layer Prompt-Injection Defense (`stage1-v1.1.0`):** (1) Linear `O(n)` `sanitize_untrusted_note()` pre-guard stripping delimiter breakouts and explicit EN/Tanglish override clauses without backtracking regexes, (2) tightened `_STAGE1_SYSTEM_PROMPT` bumped to `stage1-v1.1.0` for mixed notes and zero echoed injection/refusal text, and (3) linear `O(n)` `ambiguityNotes` post-filter dropping refusal meta-commentary (`sec-12`).
- **Operational Guardrails & `#95` Cleanup:** Shared `5.0s` total status probe deadline across `/api/tags` + `/api/ps`, shared total extraction deadline across Attempt 1 + Retry, size-based `TelemetryLogger` rotation (`5 MiB` default, `3` backups) with multi-file `summarize_proposal_outcomes()`, PEP 562 lazy `__getattr__` in `observability/__init__.py` eliminating the `runpy` `RuntimeWarning` (`#95`), `evals/runner.py` 1-hop context parity + `--max-tokens` cap, and `evals/scorer.py` scanning `sourceQuote` for forbidden names.

## Capabilities

### Modified Capabilities
- `two-stage-note-ingestion`: Optional advisory `patternKey` and `sourceQuote` on `ExtractedClaim`, lexicon pre-scan injection, bounded 1-hop anchor context (`max_people=20`), 3-layer prompt-injection hardening (`stage1-v1.1.0`), parent-anchored ordinal sibling sorting (`UAT-12`), and sole-couple existing-union absorption (`UAT-14`).
- `kinship-and-tamil-pack`: Bare `chittapa`/`chithapa` variants, informal EN grandparent phrases, Tamil/EN ordinal modifiers, `ALL_KINSHIP_PATTERN_KEYS` / `KINSHIP_PATTERN_BY_KEY`, `extract_tamil_ordinal_modifier()`, and linear `O(n)` `prescan_kinship_terms()`.
- `local-ollama-adapter`: Shared `5.0s` total deadline across `/api/tags` + `/api/ps` in `check_status()`, and shared total extraction deadline across Attempt 1 + Retry in `extract_structured()`.
- `deterministic-evals-and-observability`: Size-based log rotation with rotated backup aggregation, clean-stderr `-m familytree.observability.telemetry` (`#95`), `runner.py` 1-hop anchor context parity and `--max-tokens` cap, `scorer.py` `sourceQuote` forbidden-name scan, and `STAGE1_PROMPT_REGISTRY` retaining `stage1-v1.0.0` while adding `stage1-v1.1.0`.

## Impact

- Backend domain/ingestion/routes: `tamil_pack.py`, `schemas.py`, `compiler.py`, `ingestion/__init__.py`, `routes/ingestion.py`.
- Backend runtime/observability: `ollama_adapter.py`, `config.py`, `main.py`, `observability/telemetry.py`, `observability/__init__.py`.
- Evals & contracts: `evals/runner.py`, `evals/scorer.py`, `evals/tests/test_eval_pipeline.py`, `backend/openapi.json`, `frontend/src/api/schema.d.ts`, `evals/fixtures/recorded_*.json`, `evals/reports/v2_2_slice5_security_scorecard.md`, `evals/reports/v2_2_test_scorecard.md`.
- Docs: `docs/PRD.md` (`US-203`), `docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md`, `openspec/specs/`, `openspec/config.yaml`, `README.md`, `docs/AI_ENGINEERING_CASE_STUDY.md`.
- Non-goals: Frontend selective-apply checkboxes and inline `sourceQuote` UI belong to Slice 6 (`#68`); `evals/datasets/test.json` stays frozen and untouched.
