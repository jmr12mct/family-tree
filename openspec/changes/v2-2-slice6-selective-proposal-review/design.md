# Design: Selective Proposal Review & Citations UI

## Contract & Data Flow
1. `UserResolutions.skippedPersonTempIds: list[str] = Field(default_factory=list)` is optional and backward-compatible. A `field_validator(..., mode="after")` trims whitespace, drops empty strings, and deduplicates preserving order.
2. `ProposalResponse.extraction.claims` already includes `sourceQuote: str | None`, so the frontend looks up quotes by `claimId` with zero duplicate response fields.
3. Fixes in `Stage1Extraction`:
   - `_deduplicate_redundant_claims` preserves `kept.sourceQuote if kept.sourceQuote is not None else incoming.sourceQuote`.
   - `_expand_possessive_chain_claims` propagates `sourceQuote=claim.sourceQuote` onto both `bridge_claim` and `direct_claim`.

## Stage 2 Compiler Semantics (`compiler.py`)
- `skipped_person_set = {tid for tid in resolutions.skippedPersonTempIds if tid in extracted_by_id}`.
- `find_fuzzy_matches_and_conflicts` receives only `[ext for ext in extracted_by_id.values() if ext.tempId not in skipped_person_set]`.
- `dependent_skipped_claim_ids = {c.claimId for c in extraction.claims if c.subjectRef in skipped_person_set or c.objectRef in skipped_person_set}`.
- `effective_skipped_claims = set(resolutions.skippedClaimIds) | dependent_skipped_claim_ids`.
- **Orphaned intermediate placeholder cascade (fixed-point loop):** For each unlinked placeholder `ext` (`ext.isPlaceholderHint and ext.tempId not in resolutions.entityLinks`):
  - `bridge_claims`: `claimKind == "kinship_term"` and `subjectRef == ext.tempId`.
  - `downstream_claims`: all other claims referencing `ext.tempId` as subject or object.
  - When both `bridge_claims` and `downstream_claims` are non-empty and every `c` in `downstream_claims` is in `effective_skipped_claims`, add all `bridge_claims` to `effective_skipped_claims`.
  - When `downstream_claims` is empty (e.g., `"My chithi visited"`), do not auto-skip.
- Ambiguous multi-candidate claims in `effective_skipped_claims` still emit `AmbiguityItem(isSkipped=True, resolved=True)` without incrementing `unresolved_ambiguity_count`.
- All other claims in `effective_skipped_claims` `continue` before emitting `WARN_UNMAPPED_KINSHIP_TERM` or `WARN_CLAIM_QUARANTINED`.
- Standalone materialization skips `ext.tempId in skipped_person_set` first (even if linked in `entityLinks`), while retaining `if ext.tempId in referenced_temp_ids: continue` so claimed people whose links are all skipped never create floating orphan cards (Decision A2).

## Apply Endpoint Guard (`routes/ingestion.py`)
Check order in both preflight and `_mutator`:
1. `409 ERR_STALE_SNAPSHOT`
2. `422 ERR_UNRESOLVED_AMBIGUITIES`
3. `422 ERR_VALIDATION_FAILED` (`"Select at least one person or relationship to apply, or reject the proposal."`) when `newPeopleCount + updatedPeopleCount + reusedPlaceholderCount + newUnionsCount + updatedUnionsCount == 0`.

## Frontend State & Accessibility
- `NoteImportModal.tsx`:
  - `handleTogglePerson(tempId, included)` mutates only `resolutions.skippedPersonTempIds` so re-checking restores prior `skippedClaimIds`, `termChoices`, `entityLinks`, and `personOverrides`.
  - `handleToggleClaim(claimId, included)` mutates only `resolutions.skippedClaimIds` (preserving `termChoices[claimId]` on re-check).
  - Stateless `runRecompile` preserves `requestSeqRef` race protection and `metrics` (`requestId`/`promptVersion`).
- `selectionHelpers.ts` mirrors the compiler's exact fixed-point placeholder cascade and derives:
  - Per-person state (`isChecked`, `materializedSummary`, `hasClaims`, `allClaimsSkipped`, `allClaimsQuarantined`).
  - Per-claim state (`isChecked`, `isDisabled`, `disabledReason`, `sourceQuote`, `isQuarantined`).
  - `hasPartialExclusion`, `hasSelectedChanges`, and `primaryActionLabel` (`"Approve All"` vs. `"Apply Selected"`).
- `DiffPreviewPanel.tsx`:
  - Renders `sourceQuote` strictly as plain React text (never `dangerouslySetInnerHTML`) on Proposed Relationships, Ambiguities, and Quarantined cards.
  - Disables and dims `Link to Existing Person` rows when the person is unchecked while retaining the underlying selection.
  - Renders the 3 sections per Decision A1: **Proposed People**, **Proposed Relationships**, **Resulting Unions**.
  - Shows empty-selection helper text when `!hasSelectedChanges && unresolvedAmbiguityCount === 0`.

## Undo & Telemetry
- Partial batch apply commits one atomic `"ingestion_apply"` snapshot via `store.run_mutation`.
- `POST /api/graph/undo` restores the exact prior snapshot and emits `undone_after_apply` telemetry with matching `requestId` and `promptVersion`.
- Zero new PII enters logs or telemetry.
