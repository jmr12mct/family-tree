# Family Tree AI Application

A **local-first, privacy-preserving Family Tree web application** and **AI engineering case study**, designed and stress-tested around South Indian / Tamil (Dravidian) genealogy.

Built with a strict **Deterministic Core, Probabilistic Edge** architecture: deterministic graph invariants, pedigree layout math, and local SQLite persistence guarantee zero corrupted links or overlapping cards, while a local-only LLM ingestion pipeline (Milestone 2) turns messy English and Romanized Tanglish notes into human-confirmed graph updates.

---

## Project Status

| Phase | Status | Artifact |
|---|---|---|
| **Project Constitution & Privacy Rules** | Complete | [`AGENTS.md`](AGENTS.md) |
| **Product Requirements (`v0.7`)** | Complete | [`docs/PRD.md`](docs/PRD.md) |
| **Architecture Decisions (`ADR-001`, `ADR-002`, `ADR-003`)** | Accepted | [`docs/adr/`](docs/adr/README.md) |
| **OpenSpec Proposals & Milestone 1 App** | Complete (Merged & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-08-m1-core-tree-mvp`](openspec/changes/archive/2026-12-08-m1-core-tree-mvp/proposal.md))* |
| **Milestone 2 (Kinship, `ta-IN` Pack, Local Ollama & Evals)** | Complete (Merged & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-13-m2-kinship-ingestion-evals`](openspec/changes/archive/2026-12-13-m2-kinship-ingestion-evals/proposal.md))* + [`ADR-003`](docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md) + [`evals/reports/m2_test_scorecard.md`](evals/reports/m2_test_scorecard.md) |
| **Milestone 2.1 (Dogfooding Polish Wave 1)** | Complete (Merged & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-13-m2-1-ingestion-kinship-polish`](openspec/changes/archive/2026-12-13-m2-1-ingestion-kinship-polish/proposal.md))* + [`evals/reports/m2_1_test_scorecard.md`](evals/reports/m2_1_test_scorecard.md) *(GitHub Issues `#26`–`#30`, `#32`)* |
| **Milestone 2.1 Wave 2 (QA Kinship, Eval Polish, Demo Kinship & Launcher)** | Complete (Merged & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-14-m2-1-wave2-kinship-evals-usability`](openspec/changes/archive/2026-12-14-m2-1-wave2-kinship-evals-usability/proposal.md))* + [`evals/reports/m2_1_wave2_test_scorecard.md`](evals/reports/m2_1_wave2_test_scorecard.md) *(GitHub Issues `#38`–`#42`)* |
| **Public-Release Security Audit & Hardening** | Complete (Public Repo) | [`LICENSE`](LICENSE) + GitHub Issue `#10` (`Protect main` ruleset, Secret scanning, Push protection, CodeQL, Dependabot) |
| **CI Node 24 Actions Maintenance** | Complete (PR 1) | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) + GitHub Issue `#47` (`@v7` Node 24 actions) |
| **Agent Context Standardization (`AGENTS.md` + Workspace Skills)** | Complete | [`AGENTS.md`](AGENTS.md) + `.agents/skills/` + GitHub Issue `#49` |
| **Milestone 2.1 Wave 3 (Tamil Review Gate, Gender Inference, Scorecard & 50p Dogfooding)** | Complete (Merged, Archived & Tagged `v2.1.0`) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-21-m2-1-wave3-metadata-and-dogfooding`](openspec/changes/archive/2026-12-21-m2-1-wave3-metadata-and-dogfooding/proposal.md))* + [`evals/reports/m2_1_wave3_test_scorecard.md`](evals/reports/m2_1_wave3_test_scorecard.md) *(GitHub Issues `#52`, `#53`, `#55`, `#56`)* |
| **Release `v2.2.0` (Active Frozen Scope)** | Planned (Slices 0–7) | GitHub Milestone `#6` (`#51`, `#54`, `#57`–`#59`, `#62`–`#69`) + [`docs/PRD.md`](docs/PRD.md) (`v0.7`) *(Next: `v3.0.0` `#70`; Deferred `v3.1+` incl. `UAT-06` `#71`)* |

---

## Local Setup & Runbook (Milestones 1 & 2)

All backend APIs, deterministic pedigree layout math, canonical multi-path Tamil (`ta-IN`) kinship resolution, local Ollama note ingestion, interactive UI, Demo Mode presets, OpenAPI-to-TypeScript codegen, offline deterministic evals, and repository hygiene checks run **100% locally** with zero external cloud services required.

### 1. Repository Hygiene & Pre-Commit (Repo Root)

Install the pre-commit hooks once so staged commits are automatically scanned for banned file extensions, secret patterns, and forbidden cloud AI imports in `backend/`:

```bash
# Install pre-commit (if not already installed globally): pip install pre-commit / uv tool install pre-commit
pre-commit install

# Run tracked-file hygiene guard & its unit tests (works on Windows PowerShell & macOS/Linux)
python scripts/check_hygiene.py --tracked
uv run --project backend pytest scripts/tests/test_check_hygiene.py
```

### 2. Install Dependencies

```bash
# Backend (Python 3.12 + uv)
cd backend
uv sync

# Frontend (Node 24 + npm)
cd ../frontend
npm install

# Isolated Deterministic Evals (Python 3.12 + uv; zero cloud SDKs in base sync)
cd ../evals
uv sync
# Optional: install offline cloud frontier SDKs (google-genai, anthropic) strictly inside evals/
# uv sync --extra baselines
```

### 3. Run the Application Locally

**Option A — 1-Command Local Launcher (Recommended for Everyday Use):**

Build/serve the static UI directly from FastAPI (`127.0.0.1:8000`) and probe local Ollama status in one command from the **repo root** (never spawns `ollama serve` automatically):

```bash
python scripts/run_local.py --open
```

- Useful flags: `--db <path>` (overrides `FAMILYTREE_DB_PATH`), `--port 8000`, `--host 127.0.0.1` (loopback-only), `--rebuild` (forces `npm run build`), `--no-build`.

**Option B — Two-Terminal Dev Mode (Vite Hot-Reload):**

Start the local FastAPI backend and Vite frontend in two terminals from the **repo root**:

**Terminal 1 — FastAPI Backend (`127.0.0.1:8000`):**

```bash
# Runs from repo root so personal SQLite defaults to ./data/personal/personal.db
uv run --project backend python -m familytree.main
```

- Optional database override (`FAMILYTREE_DB_PATH`):
  - **Windows PowerShell:** `$env:FAMILYTREE_DB_PATH = "C:\temp\familytree-test.db"; uv run --project backend python -m familytree.main`
  - **macOS / Linux:** `FAMILYTREE_DB_PATH=/tmp/familytree-test.db uv run --project backend python -m familytree.main`

**Terminal 2 — Vite Frontend (`127.0.0.1:5173`):**

```bash
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173` in your browser (or `http://127.0.0.1:8000` when using Option A).

### 4. Demo Mode vs. Personal Workspace & JSON Backups

- **Personal Workspace (`data/personal/personal.db`):** The app boots in Personal Mode, persisting every change to local SQLite with **1-click Undo** (up to 100 snapshots) and automatic deletion-impact previews.
- **In-Memory Demo Mode:** Click **Demo Mode** in the top toolbar (or **Try Demo Family** on an empty tree) to explore the **Simple Family** and **Tamil Multi-Generation** presets purely in memory—including read-only Canvas Anchor kinship badges (`en-generic` ↔ `ta-IN`) and the Relationship Finder backed by precomputed zero-drift demo kinship data (`frontend/src/demo/kinship.json`). Demo Mode issues zero backend requests, leaves `personal.db` untouched, keeps AI Note Import and all edits disabled, and lets you download sample JSON files client-side.
- **JSON Backup Export & Undoable Import:**
  - Click **Export JSON** to download a full snapshot (`family-tree-export.json`).
  - Click **Import JSON** to upload a `.json` backup (up to 10 MiB), inspect the schema/entity count preview, and replace your Personal Tree in one atomic, undoable step (with structured `422`/`413` validation feedback if rejected).

### 5. Milestone 2: Local Ollama Setup, AI Note Ingestion & Telemetry

The live web backend connects strictly to **localhost Ollama** (`127.0.0.1` / `localhost` / `::1`) and never imports cloud SDKs or auto-spawns `ollama serve`. Starting Ollama is a manual local prerequisite; Ollama loads and unloads models on demand using `FAMILYTREE_OLLAMA_KEEP_ALIVE` (`5m` default).

1. **Pull the locked default local model (`gemma4:e4b`):**

```bash
ollama pull gemma4:e4b
```

2. **Start local Ollama with recommended 8 GB VRAM host flags** (set on the Ollama daemon host environment, not FastAPI):

- **Windows PowerShell:**
  ```powershell
  $env:OLLAMA_KV_CACHE_TYPE = "q8_0"
  $env:OLLAMA_FLASH_ATTENTION = "1"
  $env:OLLAMA_MAX_LOADED_MODELS = "1"
  ollama serve
  ```
- **macOS / Linux:**
  ```bash
  OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_FLASH_ATTENTION=1 OLLAMA_MAX_LOADED_MODELS=1 ollama serve
  ```

3. **Backend environment defaults** (see [`.env.example`](.env.example); copy to gitignored `.env` only if overriding locally):
   - `FAMILYTREE_OLLAMA_BASE_URL=http://127.0.0.1:11434` (loopback-only; non-loopback rejected with `ERR_LOOPBACK_VIOLATION`)
   - `FAMILYTREE_OLLAMA_MODEL=gemma4:e4b` (locked empirically in [`evals/reports/m2_test_scorecard.md`](evals/reports/m2_test_scorecard.md))
   - `FAMILYTREE_OLLAMA_NUM_CTX=4096`, `FAMILYTREE_OLLAMA_NUM_PREDICT=1024`, `FAMILYTREE_OLLAMA_TIMEOUT_SECONDS=75`, `FAMILYTREE_OLLAMA_KEEP_ALIVE=5m`
   - `FAMILYTREE_LOG_DIR=logs`

4. **Using M2 Features in Personal & Demo Modes:**
   - **Kinship & Relationship Finder (`US-201`):** Toggle `en-generic` ↔ `ta-IN` in the top bar, click any person to set the Canvas Anchor and view bilingual relationship badges, or open **Find Relationship** to inspect ranked multi-path links (`primary` + `also ...`). Works both live in Personal Mode and offline in Demo Mode (via precomputed `frontend/src/demo/kinship.json`).
   - **Import from Notes (AI) (`US-202`–`US-204`):** Click **Import from Notes (AI)** in Personal Mode. The modal checks `GET /api/ingestion/status` (`Ready`, `Ollama off` + Retry, or `Model missing` + `ollama pull` command), extracts flat `Stage1Extraction` claims with at most 1 same-model retry, compiles ambiguities/fuzzy matches/initial conflicts/overwrites/quarantines deterministically, lets you resolve choices via stateless re-compile (0 LLM calls), and commits in 1 undoable atomic snapshot.
   - *(Note: Demo Mode keeps AI Note Import and all create/edit/delete/merge/import/undo actions disabled to preserve the zero-backend Demo Mode invariant.)*

5. **PII-Safe Local Telemetry (`US-206`):**
   - Structured JSONL counters are written strictly under gitignored `logs/` (overrideable via `FAMILYTREE_LOG_DIR`):
     - `logs/llm_telemetry.jsonl` — per-call model, latency, token counts, schema validity, retry flag, and closed-enum `errorType`.
     - `logs/proposal_outcomes.jsonl` — proposal approval, rejection, and stale-snapshot counts.
   - Zero raw user notes, raw LLM responses, JSON parse snippets, names, places, or query-param PII are logged.

### 6. Deterministic Golden Evals CLI (`evals/`, Synthetic Data Only)

All evaluation datasets live as synthetic `.json` files in `evals/datasets/` (`dev.json` for prompt tuning; frozen `test.json` for committed scorecards under `evals/reports/`). Cloud baseline modes strictly refuse any path outside `evals/datasets/`, and all modes refuse `data/personal/`.

```bash
cd evals

# 1. PR-blocking offline unit tests & recorded fixture replay (zero GPU, zero API keys)
uv run ruff check
uv run pyright
uv run pytest
uv run python runner.py --mode replay --dataset datasets/test.json --fixtures fixtures/recorded_stage1_responses.json --fail-on-gates

# 2. Local Ollama GPU benchmark on frozen test.json
uv run python runner.py --mode ollama --model gemma4:e4b,qwen3.5:4b,granite4:3b --dataset datasets/test.json --report-out reports/m2_test_scorecard.md

# 3. Optional offline cloud frontier baselines (synthetic evals/datasets/*.json ONLY; requires `uv sync --extra baselines`)
# GEMINI_API_KEY=... uv run python runner.py --mode gemini --model gemini-4-hydrogen --dataset datasets/test.json --json-out ../tmp/test_gemini.json
# ANTHROPIC_API_KEY=... uv run python runner.py --mode claude --model claude-sonnet-5-5 --dataset datasets/test.json --json-out ../tmp/test_claude.json
```

### 7. Verification, Codegen & Drift Checks

**Backend (`backend/`):**

```bash
cd backend
uv run ruff check
uv run pyright
uv run pytest
uv run python scripts/export_openapi.py
uv run python scripts/export_demo_kinship.py
```

**Frontend & OpenAPI-to-TS / Demo Kinship Drift (`frontend/` and Repo Root):**

```bash
cd frontend
npx openapi-typescript ../backend/openapi.json -o src/api/schema.d.ts
npm run typecheck
npm run lint
npm test
npm run build

# From repo root: confirm zero OpenAPI <-> TypeScript and Demo Kinship drift
cd ..
git diff --exit-code backend/openapi.json frontend/src/api/schema.d.ts frontend/src/demo/kinship.json
```

---

## Core Design Pillars

- **Deterministic Core, Probabilistic Edge:** Graph invariants, `mergePeople`, 1-click Undo, layout coordinates, and Tamil kinship rules are strictly deterministic code. LLMs never write directly to storage or compute coordinates.
- **Tamil / Dravidian Genealogy Rigor:** Models cross vs. parallel relatives, birth-order seniority without birth dates, `isPlaceholder` unknown parents, patronymic initials (`R. Senthil`), pet-name aliases, remarriages, concurrent unions, cross-cousin diamonds, and inter-generational collateral (uncle–niece) unions.
- **Benchmarked Pedigree Layout:** Built on `d3-dag` with custom pedigree layering and birth-order-preserving decrossing—empirically verified in [`ADR-002`](docs/adr/ADR-002-deterministic-layout-engine.md) at **0 overlaps**, **0 birth-order violations**, and **69.85 ms warm p95** on a 180-person multi-generation graph.
- **100% Local-First Privacy:** Backend binds strictly to `127.0.0.1` with gitignored local SQLite (`data/personal/`), zero cloud SDKs in the live web backend (local Ollama only in M2), PII-safe logging, and zero real family data or secrets in Git.

---

## Target Tech Stack

- **Frontend:** React + Vite + TypeScript (strict) · `d3-dag` · `openapi-typescript` · Vitest + ESLint
- **Backend:** Python 3.12 (`uv`) · FastAPI · Pydantic v2 · Local SQLite (WAL snapshot storage) · Pytest + Ruff + Pyright
- **Milestone 2 AI & Evals:** Local `Ollama` (loopback-only runtime) + deterministic golden eval harness (`evals/`, English & Tanglish `dev`/`test` splits with offline Gemini / optional Claude frontier baselines on synthetic data only)

---

## Documentation Map

- [`AGENTS.md`](AGENTS.md) — Open-standard (`https://agents.md/`) agent instructions: commands, invariants, privacy, change control, and context hygiene
- [`.agents/skills/`](.agents/skills/) — On-demand workspace Agent Skills (`sdlc-change-control`, `tamil-genealogy-review`, `deterministic-evals-workflow`)
- [`docs/PRD.md`](docs/PRD.md) — Product scope, personas, `US-101`–`US-206` user stories, and release gates
- [`docs/adr/README.md`](docs/adr/README.md) — Architecture Decision Records index
  - [`ADR-001`](docs/adr/ADR-001-domain-invariants-storage-and-api.md) — Universal DAG Schema, Graph Invariants, Local SQLite Snapshot Storage & API Security Boundary
  - [`ADR-002`](docs/adr/ADR-002-deterministic-layout-engine.md) — Deterministic Layout Engine Selection & Benchmark Spike
  - [`ADR-003`](docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md) — Kinship Path Engine, Local Ollama Adapter, Two-Stage Ingestion & Deterministic Evals
- [`openspec/config.yaml`](openspec/config.yaml) — OpenSpec workflow configuration & milestone status
  - [`openspec/specs/`](openspec/specs/) — Canonical v1 + v2 capability specifications (`family-graph-domain`, `local-snapshot-api`, `pedigree-layout-engine`, `tree-canvas-and-inspector`, `json-backup-and-repo-hygiene`, `synthetic-demo-mode`, `kinship-and-tamil-pack`, `local-ollama-adapter`, `two-stage-note-ingestion`, `deterministic-evals-and-observability`)
  - [`openspec/changes/archive/2026-12-08-m1-core-tree-mvp/`](openspec/changes/archive/2026-12-08-m1-core-tree-mvp/proposal.md) — Archived Milestone 1 blueprint (`proposal.md`, `design.md`, `tasks.md`)
  - [`openspec/changes/archive/2026-12-13-m2-kinship-ingestion-evals/`](openspec/changes/archive/2026-12-13-m2-kinship-ingestion-evals/proposal.md) — Archived Milestone 2 blueprint (`proposal.md`, `design.md`, `tasks.md`)
  - [`openspec/changes/archive/2026-12-13-m2-1-ingestion-kinship-polish/`](openspec/changes/archive/2026-12-13-m2-1-ingestion-kinship-polish/proposal.md) — Archived Milestone 2.1 Dogfooding Polish Wave 1 blueprint (`proposal.md`, `design.md`, `tasks.md`)
  - [`openspec/changes/archive/2026-12-14-m2-1-wave2-kinship-evals-usability/`](openspec/changes/archive/2026-12-14-m2-1-wave2-kinship-evals-usability/proposal.md) — Archived Milestone 2.1 Wave 2 blueprint (`proposal.md`, `design.md`, `tasks.md`)
  - [`openspec/changes/archive/2026-12-21-m2-1-wave3-metadata-and-dogfooding/`](openspec/changes/archive/2026-12-21-m2-1-wave3-metadata-and-dogfooding/proposal.md) — Archived Milestone 2.1 Wave 3 blueprint (`proposal.md`, `design.md`, `tasks.md`)
- [`evals/`](evals/pyproject.toml) — Isolated 100% deterministic golden eval suite (`evals/datasets/{dev,test}.json`, `evals/scorer.py`, `evals/runner.py`, recorded CI replay fixtures, and committed scorecards [`evals/reports/m2_test_scorecard.md`](evals/reports/m2_test_scorecard.md), [`evals/reports/m2_1_test_scorecard.md`](evals/reports/m2_1_test_scorecard.md), [`evals/reports/m2_1_wave2_test_scorecard.md`](evals/reports/m2_1_wave2_test_scorecard.md) & [`evals/reports/m2_1_wave3_test_scorecard.md`](evals/reports/m2_1_wave3_test_scorecard.md))
