# local-snapshot-api Delta Specification

## ADDED Requirements

### Requirement: Optional moveExistingChildren Flag on Union PATCH
`PATCH /api/unions/{unionId}` SHALL accept an optional `moveExistingChildren` boolean field (default `false`, omitted from OpenAPI `required`) and commit any resulting target update, source detachment, and solo-union pruning as a single atomic SQLite snapshot so one call to `POST /api/graph/undo` reverts the entire move cleanly.

#### Scenario: Undo atomic child move in one click
- **WHEN** a caller executes `PATCH /api/unions/{targetId}` with `moveExistingChildren=true` detaching a child from (and pruning) a solo source union, then calls `POST /api/graph/undo` once
- **THEN** the single undo step MUST restore both the target union and the pruned source union to their exact prior state
