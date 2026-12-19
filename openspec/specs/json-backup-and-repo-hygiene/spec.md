# json-backup-and-repo-hygiene Specification

## Purpose

Defines lossless UUID-preserving JSON backup export, undoable atomic full-replace JSON import with explicit UI confirmation, automated pre-commit and CI guards blocking PII, secrets, backend cloud SDKs, and schema drift, and the least-privilege public-repository security baseline.

## Requirements

### Requirement: Canonical Lossless JSON Backup Export
The application SHALL provide a backup export action that downloads the canonical head `FamilyGraph` JSON preserving `schemaVersion`, all entity UUIDv4 identifiers, ordered `childIds`, aliases, placeholders, partial dates, and notes.

#### Scenario: Export canonical backup preserving entity IDs
- **WHEN** a user triggers `Export JSON` in the UI or calls `GET /api/graph/export`
- **THEN** the backend MUST return `Content-Disposition: attachment` with valid `schemaVersion: 1` canonical JSON preserving every `Person.id` and `Union.id`

### Requirement: Undoable Atomic Validated JSON Import
The application SHALL provide a JSON import workflow requiring explicit UI confirmation before full-tree replacement, validating payload size (`10 MiB` cap), `schemaVersion`, schema rules, and all graph invariants atomically with zero partial writes on error and full 1-click Undo support.

#### Scenario: Reject invalid import without modifying stored tree
- **WHEN** a user uploads a JSON backup containing an ancestry cycle, `schemaVersion != 1`, or dangling ID and confirms import
- **THEN** the backend MUST return `422` with machine-readable error details, the stored tree MUST remain unchanged, and the UI MUST display the validation error

#### Scenario: Replace tree atomically and undo import
- **WHEN** a user imports a valid JSON backup after confirming replacement and then clicks `Undo`
- **THEN** import MUST commit a single `graph_import` snapshot replacing the tree cleanly, and clicking `Undo` MUST restore the exact pre-import tree

### Requirement: Automated PII, Secret, Cloud-SDK, and Schema-Drift Guards
The repository SHALL enforce cross-platform pre-commit and CI hygiene checks blocking `.env*` files (except `.env.example`), SQLite/GEDCOM/key files, `data/personal/`, `exports/`, `backups/`, `logs/`, secret patterns, backend cloud AI SDK dependencies or imports, and OpenAPI-to-TypeScript schema drift.

#### Scenario: Block staged database files, secrets, or backend cloud SDKs
- **WHEN** the repository hygiene check runs on staged or tracked files containing `*.db`, `.env.local`, an API key pattern, or a cloud SDK import in `backend/`
- **THEN** the check MUST exit non-zero and identify the violating file path or rule

#### Scenario: Fail CI when OpenAPI and TypeScript types diverge
- **WHEN** CI runs schema export and `openapi-typescript` generation against `frontend/src/api/schema.d.ts`
- **THEN** CI MUST fail if any uncommitted diff exists between generated and committed TypeScript API definitions

### Requirement: Least-Privilege CI & Public-Repository Security Baseline
The public repository SHALL maintain an explicit MIT `LICENSE`, least-privilege CI workflow token permissions (`permissions: contents: read`) on Node 24-compatible GitHub Actions (`@v7`), active `main` branch ruleset protections (`Protect main`), and automated GitHub repository security scanning controls.

#### Scenario: Enforce read-only CI workflow token permissions and root license
- **WHEN** repository governance and CI configuration are inspected on `main`
- **THEN** `.github/workflows/ci.yml` MUST declare `permissions: contents: read` and use Node 24-compatible major action versions (`actions/checkout@v7`, `actions/setup-python@v7`, `astral-sh/setup-uv@v7`, `actions/setup-node@v7`), a root MIT `LICENSE` file MUST be present, and the `Protect main` ruleset MUST require Pull Requests, linear history, no force pushes or deletions, and green `CI (ubuntu-latest)` and `CI (windows-latest)` checks

#### Scenario: Maintain active repository security scanning controls
- **WHEN** GitHub security settings are audited for the public repository
- **THEN** Secret scanning, Push protection, CodeQL Default Setup (Python and JavaScript/TypeScript), and Dependabot alerts MUST be enabled, and default `GITHUB_TOKEN` workflow permissions MUST remain read-only
