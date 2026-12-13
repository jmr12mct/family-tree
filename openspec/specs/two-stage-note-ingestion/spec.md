# two-stage-note-ingestion Specification

## Purpose

Defines the privacy-scoped Stage 1 flat extraction contract, deterministic Stage 2 compiler with fuzzy initial-conflict guards and invariant quarantine, stateless re-compilation, and atomic human-in-the-loop Diff Preview and Apply workflow.

## Requirements

### Requirement: Scoped Stage 1 Extraction Prompt and Flat Schema
Stage 1 extraction SHALL send only the pasted note (`1..8000` UTF-8 bytes inside `<USER_NOTE>` delimiters), optional `anchorPersonId` display name/gender, and 2–3 synthetic English/Tanglish examples—never the full tree—constraining output to flat `Stage1Extraction` fields (`max 40` people, `max 60` claims, `max 20` ambiguity notes).

#### Scenario: Default gender to unknown unless stated or term-implied
- **WHEN** a note introduces `"Mani"` or `"Selvam"` without pronouns or gendered kinship terms
- **THEN** the schema and instructions MUST bind `gender` strictly to `"unknown"` rather than guessing male or female

#### Scenario: Preserve chained relationship phrases via intermediate placeholders
- **WHEN** a note states `"my chithi's husband Ramesh"` relative to an anchor person
- **THEN** Stage 1 MUST emit an intermediate `isPlaceholderHint=true` person linked via verbatim `relationTerm="chithi"` and a direct `spouse_of` claim to `Ramesh`

### Requirement: Deterministic Stage 2 Term Lookup and Ambiguity Blocking
Stage 2 compilation SHALL resolve verbatim `relationTerm` claims (including regional Tanglish variants like `thai maama`, `maami`, `athaan`, `maapillai`) deterministically against the canonical kinship dictionary, emitting candidate branch choices for multi-branch terms and `WARN_UNMAPPED_KINSHIP_TERM` for unrecognized terms.

#### Scenario: Surface ambiguity choices for two-sided Tamil terms
- **WHEN** a note states `"En chithi Kavitha"` without specifying mother's side vs. father's side
- **THEN** Stage 2 MUST emit an `AmbiguityItem` offering Mother's Younger Sister vs. Father's Younger Brother's Wife (plus `"Skip this claim"`) and MUST block Apply with `422 ERR_UNRESOLVED_AMBIGUITIES` until resolved

### Requirement: Warn-Only Fuzzy Matching and Patronymic Initial Conflict Guard
Stage 2 SHALL normalize existing and extracted names (casefolding, punctuation cleanup, stripping honorific/kinship suffixes) to emit warn-only `"Link to Existing Person"` candidates (`>= 0.84` similarity) while treating differing explicit patronymic initials (`R. Senthil` vs. `M. Senthil`) as a conflict (`WARN_INITIAL_CONFLICT`).

#### Scenario: Block auto-suggestion on differing patronymic initials
- **WHEN** `"M. Senthil"` is extracted against a tree containing `"R. Senthil"`
- **THEN** Stage 2 MUST emit `WARN_INITIAL_CONFLICT` and MUST NOT recommend merging or auto-linking them as the same person

### Requirement: Placeholder Reuse, Overwrite Highlighting, and Claim Quarantine
Stage 2 SHALL reuse matching existing `isPlaceholder=true` parents when expanding paths, surface non-empty field overwrites on linked people in `fieldOverwrites[]` (`WARN_FIELD_OVERWRITE`), and dry-run graph invariants to isolate invalid claims into `quarantinedClaims[]` (`WARN_CLAIM_QUARANTINED`).

#### Scenario: Quarantine impossible date claim without aborting valid siblings
- **WHEN** a note yields two valid relative claims and one claim where child `birthDate` precedes parent `birthDate`
- **THEN** Stage 2 MUST quarantine only the offending claim with `WARN_CLAIM_QUARANTINED` and compile the valid claims cleanly

### Requirement: Stateless Re-Compilation and Single-Snapshot Atomic Apply
The backend SHALL expose stateless `POST /api/ingestion/recompile` (zero LLM calls), `POST /api/ingestion/apply` (verifying `baseSnapshotId == head` else `409 ERR_STALE_SNAPSHOT`, blocking unresolved ambiguities, committing 1 atomic `"ingestion_apply"` snapshot undoable via 1-click Undo), and `POST /api/ingestion/reject`.

#### Scenario: Re-wire chained claim instantaneously without re-prompting Ollama
- **WHEN** the user selects `"Mother's younger sister"` or links the `"chithi"` placeholder to an existing aunt and triggers `POST /api/ingestion/recompile`
- **THEN** the compiler MUST re-wire `"Ramesh"` to that aunt deterministically in milliseconds with zero LLM calls

#### Scenario: Apply confirmed proposal in one undoable snapshot and detect staleness
- **WHEN** `POST /api/ingestion/apply` runs with matching `baseSnapshotId` and all ambiguities resolved, or with an outdated `baseSnapshotId`
- **THEN** matching `baseSnapshotId` MUST commit 1 atomic snapshot undoable in 1 click, while stale `baseSnapshotId` MUST reject with `409 ERR_STALE_SNAPSHOT`
