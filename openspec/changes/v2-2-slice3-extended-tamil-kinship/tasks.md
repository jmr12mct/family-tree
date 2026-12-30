# Tasks: v2.2.0 Slice 3 — Extended Tamil Kinship (`#65`)

## Phase 0 — Setup
- [x] Branch `feat/v2-2-slice3-extended-tamil-kinship` from up-to-date `main`
- [x] Scaffold and validate OpenSpec change `v2-2-slice3-extended-tamil-kinship`

## Phase 1 — Backend Implementation (`backend-dev`)
- [ ] Add `parentVsTargetSeniority: Seniority = "unknown"` to `KinshipPath` in `backend/src/familytree/models.py`
- [ ] Update `backend/src/familytree/kinship/path_solver.py` (Rule 7 `spouse -> spouse`, 5 canonical shapes, 4-tier sort, bounded `max_affinal_hops=2`/`max_two_affinal_hops=3`, Phase 3 Tier 4 parity, `parentVsTargetSeniority`)
- [ ] Update `backend/src/familytree/kinship/tamil_pack.py` (`Sagalai`/`Orappadi` with strict binary ego gender, `Kollu` 3-gen labels + neutral fallbacks, 4-hop parallel classificatory aunts/uncles + locked reverse labels, `REVERSE_KINSHIP_LEXICON` aliases)
- [ ] Update backend tests (`test_kinship_solver.py`, `test_tamil_pack.py`, `test_kinship_api.py`, `test_ingestion_compiler.py`, `test_demo_fixtures.py`)
- [ ] Regenerate `frontend/src/demo/kinship.json` (`< 500 KB`) and verify backend ruff/pyright/pytest green

## Phase 2 — Merge, Frontend Demo Tests & Evals Gate
- [ ] Merge `backend-dev` and verify zero OpenAPI/TS/Demo Kinship drift
- [ ] Update `frontend/src/demo/__tests__/demo.test.tsx` (`frontend-dev`) for `Kollu`, `Orappadi`, `spouse -> spouse` suppression, 4-hop `Athai`/`Periyappa` + reverse, and non-match `Wife's Brother's Wife`
- [ ] Run `frontend/` typecheck, lint, test, build
- [ ] Run `evals/` ruff, pyright, pytest, and replay gate `--fail-on-gates`

## Phase 3 — Independent Verification Gates
- [ ] `spec-verifier`: `VERDICT: PASS`
- [ ] `prover`: live temp DB + headless Chrome CDP screenshots + Demo Mode 0 `/api/` calls + cleanup, `VERDICT: PASS`
- [ ] `tamil-reviewer`: full Tamil relationship matrix & reciprocity + UX review, `VERDICT: PASS`

## Phase 4 — Doc-Sync, Archive & Pre-PR Gate
- [ ] Amend `US-201` in `docs/PRD.md`, sync `openspec/specs/kinship-and-tamil-pack/spec.md`, update `README.md` (and `docs/AI_ENGINEERING_CASE_STUDY.md` if applicable)
- [ ] Archive OpenSpec change to `openspec/changes/archive/2026-12-30-v2-2-slice3-extended-tamil-kinship/` and run `openspec validate --specs`
- [ ] Pass full Pre-PR checklist (`sdlc-change-control` §4)
- [ ] Confirm with owner before pushing branch and opening PR (`Closes #65`)
