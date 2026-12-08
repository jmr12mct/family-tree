# Design

## Context

See `proposal.md` for motivation and capability boundaries. This greenfield repository currently holds only `AGENTS.md`, `docs/PRD.md` (`v0.4.1`), accepted `ADR-001` and `ADR-002`, `.gitignore`, `README.md`, and `openspec/config.yaml`.

Technical implementation is governed by:
- **4-layer separation (`AGENTS.md` §2):** `Domain Schema (Pydantic v2 → OpenAPI → openapi-typescript)` → `Graph & Invariant Engine` → `Pure Layout Engine` → `UI Renderer`.
- **Toolchain (`ADR-001` §6.2, `ADR-002` §4):** Python 3.12 (`uv`, FastAPI, Pydantic v2, Uvicorn, stdlib `sqlite3`, `pytest`, `httpx`, `ruff`, `pyright`) and Node 24 (`npm`, React, Vite, strict TypeScript, `d3-dag ^2.0.0`, `openapi-typescript`, `vitest`, `@testing-library/react`, `eslint`).
- **Target Repository Layout:**
  ```text
  .env.example
  .pre-commit-config.yaml
  .github/workflows/ci.yml
  scripts/
    check_hygiene.py
    tests/test_check_hygiene.py
  backend/
    pyproject.toml
    openapi.json
    scripts/export_openapi.py
    src/familytree/
      __init__.py
      config.py
      models.py
      errors.py
      graph_engine.py
      storage.py
      middleware.py
      main.py
      routes/{health.py,graph.py,people.py,unions.py}
    tests/{test_schema_and_dates.py,test_invariants_and_merge.py,test_storage_and_undo.py,test_api_and_security.py,test_demo_fixtures.py}
  frontend/
    package.json
    tsconfig.json
    eslint.config.js
    vite.config.ts
    src/
      api/{schema.d.ts,client.ts}
      layout/{types.ts,pedigreeLayout.ts}
      layout/__tests__/{fixtures.ts,pedigreeLayout.test.ts}
      demo/fixtures.ts
      state/useWorkspace.ts
      components/{TopBar.tsx,WarningsBar.tsx,TreeCanvas.tsx,InspectorPanel.tsx,PartialDateInput.tsx,BackupModals.tsx,DemoBanner.tsx}
      components/__tests__/
  ```

## Goals / Non-Goals

**Goals:**
- Keep the domain invariant engine (`graph_engine.py`) and pedigree layout engine (`pedigreeLayout.ts`) 100% pure, synchronous, and I/O-free for deterministic unit and property verification.
- Guarantee zero schema drift between backend Pydantic models and frontend TypeScript via committed `backend/openapi.json` and `frontend/src/api/schema.d.ts`.
- Deliver Milestone 1 cleanly across two cohesive PR waves: **Wave 1** (Backend, Layout Engine, CI/Hygiene) and **Wave 2** (Canvas, Inspector, Demo, Backup UI, Full-Stack QA).

**Non-Goals:**
- No Milestone 2 kinship path resolver, bilingual `ta-IN` pack, local Ollama adapter, or `evals/` harness (`ADR-003`).
- No backend demo SQLite database, no M1 batch temp-ID mutation DSL, no optimistic locking (`baseGraphRevision`), no Web Workers, and no CI wall-clock timing assertions (`docs/PRD.md` §2).

## Decisions

### 1. Unified OpenSpec Blueprint with Two-Wave Execution (`Wave 1` → `Wave 2`)
- **Decision:** Model Milestone 1 (`US-101`–`US-106`) as one unified OpenSpec change (`m1-core-tree-mvp`) executed sequentially across two PR waves (`Wave 1`: Backend + Layout Engine + CI/Hygiene; `Wave 2`: UI Canvas + Inspector + Demo + Backup UI + QA).
- **Rationale:** The OpenAPI contract, `FamilyGraph` invariants, `AffectedEntities` envelope, and `d3-dag` fixed card dimensions couple backend, layout, and UI tightly. One unified OpenSpec prevents cross-slice spec drift while two PR waves keep implementation diffs reviewable.
- **Alternative Rejected:** Splitting into 3 separate OpenSpec proposals (`m1-core-backend-and-skeleton`, `m1-layout-and-canvas`, `m1-backup-ui-and-ci-gates`), which risks duplicating shared contracts or stalling mid-milestone if UI needs reveal subtle envelope requirements.

