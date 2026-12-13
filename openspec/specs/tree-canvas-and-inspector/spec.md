# tree-canvas-and-inspector Specification

## Purpose

Defines the interactive SVG tree canvas, client-side search, Person and Union Inspector workflows, contextual quick-add actions, placeholder promotion and merge UI, delete confirmations, warning bar, 1-click Undo UI, and frontend XSS/storage safeguards.

## Requirements

### Requirement: Interactive Canvas Navigation and Node Rendering
The canvas SHALL provide smooth pan, zoom, fit-to-screen, and focus-on-node navigation, rendering fixed `180x76 px` Person cards with ellipsis truncation, compact `150x52 px` placeholder cards, `16x16 px` union hubs, cross-row spouse edges, and an empty-state onboarding view when no people exist.

#### Scenario: Boot empty personal tree with onboarding actions
- **WHEN** the personal workspace loads with zero people
- **THEN** the canvas MUST display `+ Add First Person` and `Try Demo Family` actions cleanly

#### Scenario: Render placeholder and standard cards distinctly
- **WHEN** the graph contains both `isPlaceholder=true` and `isPlaceholder=false` people connected across cross-row or same-row unions
- **THEN** placeholder cards MUST render in compact dashed styling, standard cards MUST truncate overflowing text with ellipsis inside `180x76 px` bounds, and all edges MUST connect accurately

### Requirement: Client-Side Person Search and Autocomplete
The top bar SHALL provide instant case-insensitive client-side autocomplete matching `Person.displayName` and `Person.aliases[]`, displaying matched alias and `nativePlace` context and panning/zooming to select and center the chosen person without sending search queries to the backend.

#### Scenario: Locate relative by pet-name alias or patronymic initial
- **WHEN** a user types `"Kutty"` or `"R. Senthil"` into the search box and selects a result
- **THEN** the UI MUST match against `displayName` and `aliases[]` purely in memory, focus and select that node on the canvas, and issue zero backend search requests

### Requirement: Person Inspector and Liveness Form Safeguards
The Person Inspector SHALL support editing `displayName`, `aliases[]`, `gender`, `birthDate`/`deathDate` (`PartialDate` + `dateNote`), `nativePlace` (labeled with *Ooru* hint), `notes`, and a 3-state `Living` | `Deceased` | `Unknown` control that prevents invalid living-with-death-date states without locking the user out.

#### Scenario: Auto-switch Unknown to Deceased and allow reverting to Living
- **WHEN** a user enters a `deathDate` while status is `Unknown`, then clicks `Living`
- **THEN** entering `deathDate` MUST auto-switch status to `Deceased`, and clicking `Living` MUST clear any draft `deathDate` with a clear inline notice and disable `deathDate` inputs while `Living` is selected

### Requirement: Union Inspector and Ordered Sibling Controls
The Union Inspector SHALL allow selecting among multiple unions for a person, editing `unionType`, `unionStatus`, `startDate`, `endDate`, and `notes`, toggling `birthOrderKnown`, and reordering `childIds` explicitly via Move Up and Move Down controls.

#### Scenario: Reorder siblings and toggle birth order known
- **WHEN** a user selects a union, moves a child up in `childIds`, enables `birthOrderKnown`, and saves
- **THEN** the backend union MUST update `childIds` order and the canvas MUST immediately re-layout children in the updated left-to-right order

### Requirement: Contextual Quick Actions for Fast Family Entry
The Person Inspector SHALL offer contextual quick actions (`Add Spouse/Partner`, `Add Child`, `Add Parents` with an optional placeholder toggle, and `Add Sibling`) backed by atomic REST primitives, disabling `Add Parents` when a parent union already exists and rolling back partial step-1 creates on step-2 errors.

#### Scenario: Add sibling or parents in one workflow
- **WHEN** a user triggers `Add Sibling` on a person with no parent union or triggers `Add Parents` with placeholder mode
- **THEN** the UI MUST create the placeholder/parent person(s) and linking union cleanly so the new relative appears connected on the canvas

#### Scenario: Roll back partial quick-action step on validation failure
- **WHEN** step 1 creates a new person and step 2 linking fails server validation
- **THEN** the UI MUST automatically invoke Undo to remove the orphaned person and display the clear validation error

### Requirement: Placeholder Promotion, Merge Picker, and Delete Confirmations
The Inspector SHALL allow promoting placeholder people to named profiles, merging any person into another via a searchable duplicate picker with field-conflict overrides, and deleting people or unions only after displaying live `/delete-impact` counts in an explicit confirmation modal.

#### Scenario: Merge duplicate people with conflict resolution
- **WHEN** a user opens `Merge Duplicate`, selects a target person, chooses overrides for conflicting fields such as `nativePlace`, and confirms
- **THEN** the UI MUST submit `POST /api/people/merge`, close the modal, update the tree, and surface any merge warnings

#### Scenario: Confirm person deletion with live impact counts
- **WHEN** a user clicks delete on a person or union
- **THEN** the UI MUST fetch live `/delete-impact` counts, display how many unions or links will be affected or pruned, and execute deletion only after confirmation

