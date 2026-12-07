# ADR-001: Universal DAG Schema, Graph Invariants, Local SQLite Snapshot Storage & API Security Boundary

| Field | Value |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-12-07 |
| **Milestone** | Milestone 1 (v1 / Lean Core Tree MVP — `US-101` to `US-105`) |
| **Related Docs** | [`AGENTS.md`](../../AGENTS.md) · [`docs/PRD.md`](../PRD.md) · [`docs/adr/README.md`](README.md) |

> **Scope Note (Unified ADR-001):** Domain schema invariants, error codes, snapshot/undo semantics, and API response envelopes are tightly coupled across the M1 boundary. Keeping them unified in a single `ADR-001` (rather than splitting into `ADR-001a`/`ADR-001b`) prevents cross-document drift while preserving `ADR-002` for the layout benchmark spike and `ADR-003` for Milestone 2. Detailed request/response payloads and test matrices will live in `openspec/`.

---

## 1. Context & Architectural Drivers

Milestone 1 delivers a **local-first, deterministic Family Tree web application** (`US-101`–`US-105`) engineered for both personal genealogy and public-portfolio review:

1. **Strict 4-layer separation:** `Domain Schema (FastAPI OpenAPI → openapi-typescript)` → `Graph & Invariant Engine` → `Pure Layout Engine` (`ADR-002`) → `UI Renderer`.
2. **Dravidian / Tamil genealogy as flagship invariant stress test:** The v1 DAG must support ordered `childIds` + `birthOrderKnown`, `aliases[]`, `isPlaceholder` unknown-parent nodes, single-parent unions, remarriages, multiple concurrent active unions per person, disconnected forests, same-generation cross-cousin diamonds, and single, consecutive, and reciprocal inter-generational collateral unions (e.g., uncle–niece), while strictly blocking ancestry cycles, transitive ancestor–descendant unions, sibling unions, and dual-parentage (`> 1` parent union per child in v1).
3. **Zero partial writes & 1-click Undo:** Every mutation validates the entire resulting graph in memory before persisting an atomic snapshot.
4. **Local privacy & public-repo readiness:** FastAPI runs exclusively on `127.0.0.1`, stores personal data in gitignored local SQLite under `data/personal/`, enforces local CSRF/XSS/payload limits, and strips PII from error responses and logs.

---

## 2. Decision 1 — Canonical Domain Schema (`schemaVersion: 1`) & Entity Identifiers

### 2.1 Entity Identifiers: Lowercase Canonical UUIDv4
- All `Person.id` and `Union.id` values are server-generated lowercase canonical **UUIDv4** strings (`uuid.uuid4()`), validated as strict UUID strings on import/reference.
- **Alternative Rejected — ULID:** ULID embeds millisecond creation timestamps into entity IDs. In a genealogy backup exported to JSON, creation timestamps leak editing chronology and add an extra dependency without a sorting benefit (entities are already ordered deterministically by UUID or explicit `childIds`).

### 2.2 Root `FamilyGraph` Snapshot Format
The identical canonical JSON representation is used across SQLite `graph_json`, `GET /api/graph`, and `GET /api/graph/export` / `POST /api/graph/import`:

| Field | Type / Value | Constraints & Normalization |
|---|---|---|
| `schemaVersion` | `1` (integer literal) | Reject any value `!= 1` with `ERR_UNSUPPORTED_SCHEMA_VERSION`. |
| `people` | `list[Person]` | Unique `id` enforced (`ERR_DUPLICATE_ENTITY_ID`). Canonically sorted by `str(id)` on serialization. |
| `unions` | `list[Union]` | Unique `id` enforced (`ERR_DUPLICATE_ENTITY_ID`). Canonically sorted by `str(id)` on serialization (`partnerIds` and `childIds` preserve internal order). |

