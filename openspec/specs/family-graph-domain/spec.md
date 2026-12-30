# family-graph-domain Specification

## Purpose

Defines the canonical `schemaVersion: 1` universal family graph data model, validation and normalization rules, deterministic genealogical and chronological invariants, global union pruning, non-blocking soft warnings, atomic person merge, and delete-impact semantics.

## Requirements

### Requirement: Canonical Versioned Graph Schema
The domain model SHALL represent a family tree with integer `schemaVersion` equal to `1`, a `people` array sorted canonically by lowercase UUIDv4 `id`, and a `unions` array sorted canonically by lowercase UUIDv4 `id`, enforcing a safety cap of `10,000` people and `10,000` unions.

#### Scenario: Reject unsupported schema version
- **WHEN** a graph payload is validated or imported with `schemaVersion` not equal to `1`
- **THEN** validation MUST fail with `ERR_UNSUPPORTED_SCHEMA_VERSION`

#### Scenario: Reject duplicate entity identifiers
- **WHEN** a graph contains duplicate `Person.id` or duplicate `Union.id` values
- **THEN** validation MUST fail with `ERR_DUPLICATE_ENTITY_ID`

#### Scenario: Reject graphs exceeding scale safety caps
- **WHEN** a graph mutation or import produces more than `10,000` people or more than `10,000` unions
- **THEN** validation MUST fail with `ERR_VALIDATION_FAILED`

### Requirement: PartialDate Validation and Normalization
The system SHALL validate `PartialDate` objects (`year` `1..9999`, `month` `1..12`, `day` `1..31`, `circa` boolean defaulting to `false`, trimmed `dateNote` `1..200` chars) against the Gregorian calendar while allowing year-less `(month, day)` dates and normalizing empty dates with `circa=false` to `null`.

#### Scenario: Allow year-less leap-day birthday
- **WHEN** a `PartialDate` provides `year=null`, `month=2`, `day=29`, and `circa=false`
- **THEN** validation MUST succeed and preserve the year-less date

#### Scenario: Reject day without month or invalid calendar date
- **WHEN** a `PartialDate` provides `day` with `month=null` or an impossible Gregorian date such as `year=2023, month=2, day=29`
- **THEN** validation MUST fail with `ERR_VALIDATION_FAILED`

#### Scenario: Normalize empty PartialDate or reject meaningless circa
- **WHEN** a `PartialDate` has `year=null`, `month=null`, `day=null`, and blank or `null` `dateNote`
- **THEN** the system MUST normalize it to `null` when `circa=false` and MUST reject it with `ERR_VALIDATION_FAILED` when `circa=true`

### Requirement: Person Fields and Placeholder Defaults
Each `Person` SHALL record immutable `id`, `displayName` (`1..120` chars trimmed), deduplicated `aliases` (up to `20` items excluding exact case-insensitive matches of `displayName`), `isPlaceholder`, `gender` (`male | female | non_binary | unknown`), `birthDate`, `deathDate`, `isLiving`, `nativePlace`, and `notes`.

#### Scenario: Assign deterministic default name for placeholder creation
- **WHEN** a person is created with `isPlaceholder=true` and an omitted or blank `displayName`
- **THEN** the system MUST assign `"Unknown Father"` for `male`, `"Unknown Mother"` for `female`, and `"Unknown Parent"` for `non_binary` or `unknown`

#### Scenario: Reject non-placeholder person without displayName
- **WHEN** a person is created, updated, or imported with `isPlaceholder=false` and an omitted or blank `displayName`
- **THEN** validation MUST fail with `ERR_VALIDATION_FAILED`

#### Scenario: Normalize aliases case-insensitively
- **WHEN** `aliases` contains `["Kutty", "kutty", "R. Senthil", "Senthil"]` for `displayName="Senthil"`
- **THEN** `aliases` MUST normalize to `["Kutty", "R. Senthil"]` preserving first-seen casing and order

### Requirement: Liveness and Death Date Reconciliation
The system SHALL enforce that no `Person` has `isLiving=true` paired with a non-null `deathDate`, while automatically setting `isLiving=false` when a `deathDate` is supplied without an explicit `isLiving=true`.

#### Scenario: Coerce omitted liveness when deathDate is provided
- **WHEN** a person is created or updated with a non-null `deathDate` and `isLiving` is omitted or `null`
- **THEN** the system MUST persist `isLiving=false`

#### Scenario: Reject explicit living flag with non-null deathDate
- **WHEN** a person is created, updated, or imported with explicit `isLiving=true` and a non-null effective `deathDate`
- **THEN** validation MUST fail with `ERR_LIVING_WITH_DEATH_DATE`

