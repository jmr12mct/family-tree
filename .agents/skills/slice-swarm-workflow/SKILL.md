---
name: slice-swarm-workflow
description: FamilyTree's established Plan + Grill → 5-role Swarm delivery pattern for feature, behavior, API, layout, kinship, AI, and eval slices. Use when kicking off, planning, implementing, verifying, or closing out a release slice.
---

# Slice Swarm Delivery Workflow

Standard end-to-end delivery pattern for FamilyTree slices (dogfooded in `v2.2.0` Slice 1): **Plan + Grill** first, then execute with a **5-role Swarm** backed by independent spec verification, live runtime proof, and Tamil family-historian review.

---

## Stage 1 — Plan & Grill (`/plan` + `/grill-me`)

1. **Pre-Flight Gate:** Follow [sdlc-change-control](../sdlc-change-control/SKILL.md) — confirm a tracked GitHub Issue exists before editing files.
2. **Step 0 Read-Only Codebase Audit:** Inspect the actual files touched by the slice before asking questions so no existing logic is duplicated. Read `tamil-genealogy-review/SKILL.md` whenever touching kinship, prompts, layout, or user-facing UX.
3. **Grill Owner Decisions:** Ask concise multiple-choice questions to lock PR boundaries, API field shapes, state/timeout rules, UI behavior, and runtime constraints.
4. **Lock Plan & Proof Checklist:** Output the implementation plan, OpenSpec proposal outline, and concrete **Prove It Works** checklist (isolated temp DB only — never `data/personal/personal.db`). Stop for owner approval before editing code or launching `/swarm`.

---

## Stage 2 — 5-Role Swarm Execution (`/swarm`)

After the owner approves Stage 1, use the `swarm` tool (load `swarm_pane` first, set a concise swarm title, and write `.system_generated/swarm/plan.json`).

### Phase 0 — Coordinator Shared-Contract Commit (Do First)
- Branch from up-to-date `main` (`feat/<slug>` or `fix/<slug>`). Never commit to `main`.
- Scaffold and validate the OpenSpec change (`openspec new change "<slug>"`).
- Commit any shared API/schema contract changes (and regenerated `backend/openapi.json` + `frontend/src/api/schema.d.ts`) **before** spawning `workspace:"share"` workers so parallel branches never hit contract merge conflicts.

### Phase 1 — Parallel Implementers (`workspace:"share"`)
Split by non-overlapping file ownership (e.g., `backend-dev` and `frontend-dev`):
- Implement strictly per the approved OpenSpec and plan.
- Run stack-local lint, typecheck, and tests inside the share workspace.
- Commit to the share branch (never `main`) and report commit SHA, worktree path, changed files, and exact test counts to `@coordinator`.

### Phase 2 — Merge, Drift Check & Benchmarks
- Merge worker commits onto the feature branch (`git merge --no-ff`).
- Run `npm ci` in root `frontend/` whenever `package-lock.json` changed.
- Re-run canonical codegen and verify zero drift (`git diff --exit-code backend/openapi.json frontend/src/api/schema.d.ts frontend/src/demo/kinship.json`).
- Run any required local Ollama/eval benchmarks **before** launching `prover` so GPU VRAM does not contend.

### Phase 3 — 3 Independent Gates in Parallel (`workspace:"inherit"`)
| Role | Mode | Skill / Contract | Exit Gate |
|---|---|---|---|
| `spec-verifier` | Read-only | [verify-and-prove](../verify-and-prove/SKILL.md) §1 | Requirement matrix (`file:line`), proven triggers, `VERDICT: PASS` |
| `prover` | Live runtime | [verify-and-prove](../verify-and-prove/SKILL.md) §2 | Real app + temp DB + repeatability + screenshots + negative/Demo Mode proofs, `VERDICT: PASS` |
| `tamil-reviewer` | Read-only | [tamil-genealogy-review](../tamil-genealogy-review/SKILL.md) | Full kinship/topology matrix (or UX/plain-English lens on runtime/security slices), `VERDICT: PASS` |

### Phase 4 — Fix, Re-Verify, Sync & Closeout
1. Fix every `FAIL` (and high-value UX polish) in one clean batch; re-run affected gate(s) until **all 3 return `VERDICT: PASS`**.
2. Sync affected `openspec/specs/`, `.env.example`, `README.md`, and `docs/AI_ENGINEERING_CASE_STUDY.md` in the same PR.
3. Archive the OpenSpec change (`openspec/changes/archive/YYYY-MM-DD-<slug>/`) and confirm `openspec validate --specs` passes.
4. **Track every deferred finding:** Before closing out the slice, log every unfixed defect, live eval gap, or polish quirk surfaced during implementation, benchmarks, or Phase 3 gates in GitHub Issues (comment on the owning slice issue if it fits an existing Exit Gate, or open a new Backlog issue if the active milestone is scope-frozen). Never leave a fixable finding only in chat.
5. Run the full Pre-PR Verification Checklist in [sdlc-change-control](../sdlc-change-control/SKILL.md) §4.
6. Stop all temporary daemons/servers, confirm clean temp-dir cleanup, and **kill swarm workers only after all edits are merged**.
7. Present the full live Prove-It-Works table (including real local-Ollama proof on any AI/ingestion/observability slice) and clickable `file://` screenshot links, then push branch and open the PR only with owner confirmation (follow `sdlc-change-control` §5 PR template).

---

## Windows Operational Notes
- **PowerShell 5.1:** Never use `&&` or `||`; use `;` and check `$LASTEXITCODE`.
- **Windows App Control (`os error 4551`):** If `uv run pyright` fails to launch `pyright.exe`, run `uv run --offline python -m pyright`.
- **Sandbox boundaries:** On Windows, git branch/commit/push, `npm install`/`npm ci`, and local servers reached by Chrome or Ollama need `BypassSandbox: true`; keep tests, lints, builds, and hygiene checks sandboxed.
- **Temporary local Ollama for benchmarks/proof:** The "never auto-spawns `ollama serve`" invariant applies strictly to application code (`backend/` and `scripts/run_local.py`). Agents running live eval benchmarks or `prover` checks SHOULD start a temporary `ollama serve` daemon (`BypassSandbox: true`) when needed and stop it cleanly before finishing.
- **Swarm screenshot tool:** Swarm workers lack `invoke_subagent` (`browser`); instruct `prover` to capture CDP screenshots via headless Chrome + Node 24.

---

## Reusable Kickoff Prompts

**Turn 1 (Plan & Grill):**
```text
/plan /grill-me Start v2.2.0 Slice <N> (#<issues>) using slice-swarm-workflow.
```

**Turn 2 (Execute Swarm after plan sign-off):**
```text
/swarm Execute the approved Slice <N> plan using slice-swarm-workflow.
```
