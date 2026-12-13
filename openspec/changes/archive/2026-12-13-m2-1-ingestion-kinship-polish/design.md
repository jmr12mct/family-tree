# Design: Milestone 2.1 — Dogfooding Polish Wave 1 (`m2-1-ingestion-kinship-polish`)

## 1. Architectural Overview & Core Invariants

All changes preserve the **Deterministic Core, Probabilistic Edge** boundary (`AGENTS.md` §2):
- Stage 1 (`OllamaAdapter`) still emits flat `Stage1Extraction` claims with zero direct DB writes or graph rule resolution.
- Stage 2 (`compiler.py`) owns all union coalescing, child birth-order sorting, placeholder reuse, override application, invariant validation, and stateless `unionKey` stability.
- Frontend `DiffPreviewPanel.tsx` triggers zero extra LLM calls; all inline edits invoke stateless `POST /api/ingestion/recompile`.

---

## 2. Union Coalescing & Child Birth-Order Algorithm (#26)

### 2.1 Root Cause of Duplicate Unions
In Milestone 2, `_attach_parent(parent_id, child_id)` created an isolated 1-partner union per child (`[A] -> M`, `[A] -> D`) and then appended `B` as second partner without checking whether `{A, B}` already existed (either as a 0-child spouse union `[B, A]` or a sibling union `[A, B] -> [M]`). Likewise, `childIds` ignored `ExtractedClaim.birthOrderIndex` and `seniorityHint`.

### 2.2 Compatibility Rules & Merging
Two 2-partner unions $U_1, U_2$ are compatible for coalescing if and only if:
1. `len(U1.partnerIds) == 2` and `len(U2.partnerIds) == 2` and `frozenset(U1.partnerIds) == frozenset(U2.partnerIds)`.
2. **At most one** of $U_1, U_2$ existed in `existing_unions_by_id` (two separate pre-existing DB unions are never silently merged).
3. Neither `unionStatus` nor `unionType` conflicts: two values conflict only when **both** are non-`"unknown"` and unequal (so `("marriage", "unknown") + ("unknown", "active") -> ("marriage", "active")`, whereas `("marriage", "divorced")` and `("marriage", "active")` remain two separate remarriage unions).

Single-partner unions are NOT automatically merged with 2-partner unions during coalescing so half-siblings from a known single parent never silently acquire an unstated step-parent unless a claim links both partners.

When compatible `{A, B}` unions merge:
- Keep the pre-existing DB union ID if present, otherwise the earliest created union ID; retain the kept union's `partnerIds` order and any `startDate`/`endDate`/`notes`.
- Merge `unionType` and `unionStatus` using non-`"unknown"` preference.
- Deduplicate and merge `childIds`, preserving order, then apply deterministic birth-order sorting.

### 2.3 Child Birth-Order Sorting
Track `child_order_hints[child_id] = (birth_order_index, seniority_hint)` from every `parent_of` claim where `subjectRef` is parent and `objectRef` is child (keeping lowest non-null `birthOrderIndex` and non-`"unknown"` `seniorityHint`; snapshotted/restored on claim quarantine rollback).

Sort `childIds` for any union where at least one child has an explicit order cue:
- Numeric rank: `float(birthOrderIndex)` when `birthOrderIndex is not None`, else `0.5` for `"elder"`, `100.0` for `"unknown"`, `200.0` for `"younger"`, tie-broken by original insertion index.
- Set `union.birthOrderKnown = True` if any child has `birthOrderIndex is not None`, or if `len(childIds) >= 2` and any child has `seniorityHint in ("elder", "younger")`, or if `union.birthOrderKnown` was already `True`.

---

## 3. Deterministic `unionKey` & Stateless Overrides (#27, #29, #30)

### 3.1 Why `unionId` Cannot Key Inline Overrides
Newly created unions receive fresh `uuid4()` values inside each call to `compile_ingestion_proposal` (extract, stateless recompile, and atomic apply). Keying `unionOverrides` by random `unionId` would lose user edits across requests.

### 3.2 Stable `unionKey` Derivation
Track `person_origin_key[UUID] -> str` inside `_compile_internal`:
- Existing DB person: `ex:<uuid>`
- Extracted person: `tmp:<tempId>`
- Anchor speaker placeholder: `anchor_speaker`
- Bridge placeholder: `ph:<edge>:<from_origin>:<gender>:<seniority>` (with `:N` disambiguator only on rare multi-bridge collision)

For each proposed union in `working_unions`:
- If `union.id in existing_unions_by_id`: `unionKey = f"existing:{union.id}"`
- Else: base `f"new:{'+'.join(sorted(person_origin_key[pid] for pid in union.partnerIds))}"`. If multiple incompatible new unions share identical partners (e.g., remarriage extracted in one note), order them deterministically by `(unionStatus, unionType, tuple(sorted(person_origin_key[c] for c in childIds)))` and append `:1`, `:2`, etc.

