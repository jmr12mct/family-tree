## ADDED Requirements

### Requirement: Snapshot Audit Columns and Idempotent Legacy Migration
`graph_snapshots` SHALL include nullable `request_id TEXT` and `prompt_version TEXT` columns populated on `ingestion_apply` mutations. `SnapshotStore.initialize()` SHALL idempotently inspect `PRAGMA table_info(graph_snapshots)` and add missing `request_id` or `prompt_version` columns to existing pre-Slice-4 SQLite databases without losing existing snapshots.

#### Scenario: Migrate existing 5-column snapshot database cleanly
- **WHEN** `SnapshotStore` opens an existing SQLite database created without `request_id` or `prompt_version`
- **THEN** it MUST preserve all existing snapshot rows intact and add nullable `request_id` and `prompt_version` columns idempotently

### Requirement: Pre-Delete Undo Hook for Ingestion Apply Telemetry
`SnapshotStore.undo()` SHALL read the head snapshot's `(id, action_type, request_id, prompt_version)` inside the write transaction and invoke an optional `on_before_delete` callback **before** deleting that row. `POST /api/graph/undo` SHALL record a `ProposalOutcomeEvent` with `outcome="undone_after_apply"` and the popped snapshot's `request_id` / `prompt_version` strictly when `action_type == "ingestion_apply"`.

#### Scenario: Emit undone_after_apply before snapshot deletion
- **WHEN** a user applies an AI ingestion batch with `requestId` and `promptVersion` and immediately calls `POST /api/graph/undo`
- **THEN** `proposal_outcomes.jsonl` MUST record `outcome="undone_after_apply"` carrying the exact same `requestId` and `promptVersion` before the snapshot row is deleted, whereas undoing a manual edit or calling undo at baseline (`409`) MUST emit zero `undone_after_apply` events
