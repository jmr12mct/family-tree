# Family Tree AI Application

A **local-first, privacy-preserving Family Tree web application** and **AI engineering case study**, designed and stress-tested around South Indian / Tamil (Dravidian) genealogy.

Built with a strict **Deterministic Core, Probabilistic Edge** architecture: deterministic graph invariants, pedigree layout math, and local SQLite persistence guarantee zero corrupted links or overlapping cards, while a local-only LLM ingestion pipeline (Milestone 2) turns messy English and Romanized Tanglish notes into human-confirmed graph updates.

---

## Project Status

| Phase | Status | Artifact |
|---|---|---|
| **Project Constitution & Privacy Rules** | Complete | [`AGENTS.md`](AGENTS.md) |
| **Product Requirements (`v0.4.1`)** | Complete | [`docs/PRD.md`](docs/PRD.md) |
| **Architecture Decisions (`ADR-001`, `ADR-002`)** | Accepted | [`docs/adr/`](docs/adr/README.md) |
| **OpenSpec Proposals & Milestone 1 App** | Complete (Merged & Archived) | [`openspec/specs/`](openspec/specs/) *(archived: [`2026-12-08-m1-core-tree-mvp`](openspec/changes/archive/2026-12-08-m1-core-tree-mvp/proposal.md))* |
| **Milestone 2 (Kinship, `ta-IN` Pack, Local Ollama & Evals)** | OpenSpec Ready (`m2-kinship-ingestion-evals`) | [`m2-kinship-ingestion-evals`](openspec/changes/m2-kinship-ingestion-evals/proposal.md) + [`ADR-003`](docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md) |

---

## Local Setup & Runbook (Milestone 1)

All backend APIs, deterministic pedigree layout math, interactive UI, Demo Mode presets, OpenAPI-to-TypeScript codegen, and repository hygiene checks run 100% locally with zero external cloud services.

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
```

### 3. Run the Application Locally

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

Open `http://127.0.0.1:5173` in your browser.

### 4. Demo Mode vs. Personal Workspace & JSON Backups

- **Personal Workspace (`data/personal/personal.db`):** The app boots in Personal Mode, persisting every change to local SQLite with **1-click Undo** (up to 100 snapshots) and automatic deletion-impact previews.
- **In-Memory Demo Mode:** Click **Demo Mode** in the top toolbar (or **Try Demo Family** on an empty tree) to explore the **Simple Family** and **Tamil Multi-Generation** presets purely in memory. Demo Mode is read-only, issues zero backend requests, leaves `personal.db` untouched, and lets you download sample JSON files client-side.
- **JSON Backup Export & Undoable Import:**
  - Click **Export JSON** to download a full snapshot (`family-tree-export.json`).
  - Click **Import JSON** to upload a `.json` backup (up to 10 MiB), inspect the schema/entity count preview, and replace your Personal Tree in one atomic, undoable step (with structured `422`/`413` validation feedback if rejected).

### 5. Verification, Codegen & Drift Checks

**Backend (`backend/`):**

```bash
cd backend
uv run ruff check
uv run pyright
uv run pytest
uv run python scripts/export_openapi.py
```

**Frontend & OpenAPI-to-TS Schema Drift (`frontend/` and Repo Root):**

```bash
cd frontend
npx openapi-typescript ../backend/openapi.json -o src/api/schema.d.ts
npm run typecheck
npm run lint
npm test
npm run build

# From repo root: confirm zero OpenAPI <-> TypeScript schema drift
cd ..
git diff --exit-code backend/openapi.json frontend/src/api/schema.d.ts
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

- [`AGENTS.md`](AGENTS.md) — Engineering standards, coaching roles, and non-negotiable invariants
- [`docs/PRD.md`](docs/PRD.md) — Product scope, personas, `US-101`–`US-206` user stories, and release gates
- [`docs/adr/README.md`](docs/adr/README.md) — Architecture Decision Records index
  - [`ADR-001`](docs/adr/ADR-001-domain-invariants-storage-and-api.md) — Universal DAG Schema, Graph Invariants, Local SQLite Snapshot Storage & API Security Boundary
  - [`ADR-002`](docs/adr/ADR-002-deterministic-layout-engine.md) — Deterministic Layout Engine Selection & Benchmark Spike
  - [`ADR-003`](docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md) — Kinship Path Engine, Local Ollama Adapter, Two-Stage Ingestion & Deterministic Evals
- [`openspec/config.yaml`](openspec/config.yaml) — OpenSpec workflow configuration & milestone status
  - [`openspec/specs/`](openspec/specs/) — Canonical v1 capability specifications (`family-graph-domain`, `local-snapshot-api`, `pedigree-layout-engine`, `tree-canvas-and-inspector`, `json-backup-and-repo-hygiene`, `synthetic-demo-mode`)
  - [`openspec/changes/archive/2026-12-08-m1-core-tree-mvp/`](openspec/changes/archive/2026-12-08-m1-core-tree-mvp/proposal.md) — Archived Milestone 1 blueprint (`proposal.md`, `design.md`, `tasks.md`)
  - [`openspec/changes/m2-kinship-ingestion-evals/`](openspec/changes/m2-kinship-ingestion-evals/proposal.md) — Active Milestone 2 blueprint (`proposal.md`, `design.md`, `tasks.md`, 6 capability delta specs)
