# synthetic-demo-mode Specification

## Purpose

Defines the personal-first workspace boot behavior and one-click, read-only in-memory Synthetic Demo Mode (`US-106`), enabling safe exploration of Simple Family and Tamil Multi-Generation presets with zero `personal.db` access.

## Requirements

### Requirement: Personal-First Boot and Strict DB Isolation
The application SHALL boot into the personal workspace backed by local SQLite (`data/personal/personal.db`, empty on first launch) and SHALL keep Demo Mode strictly in frontend memory with zero reads from or writes to `personal.db` or backend mutation endpoints.

#### Scenario: Enter and exit Demo Mode without touching personal storage
- **WHEN** a user switches into Demo Mode, browses presets, and switches back to Personal Tree
- **THEN** zero mutating API requests MUST be sent to the backend and the personal database MUST remain untouched

### Requirement: Curated Synthetic Presets and Persistent Banner
Demo Mode SHALL display a persistent `"DEMO MODE"` banner with a preset switcher between a Simple Family fixture and a fictional Tamil Multi-Generation Topology fixture (using aliases, patronymic initials, ordered siblings, remarriage, concurrent unions, placeholders, cross-cousin and uncle-niece diamonds, and zero real village/deity community proxies).

#### Scenario: Switch between Simple and Tamil Multi-Generation presets
- **WHEN** a user activates Demo Mode and toggles between `Simple Family` and `Tamil Multi-Generation`
- **THEN** the banner MUST remain visible, the canvas MUST render the selected synthetic preset cleanly, and exiting MUST return immediately to the personal workspace

### Requirement: Interactive Read-Only Exploration and Schema Validity
While in Demo Mode, users SHALL be able to pan, zoom, fit-to-screen, search (`displayName` + `aliases[]`), inspect all Person and Union fields read-only, and download a client-side sample JSON copy, while edit/create/delete/merge/import/undo controls remain clearly disabled; both presets MUST pass backend `schemaVersion: 1` invariant validation.

#### Scenario: Explore Demo Mode read-only while guarding edits
- **WHEN** a user searches for an alias or selects a relative in Demo Mode
- **THEN** the canvas MUST focus the relative and display full read-only details while create, edit, delete, merge, import, and undo controls remain disabled with guidance to return to Personal Tree

#### Scenario: Validate demo presets against backend domain rules
- **WHEN** automated CI tests validate both demo JSON fixtures against backend `FamilyGraph` and invariant rules
- **THEN** both presets MUST pass with zero hard invariant errors
