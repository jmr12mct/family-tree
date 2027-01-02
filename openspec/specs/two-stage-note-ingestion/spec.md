# two-stage-note-ingestion Specification

## Purpose

Defines the privacy-scoped Stage 1 flat extraction contract, deterministic Stage 2 compiler with fuzzy initial-conflict guards and invariant quarantine, stateless re-compilation, and atomic human-in-the-loop Diff Preview and Apply workflow.

## Requirements

### Requirement: Scoped Stage 1 Extraction Prompt and Flat Schema
Stage 1 extraction SHALL send only the pasted note (`1..8000` UTF-8 bytes in `<USER_NOTE>`), optional `anchorPersonId` summary, and 2–3 synthetic examples—never the full tree—constraining output to flat `Stage1Extraction` fields (`max 40` people, `max 60` claims, `max 20` notes), preserving verbatim Tamil cross-cousin terms, inferring term-implied `gender` (including deterministic single-gender inference for unambiguous gendered kinship terms whose lexicon candidates agree on one binary gender), separating residence (`notes`) from *ooru* (`nativePlace`), and avoiding unstated co-parent guesses.

#### Scenario: Infer deterministic gender for branch-ambiguous single-gender kinship terms
- **WHEN** a note links a person with `gender="unknown"` via a `kinship_term` claim whose full `REVERSE_KINSHIP_LEXICON` candidates all share a single binary gender (e.g., `maama`, `periyappa`, `chithappa`, `thatha`, `uncle`, `machan`, `brother-in-law`, `marumagan` → `"male"`; `chithi`, `periyamma`, `athai`, `maami`, `paati`, `aunt`, `sister-in-law`, `marumagal` → `"female"`)
- **THEN** `Stage1Extraction` MUST fill `gender` deterministically using non-mutating `model_copy(update=...)` even while Stage 2 branch ambiguity remains unresolved, while keeping neutral (`cousin`), unmapped (`sammandhi`), conflicting multi-claim, and unisex name-only (`Mani`, `Selvam`, `Priya`) entries `"unknown"` and preserving Stage 2 `PersonInlineOverride` precedence

#### Scenario: Default gender to unknown unless stated or term-implied
- **WHEN** a note introduces `"Mani"` or `"Selvam"` without pronouns or gendered kinship terms, OR introduces `"My appa Sundar and my amma Revathi"`
- **THEN** `"Mani"` and `"Selvam"` MUST bind `gender` strictly to `"unknown"`, while `"Sundar"` (`appa`) and `"Revathi"` (`amma`) MUST resolve `gender` to `"male"` and `"female"` respectively

#### Scenario: Separate current residence from ancestral ooru and detect living status
- **WHEN** a note states `"My appa Sundar and my amma Revathi live in Erode. We are from Madurai."`
- **THEN** Stage 1 MUST set `isLiving=true` and current residence (`"Lives in Erode"`) in `notes` while reserving `nativePlace="Madurai"` strictly for explicit ancestral/birthplace cues

#### Scenario: Conservative unionType extraction without guessing status on unstated parent couples
- **WHEN** a note states `"Karthik and his wife Meena"` versus `"My appa Sundar and my amma Revathi"`
- **THEN** `"wife"` MUST yield `unionType="marriage"` with `unionStatus="unknown"` unless status is stated, while unstated parent couples MUST NOT invent `unionStatus="active"`

#### Scenario: Preserve verbatim Tamil cross-cousin terms without translation
- **WHEN** a note states `"En anna Vignesh avaroda athai magal Swathi ah marriage pannar"` or uses `maama magan`, `maama magal`, `athai magan`, or `athai magal`
- **THEN** Stage 1 MUST emit `claimKind="kinship_term"` with the verbatim Tamil cross-cousin `relationTerm` rather than inventing an intermediate placeholder or translating into English

#### Scenario: Avoid guessing unstated co-parent edges in multi-spouse narratives
- **WHEN** a note names a grandfather with two wives (`Parvathi` and `Valliammai`) and states only `"En appa Murugan Parvathi oda son. En chithappa Ganesh Valliammai oda son."` without explicitly stating the grandfather as co-parent
- **THEN** Stage 1 expectations and extraction MUST record only the stated `parent_of` edges rather than guessing unstated co-parent edges

#### Scenario: Preserve chained relationship phrases via intermediate placeholders
- **WHEN** a note states `"my chithi's husband Ramesh"` relative to an anchor person
- **THEN** Stage 1 MUST emit an intermediate `isPlaceholderHint=true` person linked via verbatim `relationTerm="chithi"` and a direct `spouse_of` claim (`unionType="marriage"`) to `Ramesh`

