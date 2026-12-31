---
name: sdlc-change-control
description: FamilyTree change-control, branching, OpenSpec track selection, doc-sync, and pre-PR checks. Use when starting any change, creating a branch, issue, or PR, deciding OpenSpec vs. lightweight PR, or syncing specs and docs.
---

# SDLC & Change Control

## 1. Pre-Flight Gate
1. Confirm a GitHub Issue exists and is linked to the GitHub Project before editing files. If missing, pause to create and link it first.
2. Branch from up-to-date `main`: `feat/<slug>`, `fix/<slug>`, `docs/<slug>`, or `chore/<slug>`. Never commit directly to `main`.

## 2. Track Decision
| Change Type | Track |
|---|---|
| Feature, behavior change, schema/API/layout/kinship/AI/eval change, multi-file refactor | Full OpenSpec: `propose → apply → verify → archive` (sync to `openspec/specs/`) |
| Small bug fix, CI/security chore, doc-only update | Lightweight PR: linked GitHub Issue + branch + PR (no full OpenSpec proposal) |

## 2b. Standard Slice Delivery & Verification Pattern
For feature/behavior slices, follow **Plan + Grill → 5-role Swarm** via [`.agents/skills/slice-swarm-workflow/SKILL.md`](../slice-swarm-workflow/SKILL.md):
- Commit OpenSpec + shared OpenAPI/TS contract **before** spawning parallel `workspace:"share"` implementers.
- Gate completion on 3 independent checks returning `VERDICT: PASS`: `spec-verifier` + `prover` ([`.agents/skills/verify-and-prove/SKILL.md`](../verify-and-prove/SKILL.md)) and `tamil-reviewer` ([`.agents/skills/tamil-genealogy-review/SKILL.md`](../tamil-genealogy-review/SKILL.md)).

## 3. Single Source of Truth & Doc-Sync
| Artifact | Owns | Do Not Duplicate |
|---|---|---|
| `AGENTS.md` | Lasting invariants, privacy, core commands, context hygiene | Milestone logs, PR lists, model IDs, hardware flags |
| `README.md` | Portfolio landing page, architecture overview, headline metrics, quick start/runbook, Ollama flags, live status, doc map | Detailed schemas or spec contracts |
| `docs/AI_ENGINEERING_CASE_STUDY.md` | Living AI engineering portfolio case study: AI architecture, eval benchmarks, ablations/lessons, skills-to-code matrix | Detailed setup runbook or per-ticket task lists |
| `docs/PRD.md` | Product scope, personas, stories, release gates | REST routes, HTTP status codes, SQL DDL |
| `docs/adr/` | Architectural trade-offs, hardware/model configs, spike results | Per-change task lists |
| `openspec/specs/` | Canonical capability contracts and scenarios | Historical milestone narratives |
| `openspec/config.yaml` | OpenSpec workflow context, stack, concise baseline | Detailed PR-by-PR changelog |
| GitHub Issues | Execution tracker linking to PRD stories & OpenSpec paths | Copies of spec text |

**Doc-sync rule:** In the same PR, update affected `openspec/specs/`, `openspec/config.yaml`, `README.md`, and `docs/AI_ENGINEERING_CASE_STUDY.md` (whenever architecture, AI/LLM behavior, eval scorecards, benchmarks, privacy/guardrails, stack, milestones, or engineering lessons change). Edit `AGENTS.md` only when a lasting rule or core command changes.

## 4. Pre-PR Verification Checklist (Mirrors `.github/workflows/ci.yml`)
- [ ] Repo root: `python scripts/check_hygiene.py --tracked` (0 violations)
- [ ] Repo root: `uv run --project backend pytest scripts/tests/test_check_hygiene.py scripts/tests/test_run_local.py`
- [ ] `backend/`: `uv run ruff check`, `uv run pyright` *(Windows App Control fallback: `uv run --offline python -m pyright`)*, `uv run pytest`
- [ ] `evals/`: `uv run ruff check`, `uv run pyright` *(or `python -m pyright`)*, `uv run pytest`
- [ ] `evals/`: `uv run python runner.py --mode replay --dataset datasets/test.json --fixtures fixtures/recorded_stage1_responses.json --fail-on-gates`
- [ ] Regen + drift check: `backend/` (`export_openapi.py`, `export_demo_kinship.py`), `frontend/` (`npx openapi-typescript ../backend/openapi.json -o src/api/schema.d.ts`), repo root (`git diff --exit-code backend/openapi.json frontend/src/api/schema.d.ts frontend/src/demo/kinship.json`)
- [ ] `frontend/`: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`
- [ ] Deferred findings tracked: every unfixed defect, benchmark gap, or polish item surfaced during implementation or verification is logged in GitHub Issues (comment on the owning planned slice issue if inside its Exit Gate, or open a new issue in Future Backlog if the active milestone is scope-frozen) — never left only in chat
- [ ] CI checks green on both `ubuntu-latest` and `windows-latest` before squash-merge

## 5. PR Body Template
```markdown
Closes #<N>

## Summary
- <concise bullet summary>

## Specs & Docs Updated
- `openspec/specs/<capability>/spec.md` (or `N/A — no contract change`)
- `openspec/config.yaml`, `README.md`, `docs/AI_ENGINEERING_CASE_STUDY.md` (as applicable)

## Verification Evidence
- Hygiene / backend / evals replay / drift / frontend: <exact pass counts or output>
```