#### Scenario: Clear deathDate when switching back to living
- **WHEN** a person update sets `isLiving=true` alongside `deathDate=null`
- **THEN** the update MUST succeed with `isLiving=true` and `deathDate=null`

### Requirement: Union Structure and Birth-Order Preservation
Each `Union` SHALL hold `1..2` unique existing `partnerIds`, ordered unique existing `childIds`, a `birthOrderKnown` boolean, `unionType` (`marriage | partnership | unknown`), `unionStatus` (`active | divorced | widowed | unknown`), and optional `startDate`, `endDate`, and `notes`.

#### Scenario: Reject invalid partner count or duplicate references
- **WHEN** a union has `0` or `>2` partners, identical `partnerIds`, duplicate `childIds`, or non-existent `Person.id` references
- **THEN** validation MUST fail with `ERR_INVALID_PARTNER_COUNT`, `ERR_SELF_PARTNER`, `ERR_DUPLICATE_PARTNER`, `ERR_DUPLICATE_CHILD`, or `ERR_DANGLING_PERSON_REF` respectively

#### Scenario: Reject direct creation of empty solo union
- **WHEN** a union creation request provides `1` partner and `0` children
- **THEN** the system MUST reject creation with `ERR_EMPTY_SOLO_UNION`

### Requirement: Hard Genealogical and Chronological Invariants
The domain engine SHALL enforce acyclicity, single parent union per child in `v1`, prohibition of transitive ancestor-descendant and full/half sibling unions, and chronological consistency on every graph mutation and import without partial writes.

#### Scenario: Reject ancestry cycle and transitive ancestor-descendant union
- **WHEN** a mutation creates a directed parent-child cycle or pairs two partners where one is an ancestor of the other
- **THEN** validation MUST fail with `ERR_ANCESTRY_CYCLE` or `ERR_ANCESTOR_DESCENDANT_UNION` respectively and leave saved state unchanged

#### Scenario: Reject sibling union and dual parent unions
- **WHEN** a union pairs full or half siblings sharing a parent OR assigns a person as a child in more than one union
- **THEN** validation MUST fail with `ERR_SIBLING_UNION` or `ERR_MULTIPLE_PARENT_UNIONS` respectively

#### Scenario: Reject impossible chronology
- **WHEN** `deathDate < birthDate`, `child.birthDate <= parent.birthDate`, or `union.endDate < union.startDate` under strict partial-date ordering
- **THEN** validation MUST fail with `ERR_DEATH_BEFORE_BIRTH`, `ERR_CHILD_NOT_YOUNGER_THAN_PARENT`, or `ERR_UNION_END_BEFORE_START` respectively

### Requirement: Permitted Complex and Dravidian Topologies
The domain engine SHALL permit single-parent unions with children, placeholder parents, remarriages including same-couple remarriages, multiple concurrent active unions, disconnected forests, cross-cousin diamonds, and single, consecutive, and reciprocal inter-generational collateral unions.

#### Scenario: Allow maternal uncle-niece and cross-cousin unions
- **WHEN** a maternal uncle marries his elder sister's daughter or two cross-cousins marry across one or consecutive generations
- **THEN** graph validation MUST succeed with zero hard invariant errors

#### Scenario: Allow concurrent active unions and remarriage
- **WHEN** a person has two concurrent `active` unions or two separate unions with the same partner (`divorced` followed by `active`)
- **THEN** graph validation MUST succeed and preserve both union records

### Requirement: Global Union-Pruning Invariant
Every persisted graph snapshot SHALL exclude unions with `0` partners or `(1 partner and 0 children)`, pruning qualifying unions automatically during person deletion, union updates, person merges, and imports while rejecting `0`-partner unions explicitly.

#### Scenario: Prune solo childless union after partner or child removal
- **WHEN** updating a union or deleting a person leaves a union with `1` partner and `0` children
- **THEN** the system MUST prune that union, include its ID in `affected.prunedUnionIds`, and emit `WARN_UNION_PRUNED`

#### Scenario: Reject union update that leaves zero partners
- **WHEN** a union update sets `partnerIds` to empty while children or partners existed
- **THEN** the system MUST reject the request with `ERR_INVALID_PARTNER_COUNT` rather than silently orphaning children

### Requirement: Deterministic Non-Blocking Soft Warnings
The domain engine SHALL compute deterministic non-blocking warnings from the graph state (never persisting warnings in stored graph JSON) for birth-order date contradictions, parallel-cousin unions, and aunt-nephew unions, plus mutation-time pruning and merge-conflict notices.

