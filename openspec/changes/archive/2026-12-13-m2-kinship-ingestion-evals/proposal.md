# Proposal

## Why

Milestone 1 (`m1-core-tree-mvp`) shipped and archived the deterministic `schemaVersion: 1` family DAG core, local SQLite snapshot persistence, pedigree layout engine, and interactive React canvas. Milestone 2 (`US-201` through `US-206`) now layers South Indian / Dravidian cultural kinship intelligence, 100% local Ollama unstructured note ingestion with human-in-the-loop disambiguation, PII-safe LLM telemetry, and 100% deterministic golden evaluations on top of that verified foundation, governed by accepted [`ADR-003`](../../docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md).

## What Changes

This change introduces the complete Milestone 2 (`v2`) specification, organized into three sequential delivery waves:

- **Wave 1 — Canonical Kinship Engine, Bilingual `ta-IN` Pack & Relationship Finder UI (`US-201`):**
  - Introduce a deterministic canonical multi-path kinship solver (`max_hops = 8`, `max_affinal_hops = 1`, explicit `sibling` hops, detour collapsing, 3-tier primary precedence) using `Union.childIds` (`birthOrderKnown=true`) first and `compare_partial_dates` second, returning `"unknown"` deterministically for dateless cross-union half-siblings.
  - Introduce the ~30-term `en-generic` + bilingual `ta-IN` (`Romanized / தமிழ்`) kinship pack with locked primary display terms (`Maama / மாமா`, `Athai / அத்தை`, `Machan / மச்சான்`, descriptive cross-cousins) and neutral/OOV fallbacks.
  - Expose read-only `/api/kinship/between` and `/api/kinship/from/{egoId}` endpoints (synced via OpenAPI-to-TypeScript codegen) plus a Canvas Anchor selector, `en-generic` ↔ `ta-IN` pack toggle, card relationship badges, and a two-person **Relationship Finder** UI in Personal Mode (keeping Demo Mode strictly backend-free).
- **Wave 2 — Local Ollama Adapter, Two-Stage Ingestion, PII-Safe Observability & Diff Preview UI (`US-202`, `US-203`, `US-204`, `US-206`):**
  - Introduce the provider-agnostic `ExtractionModelAdapter` protocol and `httpx`-based loopback-only `OllamaAdapter` enforcing `FAMILYTREE_OLLAMA_BASE_URL` loopback checks, manual Ollama start + automated `GET /api/ingestion/status` (`/api/tags` + `/api/ps` VRAM check), configurable `keep_alive`, single-flight GPU lock (`429 ERR_INGESTION_BUSY`), `temperature=0`, `think: false`, grammar `format`, and at most 1 same-model validation retry (`502 ERR_LLM_SCHEMA_FAILED`) with manual fallback (`503 ERR_OLLAMA_UNAVAILABLE`).
  - Introduce the two-stage ingestion pipeline: Stage 1 receives only `<USER_NOTE>` + optional anchor display name/gender with 2–3 synthetic English/Tanglish few-shot examples under a flat `Stage1Extraction` JSON schema (`gender` defaulting to `"unknown"`, placeholder bridge nodes for chained phrases); Stage 2 runs deterministically with zero LLM calls (term→path lookup accepting regional input variants, warn-only fuzzy matching with kinship-suffix stripping and `R. Senthil` vs. `M. Senthil` patronymic initial conflict guard, placeholder reuse, non-empty overwrite highlighting, and per-claim invariant quarantine).
  - Expose stateless `POST /api/ingestion/recompile`, atomic single-snapshot `POST /api/ingestion/apply` (extending `ActionType` with `"ingestion_apply"`, checking `baseSnapshotId`, blocking unresolved ambiguities with `422 ERR_UNRESOLVED_AMBIGUITIES`), and `POST /api/ingestion/reject`.
  - Introduce PII-safe JSONL LLM/proposal telemetry under gitignored `logs/` with 5-path canary-PII negative tests, plus the **AI Note Import & Diff Preview UI**.
- **Wave 3 — Deterministic Golden Eval Suite, CI Replay Gate & Local/Frontier Benchmarks (`US-205`):**
  - Introduce an isolated `evals/` Python package (`evals/pyproject.toml`, keeping `backend/` free of cloud SDKs) with synthetic `.json` `dev.json` (`16–20` cases) and locked `test.json` (`26–30` cases) covering all 10 required English and Romanized Tanglish slices.
  - Introduce the 100% deterministic `evals/scorer.py` (no LLM-as-a-Judge), offline PR-blocking CI replay tests, local RTX 5050 Ollama benchmark (`gemma4:e4b`, `qwen3.5:4b`, optional `granite4:3b`) + offline Gemini / optional Claude frontier baselines producing committed scorecards under `evals/reports/`, and lock the winning default `FAMILYTREE_OLLAMA_MODEL`.
