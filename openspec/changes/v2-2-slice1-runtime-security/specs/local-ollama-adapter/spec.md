# local-ollama-adapter Delta Specification

## MODIFIED Requirements

### Requirement: Manual Daemon Prerequisite and Automated Status/VRAM Check
The backend SHALL never spawn or manage the local Ollama server process and SHALL expose `GET /api/ingestion/status` checking `/api/tags` and `/api/ps` to report availability, missing model tags, optional background warm-up state (`warmingUp: bool = false`), and `WARN_VRAM_OFFLOAD` when `size_vram < size`.

#### Scenario: Report Ollama offline or model missing cleanly
- **WHEN** `GET /api/ingestion/status` runs while Ollama is stopped or the configured model tag is not pulled
- **THEN** the endpoint MUST return HTTP `200` with explicit availability state (`ollamaReachable`, `modelAvailable`, `warmingUp=false`) and actionable pull/start guidance without raising a 500 error

#### Scenario: Surface partial RAM offload warning from /api/ps
- **WHEN** `/api/ps` reports the active model loaded with `size_vram < size`
- **THEN** `GET /api/ingestion/status` MUST set `vramFullyResident=false` and emit `WARN_VRAM_OFFLOAD`

## ADDED Requirements

### Requirement: Non-Blocking Background Startup Warm-Up
When enabled via `FAMILYTREE_OLLAMA_WARMUP_ON_STARTUP` (default `true` in server startup, `false` in `create_app()` defaults for isolated tests), the backend SHALL start an idempotent, non-blocking background warm-up task during FastAPI `lifespan` that validates the loopback URL, probes `/api/tags` and `/api/ps`, exits immediately if Ollama is unreachable, the configured model is missing, or the model is already loaded, and otherwise holds the single-flight lock while issuing a zero-generation preload request to local Ollama. The task MUST cancel cleanly on shutdown and ALWAYS clear `warmingUp` in `finally` without retry loops or spawning `ollama serve`.

#### Scenario: Report warmingUp while preload is in progress and clear on completion
- **WHEN** the server starts with warm-up enabled, Ollama is reachable, the configured model is pulled but not yet loaded in `/api/ps`, and the preload request is still in flight
- **THEN** `GET /api/ingestion/status` MUST return HTTP `200` with `ollamaReachable=true`, `modelAvailable=true`, `modelLoaded=false`, `warmingUp=true`, and plain-English warm-up guidance; once preload completes or fails (or the server shuts down), `warmingUp` MUST reset to `false`

#### Scenario: Skip preload when Ollama is offline, model is missing, or already loaded
- **WHEN** warm-up probes `/api/tags` and `/api/ps` and finds Ollama unreachable, the model tag missing, or the model already resident
- **THEN** the adapter MUST NOT issue a preload request and `warmingUp` MUST remain `false`

### Requirement: Warm-Up UI Indicator and Personal-Mode-Only Polling
In Personal Mode only (zero network calls in Demo Mode), the frontend SHALL check `GET /api/ingestion/status` on startup and poll every `1.5s` only while `warmingUp=true` (stopping immediately on ready, offline, error, unmount, or entering Demo Mode). While warming up, the TopBar `Import from Notes (AI)` button SHALL display a `"Warming up..."` badge while remaining enabled, and `NoteImportModal` SHALL display a `"Warming up..."` status pill with plain-English guidance, allow typing/pasting notes, keep **Extract Proposal** disabled until `warmingUp=false`, and auto-poll so the button enables automatically without requiring a manual Retry click.

#### Scenario: Background status probe failure does not disrupt manual editing
- **WHEN** the startup background status check fails or Ollama is offline in Personal Mode
- **THEN** the workspace MUST NOT show a global error banner or block manual tree editing, and polling MUST stop immediately

#### Scenario: Demo Mode performs zero ingestion status calls
- **WHEN** the user is in Demo Mode
- **THEN** the frontend MUST NOT display a `"Warming up..."` badge and MUST make zero `GET /api/ingestion/status` requests