- **Scale Safety Caps:** Mutations and imports reject graphs exceeding **`10,000` people** or **`10,000` unions** (`422 ERR_VALIDATION_FAILED`) to bound in-memory validation and local SQLite snapshot serialization.
- **Alternative Rejected — `dict[UUID, Person]`:** Maps introduce redundant key-vs-`entity.id` mismatch bugs in Pydantic validation and OpenAPI codegen. Sorted lists keep JSON diffs deterministic and match OpenAPI array ergonomics cleanly.

### 2.3 `PartialDate` Schema & Normalization

| Field | Type | Default | Constraints & Normalization |
|---|---|---|---|
| `year` | `int \| None` | `None` | `1..9999` |
| `month` | `int \| None` | `None` | `1..12` |
| `day` | `int \| None` | `None` | `1..31` |
| `circa` | `bool` | `False` | Indicates approximate date |
| `dateNote` | `str \| None` | `None` | Trimmed, `1..200` chars; blank string normalizes to `None` |

**Validation & Normalization Rules:**
- `day` without `month` is rejected (`422 ERR_VALIDATION_FAILED`).
- `(year, month, day)` is validated against the Gregorian calendar (leap-year aware).
- Year-less `(month, day)` is permitted (including `month=2, day=29` for leap-day birthdays with unknown year).
- On create/update/import, if a `PartialDate` object has `year is None and month is None and day is None and dateNote is None`:
  - If `circa is False`, the whole `PartialDate` normalizes to `None`.
  - If `circa is True`, it is rejected (`422 ERR_VALIDATION_FAILED`) — `{circa: true}` with no date component or note is meaningless.

### 2.4 `Person` Schema, `isPlaceholder` & `isLiving` Rules

| Field | Type | Default | Constraints & Normalization |
|---|---|---|---|
| `id` | `UUID` | Server UUIDv4 | Immutable after creation |
| `displayName` | `str` | Required (see placeholder rule) | Trimmed, `1..120` chars |
| `aliases` | `list[str]` | `[]` | Max `20` entries; each trimmed `1..120` chars; case-insensitive deduplicated preserving first occurrence; excludes exact case-insensitive match of `displayName` |
| `isPlaceholder` | `bool` | `False` | Marks unknown-name parent/anchor individuals |
| `gender` | `Literal["male", "female", "non_binary", "unknown"]` | `"unknown"` | Closed enum |
| `birthDate` | `PartialDate \| None` | `None` | Validated `PartialDate` |
| `deathDate` | `PartialDate \| None` | `None` | Validated `PartialDate` |
| `isLiving` | `bool \| None` | `None` | `None` = unknown; subject to `deathDate` rule below |
| `nativePlace` | `str \| None` | `None` | Trimmed, `1..120` chars; blank normalizes to `None` |
| `notes` | `str \| None` | `None` | Trimmed, `1..4000` chars; blank normalizes to `None` |

**`isPlaceholder` Labeling & Promotion Rules:**
- On `POST /api/people`, if `isPlaceholder=True` and `displayName` is omitted or blank, the server assigns a deterministic default label by `gender`:
  - `"male"` → `"Unknown Father"`
  - `"female"` → `"Unknown Mother"`
  - `"non_binary"` / `"unknown"` → `"Unknown Parent"`
- Custom descriptive labels (e.g., `"Unknown Father of Raman"`) remain allowed while `isPlaceholder=True`.
- If `isPlaceholder=False`, `displayName` must be non-empty after trimming (`422 ERR_VALIDATION_FAILED`).
- Promoting a placeholder to a known person uses either `PATCH /api/people/{personId}` (`isPlaceholder=False` + real `displayName`) or `POST /api/people/merge`.

