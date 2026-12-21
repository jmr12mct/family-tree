# Design: Milestone 2.1 Wave 3

## 1. Deterministic Single-Gender Inference (`Stage1Extraction`)
- **Location:** `backend/src/familytree/ingestion/schemas.py`, invoked inside `Stage1Extraction._validate_refs()` immediately after `self._deduplicate_redundant_claims()`.
- **Algorithm:**
  1. Scan `self.claims` where `claimKind == "kinship_term"`, `relationTerm` is non-empty, and `subjectRef != "ANCHOR"`.
  2. Call `lookup_relation_term(claim.relationTerm)` with no side/seniority/gender narrowing so every candidate in `REVERSE_KINSHIP_LEXICON` must agree.
  3. Compute `genders = {c.targetGender for c in candidates}`. Only when `len(genders) == 1` and that value is `"male"` or `"female"`, record it in `inferred_by_tid[claim.subjectRef]`.
  4. Rebuild `self.people` immutably with `person.model_copy(update={"gender": inferred_gender})` only when `person.gender == "unknown"` and `len(inferred_by_tid[person.tempId]) == 1`.
- **Invariants:**
  - Never mutates caller `ExtractedPerson` instances in place.
  - Conflicting inferences on one `tempId` leave `gender="unknown"`.
  - Neutral (`cousin`), unmapped (`sammandhi`), and name-only entries (`Mani`, `Selvam`, `Priya`) remain `"unknown"`.
  - Explicit `PersonInlineOverride(gender=...)` in Stage 2 runs later and still overrides cleanly.

## 2. Stage 1 Prompt Tuning (`dev.json` Only)
- Measure `gemma4:e4b` baseline on `evals/datasets/dev.json`.
- Refine `_STAGE1_SYSTEM_PROMPT` strictly from `dev.json` misses across: `gender`, `aliases`, `isLiving`, `1B place routing`, and `dates`/`birthCirca`.
- Preserve test-asserted substrings (`<USER_NOTE>`, `gender to "unknown"`, `Mani`, `Selvam`, `isPlaceholderHint=true`, `athai magal`, `athai magan`, `maama magal`, `maama magan`, `copy relationTerm VERBATIM`).
- Never inspect or tune on `evals/datasets/test.json`.

## 3. Dual Tamil Genealogy Expert Gates
- **Gate A (Metadata Tuning):** `@tamil-genealogy-reviewer` audits every single-gender vs. neutral term classification, the `_STAGE1_SYSTEM_PROMPT` diff, and before/after `dev.json` metrics before any held-out `test.json` run executes.
- **Gate B (50-Person Dogfooding):** `@tamil-genealogy-reviewer` audits all ~50 fictional people, generations, unions, seniority, placeholders, remarriage, cross-cousin & uncle–niece diamonds, and >= 12 expected reciprocal `ta-IN` labels before launching the live browser build.
- Ambiguous regional Tamil customs are escalated to the owner rather than guessed.

## 4. Isolated 3-Model Eval Execution
- Load cloud baseline API keys exclusively via `uv run --env-file ../.env` inside `evals/` (never reading/printing `.env`).
- Run `gemma4:e4b` (local loopback Ollama), `gemini-4-hydrogen` (`--mode gemini`), and `claude-sonnet-5-5` (`--mode claude`) strictly against synthetic `evals/datasets/test.json`.
- Merge JSON outputs via `runner.py --merge-json ... --report-out reports/m2_1_wave3_test_scorecard.md --fail-on-gates`.

## 5. Disposable Temp-DB Dogfooding
- Launch `python scripts/run_local.py --rebuild --db <scratch>/dogfood_50p.db --port 8010` with `FAMILYTREE_LOG_DIR=<scratch>/dogfood_logs` so `data/personal/personal.db` stays untouched.
- Exercise live UI via browser subagent; audit JSONL telemetry files for counters only (zero PII).
- Log findings on Project #1; fix functional bugs with automated regression tests in PR 2; keep optional UX polish ideas open as backlog Issues.
