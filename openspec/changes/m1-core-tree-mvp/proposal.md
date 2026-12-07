# Proposal

## Why

Milestone 1 (`US-101` through `US-106`) must establish a rock-solid, local-first Family Tree core—capable of representing complex South Indian / Tamil (Dravidian) genealogy without layout overlaps, corrupted links, or privacy leaks—before Milestone 2 introduces kinship resolvers or local LLM ingestion. Authoring a single unified OpenSpec blueprint now locks the end-to-end contract across domain invariants, local persistence, deterministic layout, UI workflows, and repo hygiene before any application code is scaffolded.

## What Changes

This change introduces the complete greenfield Milestone 1 (`v1` / Lean Core Tree MVP) specification, structured for two sequential delivery waves:

- **Wave 1 — Backend, Layout Engine & CI/Hygiene (`US-101`, `US-102`, `US-103`, `US-105` backend/CI):**
  - Introduce the versioned universal DAG domain schema (`schemaVersion: 1`, `Person`, `Union`, `PartialDate`), placeholder/liveness normalization, deterministic graph & chronology invariants, global union pruning, non-blocking cultural/date soft warnings, delete-impact calculation, and atomic `mergePeople` (`ADR-001`).
  - Introduce local SQLite WAL append-only snapshot storage (`data/personal/personal.db`, rolling `100`-snapshot cap), stack-pop 1-click multi-step Undo, uniform 14-endpoint REST API, OpenAPI-to-TypeScript type generation, loopback-only host/CORS/CSRF security guards, and PII-safe error/log scrubbing (`ADR-001`).
  - Introduce the pure TypeScript `d3-dag` pedigree layout engine (`pedigreeLayering` + birth-order-preserving `pedigreeDecross`), fixed card/hub bounding boxes, cross-row spouse edge support, and automated 8-topology CI invariant verification (`ADR-002`).
  - Introduce cross-platform pre-commit and GitHub Actions CI gates blocking personal DBs, `.env*` secrets, cloud AI SDKs in the web backend, and OpenAPI-to-TypeScript schema drift.
- **Wave 2 — Canvas, Inspector, Demo, Backup UI & QA (`US-104`, `US-105` UI, `US-106`):**
  - Introduce the interactive pan/zoom/fit SVG canvas, client-side `displayName` + `aliases[]` autocomplete search, collapsible warning alerts, and 1-Click Undo toolbar control.
  - Introduce the Person & Union Inspector with 3-state liveness controls, ordered sibling controls (`birthOrderKnown` + Move Up/Down), contextual quick actions (`Add Spouse/Partner`, `Add Child`, `Add Parents`, `Add Sibling`), placeholder promotion, `mergePeople` conflict resolution, and live `/delete-impact` confirmation modals.
  - Introduce lossless UUIDv4-preserving JSON backup export and undoable atomic full-replace JSON import UI, plus a read-only in-memory Synthetic Demo Mode (Simple Family and Tamil Multi-Generation presets) isolated from `personal.db`.
- **Explicitly Out of Scope:** Milestone 2 kinship path engines, bilingual `ta-IN` labels, local Ollama ingestion, HITL diff previews, golden evals, and `ADR-003` features (`US-201`–`US-206`), as well as `v3` backlog items.

## Capabilities

### New Capabilities

- `family-graph-domain`: Canonical `schemaVersion: 1` universal DAG (`Person`, `Union`, `PartialDate`), placeholder/liveness normalization, deterministic graph invariants, global union pruning, non-blocking soft warnings, atomic `mergePeople`, and delete-impact semantics (`US-101`, `US-102`).
- `local-snapshot-api`: Local SQLite WAL append-only snapshot persistence (`100`-snapshot retention), stack-pop 1-click multi-step Undo, uniform REST API envelopes, OpenAPI-to-TypeScript schema sync, and loopback-only local security/PII-safe logging boundary (`US-101`, `US-102`, `US-105` backend).
- `pedigree-layout-engine`: Pure deterministic bipartite pedigree DAG layout (`d3-dag` with `pedigreeLayering` and birth-order-preserving `pedigreeDecross`), fixed card/hub bounding boxes, cross-row spouse support, and 8-topology CI invariant verification (`US-103`).
- `tree-canvas-and-inspector`: Interactive pan/zoom/fit SVG canvas, client-side `displayName` + `aliases[]` search, Person & Union Inspector (ordered children, contextual quick actions, placeholder promotion, `mergePeople` conflict picker, delete-impact confirmation, non-blocking warning alerts), 1-click Undo UI, and XSS/storage safeguards (`US-104`, `US-102` UX).
- `json-backup-and-repo-hygiene`: Lossless UUIDv4-preserving JSON export, undoable atomic full-replace JSON import with confirmation UI, and automated pre-commit/CI guards blocking PII/DB files, leaked secrets, backend cloud SDKs, and OpenAPI→TS drift (`US-105`).
- `synthetic-demo-mode`: Personal-first workspace boot with one-click read-only in-memory Demo Mode offering Simple Family and fictional Tamil Multi-Generation Topology presets, persistent `"DEMO MODE"` banner, and zero `personal.db` access (`US-106`).

### Modified Capabilities

None (greenfield repository).

## Impact

- **Backend (`backend/`):** Greenfield Python 3.12 (`uv`) service using `fastapi`, `pydantic>=2`, `uvicorn`, stdlib `sqlite3`, `pytest`, `httpx`, `ruff`, and `pyright`, plus `backend/openapi.json` export script.
- **Frontend (`frontend/`):** Greenfield Node 24 (`npm`) React + Vite + strict TypeScript application using `d3-dag ^2.0.0`, `openapi-typescript`, `vitest`, `@testing-library/react`, and `eslint`.
- **Tooling & CI (`scripts/`, `.github/`, `.pre-commit-config.yaml`, `.env.example`):** Cross-platform hygiene script, pre-commit hook configuration, and GitHub Actions CI workflow.
- **Privacy & External Dependencies:** Zero cloud SDKs, zero cloud credentials, and zero real family PII; personal data persists exclusively in gitignored `data/personal/personal.db`.
