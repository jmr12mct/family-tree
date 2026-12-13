# Spec Delta

## MODIFIED Requirements

### Requirement: Canvas Anchor Selection, Language Pack Toggle, and Kinship Badges
In Personal Mode, the UI SHALL let users select any person as the kinship anchor (clearing or falling back cleanly if deleted), toggle between `en-generic` and `ta-IN` (`Romanized / தமிழ்`), view primary relationship badges directly on rendered cards, and automatically set the Canvas Anchor to the Note Import Anchor upon successful AI ingestion apply only when no Canvas Anchor is currently active.

#### Scenario: Switch language pack and delete active anchor safely
- **WHEN** a user anchors the tree on a person, toggles to `ta-IN`, and later deletes the anchored person
- **THEN** cards MUST display bilingual `ta-IN` badges while anchored, and deleting that person MUST clear or reassign the anchor cleanly with zero orphaned UI state

#### Scenario: Auto-sync Canvas Anchor after Note Import apply when unset
- **WHEN** no Canvas Anchor is active, the user imports notes anchored on person `P`, and clicks **Approve All** (vs. when another Canvas Anchor `Q` is already active)
- **THEN** the UI MUST automatically set Canvas Anchor to `P` so kinship badges appear immediately when unset, and MUST preserve existing Canvas Anchor `Q` when already set

### Requirement: AI Note Import Modal and HITL Diff Preview UI
In Personal Mode, the toolbar SHALL provide an **Import from Notes (AI)** action showing live Ollama readiness (`Ready` / `Ollama off` + Retry / `Model missing`), English/Tanglish paste + optional anchor selection, stateless ambiguity & `"Link to Existing Person"` controls, overwrite/quarantine callouts, non-blocking inline Person (`Gender`, `Living`) and Union (`Type`, `Status`, **`Set Married · Active`**) overrides, and **Approve All** / **Reject All** actions.

#### Scenario: Resolve ambiguity and prevent approval until resolved
- **WHEN** extraction returns a two-sided ambiguity (`chithi`), an existing-field overwrite, and proposed people/unions with `unknown` fields
- **THEN** **Approve All** MUST stay disabled until the user selects a branch or **Skip**, overwrites MUST be highlighted clearly, inline Person/Union overrides and **`Set Married · Active`** MUST re-compile live without calling Ollama and without blocking **Approve All**, and **Reject All** MUST leave `personal.db` unchanged
