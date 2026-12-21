# Proposal: Milestone 2.1 Wave 3 — Tamil Genealogy Review Gate, Deterministic Gender Inference & 50-Person Dogfooding

- **Milestone:** #5 (`Milestone 2.1 Wave 3: CI Node 24, Metadata Tuning & 50-Person Dogfooding`)
- **GitHub Issues:** #52 (`feat(ingestion/evals)`), #53 (`test(qa)`), #55 (`bug(kinship)`), #56 (`bug(ingestion)`)
- **Follow-Up / Backlog Issues (outside Milestone #5):** #54 (Ollama `0.40.23` `llama-server` drift), #57 (Fit-to-screen zoom floor), #58 (`Link Existing Child` in Union Editor), #59 (Relationship Finder `<select>` option text & AI preview duplicate names)
- **Parent Spec / PRD:** `docs/PRD.md` §9 (Manual 50-person dogfooding + Stage 1/2 evaluation gates)

## Why
1. **Early Domain Catching:** Changes to Tamil kinship logic, extraction prompts, evals, and synthetic Tamil test trees should pass a structured Tamil Genealogy Expert review against the Tamil relationship matrix before implementation or test runs execute.
2. **Deterministic Metadata Accuracy:** Single-gender kinship terms (e.g., `maama`, `chithi`, `thatha`, `paati`, `marumagan`, `marumagal`) are deterministically gendered even when branch side is ambiguous, so code — not the LLM — should fill `"unknown"` safely.
3. **End-to-End 50-Person Dogfooding (`docs/PRD.md` §9):** Confirm a ~50-person, 4-generation synthetic Tamil family tree can be built live in `< 30 minutes` on a disposable SQLite DB using manual Quick Actions, Inspector edits, live `gemma4:e4b` note imports, Undo, Search, `en-generic` ↔ `ta-IN` badges/Relationship Finder, and JSON Export/Import round-trip.

## What Changes
- **Governance (`AGENTS.md` + `.agents/skills/tamil-genealogy-review/SKILL.md`):** Add one concise lasting rule in `AGENTS.md` and expand the skill checklist with pre-execution relationship-matrix/reciprocity checks and synthetic Tamil naming clarification.
- **Ingestion Deterministic Gender Inference (`backend/src/familytree/ingestion/schemas.py`):** Add `_infer_unambiguous_term_genders()` inside `Stage1Extraction._validate_refs()`, using `lookup_relation_term()` on full lexicon candidates (no narrowing) and non-mutating `model_copy(update=...)`. Leave neutral (`cousin`), unmapped (`sammandhi`), conflicting, and unisex-name-only entries `"unknown"`. Preserve Stage 2 `PersonInlineOverride` precedence. Lifted Gender accuracy on `gemma4:e4b` (`73.6% -> 81.3%`) and `claude-sonnet-5-5` (`92.3% -> 95.6%`) with zero extra prompt tokens.
- **Stage 1 Prompt Retained at Wave 2 Baseline:** Expanding `_STAGE1_SYSTEM_PROMPT` by `+825` tokens (`5` examples) was reverted to keep the compact 3-example Wave 2 prompt unchanged with zero post-test tuning.
- **Wave 3 3-Model Held-Out Scorecard (`evals/reports/m2_1_wave3_test_scorecard.md`):** Recorded honestly on unmodified frozen `evals/datasets/test.json` (SHA-256 `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`). Documents Ollama `0.40.23` (`2026-12-16` `llama-server.exe` runner change) hallucination drift on `gemma4:e4b` (`2.0% -> 8.4%`, tracked in Issue `#54`), while both frontier baselines stayed at `0.0%` hallucinations (`1.000` EN / `0.981` Tanglish F1).
- **50-Person Live Dogfooding (`test(qa)`, `#53`):** Gate B-approved 50-person, 16-union, 4-generation synthetic Tamil tree completed live in `22m 26s` on `<scratch>/dogfood_50p.db` (`0` card overlaps, `0` generation violations, `0` console errors, PII-free telemetry, `data/personal/personal.db` untouched). Fixed both functional bugs found (`#55` canonical-shape kinship tie-breaking with Canvas/Finder parity, `#56` pruning skipped-term placeholder nodes in Stage 2 compiler) with regression tests; logged UX polish ideas (`#57–#59`) as open backlog Issues.

## Out of Scope
- GitHub Issue `#51` (`vitest` Dependabot alerts) and Issue `#54` (Ollama `0.40.23` `llama-server` drift) — tracked separately.
- v3 Roadmap items.
- Personal workspace database (`data/personal/personal.db`).