**`isLiving` vs. `deathDate` Reconciliation (`US-101` & `US-102`):**
- **UI Form Rule (Preventative UX):** The Inspector renders a 3-choice status selector (`Living` | `Deceased` | `Unknown`), hides/disables `deathDate` inputs when `Living` is selected, automatically switches `Unknown → Deceased` when a `deathDate` is entered, and keeps `Living` clickable (clearing any draft `deathDate` in the form with an inline notice rather than locking the user out).
- **Backend Safety Invariant:** Graph invariant unconditionally rejects any `Person` where `deathDate is not None and isLiving is True` (`422 ERR_LIVING_WITH_DEATH_DATE`), protecting JSON imports and future M2 AI extractions.
- On `POST /api/people` and `PATCH /api/people/{personId}` (inspecting Pydantic v2 `model_fields_set` to distinguish omitted fields from explicit `null` or `true`):
  - If the caller explicitly provides `isLiving=True` alongside a non-null effective `deathDate` → reject with `422 ERR_LIVING_WITH_DEATH_DATE`.
  - If the caller sets a non-null `deathDate` while `isLiving` is omitted (or `False` / `None`) → automatically coerce `isLiving = False`.

### 2.5 `Union` Schema

| Field | Type | Default | Constraints & Normalization |
|---|---|---|---|
| `id` | `UUID` | Server UUIDv4 | Immutable after creation |
| `partnerIds` | `list[UUID]` | Required | Length `1..2`; unique existing `Person.id`s (`ERR_SELF_PARTNER` / `ERR_DUPLICATE_PARTNER`). Multiple distinct unions between the same partner pair are allowed (e.g., divorce → remarriage). |
| `childIds` | `list[UUID]` | `[]` | Ordered list representing birth order; unique existing `Person.id`s (`ERR_DUPLICATE_CHILD`). |
| `birthOrderKnown` | `bool` | `False` | When `True`, `childIds` order is authoritative for layout left-to-right order and M2 kinship seniority. |
| `unionType` | `Literal["marriage", "partnership", "unknown"]` | `"unknown"` | Closed enum |
| `unionStatus` | `Literal["active", "divorced", "widowed", "unknown"]` | `"unknown"` | Closed enum |
| `startDate` | `PartialDate \| None` | `None` | Validated `PartialDate` |
| `endDate` | `PartialDate \| None` | `None` | Validated `PartialDate` |
| `notes` | `str \| None` | `None` | Trimmed, `1..4000` chars; blank normalizes to `None` |

---

## 3. Decision 2 — Deterministic Graph Invariant Engine, Pruning, Soft Warnings & `mergePeople`

All mutations operate via a pure functional domain pipeline:

```
load head FamilyGraph → apply mutation → normalize & prune unions → validate_graph() → persist snapshot
```

If `validate_graph()` returns any hard error, nothing is written and no snapshot is created.

### 3.1 Hard Invariants & Machine-Readable Error Codes

Let $G_{pc} = (V, E)$ be the directed parent-to-child graph where $(p, c) \in E$ iff $\exists u \in \text{unions}$ with $p \in u.\text{partnerIds}$ and $c \in u.\text{childIds}$. Let $\text{Anc}(x)$ be the strict ancestors of $x$ in $G_{pc}$ and $\text{Parents}(x) = \{ p \mid (p, x) \in E \}$.

