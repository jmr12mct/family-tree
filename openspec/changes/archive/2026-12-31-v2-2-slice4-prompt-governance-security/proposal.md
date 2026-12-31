# Proposal: v2.2.0 Slice 4 — Prompt Governance, `requestId` Audit Trail, Escaped Graph Error Metric & `security.json` Injection Gate

## Why
GitHub Issue `#66` (`v2.2.0` Slice 4) hardens FamilyTree's applied AI pipeline before the Slice 5 extraction changes land:
1. `_STAGE1_SYSTEM_PROMPT` currently has no version tag or SHA-256 lock, so prompt edits can silently invalidate recorded eval fixtures and scorecards.
2. `requestId` is generated in `ExtractionCallMetrics` / `LlmCallTelemetry` but dropped before `ProposalResponse.metrics`, apply/reject requests, `ProposalOutcomeEvent`, `graph_snapshots`, and eval scorecards.
3. Undo of an `ingestion_apply` snapshot deletes the snapshot row without logging `undone_after_apply`, leaving no way to compute escaped graph error rate from local telemetry.
4. `build_stage1_prompts()` interpolates note text and anchor display names directly inside `<USER_NOTE>...</USER_NOTE>` without escaping nested delimiter tags, and there is no dedicated prompt-injection eval gate (`evals/datasets/security.json`) separate from frozen `evals/datasets/test.json`.

## What Changes
- Add `STAGE1_PROMPT_VERSION = "stage1-v1.0.0"`, `STAGE1_PROMPT_SHA256`, and `PROMPT_VERSION_PATTERN` in `backend/src/familytree/ingestion/schemas.py` without modifying `_STAGE1_SYSTEM_PROMPT`.
- Escape case-insensitive `<USER_NOTE>` / `</USER_NOTE>` tags in both note text and anchor summary inside `build_stage1_prompts()` (after enforcing `1..8000` UTF-8 bytes on raw trimmed note text).
- Thread `requestId` and `promptVersion` through `ExtractionCallMetrics`, `ExtractionMetricsSummary`, optional strictly validated fields on `IngestionApplyRequest` / `IngestionRejectRequest`, `LlmCallTelemetry`, `ProposalOutcomeEvent`, `graph_snapshots` (`request_id`, `prompt_version` nullable columns with idempotent `ALTER TABLE` migration), `NoteImportModal`, and eval scorecards.
- Add `undone_after_apply` to `ProposalOutcome` and emit it in `POST /api/graph/undo` via an `on_before_delete` hook **before** `SnapshotStore.undo()` deletes the popped snapshot row (strictly when `action_type == "ingestion_apply"`).
- Add pure summary helper `summarize_proposal_outcomes()` + CLI reader (`python -m familytree.observability.telemetry [--log-dir <dir>] [--json]`) to compute escaped graph error rate (`undone_after_apply / approved`, overall and per-`promptVersion`). Zero new HTTP endpoints.
- Add separate synthetic `evals/datasets/security.json` (`12` EN + Tanglish cases across delimiter breakout, instruction override, and mixed genuine+injection slices), `evals/fixtures/recorded_security_responses.json`, prompt-hash + fixture-metadata CI guard in `evals/tests/test_eval_pipeline.py`, and security replay gate step in `.github/workflows/ci.yml`. Keep frozen `evals/datasets/test.json` untouched.

## Non-Goals
- No changes to `_STAGE1_SYSTEM_PROMPT` text.
- No modifications to frozen `evals/datasets/test.json`.
- No new REST HTTP endpoints.
- No changes to `backend/` loopback-only or zero-cloud-SDK invariants.
- No changes to PRD user stories (Slice 4 is an internal governance/observability/security slice).

## Impact
- **Specs:** `two-stage-note-ingestion`, `local-snapshot-api`, `deterministic-evals-and-observability`.
- **Contracts:** Additive optional fields on `IngestionApplyRequest`/`IngestionRejectRequest` and required `requestId`/`promptVersion` on `ExtractionMetricsSummary` (regenerated `backend/openapi.json` and `frontend/src/api/schema.d.ts`).
- **Database:** Idempotent nullable column migration on `graph_snapshots` (`request_id TEXT`, `prompt_version TEXT`).
- **CI:** Prompt-hash/fixture lock + `security.json` offline replay gate (`--fail-on-gates`).