### 2. Pure Functional Domain Pipeline & SQLite WAL Snapshots (`ADR-001`)
- **Decision:** Every mutation runs inside `SnapshotStore` under an in-process `threading.Lock` + SQLite `BEGIN IMMEDIATE` transaction:
  `load head FamilyGraph → apply pure mutation → normalize & prune unions → validate_graph() → compute_warnings() → insert snapshot + trim > 100 rows`.
- **Envelope & Edge-Case Refinements:**
  - `AffectedEntities` in `GraphMutationResponse` explicitly carries `createdPersonId?`, `createdUnionId?`, `updatedPersonIds`, `updatedUnionIds`, `deletedPersonIds`, `deletedUnionIds`, and `prunedUnionIds` (separating direct `DELETE /api/unions/{id}` in `deletedUnionIds` from normalization pruning in `prunedUnionIds`).
  - `PATCH /api/people/{personId}` inspects Pydantic v2 `model_fields_set` to distinguish omitted `isLiving` / `deathDate` from explicit `null` or `true`.
  - `PATCH /api/unions/{unionId}` rejects `partnerIds: []` with `422 ERR_INVALID_PARTNER_COUNT` rather than silently orphaning children, while automatically pruning a union reduced to `1 partner + 0 children` (`WARN_UNION_PRUNED`).
  - `mergePeople` rejects unresolved `target.isLiving=true` vs. non-null `source.deathDate` with `422 ERR_LIVING_WITH_DEATH_DATE` unless `fieldOverrides` resolves the conflict, and validates post-merge `aliases <= 20` and `notes <= 4000`.
- **Alternative Rejected:** Mutable in-place SQLite entity tables (`people`, `unions`) with manual undo diffs. Whole-graph JSON snapshots keep validation, export, import, and stack-pop undo identical and atomic (`< 10 ms` per mutation up to 2,000 people).

### 3. Exact REST Payload & Error Contracts
- **Decision:** Expose the exact 14 endpoints specified in `ADR-001` §5.2 with uniform envelopes:
  - `WarningItem`: `{ code: WarningCode, message: string, entityIds: UUID[], fields?: string[] }`
  - `PersonDeleteImpactResponse`: `{ personId: UUID, partnerUnionCount: number, childUnionCount: number, wouldPruneUnionIds: UUID[] }`
  - `UnionDeleteImpactResponse`: `{ unionId: UUID, partnerCount: number, childCount: number }`
  - `ErrorResponse`: `{ error: { code: ErrorCode, message: string, details: Array<{ loc?: string[], msg: string, code?: string }> } }`
- **PII Scrubbing:** Custom FastAPI handlers for `RequestValidationError`, `AppError`, and unhandled `Exception` map failures strictly to `ErrorResponse` and never include Pydantic `input` values, query-parameter values, or SQLite parameters in responses or logs.

### 4. Pure TypeScript `d3-dag` Pedigree Layout Engine (`ADR-002`)
- **Decision:** Encapsulate `d3-dag ^2.0.0` behind `computeFamilyLayout(graph: FamilyGraph): LayoutResult` inside `frontend/src/layout/pedigreeLayout.ts`:
  - Canonical sort of `people` and `unions` by `id`; split into connected components packed left-to-right with `48 px` gutter (`24 px` outer canvas padding).
  - Bipartite DAG (`partner → unionHub → child`), emitting `childIds` in array order when `birthOrderKnown === true` and `id`-sorted order otherwise.
  - `layeringSimplex()` + `pedigreeLayering` bottom-up pull pass (aligning single/consecutive uncle-niece spouses onto the same row without breaking `y_parent < y_child`).
  - `decrossTwoLayer().order(twolayerAgg())` + 2 deterministic constrained barycenter sweeps enforcing `birthOrderKnown` slots across both `"node"` and `"link"` dummy nodes + adjacent-spouse nudging + final slot pass + `coordSimplex()`.
  - Fixed bounding boxes (`180×76 px` Person, `150×52 px` Placeholder, `16×16 px` Union hub) and `0.01 px` coordinate rounding.
  - Smooth SVG `<path>` bezier/orthogonal edge routing supporting cross-row partner anchors (`T7c` reciprocal diamonds) and CSS/SVG bounded ellipsis truncation matching exact card boxes.
- **Alternative Rejected:** `elkjs` (failed `birthOrderKnown` or blew latency/width budgets) and `@dagrejs/dagre` (failed `birthOrderKnown`), as empirically benchmarked in `ADR-002`.

