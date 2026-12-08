# Spec Delta

## ADDED Requirements

### Requirement: Canvas Anchor Selection, Language Pack Toggle, and Kinship Badges
In Personal Mode, the UI SHALL let users select any person as the kinship anchor (clearing or falling back cleanly if deleted), toggle between `en-generic` and `ta-IN` (`Romanized / தமிழ்`), and view primary relationship badges directly on rendered cards.

#### Scenario: Switch language pack and delete active anchor safely
- **WHEN** a user anchors the tree on a person, toggles to `ta-IN`, and later deletes the anchored person
- **THEN** cards MUST display bilingual `ta-IN` badges while anchored, and deleting that person MUST clear or reassign the anchor cleanly with zero orphaned UI state

### Requirement: Two-Person Relationship Finder Panel
In Personal Mode, the UI SHALL provide a searchable two-person Relationship Finder displaying ranked primary and `"also ..."` paths, hop counts, consanguineal vs. affinal distinction, and a clear message when no path exists within `8` hops.

#### Scenario: Inspect cross-cousin or uncle-niece paths in Relationship Finder
- **WHEN** a user selects two relatives connected via marriage and maternal uncle-niece lineage in Relationship Finder
- **THEN** the panel MUST display `Kanavar / கணவர்` (or `Wife`) first and list `"also Maama / மாமா (Mother's Brother)"` with exact hop counts

### Requirement: AI Note Import Modal and HITL Diff Preview UI
In Personal Mode, the toolbar SHALL provide an **Import from Notes (AI)** action showing live Ollama readiness (`Ready` / `Ollama off` + Retry / `Model missing`), allowing English or Tanglish paste + optional anchor selection, stateless ambiguity & `"Link to Existing Person"` resolution, overwrite highlighting, quarantine notices, and **Approve All** / **Reject All** controls.

#### Scenario: Resolve ambiguity and prevent approval until resolved
- **WHEN** extraction returns a two-sided ambiguity (`chithi`) and an existing-field overwrite
- **THEN** **Approve All** MUST stay disabled until the user selects a branch or **Skip**, overwrites MUST be highlighted clearly, choosing a branch MUST re-compile live without calling Ollama, and **Reject All** MUST leave `personal.db` unchanged

### Requirement: Demo Mode Isolation for Backend-Powered M2 Features
While in read-only Demo Mode, **Import from Notes (AI)**, **Relationship Finder**, and **Anchor Kinship** controls SHALL remain disabled with clear explanatory guidance so Demo Mode continues to make zero backend API requests.

#### Scenario: Keep zero backend network calls in Demo Mode
- **WHEN** a user enters Demo Mode after Milestone 2 UI controls are added
- **THEN** M2 backend-powered actions MUST show disabled Personal-Mode guidance and Demo Mode MUST emit zero network requests to `/api/kinship/*` or `/api/ingestion/*`
