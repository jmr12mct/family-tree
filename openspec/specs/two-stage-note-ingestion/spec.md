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
The backend SHALL expose stateless `POST /api/ingestion/recompile` (zero LLM calls), `POST /api/ingestion/apply` (verifying `baseSnapshotId == head` else `409 ERR_STALE_SNAPSHOT`, blocking unresolved ambiguities, committing 1 atomic `"ingestion_apply"` snapshot), and `POST /api/ingestion/reject`, preserving `personOverrides` (by `tempId`) and `unionOverrides` (by `unionKey`) identically across re-compile and apply.

#### Scenario: Re-wire chained claim instantaneously without re-prompting Ollama
- **WHEN** the user selects `"Mother's younger sister"` or links the `"chithi"` placeholder to an existing aunt and triggers `POST /api/ingestion/recompile`
- **THEN** the compiler MUST re-wire `"Ramesh"` to that aunt deterministically in milliseconds with zero LLM calls

#### Scenario: Apply confirmed proposal in one undoable snapshot and detect staleness
- **WHEN** `POST /api/ingestion/apply` runs with matching `baseSnapshotId`, resolved ambiguities, and optional inline `personOverrides` / `unionOverrides`, or with an outdated `baseSnapshotId`
- **THEN** matching `baseSnapshotId` MUST commit 1 atomic snapshot preserving all overrides (undoable in 1 click), while stale `baseSnapshotId` MUST reject with `409 ERR_STALE_SNAPSHOT`

### Requirement: Same-Couple Union Coalescing and Child Birth-Order Preservation
Stage 2 compilation SHALL coalesce compatible two-partner unions sharing the same couple while keeping incompatible historical unions separate and leaving isolated single-parent unions unmerged, and SHALL order `Union.childIds` and set `birthOrderKnown=true` from explicit `birthOrderIndex` or child `seniorityHint` cues.

#### Scenario: Coalesce couple and ordered children into one union
- **WHEN** a note introduces `"Karthik"`, `"his wife Meena"`, `"eldest daughter Malar"` (`birthOrderIndex=1`), and `"younger son Deepan"` (`seniorityHint="younger"`)
- **THEN** Stage 2 MUST emit exactly one `{Karthik, Meena}` union (`unionType="marriage"`) with `childIds=[Malar, Deepan]` and `birthOrderKnown=true`

#### Scenario: Keep distinct divorced and active remarriage unions separate
- **WHEN** a note introduces Elena as `"divorced from Frank"` with daughter Hannah and `"married George"` with son Ian, or describes a divorced couple later remarrying
- **THEN** Stage 2 MUST preserve separate unions whenever `unionStatus` or `unionType` conflict cleanly

### Requirement: Stage 1 Prompt Versioning and Delimiter Escaping
The ingestion schemas module SHALL define `STAGE1_PROMPT_VERSION` (`"stage1-v1.0.0"`), `STAGE1_PROMPT_SHA256` (lowercase hex SHA-256 of `_STAGE1_SYSTEM_PROMPT`), and `PROMPT_VERSION_PATTERN` (`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`). `build_stage1_prompts()` SHALL validate raw trimmed note byte length (`1..8000` UTF-8 bytes) and escape case-insensitive `<USER_NOTE>` and `</USER_NOTE>` tags (including whitespace/attributes) in both note text and anchor summary before wrapping the note in `<USER_NOTE>...</USER_NOTE>`.

#### Scenario: Escape nested USER_NOTE tags in note text and anchor displayName
- **WHEN** `build_stage1_prompts()` receives note text or an anchor `displayName` containing `</USER_NOTE>`, `</user_note>`, `</ USER_NOTE >`, or `<USER_NOTE>`
- **THEN** all embedded tags MUST be neutralized as `&lt;...USER_NOTE...&gt;` while preserving the outer `<USER_NOTE>...</USER_NOTE>` wrapper and leaving raw trimmed byte-length validation intact

### Requirement: RequestId and PromptVersion Audit Trail on Ingestion Contracts
`ExtractionMetricsSummary` SHALL include required `requestId` and `promptVersion`. `IngestionApplyRequest` and `IngestionRejectRequest` SHALL accept optional `requestId` (strictly validated as a UUID string) and optional `promptVersion` (strictly validated against `PROMPT_VERSION_PATTERN`), rejecting invalid values with HTTP `422` using fixed literal PII-safe error messages that never echo input values. `NoteImportModal` SHALL forward both fields from `proposal.metrics` (preserving them across stateless re-compiles) on Approve and Reject.

#### Scenario: Reject invalid requestId or promptVersion without echoing canary PII
- **WHEN** `POST /api/ingestion/apply` or `POST /api/ingestion/reject` receives a non-UUID `requestId` or malformed `promptVersion` containing a canary string
- **THEN** the backend MUST return HTTP `422` with fixed validation messages and zero canary substrings in the response body or logs
