# Spec Delta

## MODIFIED Requirements

### Requirement: Loopback-Only Local Security Boundary
The backend SHALL bind strictly to a loopback host (default `127.0.0.1:8000`), restrict CORS and mutating request `Origin`/`Referer` checks to loopback origins (including same-origin `http://127.0.0.1:<port>` / `http://localhost:<port>` and Vite dev origins by default), require `application/json` on `POST`/`PATCH`, and enforce `256 KiB` CRUD and `10 MiB` import payload caps.

#### Scenario: Reject non-loopback host bind on startup
- **WHEN** the backend server configuration specifies a non-loopback host such as `0.0.0.0`
- **THEN** startup MUST refuse to bind and exit with an error

#### Scenario: Allow loopback same-origin and Vite dev requests while blocking untrusted origins
- **WHEN** a mutating request arrives from `http://127.0.0.1:8000` (same-origin) or `http://localhost:5173` (Vite dev) versus a non-allowlisted origin
- **THEN** loopback allowlisted origins MUST pass CSRF checks while non-allowlisted origins MUST be rejected with HTTP `403 ERR_FORBIDDEN_ORIGIN`

#### Scenario: Enforce Content-Type, Origin CSRF, and payload caps
- **WHEN** a mutating request arrives with non-JSON `Content-Type`, a non-allowlisted `Origin`, or a body exceeding `256 KiB` (or `10 MiB` for import)
- **THEN** the API MUST reject it with HTTP `415 ERR_UNSUPPORTED_MEDIA_TYPE`, `403 ERR_FORBIDDEN_ORIGIN`, or `413 ERR_PAYLOAD_TOO_LARGE` respectively, while permitting headerless local CLI requests

## ADDED Requirements

### Requirement: Static Frontend Asset Serving and API 404 Isolation
When a built `frontend/dist/` directory exists, the backend SHALL serve static frontend assets and SPA routes directly from FastAPI (`include_in_schema=False`) while returning standardized JSON `404` responses for unknown `/api/*` routes and preserving OpenAPI schema parity.

#### Scenario: Serve built SPA assets and fallback without polluting OpenAPI schema
- **WHEN** `frontend/dist/` is present and a caller requests `/`, static bundle assets, or an unknown non-API route while also inspecting `/openapi.json`
- **THEN** FastAPI MUST serve the built frontend `index.html` / static assets without including static routes in `openapi.json`

#### Scenario: Keep unknown API routes returning JSON 404
- **WHEN** `frontend/dist/` is present and a caller requests an unknown `/api/...` route such as `GET /api/nonexistent`
- **THEN** the backend MUST return HTTP `404` with a JSON error payload rather than serving the SPA `index.html`
