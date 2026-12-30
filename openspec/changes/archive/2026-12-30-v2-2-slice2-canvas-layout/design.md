## Context

Slice 2 of `v2.2.0` builds on `main` after Slice 1 (`#63`, `#51`, `#54`) and follows the locked `/grill-me` owner decisions and `slice-swarm-workflow`.

## Decisions

### 1. Atomic Child Reassignment (`#58`)
- Add optional `moveExistingChildren: bool | None = None` to `UnionUpdate` (`PATCH /api/unions/{unionId}`), keeping it optional in `openapi.json` and `schema.d.ts` (`moveExistingChildren?: boolean | null`).
- Omitted, `null`, or `false` preserves `422 ERR_MULTIPLE_PARENT_UNIONS` for all existing callers.
- When `True` and `"childIds"` is present in `model_fields_set`:
  1. Run `_validate_union_local_fields(updated_union, people_by_id, allow_solo_childless=True)` first so invalid partner counts, duplicate IDs, or dangling UUIDs fail immediately with `422`.
  2. Detach any ID in `new_child_ids` from other unions (`u.id != union_id`), preserving remaining sibling order and `birthOrderKnown`, collecting modified source union IDs.
  3. Run `normalize_and_prune_unions` so any solo source union left with `(1 partner, 0 children)` is pruned automatically (`WARN_UNION_PRUNED`, `affected.prunedUnionIds`).
  4. Run `validate_graph` before returning; any failure (`ERR_ANCESTRY_CYCLE`, `ERR_CHILD_NOT_YOUNGER_THAN_PARENT`, etc.) aborts atomically with zero snapshot writes.
  5. Return sorted unique non-pruned modified union IDs in `affected.updatedUnionIds`.
- Single SQLite snapshot commit means 1-click Undo restores both the target union and any detached or pruned source union cleanly.

### 2. Same-Row Couple-Unit Grouping & Gender Ordering (`#64`, `UAT-04`, `UAT-05`)
- Root cause of `UAT-05`: unparented married-in spouses derived barycenters from normalized downstream layer ratios (`nextLayer.length` vs. `prevLayer.length`), while parented spouses used upstream parent indices; ties ignored gender; `nudgeAdjacentSpousesOnLayer` skipped adjacent couples; `layer 0` was skipped entirely.
- Replace `nudgeAdjacentSpousesOnLayer` with `orderLayerWithCoupleUnits`, run on **all layers `0..layers.length - 1`**:
  - Include a spouse edge `{p1, p2}` **only when both partners are real person nodes on that exact layer** (strictly skipping cross-row unions such as `T7c_reciprocal_collateral`).
  - Deduplicate repeated unions between the same pair (`T5`), keeping earliest `startDate` (`(year ?? Infinity, month ?? Infinity, day ?? Infinity)`), then smallest `union.id`.
  - Size-2 same-row couple: `male` left / `female` right for opposite binary genders (`(male, female)`), stable `compareIds` tie-break otherwise (same-gender, `unknown`, `non_binary`). Applies to ALL 1-to-1 same-row opposite-gender couples including cross-cousin diamonds (`T6`) and same-row uncle–niece unions (`T7a`/`T7b`).
  - Size `>= 3` same-row multi-spouse cluster: hub `H` (highest same-row spouse degree, tie-break `compareIds`) centered with spouses ordered by `(earliestStartDateKey, earliestUnionId, spouseId)` → `[S1, H, S2]` for 2 spouses, deterministic alternation around `H` for `>= 3` (or deterministic chain walk if no single hub dominates).
  - Unit barycenter: average `prevLayer` index of parented members first; fall back to normalized `nextLayer` index **only when no member in the unit has parents on `prevLayer`**.
  - Preserve `birthOrderKnown` left-to-right across sibling-couple units (including `union-to-child` dummy link nodes). If two distinct `birthOrderKnown` unions induce a unit-level ordering cycle (double-crossed sibling exchange), split only the cycle-participating couple unit(s) back to individual nodes and apply `enforceBirthOrderOnLayer(layer)`.

### 3. Collapsible Inspector & `5%` Zoom Floor (`#64` `UAT-03`, `#57`)
- `MIN_CANVAS_SCALE` drops from `0.2` to `0.05` (`5%`); `MAX_CANVAS_SCALE = 2.5` and `MIN_FOCUS_SCALE = 0.85` stay unchanged.
- `useWorkspace` owns `isInspectorCollapsed` (default `false`), `collapseInspector`, `expandInspector`, `toggleInspector`, auto-expanding in `selectPerson`, `selectUnion`, `startCreatePerson`, and `focusEntity` (when target entity exists).
- When collapsed, the `24rem` `<aside>` is omitted from flow so `.ft-canvas-pane` takes `100%` width and shows a docked **Show Inspector** button (`aria-expanded="false"`, `data-testid="inspector-expand-btn"`). When open, a compact header shows **Hide Inspector** (`aria-expanded="true"`, `data-testid="inspector-collapse-btn"`).
- `useWorkspace.updateUnion` calls `reconcileSelectionWithGraph(response.graph)` so pruning a solo union clears `selectedUnionId`.

### 4. Union Editor Child Management (`#58`)
- Each child row in `UnionEditor` gains a **Remove** button (`aria-label="Remove ${childName}"`) editing draft `childIds`, with an inline notice when saving a solo union with `0` children will prune it.
- Inline searchable `Link Existing Child` picker (disabled/hidden in Demo Mode; excludes partners & current children; displays disambiguators + current parent union).
- Parentless selection submits `onUpdateUnion(union.id, { childIds: [...current, id] })`.
- Selection with an existing parent union requires inline plain-English confirmation (**Move Child Here** / **Cancel**) explaining which union the child detaches from (and noting solo-union removal if applicable), submitting `moveExistingChildren: true`.

### 5. Relationship Finder Picker & AI Diff Preview Disambiguation (`#59`)
- Shared pure utility `frontend/src/utils/personDisplay.ts` (`formatPersonDisambiguator`, `formatPersonOptionText`, `matchesPersonQuery`, `comparePeopleForPicker`). Zero raw HTML/SVG strings.
- `RelationshipFinderModal` replaces both native `<select>` elements with accessible searchable scrollable `role="listbox"` / `role="option"` pickers (keyboard `ArrowUp`/`ArrowDown`/`Enter` + disambiguators + `Placeholder` badge) so `50–180+` people render cleanly with zero blank rows.
- `DiffPreviewPanel` annotates colliding names within each union's member lists as `(existing)` vs. `(new)` (with extra disambiguators when multiple existing or new share a name), displays a plain-English link hint when existing and new collide on a union row, and uses `formatPersonOptionText` for **Link to Existing Person** options.
- No breaking backend ingestion schema changes.
