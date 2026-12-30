# family-graph-domain Delta Specification

## ADDED Requirements

### Requirement: Atomic Child Reassignment Between Parent Unions
`update_union` SHALL accept an optional `moveExistingChildren: bool = false` flag. When `false`, dual parent unions MUST continue to fail with `ERR_MULTIPLE_PARENT_UNIONS`. When `true` and `childIds` is updated, it SHALL detach those children from prior parent unions, prune empty solo source unions (`WARN_UNION_PRUNED`), validate all invariants before returning, and list surviving modified unions in `affected.updatedUnionIds`.

#### Scenario: Move only child out of solo-parent union atomically
- **WHEN** `update_union` runs with `moveExistingChildren=true` moving the sole child from a solo-parent union into a two-parent union
- **THEN** the child MUST belong only to the target union, the empty solo source union MUST be pruned with `WARN_UNION_PRUNED` and listed in `affected.prunedUnionIds`, and `affected.updatedUnionIds` MUST include the target union

#### Scenario: Reject invalid child reassignment without modifying source union
- **WHEN** `update_union` with `moveExistingChildren=true` would introduce an ancestry cycle or violate parent-child birth-date chronology
- **THEN** validation MUST fail with `422` (`ERR_ANCESTRY_CYCLE` or `ERR_CHILD_NOT_YOUNGER_THAN_PARENT`) and leave both the source and target unions unchanged
