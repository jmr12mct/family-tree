# Family Tree AI Application

[![CI](https://github.com/jmr12mct/family-tree/actions/workflows/ci.yml/badge.svg)](https://github.com/jmr12mct/family-tree/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/tag/jmr12mct/family-tree?label=release)](https://github.com/jmr12mct/family-tree/releases)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](backend/pyproject.toml)
[![TypeScript strict](https://img.shields.io/badge/TypeScript-strict-3178C6.svg)](frontend/package.json)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A **local-first, privacy-preserving Family Tree web application** and **AI engineering case study**, stress-tested on South Indian / Tamil (Dravidian) genealogy.

Built on a strict **Deterministic Core, Probabilistic Edge** architecture: deterministic graph invariants, pedigree layout math, Tamil kinship rules, and SQLite persistence prevent corrupted links or overlapping cards, while a loopback-only local Ollama pipeline turns unstructured English and Romanized Tanglish notes into validated, human-confirmed graph updates.

> **For Recruiters & Engineers:** Read **[`docs/AI_ENGINEERING_CASE_STUDY.md`](docs/AI_ENGINEERING_CASE_STUDY.md)** for the full breakdown of AI engineering learnings, local vs. frontier model benchmarks, real ablation and runtime-drift lessons, spec-driven workflow, and a skills-to-code matrix.

---

## Table of Contents

- [Interactive Capabilities & Demo Mode](#interactive-capabilities--demo-mode)
- [Headline Results & Benchmarks](#headline-results--benchmarks)
- [System Architecture & Core Design Pillars](#system-architecture--core-design-pillars)
- [Tech Stack & Key Choices](#tech-stack--key-choices)
- [Quick Start & Local Runbook](#quick-start--local-runbook)
- [Project Status & Roadmap](#project-status--roadmap)
- [Documentation Map](#documentation-map)

---

## Interactive Capabilities & Demo Mode

<!-- Drop a 60s demo GIF or app screenshots under docs/assets/ and embed here -->

- **Deterministic Pedigree Canvas:** Pan/zoom tree rendering (down to `5%` fit-to-screen zoom) with a collapsible Inspector handles remarriages (shared partner centered), concurrent unions, half-siblings, `isPlaceholder=true` unknown parents, cross-cousin diamonds, inter-generational collateral (uncle–niece) unions, same-row couple grouping with deterministic male-left/female-right order, atomic `Link Existing Child` moves, zero overlapping cards, and preserved sibling birth order.
- **Bilingual Kinship & Relationship Finder (`en-generic` ↔ `ta-IN`):** Toggle between generic English and Tamil (`Romanized / தமிழ்`) badges anchored to any selected person, and inspect ranked multi-path links (`primary` + `also ...`) up to 8 hops.
- **Local AI Note Ingestion (English & Tanglish):** Paste messy family notes in Personal Mode to extract flat claims via local Ollama, review deterministic ambiguities/fuzzy matches/initial conflicts/overwrites/quarantines via stateless re-compile (0 extra LLM calls), and commit in **1 atomic undoable snapshot**.
- **Zero-Backend Demo Mode:** Explore **Simple Family** and **Tamil Multi-Generation** presets purely in memory—including Canvas Anchor kinship badges and the Relationship Finder backed by precomputed zero-drift data (`frontend/src/demo/kinship.json`)—with zero backend calls and `personal.db` untouched.

---

## Headline Results & Benchmarks

| Dimension | Verified Result | Reference |
|---|---|---|
| **Pedigree Layout (`B180` graph, 8 topologies)** | **`d3_dag_pedigree`**: **0 overlaps**, **0 birth-order violations**, **10 crossings**, **100% same-row spouse alignment**, **69.85 ms warm p95** (vs. `elkjs`, `dagre`, stock `d3-dag`) | [`ADR-002`](docs/adr/ADR-002-deterministic-layout-engine.md) |
| **M2 Local Model Selection (`28` EN/Tanglish cases)** | **`gemma4:e4b`** (8 GB VRAM): **100% valid JSON**, **0.992 Combined F1**, **1.6% halluc.**, 1.6 s median — vs. `qwen3.5:4b` (0.730 F1, 40.7% halluc.) & `granite4:3b` (0.757 F1, 32.7% halluc.) | [`m2_test_scorecard.md`](evals/reports/m2_test_scorecard.md) |
| **M2.1 Expanded Eval (`38` cases, 10 slices)** | Wave 2 `gemma4:e4b`: **0.985 Combined F1, 2.0% halluc. (PASS)**; Wave 3 158-key gender rule lifted Gender `73.6% → 81.3%` & caught Ollama `0.40.23` drift (`#54`); Slice 1 `0.40.25` reproduced `8.4%` halluc.; Slice 5 grounded `stage1-v1.1.0` (`#67`): **0.982 F1, 2.9% halluc.**; **UAT multi-branch `stage1-v1.2.0` (`#105`, Vulkan): 100% valid JSON, 0.990 EN / 0.902 TA / 0.972 Combined F1, 4.0% halluc. (4/101), 0% retries, 86.8% Gender, 92.3% Union (PASS)** | [`m2_1_wave2`](evals/reports/m2_1_wave2_test_scorecard.md) · [`v2_2_test`](evals/reports/v2_2_test_scorecard.md) · [`v2_2_stage1_v1_2_0`](evals/reports/v2_2_stage1_v1_2_0_test_scorecard.md) |
| **Offline Cloud Frontier Baselines (synthetic only)** | `gemini-4-hydrogen` & `claude-sonnet-5-5` (Wave 2/3, 38 cases): **0.995 Combined F1**, **0.0% hallucinations**, **95.6% Gender** (zero cloud SDKs in `backend/`) | [`AI Case Study`](docs/AI_ENGINEERING_CASE_STUDY.md#4-evaluation-engineering--empirical-benchmarks) |
| **Prompt Governance & Injection Gate (`security.json`, 12 cases)** | Slice 4 `stage1-v1.0.0` baseline: **66.7% (8/12)** live; Slice 5 `stage1-v1.1.0` (`#67`): **100.0% (12/12)**; **`stage1-v1.2.0` (`#105`, Vulkan): 100.0% (12/12) live `gemma4:e4b` PASS, 1.000 EN/TA F1, 0.0% halluc., 0.0% retry** + `100%` CI replay gate | [`v2_2_slice4`](evals/reports/v2_2_slice4_security_scorecard.md) · [`v2_2_slice5`](evals/reports/v2_2_slice5_security_scorecard.md) · [`v2_2_stage1_v1_2_0`](evals/reports/v2_2_stage1_v1_2_0_security_scorecard.md) |
| **CI, Privacy & Contract Guardrails** | Cross-OS CI (`ubuntu-latest` + `windows-latest`), 0-GPU fixture replay gates (`test.json` + `security.json`), AST cloud-SDK ban, canary-PII tests, zero OpenAPI/TS & Demo Kinship drift, CodeQL & Push protection | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) · [`check_hygiene.py`](scripts/check_hygiene.py) |

---

## System Architecture & Core Design Pillars

```mermaid
flowchart LR
    UI["React + Vite + TypeScript UI (d3-dag pedigree layout & Demo Mode)"]
    API["FastAPI Loopback API (127.0.0.1 only)"]
    CORE["Deterministic Core (Graph Engine, ta-IN Kinship, SQLite WAL + 1-click Undo)"]
    S1["Stage 1: Local Ollama Adapter (flat JSON schema, max 1 retry)"]
    S2["Stage 2: Deterministic Compiler (disambiguation, fuzzy guard, quarantine)"]
    DIFF["Human Diff Preview (stateless re-compile, 0 LLM calls)"]
    EVAL["Isolated Evals (evals/: deterministic scorer + optional offline cloud baselines)"]

    UI <--> API
    API <--> CORE
    API --> S1
    S1 --> S2
    S2 --> DIFF
    DIFF --> CORE
    EVAL -.-> S1
    EVAL -.-> S2
```

### Core Design Pillars

- **Deterministic Core, Probabilistic Edge:** Graph invariants, `mergePeople`, 1-click Undo, layout coordinates, and Tamil kinship rules are strictly deterministic code. LLMs extract raw claims only—never writing directly to storage or computing coordinates.
- **Tamil / Dravidian Genealogy Rigor:** Models cross vs. parallel relatives, birth-order seniority without birth dates, `isPlaceholder` unknown parents, patronymic initials (`R. Senthil`), pet-name aliases, remarriages, concurrent unions, cross-cousin diamonds, and inter-generational collateral (uncle–niece) unions.
- **Measured, Reproducible Quality:** Both the pedigree layout engine and local LLM selection are backed by committed benchmarks, frozen SHA-256 test splits, and a PR-blocking deterministic CI replay gate.
- **100% Local-First Privacy:** Backend binds strictly to `127.0.0.1` with gitignored local SQLite (`data/personal/`), loopback-only Ollama, zero cloud SDKs in `backend/`, PII-safe counter-only telemetry (`logs/`), and zero real family data or secrets in Git.

---

## Tech Stack & Key Choices

| Layer | Stack | Why Chosen |
|---|---|---|
| **Frontend** | React 19 · Vite · TypeScript (strict) · `d3-dag` · `openapi-typescript` · Vitest · ESLint | Pure TS pedigree pipeline benchmarked at 69.85 ms p95; build-time API contract safety via OpenAPI codegen |
| **Backend** | Python 3.12 (`uv`) · FastAPI · Pydantic v2 · SQLite (WAL snapshots) · `httpx` · Pytest · Ruff · Pyright | Typed validation, atomic undoable snapshots, direct loopback HTTP control without extra SDK bloat |
| **Local AI & Evals** | Local `Ollama` (`gemma4:e4b` default) · Isolated `evals/` deterministic scorer · Optional `google-genai` / `anthropic` (`--extra baselines` in `evals/` only) | Private local runtime on 8 GB VRAM paired with reproducible local-vs-frontier synthetic benchmarking |
| **Quality, Security & Workflow** | GitHub Actions (`ubuntu-latest`, `windows-latest`) · pre-commit · CodeQL · Dependabot · OpenSpec · `AGENTS.md` + Agent Skills | Mechanical enforcement of privacy, contract drift, deterministic replay gates, and spec-driven development |

---

## Quick Start & Local Runbook

### Prerequisites & Install

Requires **Python 3.12 + [`uv`](https://docs.astral.sh/uv/)**, **Node 24 + `npm`**, and optionally local **[Ollama](https://ollama.com/)** for AI Note Import.

```bash
# Backend (Python 3.12 + uv)
cd backend
uv sync

# Frontend (Node 24 + npm)
cd ../frontend
npm install

# Isolated Deterministic Evals (zero cloud SDKs in base sync)
cd ../evals
uv sync
# Optional: offline frontier SDKs strictly inside evals/
# uv sync --extra baselines
```

### Run the App (1-Command Launcher)

From the **repo root**, build/serve the static UI directly from FastAPI (`127.0.0.1:8000`) and probe local Ollama status (never spawns `ollama serve` automatically):

```bash
python scripts/run_local.py --open
```

- Useful flags: `--db <path>` (overrides `FAMILYTREE_DB_PATH`), `--port 8000`, `--host 127.0.0.1` (loopback-only), `--rebuild` (forces `npm run build`), `--no-build`.
- **Personal Workspace (`data/personal/personal.db`):** Persists locally with **1-click Undo** (up to 100 snapshots), deletion-impact previews, **Export JSON**, and undoable **Import JSON** (up to 10 MiB, with schema/entity count preview and `422`/`413` validation feedback).
- **Demo Mode:** Click **Demo Mode** (or **Try Demo Family** on an empty tree) to explore synthetic presets purely in memory with zero backend requests.

<details>
<summary><strong>Two-Terminal Dev Mode (Vite Hot-Reload) &amp; Database Overrides</strong></summary>

Start FastAPI and Vite in two terminals from the **repo root**:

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

Open `http://127.0.0.1:5173` in your browser.

</details>

<details>
<summary><strong>Local Ollama Setup, 8 GB VRAM Host Flags, Env Defaults &amp; PII-Safe Telemetry</strong></summary>

#### Local Ollama Setup

The live web backend connects strictly to **localhost Ollama** (`127.0.0.1` / `localhost` / `::1`) and never imports cloud SDKs or auto-spawns `ollama serve`. Starting Ollama is a manual local prerequisite; Ollama loads and unloads models on demand using `FAMILYTREE_OLLAMA_KEEP_ALIVE` (`5m` default).

1. **Pull the locked default local model (`gemma4:e4b`):**

```bash
ollama pull gemma4:e4b
```

2. **Start local Ollama with recommended 8 GB VRAM host flags** (set on the Ollama daemon host environment, not FastAPI):

- **Windows PowerShell:**
  ```powershell
  # Fast 8 GB VRAM profile (may hit intermittent launch_fattn 0xc0000409 on cold reload in Ollama 0.40.25 / RTX 5050):
  $env:OLLAMA_LLM_LIBRARY = "cuda_v12"
  $env:OLLAMA_KV_CACHE_TYPE = "q8_0"
  $env:OLLAMA_FLASH_ATTENTION = "1"
  $env:OLLAMA_MAX_LOADED_MODELS = "1"
  ollama serve

  # Crash-free Vulkan GPU fallback on Ollama 0.40.25 / RTX 5050 (bypasses Blackwell CUDA 0xc0000409 kernel crashes; 100% local GPU):
  # Remove-Item Env:OLLAMA_KV_CACHE_TYPE, Env:OLLAMA_FLASH_ATTENTION -ErrorAction SilentlyContinue
  # $env:OLLAMA_VULKAN = "1"; $env:OLLAMA_LLM_LIBRARY = "vulkan"; $env:OLLAMA_MAX_LOADED_MODELS = "1"; ollama serve

  # Alternate CUDA FA=0 fallback on Ollama 0.40.25 / RTX 5050 (80.6 s cold load, 0.61 GiB VRAM; set FAMILYTREE_OLLAMA_TIMEOUT_SECONDS=120):
  # Remove-Item Env:OLLAMA_KV_CACHE_TYPE, Env:OLLAMA_LLM_LIBRARY -ErrorAction SilentlyContinue
  # $env:OLLAMA_FLASH_ATTENTION = "0"; $env:OLLAMA_MAX_LOADED_MODELS = "1"; ollama serve
  ```
- **macOS / Linux:**
  ```bash
  OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_FLASH_ATTENTION=1 OLLAMA_MAX_LOADED_MODELS=1 ollama serve
  ```

3. **Backend environment defaults** (see [`.env.example`](.env.example); copy to gitignored `.env` only if overriding locally):
   - `FAMILYTREE_OLLAMA_BASE_URL=http://127.0.0.1:11434` (loopback-only; non-loopback rejected with `ERR_LOOPBACK_VIOLATION`)
   - `FAMILYTREE_OLLAMA_MODEL=gemma4:e4b` (locked empirically in [`evals/reports/m2_test_scorecard.md`](evals/reports/m2_test_scorecard.md))
   - `FAMILYTREE_OLLAMA_NUM_CTX=4096`, `FAMILYTREE_OLLAMA_NUM_PREDICT=2048`, `FAMILYTREE_OLLAMA_TIMEOUT_SECONDS=75`, `FAMILYTREE_OLLAMA_KEEP_ALIVE=5m`
   - `FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP=true` (non-blocking background preload on server startup; shows `"Warming up..."` badge & auto-polls in Personal Mode while keeping typing enabled; `create_app()` defaults to `false` for isolated tests)
   - `FAMILYTREE_LOG_DIR=logs`, `FAMILYTREE_LOG_MAX_BYTES=5242880` (`5 MiB` default, `>= 1024`), `FAMILYTREE_LOG_BACKUP_COUNT=3` (`0..20`)

4. **Using AI Note Ingestion &amp; Kinship in the UI:**
   - **Kinship &amp; Relationship Finder (`US-201`):** Toggle `en-generic` ↔ `ta-IN` in the top bar, click any person to set the Canvas Anchor and view bilingual relationship badges, or open **Find Relationship** to inspect ranked multi-path links (`primary` + `also ...`). Works live in Personal Mode and offline in Demo Mode.
   - **Import from Notes (AI) (`US-202`–`US-204`):** Available in Personal Mode only. Checks `GET /api/ingestion/status` (`Warming up...` with auto-poll, `Ready`, `Ollama off` + Retry, or `Model missing` + `ollama pull` command), extracts flat `Stage1Extraction` claims with at most 1 same-model retry, compiles ambiguities/fuzzy matches/initial conflicts/overwrites/quarantines deterministically, resolves choices via stateless re-compile (0 LLM calls), and commits in 1 undoable atomic snapshot.

5. **PII-Safe Local Telemetry (`US-206`):**
   - Structured JSONL counters and allowlisted OpenTelemetry `gen_ai.*` traces are written strictly under gitignored `logs/` (overrideable via `FAMILYTREE_LOG_DIR`, rotated at `5 MiB` × `3` backups):
     - `logs/llm_telemetry.jsonl` — per-call model, latency, token counts, schema validity, retry flag, and closed-enum `errorType`.
     - `logs/proposal_outcomes.jsonl` — proposal approval, rejection, stale-snapshot, and `undone_after_apply` counts.
     - `logs/otel_genai.jsonl` — local-only OpenTelemetry `gen_ai.*` inference spans (`chat <model>`) and `gen_ai.evaluation.result` human-review events (`approved=1.0`, `rejected=0.0`, `undone_after_apply=0.0`, `stale_rejected` label-only), correlated via UUID-validated `X-Request-ID` (`gen_ai.response.id`), zero OTLP network exporters.
   - Zero raw user notes, raw LLM responses, JSON parse snippets, names, places, invalid `X-Request-ID` headers, or query-param PII are logged.

</details>

<details>
<summary><strong>Deterministic Golden Evals CLI (Synthetic Data Only)</strong></summary>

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

</details>

<details>
<summary><strong>Repository Hygiene, Pre-Commit, Codegen &amp; Verification Commands</strong></summary>

**Pre-commit &amp; Hygiene (Repo Root):**

```bash
pre-commit install
python scripts/check_hygiene.py --tracked
uv run --project backend pytest scripts/tests/test_check_hygiene.py scripts/tests/test_run_local.py
```

**Backend (`backend/`):**

```bash
cd backend
uv run ruff check
uv run pyright
uv run pytest
uv run python scripts/export_openapi.py
uv run python scripts/export_demo_kinship.py
```

**Frontend &amp; Drift Checks (`frontend/` and Repo Root):**

```bash
cd frontend
npx openapi-typescript ../backend/openapi.json -o src/api/schema.d.ts
npm run typecheck
npm run lint
npm test
npm run build
npm run test:e2e

# From repo root: confirm zero OpenAPI <-> TypeScript and Demo Kinship drift
cd ..
git diff --exit-code backend/openapi.json frontend/src/api/schema.d.ts frontend/src/demo/kinship.json
```

</details>

---

## Project Status & Roadmap

| Release | Status | Highlights |
|---|---|---|
| **`v1` (Milestone 1)** | Complete & Archived | Deterministic DAG core, SQLite WAL snapshots, 1-click Undo, `d3-dag` pedigree layout, Demo Mode, JSON backup/import |
| **`v2` / `v2.1.0` (M2 + Waves 1–3)** | Complete & Tagged | Bilingual `ta-IN` kinship, loopback Ollama ingestion, deterministic evals + frontier baselines, public-release security audit, `AGENTS.md` + skills, gender inference & 50p dogfooding |
| **`v2.2.0` (Milestone `#6`)** | Code Complete (Pre-UAT) | Slices 0–7 shipped (`#51`, `#54`, `#57`–`#59`, `#62`–`#69`, `#75`); awaiting quick Dependabot `#8` PR + 15-min manual UAT sign-off on `main` before closing `#6` and tagging `v2.2.0` |
| **`v3.0.0` & `v3.1+`** | Planned | `v3.0.0` (`#70`, Slices `#76`–`#79`): local knowledge RAG, grounded graph Q&A, bounded clarification helper, ADR & case-study artifacts · `v3.1+` (`#71`, `#80`–`#84`): `UAT-06`, full Tamil audit, Tamil Unicode/`hi-IN`/`en-IN`, Schema v2, photos, GEDCOM |

<details>
<summary><strong>Detailed Milestone &amp; Wave History</strong></summary>

| Phase | Status | Artifact |
|---|---|---|
| **Project Constitution & Privacy Rules** | Complete | [`AGENTS.md`](AGENTS.md) |
| **Product Requirements (`v0.8`)** | Complete | [`docs/PRD.md`](docs/PRD.md) |
| **Architecture Decisions (`ADR-001`, `ADR-002`, `ADR-003`)** | Accepted | [`docs/adr/`](docs/adr/README.md) |
| **OpenSpec Proposals & Milestone 1 App** | Complete (Merged & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-08-m1-core-tree-mvp`](openspec/changes/archive/2026-12-08-m1-core-tree-mvp/proposal.md))* |
| **Milestone 2 (Kinship, `ta-IN` Pack, Local Ollama & Evals)** | Complete (Merged & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-13-m2-kinship-ingestion-evals`](openspec/changes/archive/2026-12-13-m2-kinship-ingestion-evals/proposal.md))* + [`ADR-003`](docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md) + [`m2_test_scorecard.md`](evals/reports/m2_test_scorecard.md) |
| **Milestone 2.1 Wave 1 (Dogfooding Polish)** | Complete (Merged & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-13-m2-1-ingestion-kinship-polish`](openspec/changes/archive/2026-12-13-m2-1-ingestion-kinship-polish/proposal.md))* + [`m2_1_test_scorecard.md`](evals/reports/m2_1_test_scorecard.md) *(Issues `#26`–`#30`, `#32`)* |
| **Milestone 2.1 Wave 2 (QA Kinship, Eval Polish, Demo Kinship & Launcher)** | Complete (Merged & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-14-m2-1-wave2-kinship-evals-usability`](openspec/changes/archive/2026-12-14-m2-1-wave2-kinship-evals-usability/proposal.md))* + [`m2_1_wave2_test_scorecard.md`](evals/reports/m2_1_wave2_test_scorecard.md) *(Issues `#38`–`#42`)* |
| **Public-Release Security Audit & Hardening** | Complete (Public Repo) | [`LICENSE`](LICENSE) + Issue `#10` (`Protect main` ruleset, Secret scanning, Push protection, CodeQL, Dependabot) |
| **CI Node 24 Actions Maintenance** | Complete (PR 1) | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) + Issue `#47` (`@v7` Node 24 actions) |
| **Agent Context Standardization (`AGENTS.md` + Workspace Skills)** | Complete | [`AGENTS.md`](AGENTS.md) + [`.agents/skills/`](.agents/skills/) + Issue `#49` |
| **Milestone 2.1 Wave 3 (Tamil Review Gate, Gender Inference & 50p Dogfooding)** | Complete (Tagged `v2.1.0`) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-21-m2-1-wave3-metadata-and-dogfooding`](openspec/changes/archive/2026-12-21-m2-1-wave3-metadata-and-dogfooding/proposal.md))* + [`m2_1_wave3_test_scorecard.md`](evals/reports/m2_1_wave3_test_scorecard.md) *(Issues `#52`, `#53`, `#55`, `#56`)* |
| **`v2.2.0` Slice 1 (Runtime Warm-Up, Security & Ollama `0.40.25`)** | Complete (Merged & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-30-v2-2-slice1-runtime-security`](openspec/changes/archive/2026-12-30-v2-2-slice1-runtime-security/proposal.md))* + [`v2_2_slice1_ollama_0_40_25_scorecard.md`](evals/reports/v2_2_slice1_ollama_0_40_25_scorecard.md) *(Issues `#63`, `#51`, `#54`)* |
| **`v2.2.0` Slice 2 (Canvas, Inspector & Layout Polish)** | Complete (Verified & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-30-v2-2-slice2-canvas-layout`](openspec/changes/archive/2026-12-30-v2-2-slice2-canvas-layout/proposal.md))* *(Issues `#64`, `#57`, `#58`, `#59`)* |
| **`v2.2.0` Slice 3 (Extended Tamil Kinship: `Sagalai`/`Orappadi`, `Kollu`, 4-Hop Parallel)** | Complete (Verified & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-30-v2-2-slice3-extended-tamil-kinship`](openspec/changes/archive/2026-12-30-v2-2-slice3-extended-tamil-kinship/proposal.md))* *(Issue `#65`; `UAT-08`–`UAT-10`)* |
| **`v2.2.0` Slice 4 (Prompt Governance, `requestId` Audit Trail & `security.json` Gate)** | Complete (Verified & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-31-v2-2-slice4-prompt-governance-security`](openspec/changes/archive/2026-12-31-v2-2-slice4-prompt-governance-security/proposal.md))* + [`v2_2_slice4_security_scorecard.md`](evals/reports/v2_2_slice4_security_scorecard.md) *(Issue `#66`)* |
| **`v2.2.0` Slice 5 (Grounded Extraction, 1-Hop Context, Injection Defense & Guardrails)** | Complete (Verified & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-31-v2-2-slice5-grounded-extraction-guardrails`](openspec/changes/archive/2026-12-31-v2-2-slice5-grounded-extraction-guardrails/proposal.md))* + [`v2_2_slice5_security_scorecard.md`](evals/reports/v2_2_slice5_security_scorecard.md) + [`v2_2_test_scorecard.md`](evals/reports/v2_2_test_scorecard.md) *(Issues `#67`, `#95`, `#54`; `UAT-11`–`UAT-15`)* |
| **`v2.2.0` Slice 6 (Selective Proposal Review, Citations UI & Empty-Apply Guard)** | Complete (Verified & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2027-01-02-v2-2-slice6-selective-proposal-review`](openspec/changes/archive/2027-01-02-v2-2-slice6-selective-proposal-review/proposal.md))* *(Issue `#68`; `UAT-07`, `US-204`)* |
| **`v2.2.0` Slice 7 (Local OTel `gen_ai` JSONL, UUID `X-Request-ID` & Mocked Playwright CI)** | Complete (Verified & Archived; Pre-UAT) | [`openspec/specs/`](openspec/specs/) *(archived: [`2027-01-02-v2-2-slice7-otel-tracing-playwright-ci`](openspec/changes/archive/2027-01-02-v2-2-slice7-otel-tracing-playwright-ci/proposal.md))* *(Issue `#69`; `US-206`; awaiting Dependabot `#8` PR + 15-min manual UAT before `v2.2.0` tag)* |

</details>

---

## Documentation Map

- **[`docs/AI_ENGINEERING_CASE_STUDY.md`](docs/AI_ENGINEERING_CASE_STUDY.md)** — Resume- and interview-ready AI engineering case study: architecture, local GPU inference, deterministic evals, ablations/drift lessons, and skills-to-code matrix
- [`AGENTS.md`](AGENTS.md) — Open-standard (`https://agents.md/`) agent instructions: commands, invariants, privacy, change control, and context hygiene
- [`.agents/skills/`](.agents/skills/) — On-demand workspace Agent Skills (`sdlc-change-control`, `tamil-genealogy-review`, `deterministic-evals-workflow`)
- [`docs/PRD.md`](docs/PRD.md) — Product scope (`v0.8`), personas, `US-101`–`US-206`, `v2.2.0` release gates, sanitized UAT matrix, public claims guardrails & intentional exclusions
- [`docs/PLAYWRIGHT_UAT_RUNBOOK.md`](docs/PLAYWRIGHT_UAT_RUNBOOK.md) — Antigravity 2.0 Playwright CLI setup, two-layer UAT strategy, prompts, localhost browser rules & safety checklist
- [`docs/adr/README.md`](docs/adr/README.md) — Architecture Decision Records (`ADR-001` invariants/storage/API · `ADR-002` layout spike · `ADR-003` kinship, Ollama, ingestion & evals)
- [`openspec/config.yaml`](openspec/config.yaml) — OpenSpec workflow configuration & canonical capability specs under [`openspec/specs/`](openspec/specs/)
- [`evals/`](evals/pyproject.toml) — Isolated deterministic golden eval suite & committed scorecards ([`m2`](evals/reports/m2_test_scorecard.md), [`m2_1`](evals/reports/m2_1_test_scorecard.md), [`m2_1_wave2`](evals/reports/m2_1_wave2_test_scorecard.md), [`m2_1_wave3`](evals/reports/m2_1_wave3_test_scorecard.md), [`v2_2_slice4_security`](evals/reports/v2_2_slice4_security_scorecard.md), [`v2_2_slice5_security`](evals/reports/v2_2_slice5_security_scorecard.md), [`v2_2_test`](evals/reports/v2_2_test_scorecard.md))