| Code | HTTP | Trigger Condition |
|---|---|---|
| `ERR_VALIDATION_FAILED` | `422` | Pydantic field/type/length/date validation or scale cap failure |
| `ERR_UNSUPPORTED_SCHEMA_VERSION` | `422` | `schemaVersion != 1` on import or snapshot load |
| `ERR_DUPLICATE_ENTITY_ID` | `422` | Duplicate `Person.id` or `Union.id` in graph |
| `ERR_DANGLING_PERSON_REF` | `422` | `partnerIds` or `childIds` references a non-existent `Person.id` |
| `ERR_INVALID_PARTNER_COUNT` | `422` | `len(partnerIds) < 1` or `len(partnerIds) > 2` |
| `ERR_SELF_PARTNER` | `422` | `partnerIds` has length 2 with identical IDs (`[a, a]`) |
| `ERR_DUPLICATE_PARTNER` | `422` | Duplicate ID in `partnerIds` (alias/fallback if length > 2 or normalized check) |
| `ERR_DUPLICATE_CHILD` | `422` | Same `Person.id` appears more than once in a union's `childIds` |
| `ERR_EMPTY_SOLO_UNION` | `422` | Direct `POST /api/unions` with `len(partnerIds) == 1` and `len(childIds) == 0` |
| `ERR_MULTIPLE_PARENT_UNIONS` | `422` | **v1 invariant:** a person appears in `childIds` of `> 1` union |
| `ERR_ANCESTRY_CYCLE` | `422` | $G_{pc}$ contains any directed cycle of length $\ge 1$ (including person as own parent) |
| `ERR_ANCESTOR_DESCENDANT_UNION` | `422` | For 2-partner union $(a, b)$, $a \in \text{Anc}(b)$ or $b \in \text{Anc}(a)$ (transitive closure) |
| `ERR_SIBLING_UNION` | `422` | For 2-partner union $(a, b)$, $\text{Parents}(a) \cap \text{Parents}(b) \neq \emptyset$ (blocks full and half-sibling unions while allowing cross-cousins and single, consecutive, and reciprocal inter-generational collateral unions) |
| `ERR_LIVING_WITH_DEATH_DATE` | `422` | `Person.isLiving is True` paired with non-null `deathDate` |
| `ERR_DEATH_BEFORE_BIRTH` | `422` | `compare_partial_dates(deathDate, birthDate) == -1` |
| `ERR_CHILD_NOT_YOUNGER_THAN_PARENT` | `422` | `compare_partial_dates(child.birthDate, parent.birthDate) in {-1, 0}` |
| `ERR_UNION_END_BEFORE_START` | `422` | `compare_partial_dates(union.endDate, union.startDate) == -1` |
| `ERR_MERGE_SELF` | `422` | `mergePeople` called with `sourceId == targetId` |
| `ERR_MERGE_PARTNERS` | `422` | `mergePeople` called when `sourceId` and `targetId` are co-partners in any union |
| `ERR_NOT_FOUND` | `404` | Target `personId` / `unionId` does not exist |
| `ERR_NOTHING_TO_UNDO` | `409` | `POST /api/graph/undo` invoked when only baseline snapshot remains |
| `ERR_PAYLOAD_TOO_LARGE` | `413` | Request body exceeds endpoint byte cap |
| `ERR_UNSUPPORTED_MEDIA_TYPE` | `415` | Mutating `POST`/`PATCH` missing `application/json` `Content-Type` |
| `ERR_FORBIDDEN_ORIGIN` | `403` | Mutating request carries a non-allowlisted `Origin` header |