### 5. Contextual Quick Actions via REST Primitives + Automatic Rollback
- **Decision:** Implement Inspector quick actions (`Add Spouse/Partner`, `Add Child`, `Add Parents`, `Add Sibling`) on the frontend by composing `POST /api/people`, `POST /api/unions`, and `PATCH /api/unions/{id}`. If creating the new person succeeds (step 1) and linking the union fails validation (step 2), the frontend immediately calls `POST /api/graph/undo` to roll back step 1 before displaying the error.
- **Rationale:** Achieves `< 30 min` manual entry for a 50-person family (`docs/PRD.md` §9) while strictly honoring the PRD non-goal against an M1 batch temp-ID mutation DSL (`docs/PRD.md` §2).
- **Alternative Rejected:** Adding a multi-entity batch DSL endpoint in M1, which duplicates validation surface and violates frozen PRD scope.

### 6. Client-Side Search & Read-Only In-Memory Demo Mode
- **Decision:**
  - **Search:** Execute case-insensitive substring/prefix search over `graph.people` (`displayName` + `aliases[]`) in frontend memory.
  - **Demo Mode:** Store `Simple Family` and `Tamil Multi-Generation` fixtures (`schemaVersion: 1`) in `frontend/src/demo/fixtures.ts`. In Demo Mode, `useWorkspace` reads purely from memory, blocks all backend calls, disables edit/delete/merge/import/undo controls with a clear banner prompt, and allows client-side sample JSON download. A backend `pytest` validates both exported/shared demo JSON fixtures against `validate_graph()`.
- **Rationale:** Client-side search eliminates URL query-param PII risk and works identically in Personal and Demo modes. Keeping Demo Mode read-only avoids duplicating `graph_engine.py` invariants in TypeScript and guarantees zero risk of polluting `personal.db`.
- **Alternative Rejected:** Backend demo database (`DemoDB` rejected in PRD §2) or duplicating `validate_graph()` in TypeScript (double maintenance and drift risk).

### 7. Cross-Platform Hygiene Guard & CI Gates
- **Decision:** Implement `scripts/check_hygiene.py` in pure Python stdlib supporting `--staged` (for `.pre-commit-config.yaml`) and `--tracked` (for GitHub Actions CI on Windows/Ubuntu). It verifies:
  1. No tracked/staged `.env` / `.env.*` (except `.env.example`), `*.db*`, `*.sqlite*`, `*.ged*`, `*.pem`, `*.key`, `data/personal/`, `exports/`, `backups/`, `logs/`.
  2. No common API-key/secret patterns (`AIza...`, `sk-...`, `ghp_...`, `AKIA...`, private key headers).
  3. Zero cloud AI SDK dependencies or imports (`google-genai`, `google.generativeai`, `anthropic`, `openai`, `boto3`, `azure`) inside `backend/`.
  4. CI runs OpenAPI export + `npx openapi-typescript` and asserts `git diff --exit-code` across `backend/openapi.json` and `frontend/src/api/schema.d.ts`.

## Risks / Trade-offs

- **Whole-graph snapshot writes on large trees** → Capped at `10,000` entities and `100` snapshots with `< 10 ms` expected serialization for personal trees (`100–2,000` people), keeping undo and export trivially reliable.
- **2-step quick action interrupted mid-flight** → Step-2 failure triggers immediate automatic `POST /api/graph/undo`; if network drops completely between step 1 and step 2, the 1-Click Undo button remains active so the user can revert cleanly.
- **SVG DOM performance on 200+ cards** → Memoize `computeFamilyLayout(graph)` by `snapshotId` / fixture key, and apply pan/zoom transforms to a single SVG `<g>` wrapper so dragging/zooming never triggers React card re-renders.
- **Windows SQLite WAL handle locks in `pytest`** → Explicitly close SQLite connections cleanly per request or store fixture teardown so temporary test directories remove cleanly on Windows.
- **Accidental PII in error responses or demo fixtures** → Enforce canary-PII negative tests across `422` and `500` paths and keep demo fixtures strictly fictional with zero real village/deity community proxies.

## Migration Plan

Greenfield repository launch (`schemaVersion: 1`):
1. First startup initializes `data/personal/personal.db` automatically with an empty `init` baseline snapshot.
2. Future Milestone 2 / v3 schema additions (`schemaVersion >= 2`) will apply deterministic forward-migration transforms inside snapshot load and `POST /api/graph/import`, preserving backward compatibility for all `schemaVersion: 1` JSON backups.