#### Scenario: Emit birth-order conflict warning without blocking save
- **WHEN** a union has `birthOrderKnown=true` and an earlier-listed child has a strictly later `birthDate` than a later-listed child
- **THEN** the mutation MUST succeed and include `WARN_BIRTH_ORDER_DATE_CONFLICT`

#### Scenario: Emit Tamil double-check alerts selectively
- **WHEN** a union pairs parallel cousins (parents are same-known-gender siblings) or an aunt with her nephew
- **THEN** the graph MUST remain valid and include `WARN_PARALLEL_COUSIN_UNION` or `WARN_AUNT_NEPHEW_UNION` respectively, while an uncle-niece union MUST NOT emit `WARN_AUNT_NEPHEW_UNION`

### Requirement: Atomic Person Merge and Placeholder Promotion
The domain engine SHALL support `mergePeople(sourceId, targetId, fieldOverrides?)` to atomically promote placeholders or consolidate duplicate records, merge aliases and scalar fields with conflict reporting, rewire and deduplicate unions, prune degenerate unions, and validate all invariants before committing.

#### Scenario: Promote placeholder target from non-placeholder source
- **WHEN** `target` has `isPlaceholder=true` and `source` has `isPlaceholder=false`
- **THEN** the merged `target` MUST adopt `isPlaceholder=false` and `source.displayName`, discarding the placeholder label without adding it to `aliases`

#### Scenario: Merge non-empty field conflicts with overrides and warnings
- **WHEN** `source` and `target` hold distinct non-empty values for `nativePlace` and no override is given
- **THEN** the merged `target` MUST keep `target.nativePlace` and emit `WARN_MERGE_FIELD_CONFLICT`, whereas an explicit `fieldOverrides.nativePlace` MUST take precedence

#### Scenario: Reject merge violating preconditions or post-merge invariants
- **WHEN** `sourceId == targetId`, `source` and `target` are co-partners, both belong to distinct parent unions, or `target.isLiving=true` conflicts with `source.deathDate` without override
- **THEN** the merge MUST fail atomically with `ERR_MERGE_SELF`, `ERR_MERGE_PARTNERS`, `ERR_MULTIPLE_PARENT_UNIONS`, or `ERR_LIVING_WITH_DEATH_DATE` respectively

### Requirement: Delete-Impact Previews and Detach Semantics
The domain engine SHALL calculate exact linked entity impact prior to deletion and execute person deletion by detaching and pruning unions without deleting linked relatives, while executing union deletion by removing only the union record.

#### Scenario: Preview and execute person deletion
- **WHEN** a caller queries person delete-impact and then deletes that person
- **THEN** delete-impact MUST report `partnerUnionCount`, `childUnionCount`, and `wouldPruneUnionIds`, and deletion MUST remove only that person plus pruned unions while leaving all other relatives intact

#### Scenario: Preview and execute union deletion
- **WHEN** a caller queries union delete-impact and then deletes that union
- **THEN** delete-impact MUST report `partnerCount` and `childCount`, and deletion MUST remove only the union while leaving all partner and child person records intact

### Requirement: Atomic Child Reassignment Between Parent Unions
`update_union` SHALL accept an optional `moveExistingChildren: bool = false` flag. When `false`, dual parent unions MUST continue to fail with `ERR_MULTIPLE_PARENT_UNIONS`. When `true` and `childIds` is updated, it SHALL detach those children from prior parent unions, prune empty solo source unions (`WARN_UNION_PRUNED`), validate all invariants before returning, and list surviving modified unions in `affected.updatedUnionIds`.

#### Scenario: Move only child out of solo-parent union atomically
- **WHEN** `update_union` runs with `moveExistingChildren=true` moving the sole child from a solo-parent union into a two-parent union
- **THEN** the child MUST belong only to the target union, the empty solo source union MUST be pruned with `WARN_UNION_PRUNED` and listed in `affected.prunedUnionIds`, and `affected.updatedUnionIds` MUST include the target union

#### Scenario: Reject invalid child reassignment without modifying source union
- **WHEN** `update_union` with `moveExistingChildren=true` would introduce an ancestry cycle or violate parent-child birth-date chronology
- **THEN** validation MUST fail with `422` (`ERR_ANCESTRY_CYCLE` or `ERR_CHILD_NOT_YOUNGER_THAN_PARENT`) and leave both the source and target unions unchanged
