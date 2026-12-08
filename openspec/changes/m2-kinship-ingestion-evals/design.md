# Design

## Context

See `proposal.md` (`Why`) for motivation and capability boundaries. Milestone 1 established the FastAPI + Pydantic v2 backend (`backend/src/familytree/`), `SnapshotStore` SQLite WAL history (`schemaVersion: 1`), loopback security middleware (`config.py`, `middleware.py`, `errors.py`), pure `d3-dag` pedigree layout engine (`frontend/src/layout/`), read-only in-memory Demo Mode (`openspec/specs/synthetic-demo-mode/spec.md`), and repo hygiene gate (`scripts/check_hygiene.py`).

Milestone 2 (`US-201`–`US-206`) is governed by accepted [`ADR-003`](../../docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md) and extends the codebase along strict layer boundaries:
- **Backend Additions (`backend/`):** Promote `httpx>=0.28.0` (already in dev deps) to main dependencies; zero cloud SDKs allowed in `backend/`.
  ```text
  backend/src/familytree/
    config.py                # + Ollama loopback & runtime bounds + log dir settings
    errors.py                # + M2 ErrorCode and WarningCode literals
    models.py                # + "ingestion_apply" ActionType + Kinship/Ingestion Pydantic models
    kinship/
      __init__.py
      path_solver.py         # Bounded BFS/simple-path solver, detour collapsing, seniority
      tamil_pack.py          # Declarative ~30-term en-generic + ta-IN rules & term->path table
    llm/
      __init__.py
      adapter.py             # Provider-agnostic ExtractionModelAdapter protocol & result types
      ollama_adapter.py      # httpx loopback client, keep_alive, single-flight lock, 1 retry
    ingestion/
      __init__.py
      schemas.py             # Flat Stage1Extraction, Prompt builder (<USER_NOTE> + few-shot)
      fuzzy_match.py         # Suffix-stripping normalization + R./M. initial conflict guard
      compiler.py            # Pure Stage 2 compiler: term resolution, placeholder reuse, quarantine
    observability/
      __init__.py
      telemetry.py           # PII-safe JSONL writers for logs/llm_telemetry & proposal_outcomes
    routes/
      kinship.py             # GET /api/kinship/between, GET /api/kinship/from/{egoId}
      ingestion.py           # GET status; POST extract, recompile, apply, reject
  ```
- **Frontend Additions (`frontend/src/`):**
  ```text
  frontend/src/
    api/{schema.d.ts,client.ts}
    state/useWorkspace.ts    # + anchorId, languagePack, kinshipLabels, delete fallback
    components/
      toolbar/TopBar.tsx     # + Language Pack toggle (en-generic / ta-IN), Finder & Import buttons
      canvas/{TreeCanvas.tsx,PersonCard.tsx}   # + Anchor click/indicator & relationship badges
      kinship/RelationshipFinderModal.tsx      # + Two-person path breakdown & "also ..." display
      ingestion/{NoteImportModal.tsx,DiffPreviewPanel.tsx}
  ```
- **Isolated Offline Evals (`evals/`):**
  ```text
  evals/
    pyproject.toml           # Separate env; optional [baselines] extra: google-genai, anthropic
    datasets/{dev.json,test.json}
    fixtures/recorded_stage1_responses.json
    scorer.py                # 100% deterministic entity/claim F1, hallucination & Stage 2 scorer
    runner.py                # Offline CI replay, local Ollama GPU runner, Gemini/Claude CLI runner
    tests/test_eval_pipeline.py
    reports/.gitkeep
  ```

## Goals / Non-Goals

**Goals:**
- Keep `kinship/path_solver.py`, `kinship/tamil_pack.py`, `ingestion/fuzzy_match.py`, `ingestion/compiler.py`, and `evals/scorer.py` pure and side-effect-free for fast `pytest` verification without Ollama or GPU hardware.
- Maintain strict separation between Personal Mode (backend APIs active) and read-only Demo Mode (zero backend fetch calls per `synthetic-demo-mode` spec).
- Enforce zero PII in logs and error envelopes across all M2 success, retry, timeout, and malformed-JSON paths.

**Non-Goals:**
- Duplicating Python kinship or compiler logic in TypeScript for Demo Mode.
- Spawning or auto-starting `ollama serve` from FastAPI.
- Swapping VRAM models mid-request, multi-affinal (`>= 2` spouse hops) chains, Tamil Unicode (`தமிழ்`) ingestion parsing, or LLM-as-a-Judge eval scoring.

## Decisions

