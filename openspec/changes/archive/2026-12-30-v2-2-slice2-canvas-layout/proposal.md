## Why

Release `v2.2.0` Slice 2 resolves four open usability, canvas, and pedigree-layout issues from live 50-person dogfooding and UAT (`#64`, `#57`, `#58`, `#59`):

- **`#64` (`UAT-04`, `UAT-05`) — Gen-3 couple gender flip & couple-unit grouping:** In `frontend/src/layout/pedigreeLayout.ts`, unparented married-in spouses compute barycenters from a normalized downstream layer ratio (`nextLayer.length` vs. `prevLayer.length`) while parented partners use upstream parent-union indices. Adding relatives elsewhere shifts that ratio and flips Gen-3 couples left-to-right. Ties break purely by ID, `nudgeAdjacentSpousesOnLayer` skips adjacent couples, and `layer 0` is never processed.
- **`#64` (`UAT-03`) — Collapsible Inspector:** The right Inspector panel is fixed at `24rem` (`384px`), narrowing wide family trees on laptop viewports.
- **`#57` — Fit-to-screen zoom floor:** `MIN_CANVAS_SCALE` is clamped at `0.2` (`20%`), clipping edge cards on wide 50-person trees.
- **`#58` — `Link Existing Child` in Union Editor:** Recovering from malformed solo-parent unions has no action to move an existing child cleanly in 1 atomic undoable snapshot or remove a child row.
- **`#59` — Duplicate-name disambiguation & 50+ picker rendering:** `RelationshipFinderModal` uses native `<select>` dropdowns (affected by blank-option rendering quirks past ~38 items in Windows Chromium) with no birth year / *ooru* disambiguators, and `DiffPreviewPanel` lists colliding existing and newly extracted union member names identically before linking.

## What Changes

- **Shared API contract (`backend/src/familytree/models.py` + generated OpenAPI/TS):** Add optional `moveExistingChildren: bool | None = None` (treated as `false` when omitted or `null`) to `UnionUpdate` (`PATCH /api/unions/{unionId}`).
- **Atomic child reassignment (`backend/src/familytree/graph_engine.py`):** Support moving existing children out of prior parent unions in one SQLite snapshot when `moveExistingChildren=True`, automatically pruning empty solo source unions (`WARN_UNION_PRUNED`, `affected.prunedUnionIds`) and rolling back atomically on any invariant failure (`422`).
- **Deterministic couple-unit layout (`frontend/src/layout/pedigreeLayout.ts`):** Replace `nudgeAdjacentSpousesOnLayer` with `orderLayerWithCoupleUnits` across all layers (`0..L-1`), grouping same-row spouses into atomic horizontal units, enforcing male-left / female-right for 1-to-1 opposite-gender couples (ID tie-break otherwise), centering multi-spouse clusters (`Spouse 1 — Shared — Spouse 2`, ordered by earliest `startDate`, then `union.id`, then spouse `id`), strictly skipping cross-row unions (`T7c`) to preserve `y_parent < y_child`, and splitting conflicting double-crossed sibling-exchange units if a cycle threatens `birthOrderKnown`.
- **Collapsible Inspector & `5%` zoom floor (`frontend/src/`):** Add `isInspectorCollapsed` (open by default on desktop, **Hide Inspector** header button, docked **Show Inspector** edge tab when collapsed, auto-expand on card click, `+ Add Person`, and Search/Warning focus), lower `MIN_CANVAS_SCALE` to `0.05` (`5%`), and reconcile selection after `updateUnion` prunes a solo union.
- **`Link Existing Child` & child removal (`InspectorPanel.tsx`):** Add child row **Remove** button (with inline solo-union prune notice) and searchable `Link Existing Child` picker with inline detach/move confirmation prompt using `moveExistingChildren: true`.
- **Relationship Finder picker & AI Diff Preview polish (`RelationshipFinderModal.tsx`, `DiffPreviewPanel.tsx`, `personDisplay.ts`):** Replace native `<select>` dropdowns in Relationship Finder with accessible searchable scrollable `listbox` pickers carrying disambiguators (`aliases`, birth year, *ooru*, `Placeholder`), tag duplicate union member names as `(existing)` vs. `(new)` with a plain-English link hint in `DiffPreviewPanel`, and include disambiguators on **Link to Existing Person** options.
- **PRD amendment:** Amend `US-103` in `docs/PRD.md`.

## Impact

- **Issues:** `#64` (`UAT-03`, `UAT-04`, `UAT-05`), `#57`, `#58`, `#59`.
- **Specs:** `pedigree-layout-engine`, `tree-canvas-and-inspector`, `family-graph-domain`, `local-snapshot-api`.
- **Compatibility:** Backwards-compatible (`moveExistingChildren` defaults to `false` and is optional in OpenAPI/TS); Demo Mode stays 100% in-memory with zero `/api/` requests; `personal.db` never touched in tests or proofs.