### 3.3 Override Application Order
1. Apply `UserResolutions.personOverrides[tempId]` (`gender`, `isLiving` mapped `"living"->True`, `"deceased"->False`, `"unknown"->None`) BEFORE `_effective_gender_for_ref()` and `_materialize_extracted_person()` so gender edits immediately feed Stage 2 kinship term lookup and parent-bridge matching.
2. Execute claim loop + `_coalesce_compatible_unions()`.
3. Compute `unionKey` per union and apply `UserResolutions.unionOverrides[unionKey]` (`unionType`, `unionStatus`), then run `normalize_and_prune_unions()`, `canonicalize_graph()`, and `validate_graph()`.
4. Keep `DiffPreviewPanel.tsx` inline edits strictly **non-blocking** (`approveDisabled` depends only on `unresolvedAmbiguityCount > 0 || isRecompiling || isApplying`).

---

## 4. Residence vs. *Ooru* (`1B`), Conservative Union Defaults (`3A`), and Anchor Sync (`4A`)

- **Residence vs. *Ooru* (`1B`):**
  - `_STAGE1_SYSTEM_PROMPT` directs current living/residence phrases (`"lives in X"`, `"is living in X"`, `"ippo X la irukkar"`) into `isLiving=true` and `notes="Lives in X"`, leaving `nativePlace` strictly for ancestral hometown / native / birth cues (`"ooru"`, `"from X"`, `"native of X"`, `"born in X"`).
  - Affected cases in `evals/datasets/{dev,test}.json` and `evals/fixtures/recorded_stage1_responses.json` are aligned with `1B` so `evals/scorer.py` and `gemma4:e4b` live benchmarks measure prompt accuracy cleanly on locked `test.json`.
- **Conservative Union Extraction (`3A`):**
  - `ExtractedClaim` gains `unionType: UnionType = "unknown"`.
  - `_STAGE1_SYSTEM_PROMPT` sets `unionType="marriage"` for explicit marriage/spouse words (`"married"`, `"husband"`, `"wife"`, `"manaivi"`, `"kanavar"`) and `"partnership"` for `"partner"`, leaving `unionStatus="unknown"` unless explicitly stated (`"active"`, `"divorced"`, `"widowed"`), and leaving implicit parent couples without spouse/marriage words as `unknown / unknown`.
  - `DiffPreviewPanel.tsx` renders inline `Type` and `Status` selects plus a 1-click **`Set Married · Active`** shortcut button whenever either is `"unknown"`.
- **Grandparent Lexicon & Parent-Gender Quarantine (#28):**
  - Add `"paternal grandfather"`, `"maternal grandfather"`, `"paternal grandmother"`, `"maternal grandmother"` to `_RAW_REVERSE_LEXICON` in `tamil_pack.py`.
  - In `_resolve_or_create_up_bridge()`, when a person already has a 2-partner non-placeholder parent union with an `"unknown"`-gender parent that blocks `male`/`female` matching, return an actionable `WARN_CLAIM_QUARANTINED` message instructing the user to set the existing parent's gender first.
- **Canvas Anchor Auto-Sync (`4A`):**
  - In `useWorkspace.ts`, after `applyIngestion(payload)` commits cleanly and reconciles selection, set `anchorPersonId` to `payload.resolutions.anchorPersonId` **only when** `anchorPersonIdRef.current === null` and that ID exists in the updated graph.

---

## 5. Deterministic Eval Suite v2 Upgrade & Scorecard Versioning (#29, #32)

- **Balanced Tamil Genealogy Dataset Expansion (`18 -> 24` dev, `28 -> 38` test):**
  - Expanded 50/50 English and Romanized Tanglish splits (`dev-19..dev-24`, `test-29..test-38`) informed by the South Indian/Tamil genealogy audit, with legacy cases aligned to `1B` (residence in `notes` vs. *ooru* in `nativePlace`) and `3A` (conservative `unionType="marriage"` and `unionStatus="unknown"` when unstated), plus full sync of `evals/fixtures/recorded_stage1_responses.json`.
- **Non-Gating Attribute & Stage 2 Union-Shape Diagnostics:**
  - `evals/scorer.py` adds `AttributeAggregateMetrics` (`gender` crediting Stage 2 compiled gender fallback, `isLiving`, `1B` place routing penalizing residence leaks into `nativePlace`, `dates`, `aliases`, `unionMeta`, `birthOrder`) and `ExpectedStage2Checks` (`expectUnmappedTermCount`, `expectNewUnionsCount`, `expectOrderedUnionChildNames`, `expectZeroFuzzyMatches`, `expectZeroInitialConflicts`), rendered in Section 2 and Section 3 of `evals/runner.py` without changing PRD §9 `GateEvaluation`.
- **Compact Prompt Discipline for 4B Local Models:**
  - `_STAGE1_SYSTEM_PROMPT` retains the compact 4-person Example 1 and existing Rules 1–7, adds explicit verbatim non-translation and grandparent/English term coverage in Rule 5, and appends a concise trailing Rule 8 for `isLiving`, `1B` residence-vs-*ooru*, `aliases`, and `3A` union defaults so 4B extraction preserves topology accuracy alongside attribute completeness.
- **Versioned Scorecard & Offline Baseline Merging:**
  - Historical `evals/reports/m2_test_scorecard.md` remains untouched; Milestone 2.1 writes to `evals/reports/m2_1_test_scorecard.md` via `--title` and supports `--merge-json` for optional offline synthetic-only `gemini-4-hydrogen` and `claude-sonnet-5-5` baseline comparisons.
