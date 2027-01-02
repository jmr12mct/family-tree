# FamilyTree — Agent Instructions

Local-first Tamil/Dravidian family tree app & MIT AI-engineering case study (`backend/` Python 3.12, uv, FastAPI, SQLite · `frontend/` React, Vite, strict TS, d3-dag · `evals/` isolated harness).

## Communication & Review
- Chat: plain English, short sentences, family examples, no needless jargon/math. `docs/` & `openspec/`: engineering style.
- Peer/UX review: flag drift, LLM overuse (prefer deterministic code), missing safeguards, scope creep, UX friction.
- Never guess varying Tamil kinship terms/customs; ask the owner.
- Tamil genealogy gate: review kinship, prompt, eval, and synthetic Tamil tree work via `.agents/skills/tamil-genealogy-review/` against the Tamil relationship matrix before implementation or test runs.
- Agree specs & acceptance criteria before coding.

## Commands
| Task | Cwd | Command |
|---|---|---|
| Hygiene | root | `python scripts/check_hygiene.py --tracked` |
| Script tests | root | `uv run --project backend pytest scripts/tests/test_check_hygiene.py scripts/tests/test_run_local.py` |
| Backend | `backend/` | `uv run ruff check` · `uv run pyright` · `uv run pytest tests/<file>.py` |
| Evals | `evals/` | `uv run ruff check` · `uv run pyright` · `uv run pytest` |
| Replay gate | `evals/` | `uv run python runner.py --mode replay --dataset datasets/test.json --fixtures fixtures/recorded_stage1_responses.json --fail-on-gates` |
| Frontend | `frontend/` | `npm run typecheck` · `npm run lint` · `npm test` · `npm run build` · `npm run test:e2e` |
| Regen API/demo | `backend/` | `uv run python scripts/export_openapi.py` · `uv run python scripts/export_demo_kinship.py` |
| Regen TS types | `frontend/` | `npx openapi-typescript ../backend/openapi.json -o src/api/schema.d.ts` |
| Drift check | root | `git diff --exit-code backend/openapi.json frontend/src/api/schema.d.ts frontend/src/demo/kinship.json` |

## Architecture Invariants
- Deterministic core owns schema, graph invariants (acyclic, 1 parent-union in v1, `isPlaceholder=true` unknown parents, atomic `mergePeople`, bidirectional links), kinship, persistence, d3-dag layout (0 overlaps, `y_parent < y_child`).
- LLMs extract raw claims only — never coordinates, kinship rules, state writes, or invariant bypass.
- Validate LLM output (flat JSON Schema + Pydantic + domain checks) before writes; AI updates require human diff preview + 1-click Undo.
- Decouple `Domain → Graph → Layout → UI`; snapshots/exports carry integer `schemaVersion`.
- One model adapter; domain/UI never import Ollama/cloud SDKs. Model IDs are config only (`docs/adr/`).
- Parse/schema failure: max 1 same-model retry with error feedback; no model swap, no circuit breaker. Ollama down → manual entry.

## Privacy & Local Runtime
- `backend/`: `127.0.0.1` bind, loopback-only Ollama, zero cloud SDKs/keys (`scripts/check_hygiene.py`).
- Cloud baselines (Gemini, optional Claude): `evals/` only, synthetic `evals/datasets/*.json` only.
- Public repo: never commit real family PII, `.env`, keys, DBs, exports. Personal data: gitignored `data/personal/` (never `localStorage`). Synthetic names only.
- Telemetry (`logs/`, gitignored): counters only — no raw notes, LLM output, names, places, query-param PII, DB traces, credentials.

## Workflow & Change Control
- GitHub Flow: branch from `main` (`feat/` `fix/` `docs/` `chore/`), squash PR; never commit to `main`.
- Pre-flight: require a GitHub Issue on the Project before editing; else stop and create/link.
- Features, behavior, schema/API, layout, kinship, AI, or eval changes use OpenSpec `propose → apply → verify → archive` (`.agents/skills/sdlc-change-control/`).
- Standard slice delivery uses **Plan + Grill → 5-role Swarm** (`implementer(s)`, `spec-verifier`, `prover`, `tamil-reviewer`) per `.agents/skills/slice-swarm-workflow/` and `.agents/skills/verify-and-prove/` (never accept unit tests alone as proof).
- Track every deferred fix: never leave unfixed defects, eval gaps, or polish findings only in chat — log each one in GitHub Issues (comment on the owning slice issue if within its Exit Gate, or open a new Backlog issue) before closing a slice.
- Sync affected `openspec/specs/`, `openspec/config.yaml`, `README.md`, and `docs/AI_ENGINEERING_CASE_STUDY.md` in same PR. Edit `AGENTS.md` only for lasting rules/commands; no history here.

## Context Hygiene
- Contracts live in `openspec/specs/`; skip `openspec/changes/archive/` unless asked for history.
- Never read in full: `frontend/src/demo/kinship.json`, `backend/openapi.json`, `frontend/src/api/schema.d.ts`, `*.lock`, `package-lock.json`, `evals/fixtures/*`, `evals/datasets/*`. Grep keys or read source models.
- Update generated files only via Commands above, never by hand.
- Read line ranges of `docs/PRD.md`, ADRs, and >1,000-line files.

## External References
| Need | Path |
|---|---|
| Setup, Ollama flags, status | `README.md` |
| AI engineering case study & skills | `docs/AI_ENGINEERING_CASE_STUDY.md` |
| Scope, stories, release gates | `docs/PRD.md` |
| ADRs, model/hardware config | `docs/adr/README.md` |
| Canonical specs | `openspec/specs/` |
| OpenSpec config | `openspec/config.yaml` |
| Eval scorecards | `evals/reports/` |