### 1. Declarative Single-Source Kinship Table Shared Across Solver and Compiler
- **Decision:** Keep the ~30-term Tamil rule table (`tamil_pack.py`) as the single declarative source of truth used both forward (`KinshipPath -> bilingual display label`) in `US-201` and in reverse (`normalized relationTerm -> candidate KinshipPath patterns`) in Stage 2 compilation (`US-203`).
- **Locked Primary `ta-IN` Terms (`ADR-003` §2.5):** Cards and Relationship Finder display `Maama / மாமா`, `Athai / அத்தை`, `Machan / மச்சான்`, and descriptive cross-cousins (`Maama Magan / மாமா மகன்`, `Maama Magal / மாமா மகள்`, `Athai Magan / அத்தை மகன்`, `Athai Magal / அத்தை மகள்`), while the reverse lexicon accepts regional input synonyms (`thai maama`, `maami`, `athaan`, `maapillai`, `madhini`).
- **Alternative Rejected:** Maintaining separate dictionaries in `kinship/` and `ingestion/`, which risks asymmetric forward/reverse mappings on regional spellings or seniority hints.

### 2. Bounded `up/down/sibling/spouse` Solver and Detour Suppression
- **Decision:** Materialize `sibling` edges deterministically (resolving `seniority` from `Union.childIds` when `birthOrderKnown=true`, `compare_partial_dates` otherwise, and `"unknown"` for dateless cross-union half-siblings) and explore simple paths via BFS capped at `max_hops=8`, `max_affinal_hops=1`, `max_paths_returned=8`. Suppress `up -> down` between siblings, co-parent `up -> spouse`, and spouse-backtrack `spouse -> down`, then rank Tier 1 (direct) > Tier 2 (consanguineal) > Tier 3 (affinal).
- **Alternative Rejected:** Unbounded DFS or modeling siblings strictly as `up -> down`, which duplicates paths through both mother and father and obscures cross vs. parallel parent-gender comparisons.

### 3. `httpx` Loopback `OllamaAdapter` with Manual Daemon Prerequisite & `keep_alive`
- **Decision:** Use `httpx.AsyncClient(follow_redirects=False, trust_env=False)` inside `OllamaAdapter`, reusing `is_loopback_host()` (`config.py`) to reject non-loopback `FAMILYTREE_OLLAMA_BASE_URL` with `ERR_LOOPBACK_VIOLATION`. `GET /api/ingestion/status` probes `/api/tags` and `/api/ps` so the UI displays `Ready`, `Ollama off` (+ Retry), or `Model missing` (`ollama pull` instruction), plus `WARN_VRAM_OFFLOAD` when `size_vram < size`. Extraction uses an `asyncio.Lock` (`429 ERR_INGESTION_BUSY`), `temperature=0`, `num_ctx=4096`, `num_predict=1024`, `keep_alive="5m"`, `think=false` + `<think>` stripping, Ollama grammar `format`, and **at most 1 same-model validation retry** (`502 ERR_LLM_SCHEMA_FAILED` on second failure; `503 ERR_OLLAMA_UNAVAILABLE` on unreachable/timeout).
- **Candidate Models (`ADR-003` §3.3):** Evaluate `gemma4:e4b`, `qwen3.5:4b`, and optional `granite4:3b` on `evals/datasets/dev.json` in Wave 3 before locking the default `FAMILYTREE_OLLAMA_MODEL` tag; 8B/9B Qwen models stay excluded unless 4B candidates miss held-out `test.json` gates.
- **Alternative Rejected:** Adding an `ollama` SDK wrapper (less control over redirects/proxy bypass) or auto-spawning `ollama serve` from FastAPI (causes Windows zombie processes, tray conflicts, and unexpected GPU wakeups).

### 4. Flat Stage 1 Extraction, Stateless Compiler/Re-Compile & Single-Snapshot Apply
- **Decision:** Stage 1 passes only `<USER_NOTE>` (`1..8000` bytes), optional anchor `{ displayName, gender }`, and **2–3 compact synthetic English/Tanglish few-shot examples** into Ollama, outputting flat `Stage1Extraction` (`ExtractedPerson[]` max 40, `ExtractedClaim[]` max 60, `ambiguityNotes[]` max 20; `gender` defaulting to `"unknown"`). Chained phrases (*"my chithi's husband Ramesh"*) emit intermediate placeholder bridge nodes (`isPlaceholderHint=true`).
- Stage 2 `compiler.py` resolves terms, runs warn-only `difflib.SequenceMatcher` matching (`>= 0.84` after suffix stripping) with differing explicit initial guard (`WARN_INITIAL_CONFLICT` for `R. Senthil` vs `M. Senthil`), reuses matching existing `isPlaceholder=true` parents, surfaces `fieldOverwrites[]` (`WARN_FIELD_OVERWRITE`), and dry-runs M1 `normalize_and_prune_unions()` + `validate_graph()` per claim to quarantine invalid claims (`WARN_CLAIM_QUARANTINED`).
- `POST /api/ingestion/recompile` re-runs `compiler.py` deterministically with zero LLM calls as the user picks ambiguity options or `"Link to Existing Person"`.
- `POST /api/ingestion/apply` executes inside `SnapshotStore.run_mutation("ingestion_apply", ...)`, checks `baseSnapshotId == head` (`409 ERR_STALE_SNAPSHOT`), blocks if any non-skipped ambiguity remains (`422 ERR_UNRESOLVED_AMBIGUITIES`), and saves **1 atomic snapshot**.
- **Alternative Rejected:** Multi-turn tool-calling agent loops (slow and brittle on 4B local models) or direct partial per-item applies (breaks atomic 1-click Undo).

