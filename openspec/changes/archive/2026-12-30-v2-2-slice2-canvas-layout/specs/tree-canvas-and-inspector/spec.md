# tree-canvas-and-inspector Delta Specification

## MODIFIED Requirements

### Requirement: Interactive Canvas Navigation and Node Rendering
The canvas SHALL provide smooth pan, zoom (`5%` / `0.05` minimum scale for Fit-to-screen and manual zoom-out; Focus stays `>= 85%`), fit-to-screen, and focus-on-node navigation, rendering fixed `180x76 px` Person cards with ellipsis truncation, compact `150x52 px` placeholder cards, `16x16 px` union hubs, cross-row spouse edges, and an empty-state onboarding view when no people exist.

#### Scenario: Boot empty personal tree with onboarding actions
- **WHEN** the personal workspace loads with zero people
- **THEN** the canvas MUST display `+ Add First Person` and `Try Demo Family` actions cleanly

#### Scenario: Render placeholder and standard cards distinctly
- **WHEN** the graph contains both `isPlaceholder=true` and `isPlaceholder=false` people connected across cross-row or same-row unions
- **THEN** placeholder cards MUST render in compact dashed styling, standard cards MUST truncate overflowing text with ellipsis inside `180x76 px` bounds, and all edges MUST connect accurately

#### Scenario: Fit wide 50-person tree below 20 percent zoom without clipping
- **WHEN** a user clicks **Fit to screen** on a wide graph requiring less than `20%` scale to fit the viewport
- **THEN** the canvas zoom scale MUST drop below `0.2` down to `0.05` (`5%`) so extreme edge cards remain visible

### Requirement: Union Inspector and Ordered Sibling Controls
The Union Inspector SHALL allow selecting among multiple unions, editing union metadata, toggling `birthOrderKnown`, reordering `childIds` via Move Up and Move Down controls, removing a child row (warning before pruning an empty solo union), and linking an existing child via a searchable picker with inline detach/move confirmation when already linked to another parent union.

#### Scenario: Reorder siblings and toggle birth order known
- **WHEN** a user selects a union, moves a child up in `childIds`, enables `birthOrderKnown`, and saves
- **THEN** the backend union MUST update `childIds` order and the canvas MUST immediately re-layout children in the updated left-to-right order

#### Scenario: Link parentless child or move existing child from solo union with confirmation
- **WHEN** a user opens **Link Existing Child** in Union Editor, searches for an existing person who already belongs to a solo-parent union, and selects them
- **THEN** the UI MUST show a plain-English confirmation explaining which union the child will be detached from (and that the empty solo union will be removed), and clicking **Move Child Here** MUST submit `PATCH /api/unions/{id}` with `moveExistingChildren: true` in one atomic undoable snapshot

#### Scenario: Remove child from union and clear stale selection if solo union pruned
- **WHEN** a user removes the only child from a solo-parent union and saves
- **THEN** the UI MUST show a prune notice before save and clear `selectedUnionId` cleanly once the union is pruned

### Requirement: Two-Person Relationship Finder Panel
In Personal Mode and in-memory Demo Mode, the UI SHALL provide a two-person Relationship Finder using custom searchable scrollable `listbox` pickers (`role="listbox"` / `role="option"` with keyboard navigation) rendering `50+` people without blank rows and displaying disambiguators (`aliases`, birth year, `nativePlace`, `Placeholder`), showing ranked primary and `"also ..."` paths, hop counts, and a clear message beyond `8` hops.

#### Scenario: Inspect cross-cousin or uncle-niece paths in Relationship Finder
- **WHEN** a user selects two relatives connected via marriage and maternal uncle-niece lineage in Relationship Finder
- **THEN** the panel MUST display `Kanavar / கணவர்` (or `Wife`) first and list `"also Maama / மாமா (Mother's Brother)"` with exact hop counts

#### Scenario: Render 60 people with duplicate-name disambiguators in Relationship Finder
- **WHEN** Relationship Finder opens on a tree with `60` people including two profiles sharing the same `displayName` with different birth years and `nativePlace` values
- **THEN** every option MUST render non-empty text with visible disambiguators so the user can distinguish and select either profile reliably

## ADDED Requirements

### Requirement: Collapsible Person and Union Inspector
The desktop workspace SHALL start with the Person/Union Inspector expanded, provide a **Hide Inspector** button in the Inspector header and a docked **Show Inspector** edge tab when collapsed (expanding the canvas to `100%` width), and auto-expand whenever the user clicks a person or union card, clicks `+ Add Person`, or jumps to a relative via Search or Warnings.

#### Scenario: Collapse Inspector for full-width canvas and auto-expand on card selection
- **WHEN** the user clicks **Hide Inspector** and subsequently selects a person card on the canvas or jumps via Search
- **THEN** collapsing MUST free full canvas width and display the **Show Inspector** edge button, and selecting a relative MUST auto-expand the Inspector cleanly

### Requirement: Duplicate-Name Disambiguation in AI Diff Preview
In `DiffPreviewPanel`, union member lists containing colliding display names SHALL annotate existing tree members as `(existing)` and newly proposed members as `(new)` (with extra disambiguators when multiple existing or new members share a name), display a plain-English hint on `Update union` rows when an existing and new person share the same name, and include disambiguators on **Link to Existing Person** options.

#### Scenario: Highlight existing vs new duplicate names before linking
- **WHEN** an `Update union` preview contains both an existing child and an unlinked newly extracted person sharing the same name
- **THEN** the row MUST label them `(existing)` and `(new)` and show a plain-English hint directing the user to **Link to Existing Person** above