**Explicitly Permitted Topologies:**
- Single-parent unions (`1` partner + `>= 1` child) and `isPlaceholder=True` parents (`1..2` partners).
- Remarriages (including same-couple divorce followed by remarriage as separate `Union` records).
- Multiple concurrent `active` unions per person.
- Disconnected forests (multiple components with no connecting edges).
- Same-generation cross-cousin diamonds and single, consecutive, or reciprocal inter-generational collateral diamonds (e.g., maternal uncle marrying elder sister's daughter — $\text{Parents}(\text{uncle}) \cap \text{Parents}(\text{niece}) = \emptyset$ and neither is in $\text{Anc}$ of the other).

### 3.2 Global Union-Pruning Invariant
- **Persisted Invariant:** No saved snapshot may contain a union with `len(partnerIds) == 0` OR (`len(partnerIds) == 1 and len(childIds) == 0`).
- **Mutation & Delete Behavior:** After `DELETE /api/people/{id}`, `PATCH /api/unions/{id}`, or `POST /api/people/merge`, normalization automatically prunes any union matching the pruning condition, records its ID in `affected.prunedUnionIds`, and emits `WARN_UNION_PRUNED`.
- **Direct Union Creation (`POST /api/unions`):** Rejects `0` partners (`ERR_INVALID_PARTNER_COUNT`) and `1 partner + 0 children` (`ERR_EMPTY_SOLO_UNION`) with `422` rather than silently creating and immediately deleting a union.
- **Import (`POST /api/graph/import`):** Rejects `0`-partner unions at schema validation (`min_length=1`) so children are never silently orphaned; automatically prunes `(1 partner, 0 children)` unions during normalization with `WARN_UNION_PRUNED`.

### 3.3 Non-Blocking Soft Warnings
Warnings are **computed deterministically** (never persisted inside `graph_json`) using a strict partial-order comparator `compare_partial_dates(a, b) -> Literal[-1, 0, 1] | None`:
- Compares `year`; if equal and both have `month`, compares `month`; if equal and both have `day`, compares `day`; returns `None` when insufficient shared precision prevents strict ordering.
- `circa=True` does not suppress warnings when dates strictly violate chronological order.

| Code | Scope | Condition |
|---|---|---|
| `WARN_BIRTH_ORDER_DATE_CONFLICT` | Persistent graph | `union.birthOrderKnown is True` and $\exists i < j$: `compare(child[i].birthDate, child[j].birthDate) == 1` *(kept non-blocking so users can fix a sibling's birth year before reordering siblings)* |
| `WARN_PARALLEL_COUSIN_UNION` | Persistent graph | 2-partner union $(a, b)$ where a parent of $a$ and a parent of $b$ are full/half siblings sharing the same known gender (`male`+`male` or `female`+`female`) — structurally allowed for universality, surfaced as a Tamil double-check alert |
| `WARN_AUNT_NEPHEW_UNION` | Persistent graph | 2-partner union $(a, b)$ where one partner is a female sibling of the other partner's parent and the other partner has `gender == "male"` — structurally allowed, surfaced as a Tamil double-check alert (uncle–niece carries no warning) |
| `WARN_UNION_PRUNED` | Mutation response | One or more unions pruned during normalization |
| `WARN_MERGE_FIELD_CONFLICT` | Mutation response | `mergePeople` kept `target` value on differing non-empty `source` vs. `target` field without override |

### 3.4 Atomic `mergePeople(sourceId, targetId, fieldOverrides?)`
- **Preconditions:** Both IDs exist (`404` otherwise); `sourceId != targetId` (`ERR_MERGE_SELF`); `sourceId` and `targetId` are not co-partners in any union (`ERR_MERGE_PARTNERS`).
- **Field Resolution Rules:**
  - **Placeholder Promotion:** If `target.isPlaceholder` is `True` and `source.isPlaceholder` is `False`, `target` becomes `isPlaceholder=False` and adopts `source.displayName` (discarding the placeholder label). Otherwise `target.displayName` wins (unless overridden), and if `source.isPlaceholder` is `False` and `source.displayName` differs case-insensitively from the final `displayName`, `source.displayName` is added to `target.aliases`. Placeholder labels are never copied into `aliases`.
  - **`aliases`:** Case-insensitive deduplicated union of `target.aliases` and `source.aliases` (plus non-placeholder `source.displayName` if distinct), excluding the final `displayName`.
  - **Scalar fields (`gender`, `birthDate`, `deathDate`, `isLiving`, `nativePlace`):** Explicit `fieldOverrides` (if supplied) take precedence; otherwise missing (`None` or `gender == "unknown"`) fields on `target` are filled from `source`. When both carry distinct non-empty values and no override is supplied, `target` wins and `WARN_MERGE_FIELD_CONFLICT` is emitted naming the conflicting field(s).
  - **`notes`:** If only one is non-empty, keep it; if both are non-empty and identical, keep once; if both differ and no override is given, concatenate `target.notes + "\n\n---\n\n" + source.notes` (enforcing `4000`-char cap validation cleanly).
- **Union Rewiring & Validation:**
  - Replace every occurrence of `sourceId` with `targetId` in `partnerIds` and `childIds` across all unions, preserving first-seen order and deduplicating within each list.
  - Delete `source` from `people`, run global union pruning, and run full `validate_graph()`.
  - If `sourceId` and `targetId` were children in two distinct unions, `validate_graph()` rejects atomically with `ERR_MULTIPLE_PARENT_UNIONS`; if rewiring introduces a cycle or forbidden union, `validate_graph()` rejects atomically with zero writes.

### 3.5 Delete Impact & Detach Semantics
- **Person Delete (`DELETE /api/people/{personId}`):** Detaches `personId` from every `Union.partnerIds` and `Union.childIds`, removes the `Person`, and runs global union pruning (`affected.prunedUnionIds` returned).
- **Union Delete (`DELETE /api/unions/{unionId}`):** Removes only the `Union` record; all partner and child `Person` records remain intact.
- **Confirmation Previews:** `GET /api/people/{personId}/delete-impact` and `GET /api/unions/{unionId}/delete-impact` compute exact linked counts (`partnerUnionCount`, `childUnionCount`, `wouldPruneUnionIds`, `partnerCount`, `childCount`) so the UI confirmation dialog never relies on stale client state (`US-102`).

---

## 4. Decision 3 — Local SQLite Snapshot Storage & 1-Click Multi-Step Undo

### 4.1 Database Location & Pragmas
- Default path: `data/personal/personal.db` (overrideable via `FAMILYTREE_DB_PATH` for `pytest` isolation / custom local storage), gitignored via `data/*` and `*.db*` rules. Parent directory is created automatically at startup.
- Connection pragmas applied on initialization/connect:
  - `PRAGMA journal_mode = WAL;`
  - `PRAGMA synchronous = FULL;`
  - `PRAGMA busy_timeout = 5000;`

### 4.2 Single-Table DDL
```sql
CREATE TABLE IF NOT EXISTS graph_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    schema_version INTEGER NOT NULL,
    action_type TEXT NOT NULL,
    graph_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
```
- `action_type` is strictly a closed enum (`init`, `person_create`, `person_update`, `person_delete`, `union_create`, `union_update`, `union_delete`, `person_merge`, `graph_import`) — **zero PII** (no names, notes, or entity titles) is stored in snapshot metadata.
- On startup, if `graph_snapshots` is empty, a baseline row (`action_type = 'init'`, `schema_version = 1`, empty `FamilyGraph`) is inserted atomically.
- **Retention Cap:** Each committed mutation trims rows older than the most recent **`100` snapshots** (`DELETE FROM graph_snapshots WHERE id NOT IN (SELECT id FROM graph_snapshots ORDER BY id DESC LIMIT 100)`), ensuring `canUndo` supports up to `99` consecutive undo steps with bounded disk usage.

### 4.3 Concurrency & 1-Click Undo (`Stack-Pop` vs. `Append-Copy`)
- **Single-Writer Serialization:** An in-process `threading.Lock` paired with `BEGIN IMMEDIATE` serializes all writes cleanly and avoids SQLite write-lock races.
- **1-Click Undo Semantics (`POST /api/graph/undo`):**
  - Inside `BEGIN IMMEDIATE`, check `SELECT COUNT(*) FROM graph_snapshots`. If `<= 1`, rollback and return `409 ERR_NOTHING_TO_UNDO`.
  - Otherwise, delete the current head row (`DELETE FROM graph_snapshots WHERE id = (SELECT MAX(id) FROM graph_snapshots)`) and return the new head snapshot (`SELECT ... ORDER BY id DESC LIMIT 1`).
  - **Alternative Rejected — Appending a copy of snapshot `N-1`:** Appending a copy on Undo turns a second Undo click into a *Redo* (ping-ponging between `N` and `N-1` forever) unless a separate undo/redo cursor column and branch-truncation logic are added. Stack-pop gives deterministic multi-step undo (including undoing JSON imports) with zero extra columns. Redo is explicitly out of M1 scope and easy to add later if desired.

---

## 5. Decision 4 — REST API Contract, Response Envelope & OpenAPI→TS Codegen

### 5.1 Unified State & Mutation Envelopes
Every state read and mutation returns the authoritative graph state so the frontend never drifts on union pruning, placeholder defaults, `isLiving` coercion, or merges:

- **`GraphStateResponse`** (`GET /api/graph`):
  `{ snapshotId: int, canUndo: bool, graph: FamilyGraph, warnings: WarningItem[] }`
- **`GraphMutationResponse`** (all mutating `POST` / `PATCH` / `DELETE` endpoints):
  `{ snapshotId: int, canUndo: bool, graph: FamilyGraph, warnings: WarningItem[], affected: { createdPersonId?, createdUnionId?, updatedPersonIds: UUID[], updatedUnionIds: UUID[], deletedPersonIds: UUID[], prunedUnionIds: UUID[] } }`
- **Standardized PII-Safe Error Envelope** (`4xx`/`5xx`):
  `{ error: { code: str, message: str, details: [{ loc?: str[], msg: str, code?: str }] } }`

### 5.2 Milestone 1 Endpoint Surface

| Method & Path | Purpose | Status Codes |
|---|---|---|
| `GET /api/health` | Liveness + DB reachability check | `200` |
| `GET /api/graph` | Read head `FamilyGraph`, `canUndo`, and deterministic warnings | `200` |
| `POST /api/people` | Create `Person` (applying `isPlaceholder` & `isLiving` rules) | `201`, `413`, `415`, `422` |
| `PATCH /api/people/{personId}` | Partial update or placeholder promotion | `200`, `404`, `413`, `415`, `422` |
| `GET /api/people/{personId}/delete-impact` | Read linked counts & `wouldPruneUnionIds` before delete | `200`, `404` |
| `DELETE /api/people/{personId}` | Detach `Person` from unions, delete `Person`, prune unions | `200`, `404` |
| `POST /api/people/merge` | Atomic `mergePeople(sourceId, targetId, fieldOverrides?)` | `200`, `404`, `413`, `415`, `422` |
| `POST /api/unions` | Create `Union` (`1..2` partners; rejects `1 partner + 0 children`) | `201`, `413`, `415`, `422` |
| `PATCH /api/unions/{unionId}` | Update `partnerIds`, ordered `childIds`, `birthOrderKnown`, dates, status | `200`, `404`, `413`, `415`, `422` |
| `GET /api/unions/{unionId}/delete-impact` | Read linked partner/child counts before delete | `200`, `404` |
| `DELETE /api/unions/{unionId}` | Delete `Union` only (people remain intact) | `200`, `404` |
| `POST /api/graph/undo` | Pop head snapshot and restore previous state (`{}` JSON body) | `200`, `409`, `413`, `415` |
| `GET /api/graph/export` | Download canonical head `FamilyGraph` JSON (`Content-Disposition: attachment`) | `200` |
| `POST /api/graph/import` | Undoable atomic full-replace from canonical `FamilyGraph` JSON | `200`, `413`, `415`, `422` |

### 5.3 OpenAPI → TypeScript Drift Guard
- A deterministic Python script exports FastAPI's OpenAPI schema (`openapi.json`, checked into `backend/` or generated cleanly in CI), and `openapi-typescript` generates `frontend/src/api/schema.d.ts`.
- CI runs schema export + `openapi-typescript` generation and fails on `git diff --exit-code` if backend Pydantic schemas and committed TypeScript types diverge.

---

## 6. Decision 5 — Local Security, Privacy Boundary & Toolchain

### 6.1 Local-Only Runtime & Browser Security Guardrails
- **Loopback-Only Bind:** Uvicorn/FastAPI defaults to `127.0.0.1:8000` and refuses to boot if configured with a non-loopback host (`0.0.0.0`, LAN IP, etc.).
- **CORS Allowlist:** Defaults strictly to `["http://localhost:5173", "http://127.0.0.1:5173"]` (overrideable via `FAMILYTREE_ALLOWED_ORIGINS`, validated to loopback origins only; never `*` and never `allow_credentials=True` unless needed).
- **Local Browser CSRF Defense:**
  1. All `POST` and `PATCH` endpoints (including `POST /api/graph/undo`, which accepts `{}`) enforce `Content-Type: application/json` (`415 ERR_UNSUPPORTED_MEDIA_TYPE` otherwise), blocking simple cross-site HTML `<form>` submissions.
  2. Middleware validates the `Origin` header (and `Referer` origin when `Origin` is absent on browser requests) against the loopback allowlist on all mutating methods (`POST`, `PATCH`, `DELETE`), blocking `DELETE` or fetch-driven CSRF from untrusted websites (`403 ERR_FORBIDDEN_ORIGIN`). Non-browser CLI/test requests with no `Origin`/`Referer` continue to work on `127.0.0.1`.
- **Payload Size Caps:** Middleware enforces `256 KiB` on standard CRUD endpoints and `10 MiB` on `POST /api/graph/import` across both `Content-Length` and streaming body reads (`413 ERR_PAYLOAD_TOO_LARGE`).
- **PII-Safe Validation & Error Logging:**
  - Custom FastAPI `RequestValidationError` and unhandled exception handlers strip Pydantic's raw `input` echo, query-parameter values, and SQLite parameter traces from both HTTP responses and server logs — logging only route path, HTTP status, closed error code, and request latency.
- **Frontend XSS & Storage Guard:**
  - React forbids `dangerouslySetInnerHTML`, `innerHTML`, and raw HTML/SVG string interpolation (enforced via ESLint rules).
  - Personal tree data is never persisted in `localStorage` or `sessionStorage` (`AGENTS.md` §6).
- **Repo Hygiene Guard:** Pre-commit hook + CI check reject `.env*` (except `.env.example`), `*.db*`, `*.sqlite*`, `data/personal/`, and common credential/secret patterns.

### 6.2 Repository Layout & Toolchain Choice
- **`backend/` (Python 3.12 + `uv`):** `fastapi`, `pydantic>=2`, `uvicorn`, stdlib `sqlite3`, `pytest`, `ruff`, `pyright`.
- **`frontend/` (Node 24 + `npm`):** `react`, `vite`, `typescript` (`strict: true`), `vitest`, `eslint`, `openapi-typescript`.
- **Package Manager Note (`npm` vs. `pnpm`):** Standard `npm` (bundled with Node 24) is selected over `pnpm` so contributors and CI environments on Windows require zero extra global package-manager setup; this is easy to revisit before M1 scaffolding if `pnpm` workspaces are preferred.

---

## 7. Consequences, Trade-Offs & Sign-Off Readiness

- **Positive Consequences:**
  - Zero-drift type contract from Pydantic v2 → OpenAPI → TypeScript.
  - Pure, side-effect-free `validate_graph()` and `mergePeople()` functions enable fast, exhaustive property/invariant testing in `pytest` without SQLite or HTTP overhead.
  - Whole-graph JSON snapshots keep 1-click Undo, JSON backup export, and atomic import identical in representation and trivial to audit.
- **Accepted Trade-Offs:**
  - Whole-graph JSON serialization on each mutation is fast (`< 10 ms`) for target personal trees (100–2,000 people) and bounded up to the 10,000-entity cap; incremental event sourcing is unnecessary complexity for single-user local v1.
  - No Redo stack or multi-user `baseGraphRevision` optimistic locking in M1 (per `docs/PRD.md` §2 & §8).
- **Status & Next Gate:** `ADR-001` was accepted by the owner on `2026-12-07` (and synced to `docs/PRD.md` v0.4.1). Next gate: **`ADR-002` throwaway layout benchmark spike** comparing candidate layout engines across all 8 canonical topologies.