### Requirement: Non-Blocking Soft Warnings and 1-Click Undo UI
The UI SHALL display deterministic soft warnings (`WARN_BIRTH_ORDER_DATE_CONFLICT`, `WARN_PARALLEL_COUSIN_UNION`, `WARN_AUNT_NEPHEW_UNION`, `WARN_UNION_PRUNED`, `WARN_MERGE_FIELD_CONFLICT`) in a collapsible alert bar with click-to-focus on affected entities, alongside a prominent 1-Click Undo button enabled whenever `canUndo` is `true`.

#### Scenario: Click warning to focus affected relative and undo last action
- **WHEN** a parallel-cousin or birth-order warning appears and the user clicks the warning item or clicks `Undo`
- **THEN** clicking the warning MUST focus the affected person or union, and clicking `Undo` MUST restore the prior snapshot and update `canUndo`

### Requirement: Frontend XSS and Local-Storage Privacy Guards
Frontend source code SHALL forbid `dangerouslySetInnerHTML`, `innerHTML`, raw HTML/SVG string interpolation, and storing personal family data in browser `localStorage` or `sessionStorage`, enforced statically by ESLint.

#### Scenario: Enforce static XSS and storage lint rules
- **WHEN** `npm run lint` runs against `frontend/src/`
- **THEN** any use of `dangerouslySetInnerHTML`, `innerHTML`, `localStorage`, or `sessionStorage` MUST fail lint

### Requirement: Canvas Anchor Selection, Language Pack Toggle, and Kinship Badges
In Personal Mode, the UI SHALL let users select any person as the kinship anchor (clearing or falling back cleanly if deleted), toggle between `en-generic` and `ta-IN` (`Romanized / தமிழ்`), view primary relationship badges directly on rendered cards, and automatically set the Canvas Anchor to the Note Import Anchor upon successful AI ingestion apply only when no Canvas Anchor is currently active.

#### Scenario: Switch language pack and delete active anchor safely
- **WHEN** a user anchors the tree on a person, toggles to `ta-IN`, and later deletes the anchored person
- **THEN** cards MUST display bilingual `ta-IN` badges while anchored, and deleting that person MUST clear or reassign the anchor cleanly with zero orphaned UI state

#### Scenario: Auto-sync Canvas Anchor after Note Import apply when unset
- **WHEN** no Canvas Anchor is active, the user imports notes anchored on person `P`, and clicks **Approve All** (vs. when another Canvas Anchor `Q` is already active)
- **THEN** the UI MUST automatically set Canvas Anchor to `P` so kinship badges appear immediately when unset, and MUST preserve existing Canvas Anchor `Q` when already set

### Requirement: Two-Person Relationship Finder Panel
In Personal Mode, the UI SHALL provide a searchable two-person Relationship Finder displaying ranked primary and `"also ..."` paths, hop counts, consanguineal vs. affinal distinction, and a clear message when no path exists within `8` hops.

#### Scenario: Inspect cross-cousin or uncle-niece paths in Relationship Finder
- **WHEN** a user selects two relatives connected via marriage and maternal uncle-niece lineage in Relationship Finder
- **THEN** the panel MUST display `Kanavar / கணவர்` (or `Wife`) first and list `"also Maama / மாமா (Mother's Brother)"` with exact hop counts

### Requirement: AI Note Import Modal and HITL Diff Preview UI
In Personal Mode, the toolbar SHALL provide an **Import from Notes (AI)** action showing live Ollama readiness (`Ready` / `Ollama off` + Retry / `Model missing`), English/Tanglish paste + optional anchor selection, stateless ambiguity & `"Link to Existing Person"` controls, overwrite/quarantine callouts, non-blocking inline Person (`Gender`, `Living`) and Union (`Type`, `Status`, **`Set Married · Active`**) overrides, and **Approve All** / **Reject All** actions.

#### Scenario: Resolve ambiguity and prevent approval until resolved
- **WHEN** extraction returns a two-sided ambiguity (`chithi`), an existing-field overwrite, and proposed people/unions with `unknown` fields
- **THEN** **Approve All** MUST stay disabled until the user selects a branch or **Skip**, overwrites MUST be highlighted clearly, inline Person/Union overrides and **`Set Married · Active`** MUST re-compile live without calling Ollama and without blocking **Approve All**, and **Reject All** MUST leave `personal.db` unchanged

### Requirement: Demo Mode Isolation for Backend-Powered M2 Features
While in read-only Demo Mode, **Import from Notes (AI)**, **Relationship Finder**, and **Anchor Kinship** controls SHALL remain disabled with clear explanatory guidance so Demo Mode continues to make zero backend API requests.

#### Scenario: Keep zero backend network calls in Demo Mode
- **WHEN** a user enters Demo Mode after Milestone 2 UI controls are added
- **THEN** M2 backend-powered actions MUST show disabled Personal-Mode guidance and Demo Mode MUST emit zero network requests to `/api/kinship/*` or `/api/ingestion/*`