### 5. Preservation of Demo Mode Zero-Backend Invariant (`synthetic-demo-mode`)
- **Decision:** Keep M2 backend-powered features (`Import from Notes (AI)`, `Relationship Finder`, and `Anchor Kinship`) clearly disabled with explanatory tooltips while the user is in read-only Demo Mode.
- **Rationale:** M1's `synthetic-demo-mode` specification strictly forbids backend requests while exploring Demo presets, and duplicating the Dravidian kinship solver in TypeScript would violate single-source-of-truth invariants (`AGENTS.md` §2). Users dogfooding M2 features do so cleanly in Personal Mode (including on imported synthetic presets if desired).

### 6. Isolated `.json` Evals & PII-Safe Telemetry
- **Decision:** Store synthetic `dev.json` (`16–20` cases) and held-out `test.json` (`26–30` cases) as `.json` files in `evals/datasets/` (keeping `.gitignore`'s `*.jsonl` PII block intact). `evals/scorer.py` grades deterministically via bipartite name/alias/role entity alignment + canonical claim F1 + Stage 2 warning/quarantine recall. Write closed-enum telemetry to `logs/` (`FAMILYTREE_LOG_DIR` override) and enforce 5-path canary-PII negative tests in CI.

### 7. Three-Wave Implementation Sequencing
- **Wave 1 (`feat/m2-wave1-kinship-tamil`):** `kinship/` solver & bilingual `ta-IN` pack, `/api/kinship/*`, OpenAPI sync, Anchor/Pack/Relationship Finder UI.
- **Wave 2 (`feat/m2-wave2-ollama-ingestion-ui`):** `llm/OllamaAdapter`, `ingestion/` Stage 1/2 + stateless re-compile + atomic `"ingestion_apply"`, `observability/` + 5-path canary-PII tests, OpenAPI sync, Note Import + Diff Preview UI.
- **Wave 3 (`feat/m2-wave3-deterministic-evals`):** `evals/` package, `dev.json`/`test.json` datasets, deterministic `scorer.py`, offline CI replay in `.github/workflows/ci.yml`, RTX 5050 Ollama benchmark (`gemma4:e4b`, `qwen3.5:4b`, optional `granite4:3b`) + offline Gemini/optional Claude frontier baselines in `evals/reports/`, winning model default lock, and `README.md` runbook update.

## Risks / Trade-offs

- **4B Tanglish extraction variance on chained phrases** → Mitigated by flat schema fields, Ollama grammar `format`, 2–3 `dev.json`-tuned synthetic few-shot examples, 1 same-model retry, and held-out `test.json` regression floors (`>= 0.75` EN / `>= 0.65` Tanglish F1) compared against Gemini frontier baselines.
- **Windows VRAM spill when running 4.5B models on 8 GB VRAM** → Mitigated by `num_ctx=4096`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `/api/ps` `WARN_VRAM_OFFLOAD` detection, and testing `qwen3.5:4b` (~4.5–5.5 GB) alongside `gemma4:e4b` (~6.3–6.8 GB).
- **Stale tree edits between extraction preview and Apply** → Mitigated by `baseSnapshotId` staleness check returning `409 ERR_STALE_SNAPSHOT` instead of blindly overwriting newer manual edits.
- **PII leakage on malformed Ollama JSON responses** → Mitigated by stripping raw LLM output and Pydantic `input_value` in `OllamaAdapter` and `errors.py`, verified across all 5 canary-PII negative test paths.

## Migration Plan

No breaking data schema changes (`schemaVersion` remains `1`):
1. Existing M1 SQLite databases (`data/personal/personal.db`) and M1 JSON exports load directly in M2 without migration; `SnapshotStore` simply begins writing `"ingestion_apply"` alongside M1 `action_type` values on new AI imports.
2. `.env.example` gains documented local defaults for `FAMILYTREE_OLLAMA_*` and `FAMILYTREE_LOG_DIR`; all existing M1 env vars remain valid unchanged.
