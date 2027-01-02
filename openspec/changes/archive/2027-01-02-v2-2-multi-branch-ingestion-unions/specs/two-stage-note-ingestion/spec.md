## MODIFIED Requirements

### Requirement: Stage 1 Prompt Versioning and Delimiter Escaping
The ingestion schemas module SHALL define `STAGE1_PROMPT_VERSION` (`"stage1-v1.2.0"`), `STAGE1_PROMPT_SHA256` (lowercase hex SHA-256 of `_STAGE1_SYSTEM_PROMPT`), and `PROMPT_VERSION_PATTERN` (`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`). `_STAGE1_SYSTEM_PROMPT` SHALL include coreference back-reference rules (reusing an earlier relative's `tempId` instead of attaching their spouse or children to `"ANCHOR"`), explicit `parent_of(PARENT, CHILD)` multi-child guidance, and a synthetic multi-branch sibling example. `build_stage1_prompts()` SHALL validate raw trimmed note byte length (`1..8000` UTF-8 bytes) and escape case-insensitive `<USER_NOTE>` and `</USER_NOTE>` tags (including whitespace/attributes) in both note text and anchor summary before wrapping the note in `<USER_NOTE>...</USER_NOTE>`.

#### Scenario: Escape nested USER_NOTE tags in note text and anchor displayName
- **WHEN** `build_stage1_prompts()` receives note text or an anchor `displayName` containing `</USER_NOTE>`, `</user_note>`, `</ USER_NOTE >`, or `<USER_NOTE>`
- **THEN** all embedded tags MUST be neutralized as `&lt;...USER_NOTE...&gt;` while preserving the outer `<USER_NOTE>...</USER_NOTE>` wrapper and leaving raw trimmed byte-length validation intact

#### Scenario: Resolve sibling back-references and ordered multi-child direction
- **WHEN** a note introduces siblings (`thambi`, `thangachi`) relative to an anchor and later sentences describe `"my brother is married to X and has 2 children: elder daughter C1 and younger son C2"`
- **THEN** Stage 1 guidance directs reusing the sibling's `tempId` (never `"ANCHOR"`) for `spouse_of` and emitting `parent_of` with `subjectRef=parent` and `objectRef=child` from both married partners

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

## ADDED Requirements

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
