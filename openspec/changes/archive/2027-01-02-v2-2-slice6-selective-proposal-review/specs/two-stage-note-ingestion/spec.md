## ADDED Requirements

### Requirement: Selective Proposal Review, Dependency Cascading, and Source Citations
The ingestion review contract and Diff Preview UI SHALL allow users to selectively include or exclude individual proposed people (`UserResolutions.skippedPersonTempIds`) and individual proposed relationships (`UserResolutions.skippedClaimIds`) prior to apply, deterministically cascading person exclusions to dependent claims and orphaned intermediate placeholders without creating floating orphan people, displaying optional verbatim `sourceQuote` citations inline as plain text, and supporting 1-click Undo after partial batch apply.

#### Scenario: Uncheck a person and cascade to dependent claims and ambiguity blocking
- **WHEN** a user unchecks a proposed person (`skippedPersonTempIds` contains their `tempId`)
- **THEN** Stage 2 MUST treat all claims referencing that person as skipped, omit fuzzy matches / initial conflicts / field overwrites / quarantine warnings for them, mark affected ambiguous claims `isSkipped=true, resolved=true` without counting them as unresolved, and the UI MUST auto-uncheck and disable dependent relationship checkboxes (and the person's `Link to Existing Person` selector) with a plain-English reason while preserving prior per-claim and link selections if the person is re-checked

#### Scenario: Prune orphaned intermediate placeholder bridge when downstream claims are skipped
- **WHEN** an unlinked `isPlaceholderHint=true` bridge person (e.g., `"Anchor's Chithi"` in `"my chithi's husband Ramesh"`) has both bridge `kinship_term` claim(s) and downstream claim(s), and all downstream claims are skipped (directly or via unchecking `"Ramesh"`)
- **THEN** Stage 2 MUST cascade the skip to the bridge claim(s), omit the placeholder from the materialized proposal, and unblock any ambiguity on the bridge term, while leaving unlinked placeholders with zero downstream claims (e.g., `"My chithi visited"`) and explicitly linked placeholders untouched

#### Scenario: Cascade skipped unlinked bridge placeholder to all downstream claims
- **WHEN** an unlinked `isPlaceholderHint=true` bridge person has all of its bridge `kinship_term` claims skipped (`subjectRef == ext.tempId`)
- **THEN** Stage 2 MUST cascade the skip to all downstream claims referencing that placeholder (both `direct` and `kinship_term` claims, including multi-hop chains via fixed-point iteration), matching `selectionHelpers.ts`, while leaving explicitly linked placeholders (`tempId` in `entityLinks`) unaffected

#### Scenario: Exclude claimed people whose links are all skipped without floating orphans
- **WHEN** a proposed person has one or more claims in `extraction.claims` and all of those claims are skipped by the user (or quarantined by safety checks)
- **THEN** Stage 2 MUST NOT materialize an unlinked orphan person card, and the UI MUST show plain-English status text on that person's row (`"Not added because all links are skipped"` or `"Not added (relationship skipped by safety check)"`); standalone people with zero claims in `extraction.claims` remain directly toggleable via their checkbox (including suppressing materialization when also listed in `entityLinks`)

#### Scenario: Render plain-text inline source quotes and dynamic Apply Selected button
- **WHEN** a proposal contains claims with non-empty `sourceQuote` values and/or partial exclusions
- **THEN** the UI MUST render `sourceQuote` strictly as escaped plain text (never raw HTML) on Proposed Relationships rows, Ambiguity cards, and Quarantined claim cards, switch the primary action label from `"Approve All"` to `"Apply Selected"` whenever `skippedPersonTempIds` or `skippedClaimIds` is non-empty, and disable Apply with `"Select at least one person or relationship to apply, or click Reject All."` when zero material changes remain

#### Scenario: Partial batch apply commits one atomic undoable snapshot
- **WHEN** the user applies a partial selection via `"Apply Selected"` and then triggers 1-click Undo
- **THEN** `POST /api/ingestion/apply` MUST commit only the selected changes in one `"ingestion_apply"` snapshot, and `POST /api/graph/undo` MUST restore the exact prior snapshot and emit `undone_after_apply` telemetry carrying the matching `requestId` and `promptVersion`

## MODIFIED Requirements

### Requirement: Stateless Re-Compilation and Single-Snapshot Atomic Apply
The backend SHALL expose stateless `POST /api/ingestion/recompile` (zero LLM calls), `POST /api/ingestion/apply` (verifying `baseSnapshotId == head` else `409 ERR_STALE_SNAPSHOT`, blocking unresolved ambiguities with `422 ERR_UNRESOLVED_AMBIGUITIES`, rejecting zero-change applies with `422 ERR_VALIDATION_FAILED`, and committing 1 atomic `"ingestion_apply"` snapshot), and `POST /api/ingestion/reject`, preserving `skippedPersonTempIds`, `skippedClaimIds`, `personOverrides` (by `tempId`), and `unionOverrides` (by `unionKey`) identically across re-compile and apply.

#### Scenario: Re-wire chained claim instantaneously without re-prompting Ollama
- **WHEN** the user selects `"Mother's younger sister"` or links the `"chithi"` placeholder to an existing aunt and triggers `POST /api/ingestion/recompile`
- **THEN** the compiler MUST re-wire `"Ramesh"` to that aunt deterministically in milliseconds with zero LLM calls

#### Scenario: Apply confirmed proposal in one undoable snapshot and detect staleness
- **WHEN** `POST /api/ingestion/apply` runs with matching `baseSnapshotId`, resolved ambiguities, non-zero material changes, and optional inline `personOverrides` / `unionOverrides`, or with an outdated `baseSnapshotId`
- **THEN** matching `baseSnapshotId` MUST commit 1 atomic snapshot preserving all overrides (undoable in 1 click), while stale `baseSnapshotId` MUST reject with `409 ERR_STALE_SNAPSHOT`

#### Scenario: Reject zero-change apply without committing snapshots or approved telemetry
- **WHEN** `POST /api/ingestion/apply` runs with matching `baseSnapshotId` and zero unresolved ambiguities, but zero material changes remain (`newPeopleCount + updatedPeopleCount + reusedPlaceholderCount + newUnionsCount + updatedUnionsCount == 0`)
- **THEN** the backend MUST return HTTP `422 ERR_VALIDATION_FAILED` (`"Select at least one person or relationship to apply, or reject the proposal."`) without committing a snapshot or logging an `approved` telemetry outcome

### Requirement: Advisory `patternKey`, Optional `sourceQuote`, and Lexicon Pre-Scan Grounding
`ExtractedClaim` SHALL accept optional `patternKey` (`str | None`, max 80 chars, NOT emitted as a JSON Schema `enum`) and optional `sourceQuote` (`str | None`, max 200 chars), neither of which is required in OpenAPI. `patternKey` SHALL be validated against `ALL_KINSHIP_PATTERN_KEYS` in Pydantic and disallowed when `claimKind` is `"direct"`. `build_stage1_prompts` SHALL pre-scan the note with `prescan_kinship_terms(..., include_basic_direct=False)` and inject matched candidates in a `<KINSHIP_CANDIDATES>` block when non-empty. `Stage1Extraction` normalization SHALL preserve `sourceQuote` across claim deduplication and propagate `sourceQuote` to both generated claims when expanding possessive-chain phrases.

#### Scenario: Advisory `patternKey` does not bypass ambiguous side picker
- **WHEN** a Stage 1 `kinship_term` claim carries an ambiguous term such as `"chittapa"`, `"nadu chittapa"`, or `"chithi"` with `sideHint="unknown"` and includes a valid `patternKey`
- **THEN** the Stage 2 compiler ignores `patternKey` for disambiguation and still emits the deterministic 2-option side picker

#### Scenario: Valid `patternKey` rescues an unmapped paraphrased term
- **WHEN** a Stage 1 `kinship_term` claim has a `relationTerm` absent from `REVERSE_KINSHIP_LEXICON` and carries a valid, compatible `patternKey`
- **THEN** the Stage 2 compiler uses the referenced `KinshipPatternCandidate` instead of quarantining the claim as unmapped

#### Scenario: Preserve `sourceQuote` across deduplication and possessive-chain expansion
- **WHEN** duplicate claims merge in `_deduplicate_redundant_claims` (where only one copy carries `sourceQuote`) or a possessive chain like `"my chithi's husband Ramesh"` expands into a bridge claim and a direct claim
- **THEN** the merged deduplicated claim MUST retain the non-null `sourceQuote`, and both the generated bridge claim and direct claim MUST carry the original `sourceQuote`
