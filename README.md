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
| **OpenSpec Proposals & Milestone 1 App** | Wave 1 Complete / Wave 2 Pending | [`openspec/config.yaml`](openspec/config.yaml) *(active blueprint: [`m1-core-tree-mvp`](openspec/changes/m1-core-tree-mvp/proposal.md))* |
| **Milestone 2 (Kinship, `ta-IN` Pack, Local Ollama & Evals)** | Planned | `ADR-003` + `evals/` |

---

## Local Setup & Verification (Wave 1)

All Wave 1 backend, deterministic layout engine, OpenAPI-to-TypeScript codegen, and repository hygiene checks run locally with zero external cloud services:

### Repository Hygiene & Pre-Commit (Repo Root)

```bash
pre-commit install
python scripts/check_hygiene.py --tracked
uv run --project backend pytest scripts/tests/test_check_hygiene.py
```

### Backend (`backend/`)

```bash
cd backend
uv sync
uv run ruff check
uv run pyright
uv run pytest
uv run python scripts/export_openapi.py
```

### Frontend & Schema Codegen (`frontend/`)

```bash
cd frontend
npm install
npx openapi-typescript ../backend/openapi.json -o src/api/schema.d.ts
npm run typecheck
npm run lint
npm test
npm run build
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
- [`openspec/config.yaml`](openspec/config.yaml) — OpenSpec workflow configuration & unified Milestone 1 blueprint (Wave 1 & Wave 2)
  - [`proposal.md`](openspec/changes/m1-core-tree-mvp/proposal.md) — Milestone 1 scope, capabilities, and release gates
  - [`design.md`](openspec/changes/m1-core-tree-mvp/design.md) — Milestone 1 technical architecture, module boundaries, and API/layout contracts
  - [`tasks.md`](openspec/changes/m1-core-tree-mvp/tasks.md) — Wave 1 & Wave 2 implementation checklist
  - [`specs/`](openspec/changes/m1-core-tree-mvp/specs/) — Detailed Milestone 1 capability specifications