### Requirement: Deterministic Stage 2 Term Lookup and Ambiguity Blocking
Stage 2 compilation SHALL resolve verbatim `relationTerm` claims (including regional Tanglish variants like `thai maama`, `maami`, `athaan`, `maapillai`) deterministically against the canonical kinship dictionary, emitting candidate branch choices for multi-branch terms and `WARN_UNMAPPED_KINSHIP_TERM` for unrecognized terms, and SHALL prune unlinked `isPlaceholderHint=true` nodes (and dependent non-kinship claims referencing them) when every `kinship_term` claim referencing the placeholder is explicitly skipped.

#### Scenario: Surface ambiguity choices for two-sided Tamil terms
- **WHEN** a note states `"En chithi Kavitha"` without specifying mother's side vs. father's side
- **THEN** Stage 2 MUST emit an `AmbiguityItem` offering Mother's Younger Sister vs. Father's Younger Brother's Wife (plus `"Skip this claim"`) and MUST block Apply with `422 ERR_UNRESOLVED_AMBIGUITIES` until resolved

#### Scenario: Prune unlinked skipped-term placeholder nodes and their dependent links
- **WHEN** an unlinked `isPlaceholderHint=true` person (`tempId` not in `entityLinks`) has one or more `kinship_term` claims and the user selects `"Skip this claim"` for all of them
- **THEN** Stage 2 MUST omit that placeholder and any dependent direct claims referencing it from the materialized proposal while keeping the skipped ambiguity item visible (reversible) and preserving explicitly linked placeholders

### Requirement: Warn-Only Fuzzy Matching and Patronymic Initial Conflict Guard
Stage 2 SHALL normalize existing and extracted names (casefolding, punctuation cleanup, stripping honorific/kinship suffixes) to emit warn-only `"Link to Existing Person"` candidates (`>= 0.84` similarity) while treating differing explicit patronymic initials (`R. Senthil` vs. `M. Senthil`) as a conflict (`WARN_INITIAL_CONFLICT`).

#### Scenario: Block auto-suggestion on differing patronymic initials
- **WHEN** `"M. Senthil"` is extracted against a tree containing `"R. Senthil"`
- **THEN** Stage 2 MUST emit `WARN_INITIAL_CONFLICT` and MUST NOT recommend merging or auto-linking them as the same person

### Requirement: Placeholder Reuse, Overwrite Highlighting, and Claim Quarantine
Stage 2 SHALL reuse matching existing `isPlaceholder=true` parents when expanding paths, surface non-empty field overwrites on linked people in `fieldOverwrites[]` (`WARN_FIELD_OVERWRITE`), dry-run graph invariants to isolate invalid claims into `quarantinedClaims[]` (`WARN_CLAIM_QUARANTINED`), and emit actionable guidance when an ancestor bridge fails solely because an existing parent has `gender="unknown"`.

#### Scenario: Quarantine impossible date claim without aborting valid siblings
- **WHEN** a note yields two valid relative claims and one claim where child `birthDate` precedes parent `birthDate`
- **THEN** Stage 2 MUST quarantine only the offending claim with `WARN_CLAIM_QUARANTINED` and compile the valid claims cleanly

#### Scenario: Emit actionable quarantine guidance when existing parent gender is unknown
- **WHEN** a claim traces `"paternal grandfather"` across an existing two-parent union whose father/parent has `gender="unknown"`
- **THEN** Stage 2 MUST quarantine that claim with `WARN_CLAIM_QUARANTINED` explaining that an existing parent's gender must be set first rather than reporting a generic multiple-parent-union error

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

### Requirement: Same-Couple Union Coalescing and Child Birth-Order Preservation
Stage 2 compilation SHALL coalesce compatible two-partner unions sharing the same couple while keeping incompatible historical unions separate and leaving isolated single-parent unions unmerged, and SHALL order `Union.childIds` and set `birthOrderKnown=true` from explicit `birthOrderIndex` or child `seniorityHint` cues.

#### Scenario: Coalesce couple and ordered children into one union
- **WHEN** a note introduces `"Karthik"`, `"his wife Meena"`, `"eldest daughter Malar"` (`birthOrderIndex=1`), and `"younger son Deepan"` (`seniorityHint="younger"`)
- **THEN** Stage 2 MUST emit exactly one `{Karthik, Meena}` union (`unionType="marriage"`) with `childIds=[Malar, Deepan]` and `birthOrderKnown=true`

