# Proposal: Milestone 2.1 Wave 3 — Tamil Genealogy Review Gate, `gemma4:e4b` Metadata Tuning & 50-Person Dogfooding

- **Milestone:** #5 (`Milestone 2.1 Wave 3: CI Node 24, Metadata Tuning & 50-Person Dogfooding`)
- **GitHub Issues:** #52 (`feat(ingestion/evals)`), #53 (`test(qa)`)
- **Parent Spec / PRD:** `docs/PRD.md` §9 (Manual 50-person dogfooding + Stage 1/2 evaluation gates)

## Why
1. **Early Domain Catching:** Changes to Tamil kinship logic, extraction prompts, evals, and synthetic Tamil test trees should pass a structured Tamil Genealogy Expert review against the Tamil relationship matrix before implementation or test runs execute.
2. **Deterministic Metadata Accuracy (`gemma4:e4b`):** While Wave 2 passed every PRD §9 release gate (`100.0%` valid JSON, `0.971` EN Claim F1, `0.971` Tanglish Claim F1, `2.0%` hallucinations), non-gating Stage 1 metadata diagnostics lagged on `gender` (`73.6%`), `aliases` (`0/2`), `isLiving` (`85.1%`), `1B place routing` (`85.1%`), and `dates` (`81.0%`). Single-gender kinship terms (e.g., `maama`, `chithi`, `thatha`, `paati`, `marumagan`, `marumagal`) are deterministically gendered even when branch side is ambiguous, so code — not the LLM — should fill `"unknown"` safely.
3. **End-to-End 50-Person Dogfooding (`docs/PRD.md` §9):** Confirm a ~50-person, 4-generation synthetic Tamil family tree can be built live in `< 30 minutes` on a disposable SQLite DB using manual Quick Actions, Inspector edits, live `gemma4:e4b` note imports, Undo, Search, `en-generic` ↔ `ta-IN` badges/Relationship Finder, and JSON Export/Import round-trip.

## What Changes
- **Governance (`AGENTS.md` + `.agents/skills/tamil-genealogy-review/SKILL.md`):** Add one concise lasting rule in `AGENTS.md` and expand the skill checklist with pre-execution relationship-matrix/reciprocity checks and synthetic Tamil naming clarification.
- **Ingestion Deterministic Gender Inference (`backend/src/familytree/ingestion/schemas.py`):** Add `_infer_unambiguous_term_genders()` inside `Stage1Extraction._validate_refs()`, using `lookup_relation_term()` on full lexicon candidates (no narrowing) and non-mutating `model_copy(update=...)`. Leave neutral (`cousin`), unmapped (`sammandhi`), conflicting, and unisex-name-only entries `"unknown"`. Preserve Stage 2 `PersonInlineOverride` precedence.
- **Stage 1 Prompt Metadata Tuning (`_STAGE1_SYSTEM_PROMPT`):** Tune strictly on `evals/datasets/dev.json` across `gender`, `aliases`, `isLiving`, residence vs. ancestral *ooru*, and `dates`/`birthCirca`, preserving all existing test-asserted prompt substrings.
- **Wave 3 3-Model Held-Out Scorecard (`evals/reports/m2_1_wave3_test_scorecard.md`):** After Gate A Tamil Genealogy Expert sign-off, run one final 3-model evaluation (`gemma4:e4b`, `gemini-4-hydrogen`, `claude-sonnet-5-5`) on unmodified frozen `evals/datasets/test.json` (SHA-256 `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`).
- **50-Person Live Dogfooding (`test(qa)`):** After Gate B Tamil Genealogy Expert sign-off on the blueprint and expected `ta-IN` matrix, execute live browser build against `<scratch>/dogfood_50p.db`, log findings on Project #1, fix functional bugs with automated regression tests, and leave optional UX polish ideas as open backlog Issues.

## Non-Regression Gates (vs. Wave 2 `gemma4:e4b`)
- Post-retry Valid JSON: `= 100.0% (38/38)`
- EN Claim F1: `>= 0.971`
- Tanglish Claim F1: `>= 0.971`
- Hallucinated-Edge Rate: `<= 2.0% (<= 2/102)`
- No-Op Hallucinations: `= 0`
- Historical scorecards (`m2_test_scorecard.md`, `m2_1_test_scorecard.md`, `m2_1_wave2_test_scorecard.md`) and `evals/datasets/test.json` remain untouched.

## Out of Scope
- GitHub Issue `#51` (`vitest` Dependabot alerts) — tracked separately.
- v3 Roadmap items.
- Personal workspace database (`data/personal/personal.db`).