- **Explicitly Out of Scope:** 2-affinal terms (*Sagalai*/*Orappadi*), Tamil Unicode (`தமிழ்`) note ingestion, autonomous agent loops, mid-request VRAM swapping, circuit breakers, LLM-as-a-Judge, and `v3` backlog items (`docs/PRD.md` §2).

## Capabilities

### New Capabilities

- `kinship-and-tamil-pack`: Deterministic bounded multi-path kinship solver (`max_hops=8`, `max_affinal_hops=1`, detour collapsing, 3-tier precedence), seniority rules, ~30-term `en-generic` / bilingual `ta-IN` display table (`Maama / மாமா`, `Athai / அத்தை`, `Machan / மச்சான்`, descriptive cross-cousins), neutral fallbacks, and two-person Relationship Finder behavior (`US-201`).
- `local-ollama-adapter`: Provider-agnostic `ExtractionModelAdapter` protocol and loopback-only `httpx` `OllamaAdapter` supporting manual daemon prerequisite + `/api/tags`/`/api/ps` health & VRAM checks, `keep_alive`, single-flight GPU lock, `think: false`, structured `format`, 1 same-model retry, and manual fallback (`US-202`).
- `two-stage-note-ingestion`: Scope-bounded `<USER_NOTE>` flat `Stage1Extraction` schema, deterministic Stage 2 compiler (term→path lookup with regional synonyms, warn-only fuzzy matcher with patronymic initial conflict guard, placeholder reuse, overwrite diff, per-claim quarantine), stateless `/api/ingestion/recompile`, atomic single-snapshot `/api/ingestion/apply` (`ERR_STALE_SNAPSHOT`, blocking unresolved ambiguities), and HITL Diff Preview UI (`US-203`, `US-204`).
- `deterministic-evals-and-observability`: Isolated `evals/` package, `.json` `dev`/`test` synthetic splits across 10 English/Tanglish slices, 100% deterministic Python scorer + ship-readiness gates, offline CI replay + local Ollama / offline Gemini & optional Claude CLI runner, and PII-safe `logs/` telemetry + 5-path canary-PII negative verification (`US-205`, `US-206`).

### Modified Capabilities

- `local-snapshot-api`: Extend closed `ActionType` enum with `"ingestion_apply"`, register the 7 read-only kinship and two-stage ingestion endpoints, add M2 `ErrorCode`/`WarningCode` enums and `httpx` loopback runtime dependency, and preserve OpenAPI-to-TypeScript schema parity and PII-safe error scrubbing (`ADR-003` §7).
- `tree-canvas-and-inspector`: Add Canvas Anchor selection (with delete fallback), `en-generic` / `ta-IN` pack toggle, card relationship badges, Relationship Finder panel, and **Import from Notes (AI)** + Diff Preview UI in Personal Mode while preserving read-only zero-backend isolation in Demo Mode.

## Impact

- **Backend (`backend/`):** Promote `httpx>=0.28.0` to runtime dependencies in `backend/pyproject.toml` (still zero cloud SDKs); extend `models.py`, `errors.py`, and `config.py`; add `kinship/`, `llm/`, `ingestion/`, `observability/`, and `routes/{kinship,ingestion}.py`; update `backend/openapi.json` and tests.
- **Frontend (`frontend/`):** Regenerate `src/api/schema.d.ts`, extend `src/api/client.ts`, `src/state/useWorkspace.ts`, `TopBar.tsx`, and `TreeCanvas.tsx`, and add `src/components/kinship/` and `src/components/ingestion/` + Vitest/Testing Library coverage.
- **Offline Evals (`evals/`):** Add standalone `evals/pyproject.toml` (optional `baselines` extra for `google-genai` and `anthropic`), `evals/datasets/{dev,test}.json`, deterministic scorer/runner modules, and `evals/reports/` Markdown scorecards.
- **Config, CI & Docs (`.env.example`, `.github/workflows/ci.yml`, `README.md`):** Document M2 Ollama/log env vars (zero secrets), add offline eval replay/scorer tests to CI, and publish Milestone 2 runbook instructions.
