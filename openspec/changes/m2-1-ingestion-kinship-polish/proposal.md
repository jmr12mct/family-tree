# Proposal: Milestone 2.1 — Dogfooding Polish Wave 1 (`m2-1-ingestion-kinship-polish`)

## Why

First-wave manual dogfooding of the local Milestone 2 application (starting from a child Anchor and importing parent, sibling, and grandparent notes via local `gemma4:e4b`) surfaced **5 practical usability and compiler defects**:

1. **Duplicate same-couple unions & ignored birth order (#26 / Finding #5 — P0):** Introducing a couple plus ordered children (e.g., *"My anna is Karthik and his wife name is Meena. Their eldest daughter name is Malar and the younger son name is Deepan"*) created 3 separate unions (`Meena + Karthik`, `Karthik + Meena -> Deepan`, `Karthik + Meena -> Malar`) instead of 1 merged union (`Karthik + Meena -> [Malar, Deepan]`), and dropped `birthOrderIndex` / child `seniorityHint`.
2. **Missing gender inference on `"appa"` / `"amma"` & hidden gender in Diff Preview (#27 / Finding #3 — P0):** Notes such as *"My appa Sundar and my amma's name is Revathi"* omitted `gender`, leaving parents as `"unknown"`, and `DiffPreviewPanel.tsx` provided no inline way to see or adjust proposed person `gender` before approving.
3. **Manual workarounds for Anchor-based grandparent derivation (#28 / Finding #4 — P0):** Cascade from `"unknown"` parent gender blocked paternal/maternal grandparent path matching and downgraded labels, `_RAW_REVERSE_LEXICON` lacked explicit `"paternal/maternal grandfather/grandmother"` entries, parent-gender bridge conflicts threw a confusing `"multiple parent unions"` message, and `applyIngestion()` did not auto-sync the Canvas Anchor when unset.
4. **Missing `isLiving` detection & conflation of current residence with *Ooru* (`nativePlace`) (#29 / Finding #1 — P1):** Present-tense living statements (*"They live in Kallakurichi"*, *"living in Saudi"*) left `isLiving` as `Unknown`, and current residence overwrote/populated ancestral `nativePlace` instead of `notes`. `DiffPreviewPanel.tsx` also did not display or edit `isLiving`.
5. **No `unionType` extraction or inline `Married · Active` controls (#30 / Finding #2 — P1):** Couples defaulted to `unknown / unknown` with no inline **Type** / **Status** controls or 1-click **`Set Married · Active`** shortcut in `DiffPreviewPanel.tsx`.

## What Changes

Incorporating locked owner decisions (`1B`, `2A`, `3A`, `4A`, `5A`):

- **Deterministic Compiler Union Coalescing & Child Birth Order (#26):**
  - Coalesce compatible `{A, B}` unions within a proposal and against a single compatible pre-existing union while keeping explicitly distinct historical unions (`divorced` vs. `active` remarriages) separate and never merging unlinked single-parent unions into 2-partner unions.
  - Wire `ExtractedClaim.birthOrderIndex` and child `seniorityHint` into sorted `Union.childIds` and `birthOrderKnown=true`.
- **Stage 1 Prompt, Conservative Schema & Place Boundary `1B` (#27, #29, #30):**
  - Reinforce gendered-term inference (`appa`/`father`, `amma`/`mother`, `husband`/`wife`, `son`/`daughter`, `anna`/`thambi`, `akka`/`thangai`) while keeping `"appa"`/`"amma"` backed by the deterministic lexicon and keeping unisex names without context strictly `"unknown"`.
  - Add `isLiving` extraction rules (`true` for present-tense living cues, `false` for deceased cues, `null` when unclear).
  - Route current residence (`"lives in <place>"`, `"is living in <place>"`, `"<place> la irukkar/irukkanga"`) to `notes` (`"Lives in <place>"`), reserving `nativePlace` (*Ooru*) strictly for ancestral hometown / native / birth cues (`"ooru"`, `"from"`, `"native of"`, `"born in"`). Update affected `evals/` cases/fixtures cleanly for `1B`.
  - Add `unionType` (`"marriage"` | `"partnership"` | `"unknown"`) to `ExtractedClaim` and `ProposedUnionSummary`, conservatively extracting `"marriage"` for explicit marriage/spouse cues (`"married"`, `"husband"`, `"wife"`, `"manaivi"`, `"kanavar"`) and `"partnership"` for `"partner"`, leaving unstated parent unions as `"unknown"`, and keeping `unionStatus="unknown"` unless explicitly stated (`3A`).
- **Kinship Lexicon, Bridge Guidance & Anchor Auto-Sync (#28):**
  - Add `"paternal grandfather"`, `"maternal grandfather"`, `"paternal grandmother"`, and `"maternal grandmother"` to `_RAW_REVERSE_LEXICON` in `tamil_pack.py`.
  - Emit a clear parent-gender quarantine guidance message when bridging paternal/maternal ancestors across an existing `gender="unknown"` parent.
  - Auto-set Canvas Anchor in `useWorkspace.ts` on successful `applyIngestion()` only if no Canvas Anchor is currently active (`4A`).
- **Stateless Diff Preview Inline Controls (`2A`) & Stable `unionKey` (#27, #29, #30):**
  - Add deterministic `unionKey` and `birthOrderKnown` to `ProposedUnionSummary`, `isLiving` to `ProposedPersonSummary`, and `personOverrides` (by `tempId`) + `unionOverrides` (by `unionKey`) to `UserResolutions`.
  - Render non-blocking inline `Gender` and `Living / Deceased / Unknown` selects on proposed people, and inline `Type` / `Status` selects + 1-click **`Set Married · Active`** shortcut on proposed unions in `DiffPreviewPanel.tsx` via stateless `/api/ingestion/recompile` (zero extra LLM calls).
- **Eval Suite v2 Upgrade, Tamil Genealogy Expansion & M2.1 Scorecard (#29, #32):**
  - Expand `evals/datasets/dev.json` (`18 -> 24`, 12 EN / 12 TA) and `evals/datasets/test.json` (`28 -> 38`, 19 EN / 19 TA) with Tamil genealogy audit scenarios (`1B` residence vs. *ooru*, spouse-side in-laws, unmapped multi-affinals, ambiguous English kinship terms, cross-cousin and uncle–niece unions, historical two-wife unions, multi-letter patronymic initials, birth-ordered children, and parent-gender quarantine), align legacy cases with `1B` and `3A`, and sync `evals/fixtures/recorded_stage1_responses.json`.
  - Upgrade `evals/scorer.py` and `evals/runner.py` with non-gating Section 3 Attribute & Metadata Accuracy diagnostics (`gender`, `isLiving`, `1B` place routing, `dates`, `aliases`, `unionMeta`, `birthOrder`) and Section 2 Stage 2 unmapped-term / union-shape / zero-guard checks while keeping PRD §9 release gates unchanged.
  - Tune/verify the compact Stage 1 prompt on `dev.json` (`24` cases), run locked `evals/datasets/test.json` (`38` cases) with local `gemma4:e4b` (and optional offline synthetic-only `gemini-4-hydrogen` and `claude-sonnet-5-5` baselines via `--merge-json`), confirm all PRD §9 gates pass (`100%` valid JSON, `>= 0.75` EN F1, `>= 0.65` Tanglish F1, `<= 5%` hallucinations, `0` no-op hallucinations), and write a fresh versioned `evals/reports/m2_1_test_scorecard.md` while keeping historical `evals/reports/m2_test_scorecard.md` immutable.

## Out of Scope / Deferred

- **Wave 2 Spouse-Side Dogfooding:** Any newly discovered defects from future spouse-side or inter-generational collateral testing (e.g., mother as father's sister's daughter) will be captured separately in Wave 2 after Wave 1 is verified.
- **`maami` Regional Spouse-Side Lexicon Extension:** Kept unchanged (`mothers_brothers_wife`, `fathers_sister`) for Wave 1; any regional spouse-side extension is deferred to Wave 2 pending owner confirmation.
- **Dedicated `currentLocation` Schema Field (v3):** Keeping `schemaVersion=1` by storing current residence in `notes` (`1B`).
- **Open-ended chat UI, cloud LLM live runtime, or `qwen3.5:9b`.**

## Impact

- **Backend:** `backend/src/familytree/kinship/tamil_pack.py`, `backend/src/familytree/ingestion/{schemas.py,compiler.py}`, `backend/openapi.json`, and tests.
- **Frontend:** `frontend/src/api/{schema.d.ts,client.ts}`, `frontend/src/components/ingestion/{NoteImportModal.tsx,DiffPreviewPanel.tsx}`, `frontend/src/state/useWorkspace.ts`, `frontend/src/App.css`, and Vitest specs.
- **Evals:** `evals/scorer.py`, `evals/runner.py`, `evals/tests/test_eval_pipeline.py`, `evals/datasets/{dev,test}.json`, `evals/fixtures/recorded_stage1_responses.json`, and `evals/reports/m2_1_test_scorecard.md` (preserving immutable `evals/reports/m2_test_scorecard.md`).
- **Tracking:** GitHub Milestone #3 (`Milestone 2.1`), Issues `#26`, `#27`, `#28`, `#29`, `#30`, `#32` on GitHub Project #1.
