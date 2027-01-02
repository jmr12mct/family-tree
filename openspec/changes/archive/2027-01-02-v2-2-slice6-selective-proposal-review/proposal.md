# Proposal: `v2.2.0` Slice 6 — Selective Proposal Review & Citations UI (`#68`, `UAT-07`, `US-204`)

## Why
Currently the Diff Preview modal only supports resolving ambiguities, skipping individual ambiguous claims via dropdown, and clicking **Approve All** or **Reject All**. For mixed-accuracy batches from local AI extraction, family historians need to selectively accept or reject individual proposed people and relationships, see exact supporting quotes inline, avoid accidental floating orphan people when all links are skipped, and undo partial batch applies in 1 click.

## What Changes
- **Backward-compatible contract (`backend/src/familytree/ingestion/schemas.py`):**
  - Add optional `skippedPersonTempIds: list[str] = []` to `UserResolutions` (trimmed, empty-filtered, deduplicated preserving order).
  - Preserve `sourceQuote` across `Stage1Extraction._deduplicate_redundant_claims` and propagate `sourceQuote` to both generated claims in `_expand_possessive_chain_claims`.
- **Deterministic Stage 2 compiler & apply guard (`backend/src/familytree/ingestion/compiler.py`, `backend/src/familytree/routes/ingestion.py`):**
  - Cascade `skippedPersonTempIds` to `dependent_skipped_claim_ids`, forming `effective_skipped_claims`.
  - Run a fixed-point orphaned intermediate placeholder cascade so unlinked `isPlaceholderHint=true` bridge nodes (e.g., `"Anchor's Chithi"` in `"my chithi's husband Ramesh"`) are automatically pruned when all downstream claims are skipped.
  - Exclude skipped people from `find_fuzzy_matches_and_conflicts` and standalone materialization (even if `entityLinks` still holds a mapping, preserving restore on re-check).
  - Suppress spurious `WARN_UNMAPPED_KINSHIP_TERM` / `WARN_CLAIM_QUARANTINED` warnings for skipped claims while keeping skipped multi-candidate ambiguities visible as `AmbiguityItem(isSkipped=True, resolved=True)`.
  - Guard `POST /api/ingestion/apply` (after `409 ERR_STALE_SNAPSHOT` and `422 ERR_UNRESOLVED_AMBIGUITIES`) to reject 0-change applies with `422 ERR_VALIDATION_FAILED`.
- **Diff Preview UI (`frontend/src/components/ingestion/`):**
  - Add pure helper module `selectionHelpers.ts` mirroring backend dependency and orphaned-placeholder cascade rules.
  - **Owner Decision A1:** Replace the single `"People & Unions in This Proposal"` list with two checklists — **Proposed People** and **Proposed Relationships** (inline XSS-safe plain-text `sourceQuote`, auto-uncheck/disable with plain-English reason) — followed by the live **Resulting Unions** preview. Also show `sourceQuote` inline on Ambiguity and Quarantined cards.
  - **Owner Decision A2:** Keep claimed people whose links are all skipped unmaterialized (no floating orphan card) with plain-English notice `"Not added because all links are skipped"` (or quarantined equivalent). Standalone 0-claim people stay directly toggleable.
  - **Owner Decision A3:** Switch primary button label between `"Approve All"` (all selected) and `"Apply Selected"` (partial exclusion). Disable Apply when 0 material changes remain, showing `"Select at least one person or relationship to apply, or click Reject All."`.
  - Preserve 1-click Undo after partial batch apply (`ingestion_apply` snapshot + `undone_after_apply` telemetry).

## Non-Goals (Scope Freeze)
- No changes outside GitHub Issue `#68` (`v2.2.0` Milestone `#6`). Do NOT pull in `#97` Slice 5 follow-ups or Future Backlog `#8` items.
- No changes to Stage 1 prompt wording, LLM models, `evals/datasets/`, or `frontend/src/demo/kinship.json`.
- No raw HTML/SVG rendering; `sourceQuote` renders strictly as plain React text.
