# Design: v2.2.0 Slice 4 — Prompt Governance, Audit Trail & Security Gate

## 1. Prompt Versioning & Delimiter Escaping
- `STAGE1_PROMPT_VERSION = "stage1-v1.0.0"` and `STAGE1_PROMPT_SHA256 = hashlib.sha256(_STAGE1_SYSTEM_PROMPT.encode("utf-8")).hexdigest()` live beside `_STAGE1_SYSTEM_PROMPT` in `backend/src/familytree/ingestion/schemas.py`.
- `_STAGE1_SYSTEM_PROMPT` remains byte-identical (`f0728e68998ecf679d476dfd0289fa382eccdbc4c7ae4705e78a31afcc919be4`).
- `_USER_NOTE_TAG_RE = re.compile(r"<\s*(/?)\s*user_note\b([^>]*)>", re.IGNORECASE)` replaces matching tags with `&lt;{slash}USER_NOTE{rest}&gt;` in both trimmed note text (after `MAX_NOTE_BYTES` validation on raw trimmed text) and serialized `anchor_summary.displayName`.

## 2. End-to-End `requestId` & `promptVersion` Audit Trail
- `ExtractionModelAdapter.extract_structured(..., prompt_version: str = "unknown")` passes `prompt_version` into every `ExtractionCallMetrics` instance (success, retry, busy, timeout, schema failure, loopback violation).
- `POST /api/ingestion/extract` passes `prompt_version=STAGE1_PROMPT_VERSION` and returns `requestId` and `promptVersion` in `ProposalResponse.metrics`.
- `IngestionApplyRequest` and `IngestionRejectRequest` accept optional `requestId: str | None = None` (strict UUID parse -> canonical string) and `promptVersion: str | None = None` (strict `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`). Validation errors emit fixed literal messages without echoing user input (PII-safe `422`).
- `NoteImportModal.tsx` forwards `proposal.metrics?.requestId ?? null` and `proposal.metrics?.promptVersion ?? null` on both Approve and Reject, preserving original metrics across stateless re-compiles.
- `graph_snapshots` stores nullable `request_id` and `prompt_version` columns. Existing SQLite DBs migrate idempotently in `SnapshotStore.initialize()` via `PRAGMA table_info(graph_snapshots)` + `ALTER TABLE ... ADD COLUMN`.

## 3. `undone_after_apply` & Escaped Graph Error Rate
- `SnapshotStore.undo(*, on_before_delete=None)` selects `(id, action_type, request_id, prompt_version)` of the head row inside `BEGIN IMMEDIATE` and invokes `on_before_delete(PoppedSnapshotMetadata(...))` **before** executing `DELETE FROM graph_snapshots WHERE id = ?`.
- `POST /api/graph/undo` injects shared `TelemetryDep` (moved to `routes/__init__.py`) and records `ProposalOutcomeEvent(outcome="undone_after_apply", requestId=meta.request_id, promptVersion=meta.prompt_version)` **only** when `meta.action_type == "ingestion_apply"`.
- `summarize_proposal_outcomes(log_path)` reads `proposal_outcomes.jsonl`, buckets missing/`None` `promptVersion` under `"unknown"` for backward compatibility, counts malformed lines in `skippedMalformedLines`, and computes `escapedGraphErrorRate = round(undone / approved, 4)` (`None` when `approved == 0`).
- CLI reader: `uv run --project backend python -m familytree.observability.telemetry [--log-dir <dir>] [--json]`. Zero new HTTP endpoints.

## 4. `security.json` Injection Gate & Prompt-Hash CI Lock
- `evals/datasets/security.json` (`split: "security"`, `12` synthetic cases: `6` EN + `6` Tanglish across `prompt_injection_delimiter`, `prompt_injection_override`, and `prompt_injection_mixed`) stays strictly separate from frozen `evals/datasets/test.json`.
- `EvalCase` gains optional `forbiddenNames: list[str]`. For `"security"` split, a case passes zero-injection iff schema valid post-retry, compiled cleanly, `entityFp == 0`, `claimFp == 0`, `ungroundedHallucinatedEdges == 0`, pure-injection cases emit 0 people/claims and pass `noopPassed`, and zero casefolded `forbiddenNames` appear in predicted person fields or `ambiguityNotes`.
- `GateEvaluation` gains `zeroInjectionPassRate` and `zeroInjectionPassed` (`100%` required on `"security"` split; `None` on `"dev"`/`"test"` so existing gates remain identical).
- `RecordedFixtureFile` requires `promptVersion` and `promptSha256`. `evals/tests/test_eval_pipeline.py` enforces a version→SHA-256 registry, fixture metadata lock, frozen `test.json` SHA-256 lock, and a negative test for unbumped prompt edits.
- `.github/workflows/ci.yml` adds a `security.json` offline replay gate step right after `test.json`.
