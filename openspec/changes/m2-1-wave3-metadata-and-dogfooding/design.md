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

## 2. Ollama `0.40.23` Drift & Prompt-Expansion Ablation (Issue `#54`)
- **Runtime Drift Found:** Local `ollama.exe` auto-updated on `2026-12-16` to `0.40.23`, switching `gemma4:e4b` to `llama-server.exe` (`--no-jinja --chat-template chatml` + `--spec-type draft-mtp --spec-draft-n-max 3`). On the exact unchanged Wave 2 prompt, `gemma4:e4b` hallucinations rose from `2.0% (2/102)` to `8.4% (9/107)` (concentrated on `test-38`), while `isLiving` (`97.9%`) and `placeRouting` (`91.5%`) improved.
- **Draft Tweak Reverted:** Testing `options.draft_num_predict=0` stripped `--spec-type draft-mtp` and flipped `dev.json` (`5.48% -> 4.17%`), but on `test.json` tripled latency (`1.3 s -> 3.7 s`) and still produced `7.5% (8/106)` hallucinations. Reverted `ollama_adapter.py` to exact Wave 2 controls and logged Issue `#54` for follow-up investigation.
- **8 GB VRAM Flags Kept:** Omitting `OLLAMA_KV_CACHE_TYPE=q8_0` triggered transient CUDA initialization crashes on reload (`dev-01..03`), so `README.md` §5's `q8_0` + `flash_attn=1` + `max_loaded_models=1` daemon flags remain unchanged.
- **Prompt Retained:** Expanding `_STAGE1_SYSTEM_PROMPT` by `+825` tokens (`5` examples) was reverted to keep the compact 3-example Wave 2 baseline intact with zero post-test tuning.

## 3. Dual Tamil Genealogy Expert Gates
- **Gate A (Metadata Tuning):** `@tamil-genealogy-reviewer` audited every single-gender (`158` keys: `80` male / `78` female) vs. neutral (`cousin`) term classification in `REVERSE_KINSHIP_LEXICON` and signed off `GATE A APPROVED`.
- **Gate B (50-Person Dogfooding):** `@tamil-genealogy-reviewer` audited all 50 fictional people, 16 unions, 4 generations, seniority, placeholder, remarriage, cross-cousin & uncle–niece diamonds, and 26 expected reciprocal `ta-IN` labels and signed off `GATE B APPROVED`.
- Ambiguous regional Tamil customs are escalated to the owner rather than guessed.

## 4. Isolated 3-Model Eval Execution
- Load cloud baseline API keys exclusively via `uv run --env-file ../.env` inside the main repo `evals/` directory (avoiding Windows MAX_PATH inside deep worktree `.venv`s and never reading/printing `.env`).
- Run `gemma4:e4b` (local loopback Ollama), `gemini-4-hydrogen` (`--mode gemini`), and `claude-sonnet-5-5` (`--mode claude`) strictly against synthetic `evals/datasets/test.json`.
- Merge JSON outputs via `runner.py --merge-json ... --report-out reports/m2_1_wave3_test_scorecard.md`.

## 5. Disposable Temp-DB Dogfooding
- Launch `python scripts/run_local.py --no-build --db <scratch>/dogfood_50p.db --port 8010` with `FAMILYTREE_LOG_DIR=<scratch>/dogfood_logs` so `data/personal/personal.db` stays untouched.
- Exercise live UI via browser subagent; audit JSONL telemetry files for counters only (zero PII).
## 6. Dogfooding Bug Fixes (`#55` & `#56`)
- **Parity-Safe Kinship Tie-Breaking (`#55`):** Added `_CANONICAL_MULTI_HOP_SHAPES` (12 canonical 2- and 3-hop shapes) and `_hop_shape_rank()` in `backend/src/familytree/kinship/path_solver.py`, applied identically in `_path_sort_key()` and `solve_primary_paths_from_ego()` (Phase 1 & Phase 2). Guarantees `solve_primary_paths_from_ego(graph, ego)[target] == solve_kinship_paths(graph, ego, target)[0]`, lifting `Maama Magan / மாமா மகன்` above stepped half-sibling fallbacks (`B. Karthik -> E. Harish`) and improving 8 demo preset labels in `frontend/src/demo/kinship.json` (`Maama / மாமா`, `Athai / அத்தை`).
- **Skipped-Term Placeholder Pruning (`#56`):** In `backend/src/familytree/ingestion/compiler.py`, any unlinked `isPlaceholderHint=true` node whose referencing `kinship_term` claims are ALL in `skipped_set` is added to `skipped_placeholder_ids`, skipping dependent non-kinship claims so spurious placeholders (e.g., `"Anchor's Chithi"`) and their unions are not materialized while keeping the ambiguity card visible/reversible and preserving explicitly linked placeholders.