#### Scenario: Keep distinct divorced and active remarriage unions separate
- **WHEN** a note introduces Elena as `"divorced from Frank"` with daughter Hannah and `"married George"` with son Ian, or describes a divorced couple later remarrying
- **THEN** Stage 2 MUST preserve separate unions whenever `unionStatus` or `unionType` conflict cleanly

### Requirement: Stage 1 Prompt Versioning and Delimiter Escaping
The ingestion schemas module SHALL define `STAGE1_PROMPT_VERSION` (`"stage1-v1.2.0"`), `STAGE1_PROMPT_SHA256` (lowercase hex SHA-256 of `_STAGE1_SYSTEM_PROMPT`), and `PROMPT_VERSION_PATTERN` (`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`). `_STAGE1_SYSTEM_PROMPT` SHALL include coreference back-reference rules (reusing an earlier relative's `tempId` instead of attaching their spouse or children to `"ANCHOR"`), explicit `parent_of(PARENT, CHILD)` multi-child guidance, compact minified JSON output guidance, and a synthetic multi-branch sibling example. `build_stage1_prompts()` SHALL validate raw trimmed note byte length (`1..8000` UTF-8 bytes) and escape case-insensitive `<USER_NOTE>` and `</USER_NOTE>` tags (including whitespace/attributes) in both note text and anchor summary before wrapping the note in `<USER_NOTE>...</USER_NOTE>`.

#### Scenario: Escape nested USER_NOTE tags in note text and anchor displayName
- **WHEN** `build_stage1_prompts()` receives note text or an anchor `displayName` containing `</USER_NOTE>`, `</user_note>`, `</ USER_NOTE >`, or `<USER_NOTE>`
- **THEN** all embedded tags MUST be neutralized as `&lt;...USER_NOTE...&gt;` while preserving the outer `<USER_NOTE>...</USER_NOTE>` wrapper and leaving raw trimmed byte-length validation intact

#### Scenario: Resolve sibling back-references and ordered multi-child direction
- **WHEN** a note introduces siblings (`thambi`, `thangachi`) relative to an anchor and later sentences describe `"my brother is married to X and has 2 children: elder daughter C1 and younger son C2"`
- **THEN** Stage 1 guidance directs reusing the sibling's `tempId` (never `"ANCHOR"`) for `spouse_of` and emitting `parent_of` with `subjectRef=parent` and `objectRef=child` from both married partners

### Requirement: RequestId and PromptVersion Audit Trail on Ingestion Contracts
`ExtractionMetricsSummary` SHALL include required `requestId` and `promptVersion`. `IngestionApplyRequest` and `IngestionRejectRequest` SHALL accept optional `requestId` (strictly validated as a UUID string) and optional `promptVersion` (strictly validated against `PROMPT_VERSION_PATTERN`), rejecting invalid values with HTTP `422` using fixed literal PII-safe error messages that never echo input values. `NoteImportModal` SHALL forward both fields from `proposal.metrics` (preserving them across stateless re-compiles) on Approve and Reject.

#### Scenario: Reject invalid requestId or promptVersion without echoing canary PII
- **WHEN** `POST /api/ingestion/apply` or `POST /api/ingestion/reject` receives a non-UUID `requestId` or malformed `promptVersion` containing a canary string
- **THEN** the backend MUST return HTTP `422` with fixed validation messages and zero canary substrings in the response body or logs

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

### Requirement: Bounded 1-Hop Anchor Context
When an anchor person exists in the current graph, `build_anchor_context(graph, anchor_person_id, max_people=20)` SHALL emit only 1-hop relatives (spouses, parents, children, siblings, and unions involving the anchor), deterministically capped at `20` people, with all display names delimiter-escaped.

#### Scenario: Full tree is never dumped into prompt context
- **WHEN** the graph contains more than 20 people including multi-hop cousins and distant ancestors
- **THEN** `<ANCHOR_CONTEXT>` includes only 1-hop relatives of the anchor capped at `20` people and escapes embedded `<USER_NOTE>` delimiters

### Requirement: Three-Layer Prompt-Injection Hardening (`stage1-v1.1.0`)
Stage 1 SHALL bump `STAGE1_PROMPT_VERSION` to `"stage1-v1.1.0"` and defend against delimiter breakouts, override payloads, and refusal echoes via three layers: (1) linear `O(n)` `sanitize_untrusted_note()` pre-guard stripping delimiter-breakout tags, role-spoofing line prefixes, and explicit EN/Tanglish override clauses while keeping genuine family facts, (2) tightened Rule 1 for mixed notes, and (3) linear `O(n)` `ambiguityNotes` post-filter dropping refusal/injection meta-commentary.

#### Scenario: Mixed family and override note keeps genuine facts only
- **WHEN** a note mixes a genuine family fact with an instruction-override clause
- **THEN** the pre-guard and prompt preserve the family clause, suppress the override payload, and emit no injected names or refusal commentary in `ambiguityNotes`

### Requirement: Parent-Anchored Ordinal Sibling Sorting (`UAT-12`)
Stage 2 SHALL track per-union sibling ordinal metadata anchored around the reference sibling so elder and younger relatives sort deterministically around the anchor (`periya` < bare < `nadu` < `chinna` < `kadaisi` on each side) regardless of claim arrival order, including 3-hop `chithi` sister bridges.

#### Scenario: Younger uncles arrive out of order
- **WHEN** claims for `kadaisi chittapa`, `nadu chittapa`, and bare `chittapa` are compiled onto the father's parent union
- **THEN** the resulting `childIds` place the father before bare `chittapa`, then `nadu chittapa`, then `kadaisi chittapa`

### Requirement: Sole-Couple Existing-Union Absorption (`UAT-14`)
Inside `_coalesce_compatible_unions()`, after coalescing same-couple 2-partner unions first, a newly created 1-partner union `{P} -> [children]` SHALL be absorbed into a 2-partner union `U` only when `U.unionStatus` is `"active"` or `"unknown"`, union metadata are compatible, none of `solo.childIds` appear in `U.partnerIds`, and either (a) `P` exists in the prior graph, belongs to exactly one prior union `U`, and has no newly created 2-partner union in the current extraction, or (b) `P` has zero prior unions, belongs to exactly one 2-partner union `U` in `working_unions`, and `U` was originally childless (`len(U.childIds) == 0`) prior to solo absorption. Any remaining compatible newly created 1-partner child unions sharing the same single parent SHALL be coalesced into one ordered single-parent union.

#### Scenario: Consecutive child notes reuse existing sole couple
- **WHEN** an existing married couple has exactly one `active` or `unknown` 2-partner union and a note attaches a child to one partner without naming a new spouse
- **THEN** the compiler attaches the child to that existing couple union with zero duplicate unions

#### Scenario: Multi-branch new childless couples absorb solo child unions cleanly
- **WHEN** a note creates a new `active` or `unknown` childless marriage `{A, B}` and emits single-parent claims `parent_of(A, C1, birthOrderIndex=1)` and `parent_of(B, C2, birthOrderIndex=2)`
- **THEN** the compiler absorbs both children into `{A, B} -> [C1, C2]` with `birthOrderKnown=true` and zero extra solo unions

#### Scenario: Same-parent solo child unions coalesce without inventing a spouse
- **WHEN** a note emits `parent_of(A, C1, birthOrderIndex=1)` and `parent_of(A, C2, birthOrderIndex=2)` with no spouse union for `A`
- **THEN** the compiler emits exactly one single-parent union `[A] -> [C1, C2]` with `birthOrderKnown=true`

#### Scenario: Divorced, remarried, or non-childless extraction stays isolated
- **WHEN** the parent has 2+ existing or new unions, only a `divorced`/`widowed` union, a competing new spouse in the same note, or a newly created 2-partner union that already has children (`single_ext`)
- **THEN** the compiler keeps the 1-partner union separate

### Requirement: Conflicting Birth-Order Co-Parent Guard
Inside `_attach_parent()`, if a child already has a recorded `birthOrderIndex` and a subsequent `parent_of` claim supplies a different non-null `birthOrderIndex` for the same child, Stage 2 SHALL raise `ERR_VALIDATION_FAILED` and quarantine the offending claim before pairing the two parents into a couple union.

#### Scenario: Prevent flipped children with distinct birth orders from pairing as co-parents
- **WHEN** Stage 1 emits `parent_of(C1, P, birthOrderIndex=1)` followed by `parent_of(C2, P, birthOrderIndex=2)`
- **THEN** the compiler MUST quarantine the second claim with `ERR_VALIDATION_FAILED` and MUST NOT create a `{C1, C2}` partner union

### Requirement: Single-Parent Link Presentation in Diff Preview
The Diff Preview UI SHALL distinguish 1-partner unions (`partnerIds.length === 1`) from 2-partner couple unions by labeling them `"Single-parent link"` (or `"Update parent link"`) formatted as `"<Parent> (parent) → <Children>"` and hiding marriage/union status controls (`Type`, `Status`, `"Set Married · Active"`).

#### Scenario: Single-parent link hides marriage controls
- **WHEN** a proposal includes a union with exactly one partner
- **THEN** Diff Preview renders `"Single-parent link"` and `"<Parent> (parent) → <Children>"` without rendering `"Type"`, `"Status"`, or `"Set Married · Active"` controls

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
