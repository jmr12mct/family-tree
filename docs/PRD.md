# Product Requirements Document (PRD): Family Tree AI Application

| Field | Value |
|---|---|
| **Status** | v0.8 (v2.1.0 Shipped & Tagged — Active Frozen Target: v2.2.0; Next Project: v3.0.0; Deferred: v3.1+; Full Obsidian Migration Complete) |
| **Repository** | `https://github.com/jmr12mct/family-tree.git` |
| **Project Constitution** | [`AGENTS.md`](../AGENTS.md) |
| **Target Stack** | React + Vite (TypeScript) UI · Python (FastAPI + Pydantic) Backend · Local SQLite Storage · Local Ollama (100% Local Runtime) + Offline CLI Evals (Gemini API / Optional One-Time Claude API Frontier Baselines Only) |
| **Visibility Strategy** | Public portfolio repository (GitHub Issue #10 security audit, MIT LICENSE, branch protection & CodeQL complete; zero real family PII or secrets in Git) |

---

## 1. Problem Statement, Delivery Context & Domain Glossary

Milestones 1, 2, and 2.1 (Waves 1–3, tagged `v2.1.0`) are shipped and archived under `openspec/changes/archive/`, governed by this PRD, accepted Architecture Decision Records (`docs/adr/`), and canonical OpenSpec specifications (`openspec/specs/`, where changes follow `propose → apply → verify → archive`).

This project builds a **Universal Family Tree AI Application**—a deterministic graph application with an LLM-assisted unstructured ingestion pipeline, **not** an autonomous agent. It is **designed and stress-tested around Tamil / South Indian (Dravidian) genealogy as the flagship domain standard and reference cultural pack**, because Dravidian kinship is a strict superset of Western genealogy: it requires relative sibling seniority even without birth dates, cross- vs. parallel-relative path tracking, inter-generational collateral unions, concurrent historical unions, pet-name aliases, and patronymic initials.

Personal family tree applications frequently fail in three ways:
1. **Fragile graph & UI coupling:** Adding non-trivial relationships (remarriages, concurrent unions, half-siblings, multi-generation trees, cross-cousin unions, or inter-generational collateral unions such as uncle–niece marriages) breaks hand-rolled layout math and corrupts bidirectional links, causing overlapping cards, skewed trees, and cascading UI regressions.
2. **Western-centric data models:** Schemas without ordered children, per-hop gender/seniority paths, aliases, or unknown-name placeholders cannot represent Indian/Tamil kinship accurately.
3. **High-friction data entry:** Manually clicking through multi-step forms to enter dozens of relatives from mixed-language notes or family conversations is tedious and error-prone.

**Why Python + React/TypeScript:** Chosen intentionally as an AI-engineering portfolio stack supporting Python AI/evaluation tooling (`FastAPI` + `Pydantic`) paired with a `React` + `Vite` (TypeScript) canvas UI and strict schema sharing via OpenAPI-to-TypeScript generation (`openapi-typescript`).

### Domain Glossary (For Engineers & Reviewers)

| Term | Plain-English Meaning & Relevance |
|---|---|
| **Dravidian Kinship (Cross vs. Parallel Relatives)** | Kinship depends on whether intermediate parents are same-sex (**parallel**: father's brother's children / mother's sister's children are called elder/younger brother or sister—*anna/thambi, akka/thangai*) or opposite-sex (**cross**: father's sister's children / mother's brother's children—*athai magan/magal, maaman magan/magal*). |
| **Inter-Generational Collateral Union (Diamond)** | Acyclic marriage between a collateral elder and younger generation relative, such as a maternal uncle marrying his elder sister's daughter (uncle–niece / *akka magal* marriage). Not a parent-child cycle; creates multiple simultaneous kinship paths (*diamond* / pedigree reconvergence) and may repeat in consecutive generations or reciprocally. |
| **Patronymic Initial (`R. Senthil`)** | Naming style where an initial denotes father's (or post-marriage husband's) given name. Differing initials across branches (e.g., `R. Senthil` vs. `M. Senthil`) often identify distinct cousins named after the same grandparent. |
| **Tanglish** | Romanized Tamil-English code-mixed prose written in Latin script (e.g., *"En periyappa oda second son Karthik lives in Chennai"*). |
| **Ooru (`nativePlace`)** | Ancestral hometown or village used by families to disambiguate branches. |
| **Core Tamil Kinship Examples (`ta-IN`)** | *appa/amma* (father/mother), *anna/thambi* (elder/younger brother), *akka/thangai* (elder/younger sister), *periyappa/chithappa* (father's elder/younger brother, or mother's elder/younger sister's husband), *periyamma/chithi* (mother's elder/younger sister, or father's elder/younger brother's wife), *maama* (mother's brother, father's sister's husband, or father-in-law), *athai* (father's sister, mother's brother's wife, or mother-in-law), *thatha/paati* (grandfather/grandmother), *marumagan/marumagal* (cross-nephew/cross-niece or son-/daughter-in-law—depends on anchor gender). |

---

## 2. Vision, Goals & Non-Goals

**Release Mapping:** `v1` = Milestone 1 (Lean Core Tree MVP) · `v2` / `v2.1.0` = Milestone 2 + Waves 1–3 (Shipped & Tagged) · `v2.2.0` = Frozen Product Polish, Extended Tamil Kinship & Applied AI Hardening (Active, Milestone `#6`) · `v3.0.0` = Local RAG, Graph Q&A, Clarification Helper & Case Study (Next Project, Milestone `#7`) · `v3.1+` = Deferred Future Backlog (Milestone `#8`).

### Vision
A local-first, privacy-preserving Family Tree web application where a **deterministic graph and proven layout engine** guarantees clean, zero-overlap visualization for arbitrary global and South Indian/Tamil topologies, and a **config-driven local LLM ingestion pipeline** translates unstructured English and Tanglish family narratives into validated, human-confirmed graph updates without leaking personal data to external clouds.

### Goals
- **Lean, rock-solid core tree first (M1):** Ship manual CRUD, unified `isPlaceholder=true` unknown-parent handling (`1..2` partners per union), atomic `mergePeople`, 1-click Undo, Search, JSON backup/import, in-memory Demo mode, and a zero-overlap layout engine tested across 8 canonical topologies before adding LLM complexity.
- **Universal DAG verified on Dravidian/Tamil kinship (M1–M2):** Represent any family using a versioned `Person` + `Union` Directed Acyclic Graph (DAG) with ordered `childIds` + `birthOrderKnown`, `aliases[]`, `isPlaceholder`, `PartialDate` + `dateNote`, optional `nativePlace`, and a canonical kinship path model powering a deterministic **bilingual `ta-IN` kinship pack** and **Relationship Finder** in M2.
- **Strict 100% local runtime privacy (M2):** Run all live personal ingestion exclusively against **localhost Ollama** (loopback URL validated; zero cloud SDKs or credentials in the web backend), using 1 config-selected local model with 1 fast same-model schema retry and graceful fallback to manual entry.
- **Deterministic evals & offline frontier baselines (M2):** Grade Stage 1 extraction claims and Stage 2 compiler/ambiguity outputs **100% deterministically** across `dev` and held-out `test` splits (English + Romanized Tanglish) against minimum accuracy floors and hallucination ceilings, comparing against offline **Gemini API** (and optional one-time **Claude API**) frontier baselines through the same deterministic scorer.

### Non-Goals (Explicitly Out of Scope)
- **No LLM-computed `(x, y)` coordinates, direct LLM writes to storage, or LLM resolution of ambiguous kinship rules.**
- **No cloud SDKs, cloud credentials, or cloud failover inside the live web backend** (cloud APIs live strictly in offline CLI `evals/` scripts running synthetic data only).
- **No autonomous agent loop in M1–M2** (a bounded read-only clarification agent is deferred to Future Backlog).
- **No mid-request VRAM model swapping, circuit breakers, or LLM-as-a-Judge in M2.**
- **No custom key-value `customFields` engine (use `notes`), no M1 batch temp-ID mutation DSL, no multi-user optimistic locking (`baseGraphRevision`), no backend demo database, and no Web Worker or CI wall-clock timing gates.**
- **No caste or gothram fields** (privacy and ethical hygiene for a future public portfolio repository).
- **No Tamil/lunar calendar date conversion engine** (`dateNote` is free text only).
- **No heavy phonetic/transliteration engine** and **no Tamil Unicode (`தமிழ்`) ingestion/gating in M2** (M2 live ingestion and gating evals are strictly English + Romanized Tanglish; Tamil Unicode script is deferred to v3).
- **No cloud SaaS hosting, multi-tenant auth, real-time collaboration, or real personal PII/secrets in version control.**
- **No model fine-tuning, GEDCOM (*Genealogical Data Communication*), photo galleries, life-event timelines, adoptive/step parentage typing, or additional regional packs (`hi-IN`, `en-IN`) in M1–M2** (deferred to Future Backlog).

---

## 3. Target Personas & Primary Workflows

| Persona | Goal | Core Workflow |
|---|---|---|
| **Family Historian (Primary User)** | Build, verify, and explore a personal Tamil or universal family tree locally without UI breakage, cloud lock-in, or privacy leaks. | **M1:** Add/edit relatives (birth order, aliases, placeholder parents, `mergePeople`, `nativePlace`, `dateNote`) & unions cleanly, search relatives, undo mistakes in 1 click, and export portable JSON backups. **M2:** Trace exact multi-path relationships in `en-generic` or bilingual `ta-IN` (`Periyappa / பெரியப்பா`), and paste messy English or Tanglish notes into local Ollama → resolve deterministic kinship choices & review diff preview → confirm & render cleanly. |
| **Engineering Reviewer / Hiring Manager (Public Case Study Reader)** | Evaluate production AI engineering rigor. | Inspect [`AGENTS.md`](../AGENTS.md), [`docs/PRD.md`](PRD.md), `docs/adr/`, `openspec/`, deterministic invariant & no-overlap tests, in-memory synthetic demo mode, two-stage LLM extraction → deterministic compiler + stateless re-compile, and committed deterministic `evals/reports/` scorecards comparing local models against offline frontier baselines. |

---

## 4. High-Level System Architecture

```mermaid
flowchart LR
    subgraph UI["Frontend: React + Vite (TypeScript)"]
        Layout["Pure Layout Engine"]
        Canvas["Interactive Canvas & Search"]
        Inspector["Inspector, Undo & M2 Diff Preview"]
        DemoData["In-Memory Synthetic Demo Fixtures"]
    end

    subgraph API["Backend: Python (FastAPI + Pydantic, 127.0.0.1 only)"]
        GraphEngine["Deterministic DAG, Invariants & Merge Engine"]
        Kinship["M2 Kinship & Term Resolver (en-generic + bilingual ta-IN)"]
        Compiler["M2 Deterministic Compiler & Stateless Re-Compiler"]
        Router["M2 Local Ollama Adapter (Loopback-Only + PII-Safe Logs)"]
    end

    subgraph Storage["Local Persistence (SQLite, Gitignored)"]
        PersonalDB["Local SQLite Snapshots (data/personal/personal.db)"]
    end

    subgraph RuntimeModels["Runtime Local Model (100% Local)"]
        Ollama["Local Ollama (127.0.0.1, config-selected model)"]
    end

    subgraph OfflineEvals["Offline CLI Eval Harness (evals/, Synthetic Data Only)"]
        EvalHarness["Deterministic Golden Eval Runner (dev / test splits)"]
        CloudBaseline["Offline Cloud Frontier Baselines (Gemini API + Optional Claude API)"]
    end

    GraphEngine --> Layout
    Layout --> Canvas
    Canvas <--> Inspector
    DemoData --> Layout
    Inspector <--> GraphEngine
    Inspector <--> Kinship
    Inspector <--> Compiler
    Compiler <--> Kinship
    Compiler <--> GraphEngine
    Compiler <--> Router
    GraphEngine <--> PersonalDB
    Router <--> Ollama
    EvalHarness <--> Router
    EvalHarness <--> Compiler
    EvalHarness <--> Kinship
    EvalHarness <--> Ollama
    EvalHarness <--> CloudBaseline
```

### Non-Negotiable Architectural Boundaries
1. **Strict 4-layer separation:** `Domain Schema (FastAPI OpenAPI → generated TS types via openapi-typescript)` → `Graph & Invariant Engine` → `Pure Layout Engine` → `UI Renderer`. Exact REST routes, HTTP status codes, and SQLite table DDL live in `ADR-001` and `openspec/`, not in this PRD.
2. **Universal DAG with unified unknown-parent & kinship invariants:** Every `Union` holds `1..2` partners via unified `isPlaceholder=true` unknown parents (zero `0`-partner unions), enforcing the **v1 invariant that a person appears as a child in at most one union** (adoption deferred to v3), permitting **multiple concurrent active unions per person**, disconnected forests, same-generation cross-cousin diamonds, and **single, consecutive, and reciprocal inter-generational collateral unions**, while banning ancestry cycles, **transitive** ancestor–descendant unions, and sibling unions.
3. **Practical local privacy & security boundary:** FastAPI binds strictly to `127.0.0.1` with localhost CORS allowlist and strict `application/json` `Content-Type` on mutating endpoints; the Ollama client enforces loopback-only URL validation (`127.0.0.1` / `localhost` / `::1`) and zero cloud SDKs/keys exist in the web backend; React forbids raw HTML/SVG string interpolation (XSS guard); backend logs strip raw user notes, raw LLM responses, JSON parse snippets, DB parameter traces, and query-param PII; personal data persists exclusively in gitignored SQLite under `data/personal/` (including WAL/SHM/journal suffixes in `.gitignore`).

---

## 5. Release Milestones & User Stories (GitHub Projects Mapping)

Each Milestone maps to a **GitHub Milestone (Epic)**; each User Story (`US-*`) maps to one or more **GitHub Issues** refined via **OpenSpec** prior to implementation.  
**Priority Gate Policy:** **`P0`** stories are mandatory milestone completion gates; **`P1`** stories are post-core polish within the milestone (non-blocking for core completion).

### Milestone 1 (v1 / Lean Core Tree MVP): Deterministic DAG, Proven Layout & Local Persistence — Complete (Shipped)
*Goal: Deliver a fast, zero-overlap Family Tree app with unified placeholder handling, `mergePeople`, undo, search, JSON backup, and full test coverage before introducing kinship packs or LLM complexity.*

| ID | User Story | Priority | Acceptance Criteria |
|---|---|---|---|
| **US-101** | **Versioned Universal DAG Schema, CRUD/Merge API & Local Snapshot Storage:** As a user, I want my people and family unions stored in a versioned local database capturing aliases, birth order, and placeholder ancestors so my data survives restarts cleanly. | **P0** | - Defines integer `schemaVersion` (`1`).<br>- `Person`: `id` (UUIDv4/ULID), `displayName`, `aliases[]` (pet names like *Kutty*, patronymic initials like `R. Senthil`), `isPlaceholder` (boolean flag for unknown-name individuals), `gender` (`male \| female \| non_binary \| unknown`), optional `birthDate`/`deathDate` as `PartialDate {year?, month?, day?, circa?, dateNote?}` (year-less month/day permitted), optional `isLiving` (setting `deathDate` forces `isLiving=false`), optional `nativePlace` (*ooru*), and `notes`.<br>- `Union`: `id`, `partnerIds` (cardinality `1..2`), **ordered `childIds` representing birth order** + `birthOrderKnown` boolean flag, `unionType` (`marriage \| partnership \| unknown`), `unionStatus` (`active \| divorced \| widowed \| unknown`), and optional `startDate`/`endDate`/`notes`.<br>- Exposes clean Person/Union CRUD + atomic `mergePeople`/promote API; FastAPI OpenAPI spec generates TypeScript types (`openapi-typescript`) enforced by a CI drift check.<br>- Persists append-only versioned whole-graph snapshots in gitignored local SQLite (`data/personal/personal.db`, rolling retention cap e.g. 100 snapshots), enabling pre-commit validation, canonical JSON backup parity, and 1-click Undo. Exact routes, status codes, and DDL live in `ADR-001` / `openspec/`. |
| **US-102** | **Deterministic Graph, Invariant & Merge Engine:** As a user, I want adding, editing, merging, and deleting relatives to remain mathematically consistent so links never silently corrupt. | **P0** | - Atomic updates maintain strict referential integrity between `Person` and `Union`.<br>- Hard rejections with machine-readable error codes for: ancestry cycles, **transitive** ancestor–descendant unions (e.g., parent–child, grandparent–grandchild), sibling unions, self-partnering, duplicate partner or child IDs within a union, dangling IDs, `isLiving=true` paired with non-null `deathDate` (prevented in UI via `Living`/`Deceased`/`Unknown` state control), impossible chronology (`deathDate < birthDate`, `child.birthDate <= parent.birthDate`, `union.endDate < union.startDate`), and the **v1 invariant that a person is a child in at most one union**.<br>- Explicitly permits: single-parent unions (`1` partner + `≥ 1` child), `isPlaceholder=true` parents (`1..2` partners per union), remarriages (including same-couple divorce → remarriage as separate unions), **multiple concurrent active unions per person**, disconnected forests, cross-cousin diamonds, and **single, consecutive, and reciprocal inter-generational collateral unions**.<br>- **Global union-pruning invariant** (enforced across all edits, deletes, merges, and imports): prune any union with `0` partners OR (`1` partner AND `0` children).<br>- Non-blocking soft warnings for `birthOrderKnown=true` contradicting `birthDate`s and culturally-aware double-check alerts on parallel-cousin or aunt–nephew unions.<br>- Person deletion and direct Union deletion require confirmation with linked-entity counts before detaching/pruning. Atomic `mergePeople`/promote-placeholder transfers non-empty fields cleanly, re-wires unions without duplicates, and validates all invariants before commit. |
| **US-103** | **Proven Deterministic Layout Engine:** As a user, I want the tree layout to stay clean and readable across complex generations and remarriages without overlapping cards. | **P0** | - Pure deterministic layout function selected via throwaway benchmark spike in `ADR-002`.<br>- Preserves `Union.childIds` left-to-right order when `birthOrderKnown=true`, using stable ID ordering strictly for tie-breaking when `birthOrderKnown=false` or across unrelated unions/components.<br>- Groups partners into **same-row couple units** across **all layout layers (`0..layers.length - 1`)** strictly when both partners are real person nodes on that exact layer (skipping cross-row inter-generational collateral unions so `y_parent < y_child` is never violated). Orders 1-to-1 same-row opposite-gender couples strictly **male left / female right** (stable ID tie-break for same-gender, `unknown`, or `non_binary`), and centers multi-spouse same-row clusters on the shared partner (**Spouse 1 — Shared — Spouse 2**, ordered by earliest `startDate`, `union.id`, then spouse `id`). Computes unit barycenters from parented members' previous-layer indices first (falling back to normalized next-layer positions only when no member has parents on the previous layer), and splits only cycle-participating couple units if two `birthOrderKnown` unions induce a double-crossed sibling-exchange cycle.<br>- Automated `vitest` suite asserts **zero bounding-box overlaps** (cards + union hubs, min gutter `> 0` px), **strict `y_parent < y_child` monotonicity**, and **valid connected edges** as **hard invariants** across **8 canonical topologies**: (1) empty & single node, (2) minimal trio, (3) 3-generation tree, (4) large sibling group (`≥ 6` siblings), (5) **remarriage, concurrent unions & half-siblings**, (6) same-generation cross-cousin diamond, (7) **single, consecutive, and reciprocal inter-generational collateral unions (uncle–niece / aunt–nephew diamonds)**, and (8) disconnected forest & post-delete/post-merge states.<br>- Same-row horizontal spouse alignment is a **best-effort soft objective** (gracefully rendering cross-row spouse edges when reciprocal collateral unions prevent exact row equality).<br>- Fixed card bounding boxes with ellipsis truncation matching rendered DOM; visual rows remain purely layout-driven (no single biological generation number). Benchmark `< 250 ms` warm p95 on 150–200 people during the `ADR-002` spike only (no CI timing gate or Web Worker). |
| **US-104** | **Interactive Canvas, Inspector, Search & 1-Click Undo:** As a user, I want to pan, zoom, search relatives, edit profiles cleanly, and undo mistakes in one click so building my tree is fast and safe. | **P0** | - Smooth pan, zoom, fit-to-screen, compact visual styling for `isPlaceholder=true` parent nodes, and zero raw HTML/SVG string interpolation.<br>- **Person Search / Autocomplete** (matching `displayName` + `aliases[]`) to jump to and focus any node.<br>- Person & Union Inspector handles multi-union selection, ordered `childIds` / `birthOrderKnown` ordering, `aliases[]`, `isPlaceholder` promotion & `mergePeople` picker, `nativePlace`, `PartialDate`/`dateNote`, `unionType`/`unionStatus`, and `notes`.<br>- **1-Click Undo** button restores the previous snapshot cleanly (append-only snapshot history, including undo of JSON imports). |
| **US-105** | **Versioned JSON Backup Export, Validated Import & PII/Secret Guard:** As a user, I want to export my tree as JSON, restore it safely, and block accidental PII commits so my personal data stays under my control. | **P0** | - Export downloads canonical head-snapshot JSON preserving stable entity UUIDv4/ULIDs and all `US-101` fields.<br>- Import performs **undoable atomic full-replace** after explicit UI confirmation, validating payload size cap, `schemaVersion`, full Pydantic schema, and all `US-102` invariants before committing (zero partial writes on failure).<br>- Repo hygiene guardrails (local pre-commit hook + CI check) block `.env*`, SQLite files (`*.db*`, `*.sqlite*`), `data/personal/` artifacts, and leaked secret patterns from ever entering Git. |
| **US-106** | **In-Memory Synthetic Demo Mode:** As a user or reviewer, I want to explore a built-in synthetic sample family without risking real personal data in Git or polluting my personal DB. | **P1** | - App boots into the personal workspace (`data/personal/personal.db`, empty on first launch).<br>- One-click Demo switcher loads an **in-memory frontend synthetic fixture** (including both a simple sample and a fictional multi-generation Tamil-topology preset with aliases, remarriage, placeholders, and cross-cousin/uncle–niece diamonds—using zero real village/deity community proxies) with a persistent **"DEMO MODE"** banner—never writes to or reads `personal.db`. |

---

### Milestone 2 (v2 / Kinship Engine, Bilingual `ta-IN` Pack, Local AI Ingestion & Deterministic Evals) — Complete (Shipped)
*Goal: Add canonical multi-path kinship + bilingual Tamil labels, local-only Ollama note ingestion with stateless Stage 2 disambiguation, HITL diff preview, PII-safe logs, and 100% deterministic golden evals.*  
*Post-M2 Dogfooding Polish:* Wave 1 shipped and archived at [`openspec/changes/archive/2026-12-13-m2-1-ingestion-kinship-polish/`](../openspec/changes/archive/2026-12-13-m2-1-ingestion-kinship-polish/); Wave 2 (QA kinship fixes, cross-cousin evals, offline Demo Mode kinship & 1-command local startup) shipped and archived at [`openspec/changes/archive/2026-12-14-m2-1-wave2-kinship-evals-usability/`](../openspec/changes/archive/2026-12-14-m2-1-wave2-kinship-evals-usability/); Wave 3 (Tamil genealogy review gate, deterministic gender inference, 3-model scorecard & 50-person live Tamil tree dogfooding in `22m 26s`) shipped and archived at [`openspec/changes/archive/2026-12-21-m2-1-wave3-metadata-and-dogfooding/`](../openspec/changes/archive/2026-12-21-m2-1-wave3-metadata-and-dogfooding/).

| ID | User Story | Priority | Acceptance Criteria |
|---|---|---|---|
| **US-201** | **Canonical Multi-Path Kinship Engine, Bilingual `ta-IN` Pack & Relationship Finder:** As a user, I want accurate multi-path relationship labels in English or bilingual Tamil and a two-person Relationship Finder so diamond and cousin paths are crystal clear. | **P0** | - Canonical path model records `(egoGender, targetGender, per-hop gender/edgeType/seniority, egoVsTargetSeniority, internal parentVsTargetSeniority)`.<br>- Seniority resolution rule: use ordered `Union.childIds` when `birthOrderKnown=true` (emitting a soft warning if `birthDate`s contradict), use unambiguous `PartialDate`/`circa` years when `birthOrderKnown=false` or across different unions, and fall back deterministically to `seniority: unknown` for dateless cross-union half-siblings. On `4`-hop parallel aunt/uncle paths, compare **only** the cousin's `birthDate` to ego's parent's `birthDate` (never infer from grandparent sibling seniority).<br>- Bounded path enumeration (max `8` hops, top `5–10` paths, consanguineal + `≤ 1` affinal hop for `4..8` hops and bounded `≤ 2` affinal hops strictly within `≤ 3` hops for `Sagalai`/`Orappadi`, collapsing trivial co-parent, spouse-backtrack, `sibling → up`, and `spouse → spouse` remarriage detours).<br>- **Four-tier primary label + `"also ..."` precedence:** direct `1`-hop (spouse / parent / child / sibling) > shortest consanguineal path > `1`-affinal path (Tier 3) > `2`-affinal path within `≤ 3` hops (Tier 4), with canonical hop-shape tie-breaking and 100% Canvas-vs-Finder parity.<br>- Expanded deterministic `ta-IN` pack & shared reverse lexicon (`UAT-08` architecture: deterministic `tamil_pack.py` rules + Slice 5 lexicon pre-scan grounding + `v3.0.0` Stage A cards; broader audit incl. *Sammandhi* tracked in `#80`) renders **bilingual labels (e.g., `Periyappa / பெரியப்பா`, `Sagalai / சகலை`, `Orappadi / ஓரப்படி`, `Kollu Thatha / கொள்ளுத் தாத்தா`, 4-hop parallel classificatory aunts/uncles with locked `Marumagan`/`Marumagal` vs. `Cousin's Son`/`Cousin's Daughter` reverse labels)** with an `en-generic` ↔ `ta-IN` toggle, exact lineage chains in `englishGloss`, and deterministic neutral/English fallbacks for `non_binary`/`unknown` gender, mismatched `Sagalai`/`Orappadi` ego gender, `unknown` seniority, parent's cross-cousins, or out-of-vocabulary paths.<br>- Deterministic **Relationship Finder** UI (two-person search + per-path hop counts) + canvas anchor selection with delete fallback. |
| **US-202** | **Local Ollama Adapter & Honest Single-GPU Recovery:** As an engineer, I want strict loopback-only local model execution with fast same-model error recovery and graceful manual fallback so ingestion never stalls or leaks personal data. | **P0** | - Single provider-agnostic adapter interface (zero raw SDK imports in domain/UI; adapter choice & pinned tags in `ADR-003`).<br>- **100% Local Runtime Boundary:** Live FastAPI backend supports **localhost Ollama only**, enforces mandatory loopback URL validation (`127.0.0.1` / `localhost` / `::1`), and contains **zero cloud SDKs or cloud keys**.<br>- Config-selected local model profile executes with `temperature=0`, capped `num_ctx` (`4096`–`8192`), `num_predict` cap, programmatic `GET /api/ps` VRAM check, single-flight GPU lock (`max_concurrent=1`), thinking-mode stripping, and 60–90s timeout.<br>- On schema/parse failure, runs **1 fast retry on the same loaded model** injecting the validation error (no mid-request VRAM swap, no circuit breaker); if Ollama is unreachable, degrades cleanly to manual entry. |
| **US-203** | **Two-Stage Unstructured Ingestion (Raw LLM Extraction → Deterministic Compiler & Stateless Re-Compile):** As a user, I want to paste raw English or Tanglish notes and get deterministically resolved, conflict-checked graph proposals. | **P0** | - **Stage 1 (Probabilistic Edge):** Receives the sanitized English or Romanized Tanglish note, optional `anchorPersonId` summary, bounded **1-hop `<ANCHOR_CONTEXT>`** (max `20` relatives/unions, delimiter-escaped; never full-tree dumps), and pre-scanned `<KINSHIP_CANDIDATES>` (excluding bare 1-hop English direct nouns) under a flat JSON Schema extracting `extractedPeople[]` (`displayName`, `aliases[]`, initials, `gender` defaulting strictly to `unknown` unless explicitly stated or implied by a gendered term, optional `PartialDate`s, `nativePlace`, placeholder hints), `relationshipClaims[]` (atomic `parent_of`/`spouse_of`/`sibling_of` + optional `unionStatus`/birth-order hint OR verbatim `relationTerm` + optional `sideHint`/`seniorityHint`, plus optional advisory **`patternKey`** validated as a string—not a JSON Schema `enum`—and optional verbatim **`sourceQuote`** `≤ 200` chars), and `ambiguityNotes[]` (filtered of refusal/injection meta-commentary), binding first-person pronouns to `anchorPersonId` or a speaker placeholder when omitted, with hard entity/claim count caps and 3-layer prompt-injection defense (`stage1-v1.1.0`).<br>- **Stage 2 (Deterministic Compiler + Stateless Re-Compile):** (1) Deterministic **term → candidate-paths lookup table** resolves verbatim terms (sharing `US-201`; `patternKey` stays strictly advisory on ambiguous terms and never bypasses the 2-option side picker, rescuing only compatible unmapped paraphrases; warn + skip unmapped terms); (2) parent-anchored Tamil ordinal sibling sorting (`periya`/`nadu`/`chinna`/`kadaisi`) and **sole-couple existing-union absorption** (`UAT-14`, isolating remarriages/divorced/widowed/competing-spouse cases); (3) warn-only fuzzy matching over `displayName` + `aliases[]` (lowercase/punctuation normalization, kinship-suffix stripping, standard string similarity, treating differing patronymic initials like `R. Senthil` vs. `M. Senthil` as a conflict signal); (4) reuses existing placeholder parents where valid, flags overwrites of non-empty fields, runs dry-run `US-102` checks & chronology warnings (quarantining invalid claims rather than crashing), and exposes a **stateless deterministic re-compile endpoint** so ambiguity selections (including chained terms like *"Chithi's husband"*) and `"Link to Existing Person"` choices re-compile cleanly without calling the LLM again. |
| **US-204** | **Human-in-the-Loop Diff Preview & Atomic Apply UI:** As a user, I want to resolve kinship ambiguities and selectively accept, reject, or review proposed relatives before they modify my saved tree. | **P0** | - Renders before/after diff summary, highlighted overwrites on existing non-empty fields, ambiguity/chronology warnings, **candidate-path selectors** (triggering Stage 2 stateless re-compile), `"Link to Existing Person"` overrides, **Proposed People** and **Proposed Relationships** per-item accept/reject checklists (`skippedPersonTempIds` / `skippedClaimIds`) with dependency auto-uncheck/disable + plain-English reasons (plus orphaned unlinked placeholder cascade and zero floating orphan cards when all links are skipped), inline XSS-safe plain-text `sourceQuote` citations on relationships/ambiguities/quarantines, live **Resulting Unions** preview, dynamic **Approve All / Apply Selected / Reject All** actions (disabled with plain-English guidance on zero changes; backend enforces `422 ERR_VALIDATION_FAILED`), and 1-click Undo after partial batch apply (`undone_after_apply` telemetry).<br>- Approving commits atomically via `US-102`; rejecting leaves stored state unchanged. |
| **US-205** | **Deterministic Golden Eval Suite & Offline Cloud Frontier Baselines:** As an AI engineer, I want a deterministic eval suite across `dev` and held-out `test` splits to benchmark local models against offline cloud frontier baselines and block regressions. | **P0** | - **PR-Blocking CI Mode (no GPU / no live cloud calls):** Unit tests for deterministic scorer, term→path lookup, fuzzy matcher, Stage 2 compiler/re-compiler, mocked same-model retry & manual degradation, and recorded fixture replay.<br>- **Local GPU + Offline Frontier CLI (`evals/`):** Evaluates synthetic narratives split strictly into **`dev` (prompt tuning)** and **held-out `test` (committed scorecards)** across **English** and **Romanized Tanglish** slices—covering core topologies, verbatim kinship terms, seniority statements, patronymic initials, spelling variants, chained relation-only references, contradictory dates, negative/no-op text, and **pre-populated incremental graph linking**.<br>- **100% Deterministic Grading:** Grades Stage 1 entity/claim/term F1, hallucination rate, and schema validity, plus Stage 2 candidate-path/warning recall. Meets explicit minimum ship-readiness floors on held-out `test` (`100%` post-retry JSON schema validity, `≥ 0.75` English / `≥ 0.65` Tanglish Stage 1 F1, `≤ 5%` ungrounded hallucinated-edge rate) and baseline-locked regression floors.<br>- Offline **Gemini API** (and optional one-time **Claude API** via optional `ANTHROPIC_API_KEY` in CLI only) run strictly as frontier baselines through the **same deterministic scorer**; scorecards committed to `evals/reports/`. |
| **US-206** | **PII-Safe LLM Observability & Usage Counters:** As an engineer, I want lean structured telemetry on LLM calls and proposal outcomes without leaking personal family data. | **P1** | - Emits structured JSON logs per call (`model`, `latencyMs`, `promptTokens`, `completionTokens` nullable on error, `schemaValid`, `retryTriggered`, closed-enum `errorType`) plus non-PII `MutationPlan` approval/edit/reject/undone_after_apply counters under gitignored `logs/` (rotated `llm_telemetry.jsonl`, `proposal_outcomes.jsonl`).<br>- Emits allowlisted local JSONL OpenTelemetry `gen_ai.*` inference spans (`gen_ai.operation.name="chat"`, `gen_ai.provider.name="ollama"`, `gen_ai.request.model`, `gen_ai.response.id`, optional token counts, closed-enum `error.type` on error only) and `gen_ai.evaluation.result` human-review events (`approved=1.0`, `rejected=0.0`, `undone_after_apply=0.0`, `stale_rejected` label-only) to rotated `logs/otel_genai.jsonl` using pinned `opentelemetry-api` + `opentelemetry-sdk` (zero OTLP network exporters).<br>- Validates inbound `X-Request-ID` strictly as a UUID (fresh UUID4 fallback on missing/invalid/canary values), echoes on every HTTP response, exposes/allows in CORS, logs in access/error logs, and unifies correlation IDs across HTTP, telemetry, SQLite snapshots, and OTel `gen_ai.response.id`.<br>- Strips raw user notes, raw LLM responses, JSON decode snippets, DB parameter traces, and query-param PII; automated canary-PII negative test covers success, malformed JSON, Ollama failure, validation errors, `otel_genai.jsonl*`, and invalid canary `X-Request-ID` headers. |

---

### Release `v2.2.0` (Active Frozen Scope — Milestone `#6`, Slices 0–7)
*Goal: Close open backlog issues (`#51`, `#54`, `#57`–`#59`), ship approved UAT fixes (`UAT-02`–`UAT-15` except `UAT-06`), and harden the Applied AI pipeline (Master Plan Phases 1–3) in small single-PR slices. Hard scope freeze: zero new features enter `v2.2.0`; any new finding or idea is filed directly into `Future Backlog (v3.1+)` (`#8`). Every slice starts with a quick codebase audit so no logic is duplicated.*

| Slice | Track | GitHub Issues | Key Scope, Amendment Gates & Exit Gate |
|---|---|---|---|
| **Slice 0** | Setup (Lightweight PR) | `#62` *(closed)* | Tag `v2.1.0`, create Milestones `#6`–`#8` & Issues `#62`–`#71`, sync `PRD.md` (`v0.7`), `openspec/config.yaml`, `README.md`. |
| **Slice 0b** | Complete Migration (Lightweight PR) | `#75` | Migrate all remaining Obsidian Master Plan, Architecture, Playwright & UAT items into repo/GitHub (`v0.8`), add `docs/PLAYWRIGHT_UAT_RUNBOOK.md`, create Milestone `#7` slices (`#76`–`#79`) & `#8` deferred issues (`#80`–`#84`), enrich `#54` & `#63`–`#70`. |
| **Slice 1** | Security & Ollama Runtime | `#63`, `#51`, `#54` | Codebase audit first; upgrade `vitest` (0 Dependabot alerts); re-benchmark **updated** local Ollama forward-only (never downgrade) & update runbook; background startup warm-up + `"Warming up..."` UI badge (`UAT-02`). |
| **Slice 2** | Canvas, Inspector & Layout | `#64`, `#57`, `#58`, `#59` | Codebase audit first; collapsible Inspector (`UAT-03`); same-row couple grouping + deterministic male-left/female-right order (`UAT-04`, `UAT-05`) with root-cause **multi-step mutation-repro test**; zoom floor `< 20%`; Link Existing Child; duplicate-name disambiguation. **PRD amendment gate:** `US-103`. |
| **Slice 3** | Extended Tamil Kinship | `#65` | Codebase audit + **Tamil Genealogy Review Gate first**; lock `UAT-08` architecture (deterministic `tamil_pack.py` + Slice 5 grounding + `v3.0.0` Stage A cards; broader audit in `#80`); 2-hop in-laws (`Sagalai`, `Orappadi`, alias `Orakathi`), 3-gen `Kollu` labels (`UAT-10`), 4-hop parallel classificatory aunts/uncles (`UAT-09`); regen `kinship.json` with 100% Canvas–Finder parity. **PRD amendment gate:** `US-201`. |
| **Slice 4** | Prompt Governance & Injection Gate | `#66` | Codebase audit first; `STAGE1_PROMPT_VERSION` + SHA-256 CI guard; `requestId` + `promptVersion` trail across `LlmCallTelemetry`, `ProposalResponse.metrics`, `IngestionApplyRequest`, `IngestionRejectRequest`, `ProposalOutcomeEvent`, `graph_snapshots` & scorecards; `undone_after_apply` + escaped graph error rate; `<USER_NOTE>` escaping; separate `evals/datasets/security.json` `100%` zero-injection gate (frozen `test.json` untouched). |
| **Slice 5** | Grounded Extraction, 1-Hop Context & Guardrails | `#67` | Codebase audit + **Tamil Genealogy Review Gate first**; lexicon `patternKey` pre-scan (incl. multi-word `nadu chittapa` / `kadaisi chittapa`); bounded 1-hop anchor + union context (`UAT-14`); Tamil ordinal birth-order hints (`periya`/`nadu`/`kadaisi`, `UAT-12`) with bare `chittapa`/`chithi` picker (`UAT-11`); `sourceQuote`; 5s probe timeout, shared retry deadline, log rotation, `--max-tokens`; synthetic `UAT-11`–`UAT-15` regressions; conditional sentence-splitting Plan B only if `UAT-13`/`UAT-15` still fail; `evals/reports/v2_2_test_scorecard.md`. **PRD & ADR amendment gate:** `US-203`, `ADR-003`. |
| **Slice 6** | Selective Proposal Review & Citations UI | `#68` | Codebase audit first; per-proposal accept/reject checkboxes in `DiffPreviewPanel` with auto-uncheck/disable of dependent links & plain-English reason (`UAT-07`); inline `sourceQuote`; 1-click Undo intact. **PRD amendment gate:** `US-204`. |
| **Slice 7** | Local Tracing, Mocked Playwright CI & Release | `#69` | Codebase audit first; pinned OpenTelemetry (owner-approved) emitting `gen_ai.operation.name`/`provider.name`/`request.model`/`error.type` spans & `gen_ai.evaluation.result` events to local JSONL (`logs/`, PII-canary tested); Playwright CLI + mocked `tests/e2e/ingestion-uat.spec.ts` (owner-approved devDep) per [`docs/PLAYWRIGHT_UAT_RUNBOOK.md`](PLAYWRIGHT_UAT_RUNBOOK.md) wired into `.github/workflows/ci.yml`; 15-min manual UAT check; archive OpenSpec, sync docs, close `#6`, tag `v2.2.0`. |

**Deferment Rule:** No deferred item is considered tracked until it has **both** a GitHub Issue in a milestone outside `v2.2.0` (`#7` or `#8`) **and** an entry in the backlog subsections below. Chat-only deferments do not count.

---

### Sanitized UAT Traceability Matrix (`UAT-01`–`UAT-15`)
*All entries use generic or fictional descriptions only — zero personal names from external UAT notes.*

| ID | Area | Sanitized Observation | Locked Decision / Target | Tracking |
|---|---|---|---|---|
| **UAT-01** | Security & Release | Verify repository safety before making GitHub public | Complete (Track 0 public-release audit, MIT license, ruleset, CodeQL, Secret scanning) | `#10` *(closed)* |
| **UAT-02** | Startup Speed | Cold Ollama causes noticeable delay on first extraction | Non-blocking background warm-up on startup; AI button shows `"Warming up..."` (`v2.2.0` Slice 1) | `#63` |
| **UAT-03** | Canvas Space | Fixed-width Inspector reduces visible graph area | Collapsible Person/Union Inspector (`v2.2.0` Slice 2) | `#64` |
| **UAT-04** | Layout Rule | Couple adjacency conflicts with elder-on-the-left rule | Same-row couple grouping first, elder-to-younger across sibling-couple units (`v2.2.0` Slice 2) | `#64` |
| **UAT-05** | Layout Bug | 3rd-gen couple gender order flips back when adding relatives | Fixed male-left/female-right on same row + root-cause multi-step mutation-repro test (`v2.2.0` Slice 2) | `#64` |
| **UAT-06** | Large-Tree Scaling | 11+ people on one generation grows too wide | Immediate mitigations `#57` (`<20%` zoom) + `UAT-03`; branch-tree/focus redesign deferred (`v3.1+`) | `#71` *(backlog)* |
| **UAT-07** | Review Workflow | Only Accept All / Reject All exist for mixed-accuracy batches | Per-proposal checkboxes; unchecking a person auto-unchecks/disables dependent links (`v2.2.0` Slice 6) | `#68` |
| **UAT-08** | Tamil Kinship | Missing *Sagalai* & kinship-library design question | `Sagalai`/`Orappadi` in `v2.2.0` Slice 3; deterministic + grounding + Stage A cards; full audit (*Sammandhi*, *maami*) deferred | `#65`, `#80` *(backlog)* |
| **UAT-09** | Tamil Kinship | Extended 4-hop path (e.g., paternal grandfather's younger brother's daughter → *Athai*) | Parent's parallel cousins using parent-`birthDate`-only seniority & locked reverse labels (`v2.2.0` Slice 3) | `#65` |
| **UAT-10** | Tamil Display | Raw chain `"Father's Father's Father"` shown instead of friendly titles | `Great-Grandfather` / `Kollu Thatha` (preserving exact chain in `englishGloss`; `v2.2.0` Slice 3) | `#65` |
| **UAT-11** | Tanglish Accuracy | Multi-uncle Tanglish note dropped an entity & omitted side context | Lexicon pre-scan incl. multi-word terms + 1-hop context + bare `chittapa`/`chithi` 2-option picker (`v2.2.0` Slice 5) | `#67` |
| **UAT-12** | Birth Order | Younger uncles placed out of order (*middle* vs. *youngest*) | Deterministic ordinal hints (`periya`/`nadu`/`kadaisi`) anchored around parent + manual sort (`v2.2.0` Slice 5) | `#67` |
| **UAT-13** | Indirect Phrasing | Adding a grandmother via *"father's mother"* / *"grandfather's wife"* hallucinated | Grounded extraction + 1-hop context; conditional sentence-splitting Plan B if still failing (`v2.2.0` Slice 5) | `#67` |
| **UAT-14** | Duplicate Unions | Adding a daughter without naming the wife created 3 duplicate unions | Bounded 1-hop existing-union context + compiler union matching (`v2.2.0` Slice 5) | `#67` |
| **UAT-15** | Complex Prompts | Multi-step relationship prompt triggered frequent hallucinations | Grounded extraction + 1-hop context; conditional sentence-splitting Plan B if still failing (`v2.2.0` Slice 5) | `#67` |

---

### Source-of-Truth & Decisions Log (Superseding Earlier Planning Notes)
1. **Prompt-injection dataset split:** Earlier Master Plan proposed adding injection cases into `evals/datasets/test.json`. Decision: place them in a separate `evals/datasets/security.json` so frozen `test.json` stays apples-to-apples across waves.
2. **2-hop in-laws pulled forward:** Earlier Master Plan placed `Sagalai`/`Orappadi` in Phase 4 (`v3.0.0`). Decision: moved into `v2.2.0` Slice 3 (`#65`).
3. **Canonical source of truth:** External planning notes are superseded by this PRD (`v0.8`), `docs/PLAYWRIGHT_UAT_RUNBOOK.md`, and GitHub Milestones `#6`–`#8` (external notes can be safely archived).
4. **Live 3-note Playwright smoke test cadence:** Runs weekly or after prompt/model changes against local FastAPI + Ollama, tracked in `v3.0.0` Slice 4 (`#79`) and documented in [`docs/PLAYWRIGHT_UAT_RUNBOOK.md`](PLAYWRIGHT_UAT_RUNBOOK.md).

---

### Next Project (`v3.0.0` — Separate Release, Post-`v2.2.0`, Milestone `#7`, Epic `#70`)
*Starts only after `v2.2.0` is tagged and closed (Master Plan Phases 4 & 5).*
- **Slice 1 (`#76`) — Stage A Tamil Kinship Knowledge RAG + Typed `GraphQuery` Q&A:** Never use RAG for deterministic graph facts; classify intent (`graph facts` / `kinship explanation` / `family memories`); author 35–50 structured kinship cards derived from `tamil_pack.py` (whole definition + branch rules intact per chunk); rebuildable local hybrid index (`REVERSE_KINSHIP_LEXICON` + `SQLite FTS5` + local Ollama multilingual Tamil/Tanglish/English embeddings + reranking) benchmarked against lexical-only search; offline `Recall@k`, `MRR`, faithfulness & abstention evals.
- **Slice 2 (`#77`) — Bounded Clarification Helper:** Tool-using, read-only helper invoked only when Stage 2 hits ambiguity (*"Which Kutty?"*) with bounded turns/tools, returning a standard reviewable proposal without mutating the graph; offline resolution accuracy & safe abstention evals.
- **Slice 3 (`#78`) — Stages B & C Family Memories & Hybrid Graph + RAG Q&A:** Ingest uploaded biographies, letters, and `Person.notes` into the local derived index (Stage B) and combine deterministic graph traversal with narrative retrieval (Stage C), with separate offline `Recall@k`, citation faithfulness, and abstention evals.
- **Slice 4 (`#79`) — 3-Note Live Playwright Smoke Test, v3 ADR & 4 Sanitized Case-Study Artifacts:** Weekly/post-prompt-change 3-note live check, ADR covering guardrails/audit-trail/Stage-A-RAG/intentional-exclusions, and 4 synthetic artifacts (architecture diagram, sanitized scorecard, Tamil/Tanglish failure analysis, demo recording); sync `docs/AI_ENGINEERING_CASE_STUDY.md` and tag `v3.0.0`.

---

### Deferred Future Backlog (`v3.1+` — Non-Committed, Milestone `#8`)
- **Wide-Generation Scaling (`UAT-06`, `#71`):** Handle wide generations (`11+` people on one row) via linked branch family trees anchored on a shared relative (preserving cross-branch kinship tracing) or focus/collapse/subgraph views. Cross-referenced with immediate `v2.2.0` mitigations `#57` (zoom floor `< 20%`) and `UAT-03` (collapsible Inspector).
- **Full Tamil Kinship Audit (`UAT-08` follow-up, `#80`):** Comprehensive audit of remaining unmapped Tamil terms (including *Sammandhi* / child's spouse's parent, optional regional *maami* extensions, and other missing relations) with mandatory Tamil genealogy review.
- **Tamil Unicode (`தமிழ்`) Ingestion & Additional Regional Kinship Packs (`hi-IN`, `en-IN`, `#81`):** Script-to-Latin map alongside Tanglish plus additional packs on the canonical path model.
- **Adoptive/Step Parentage Typing & Life Events Timeline — Schema v2 (`#82`):** Additive `schemaVersion = 2` bump supporting backward-compatible import of v1 backups, lifting the v1 1-parent-union-per-child invariant, and separating `currentLocation` vs. ancestral `nativePlace` (*ooru*).
- **Local Photo / Media Attachments (`#83`):** Stored outside Git, canonicalized paths, raster-only magic-byte validation (`png`/`jpeg`/`webp`).
- **GEDCOM 5.5.1/7.0 Import / Export (`#84`):** Interoperability with external genealogy tools.

---

## 6. Non-Functional Requirements (Production Standards)

| Category | Requirement |
|---|---|
| **Determinism & Integrity** | Identical graph data always yields identical layout coordinates and kinship results. Zero partial writes on validation errors. |
| **Performance** | Layout calculation completes in **`< 250 ms` warm p95 on 150–200 people** during the `ADR-002` benchmark spike. Local Ollama extraction enforces `num_ctx` (`4096`–`8192`), `num_predict` caps, and programmatic `GET /api/ps` VRAM residency checks. |
| **Security & Privacy** | FastAPI binds strictly to `127.0.0.1` with localhost CORS allowlist, strict `application/json` `Content-Type`, max payload/note byte limits, and prompt data delimiters. Ollama client enforces loopback-only URL validation; live backend imports zero cloud SDKs/keys. React forbids raw HTML/SVG interpolation. Logs never contain raw notes, raw LLM output, DB params, or query-param PII. |
| **Testability & CI** | `pytest`, `vitest`, `tsc`, `mypy`/`pyright`, linter, OpenAPI→TS schema drift check, and CI/pre-commit PII/secret guards must pass before any PR/milestone closes. |
| **Portability** | Runs cleanly on Windows (primary target, e.g. Vite dev server + FastAPI `127.0.0.1` or FastAPI serving static `dist/`) with reproducible dependency manifests (`pyproject.toml` + `package.json`) and `.env.example`. |

---

## 7. Key Risks, Failure Modes & Mitigations

| Risk | Failure Mode | Mitigation |
|---|---|---|
| **Layout regressions on complex families** | Overlapping cards or skewed generation rows on remarriages, concurrent unions, cross-cousin diamonds, or consecutive/reciprocal uncle–niece unions. | Benchmark `ADR-002` layout spike across all 8 topologies + enforce `y_parent < y_child` and zero-overlap hard invariants (with soft same-row spouse alignment) in CI. |
| **Ambiguous Tamil kinship terms & spelling variants** | Local LLM guesses wrong side for *maama*/*chithi* or merges distinct cousins (`R. Senthil` vs. `M. Senthil`) or neutral names (*Mani*, *Selvam*). | Stage 1 receives note + anchor only, preserves `gender: unknown` unless stated, and emits verbatim `relationTerm` + `aliases[]`; Stage 2 runs deterministic term→path lookup, differing-initial conflict checks, and stateless HITL re-compilation (`US-203`/`US-204`). |
| **Silent PII exfiltration to cloud APIs or logs** | Cloud route or remote Ollama URL leaks notes, or malformed JSON / access logs print real family names. | Zero cloud SDKs/keys in live web backend, loopback-only `OLLAMA_BASE_URL` validation, scrubbed log formatters, and canary-PII negative tests across error paths (`US-206`). |
| **Single-GPU 8 GB VRAM stalls or truncation** | KV cache spills to RAM, thinking mode burns timeout, or double-clicks queue GPU jobs. | `num_ctx` (`4096`–`8192`) + `num_predict` caps, `GET /api/ps` VRAM check, single-flight GPU lock, 1 fast same-model schema retry (no VRAM swap), and graceful fallback to manual entry. |
| **Accidental PII or secret leak before public release** | SQLite `-wal`/`-shm` files, local DBs, exports, `.vscode/settings.json`, or API keys staged in Git. | Hardened `.gitignore` (`data/*` except `!data/demo/`, all `-wal`/`-shm`/journal patterns, `*.jsonl`), `.env.example`, synthetic-only fixtures, caste/gothram non-goal, and pre-commit + CI hygiene checks. |

---

## 8. Just-in-Time ADRs & Owner Sign-Off Decisions

Milestone 1 is gated on **2 lean ADRs** in `docs/adr/` (`ADR-003` is deferred until Milestone 1 ships):
- **`ADR-001` — Universal DAG Schema, Invariants, API Contract & Local SQLite Snapshot Storage** *(may split into `ADR-001a` Domain/Storage and `ADR-001b` API/Security)*: Exact `Person`/`Union`/`PartialDate` fields, ordered `childIds` + `birthOrderKnown`, `isPlaceholder` labeling rules, global union pruning, `mergePeople`, append-only snapshot retention/undo, exact CRUD routes/error codes, and 1-table SQLite DDL.
- **`ADR-002` — Deterministic Layout Engine Selection:** Throwaway benchmark spike comparing candidate DAG/pedigree algorithms across all 8 canonical topologies (ordered `childIds` preservation, reciprocal collateral diamonds, soft spouse alignment) + 150–200 person latency benchmark (`< 250 ms` warm p95).
- **`ADR-003` *(Deferred to M2)* — Local Ollama Adapter, Canonical Kinship Path Engine & Deterministic Eval Harness:** Pinned local model tag & VRAM quantization (`OLLAMA_KV_CACHE_TYPE`), canonical path schema & primary-label precedence, bilingual `ta-IN` table & Stage 2 term→path resolver, `dev`/`test` split design, and offline Gemini/optional-Claude frontier baseline runner.

### Owner Sign-Off Decisions Locked Into `v0.4`
1. **100% Local Web Backend:** FastAPI runs **localhost Ollama only** (loopback URL validated); cloud APIs (Gemini + optional one-time Claude) live strictly in offline CLI `evals/` scripts.
2. **Lean M1 Scope on Portfolio Stack:** Keep Python FastAPI + React intentionally, shipping a lean M1 (`DAG + Invariants + mergePeople + Layout + CRUD + Undo + Search + JSON Backup + In-Memory Demo`); cut `customFields`, M1 batch temp-ID DSL, optimistic locking, and backend `DemoDB`; ship multi-path kinship, Relationship Finder, and bilingual `ta-IN` together in M2.
3. **Enterprise SDLC Boundaries:** Retain `AGENTS.md`, `PRD.md`, `ADRs`, `OpenSpec`, and GitHub Projects with strict single-source-of-truth boundaries (no cross-layer duplication).
4. **Unified Unknown-Parent & Cross-Union Seniority Rules:** Drop `0`-partner unions in favor of `isPlaceholder=true` parents (`1..2` partners) + M1 `mergePeople`; use `Union.childIds` within unions and `PartialDate`/`circa` across unions, accepting `seniority: unknown` for dateless cross-union half-siblings in v1.
5. **Simple M2 Recovery, Deterministic Evals & Bilingual `ta-IN` Labels:** Single local model + 1 fast same-model retry + manual fallback (no VRAM swap, no LLM-as-a-Judge); 100% deterministic `dev`/`test` evals covering **English + Romanized Tanglish** with minimum accuracy floors & hallucination ceilings; bilingual `ta-IN` display (`Periyappa / பெரியப்பா`) with `en-generic` toggle.

### Owner Sign-Off Decisions Locked Into `v0.7` (`v2.2.0` Release)
1. **Release Boundary & Hard Scope Freeze:** Tag `v2.1.0` on Milestone 2.1 Wave 3; freeze `v2.2.0` (Milestone `#6`, Slices 0–7); keep `v3.0.0` (Milestone `#7`, Epic `#70`) as a separate next project; defer items outside both releases to Milestone `#8` (`Future Backlog (v3.1+)`). Every deferment requires both a GitHub Issue outside `v2.2.0` and a PRD backlog entry.
2. **Background Ollama Warm-Up (`UAT-02`):** Non-blocking warm-up on startup so the browser opens immediately; AI Note Import displays `"Warming up..."` until ready.
3. **Couple Grouping & Gender Order (`UAT-04`, `UAT-05`):** Keep married spouses side-by-side first (elder-to-younger across sibling-couple units) and enforce fixed **male-left / female-right** ordering for opposite-gender couples **only when both spouses share a layout row** (preserving `y_parent < y_child` on uncle–niece unions).
4. **Wide-Generation Scaling (`UAT-06`, `#57`, `UAT-03`):** Ship zoom floor `< 20%` and collapsible Inspector in `v2.2.0`; defer linked branch family trees / focus-collapse redesign to `Future Backlog (v3.1+)` (`#71`).
5. **Tamil Kinship Additions & Spellings (`UAT-08`, `UAT-10`):** Add symmetric 2-hop in-laws `Sagalai / சகலை` (wife's sister's husband) and `Orappadi / ஓரப்படி` (husband's brother's wife; accept `Orakathi` alias) strictly below 1-hop in-laws; add 3-gen `Kollu Thatha / Paati / Peran / Pethi` (preserving branch chain in `englishGloss`); retain existing spellings `Athai` and `Chithappa`.
6. **4-Hop Classificatory Seniority & Scope (`UAT-09`):** Cover parent's parallel cousins (`Athai`, `Periyappa / Chithappa`, `Maama`, `Periyamma / Chithi`). Compare **only** the cousin's `birthDate` against ego's parent's `birthDate`; emit neutral fallback when either date is missing (never guess from grandparent sibling order). Reverse labels: `Marumagan / Marumagal` from `Athai`/`Maama`; descriptive `"Cousin's Son"` / `"Cousin's Daughter"` from `Periyappa`/`Chithi`.
7. **Separate Security Eval Dataset (Master Plan Phase 1):** Store prompt-injection / delimiter-breakout cases in `evals/datasets/security.json` with a zero-injection CI gate, keeping frozen `evals/datasets/test.json` untouched.
8. **Tanglish Birth-Order Hints (`UAT-12`) & Side Context (`UAT-11`):** Extract deterministic ordinal hints (`periya` → elder, `nadu` → middle, `kadaisi` → youngest) anchored around the parent; keep bare `chittapa`/`chithi` as a deterministic 2-option picker unless side context is explicit.
9. **Selective Proposal Review Dependency Rule (`UAT-07`):** Unchecking a proposed person auto-unchecks and disables dependent relationships with a plain-English reason; re-checking restores them.
10. **Synthetic-Only Test Hygiene:** Never copy personal names from manual UAT notes into GitHub Issues, tests, fixtures, or evals; use strictly fictional synthetic names.

### Owner Sign-Off Decisions Locked Into `v0.8` (Gap Closure & Complete Obsidian Migration)
11. **Forward-Only Updated Ollama Policy (`#54`):** The owner has updated local Ollama. Never downgrade or pin an older Ollama release. Re-benchmark `gemma4:e4b` on the updated runtime in Slice 1 (`#63`) and adapt config as needed. If hallucinations stay `> 5%` after Slice 5 grounding, pause for owner decision (e.g., alternate local model).
12. **Kinship Library Architecture & Broader Audit (`UAT-08`, `#65`, `#80`):** Lock deterministic rules in `tamil_pack.py` + Slice 5 lexicon grounding (`#67`) + `v3.0.0` Stage A kinship cards (`#76`). Keep Slice 3 focused on `Sagalai`/`Orappadi`, `Kollu`, and `UAT-09`; track full Tamil audit (incl. *Sammandhi* & optional regional *maami*) in Milestone `#8` (`#80`).
13. **Grounded-First & Conditional Sentence-Splitting Plan B (`UAT-11`, `UAT-13`, `UAT-15`, `#67`):** Test grounded `gemma4:e4b` (lexicon pre-scan + multi-word terms + 1-hop context) before any bigger model upgrade or fine-tuning. Add deterministic sentence-splitting **only** if synthetic `UAT-13`/`UAT-15` still fail after grounding. Defer fine-tuning until a large expert-verified Tamil/Tanglish dataset exists.
14. **Third-Party Dependency Approval (`#69`):** Owner approves adding pinned OpenTelemetry packages (`backend/pyproject.toml`) and Playwright (`frontend/` devDependency) in `v2.2.0` Slice 7.
15. **Complete In-Repo Tracking:** All planning, architecture, Playwright runbook, and sanitized UAT traceability items live inside Git and GitHub (`docs/PRD.md` `v0.8`, `docs/PLAYWRIGHT_UAT_RUNBOOK.md`, Milestones `#6`–`#8`, Issues `#51`–`#84`). External Obsidian notes are safe to archive.

### Public Claims Guardrails & Intentional Exclusions (ADR & Portfolio Policy)
**Documented Intentional Exclusions (for `v3.0.0` ADR `#79`):**
- **Multi-user RAG ACLs and cloud vector databases:** Single-user local-first design fits `SQLite FTS5` plus local embeddings better.
- **Cloud model fallback in live web app:** Keeping localhost Ollama enforces strict family-data privacy.
- **Paid hosted observability:** Local JSONL OpenTelemetry spans prove standard instrumentation at zero cost.
- **Premature 8B/35B model upgrades and fine-tuning:** Test grounded `gemma4:e4b` first; defer fine-tuning until a large expert-verified dataset exists.

**Public Claims Guardrails (GitHub, CV, LinkedIn):**
- Describe the architecture as **hybrid probabilistic-deterministic** (or **neuro-symbolic-inspired**), not a formal neuro-symbolic reasoning engine.
- Scope local-vs-cloud performance claims strictly to the evaluated short-input workload.
- Use synthetic family examples only; never expose real family records, personal DBs, or API keys.
- Claim RAG, fine-tuning, agent orchestration, or model training publicly **only after** implemented and verified by offline evals.

---

## 9. Definition of Done & Release Metrics

### Engineering Gates (`P0` Stories Mandatory; CI & Benchmarks)
- **Milestone 1 Complete When:**
  - All `P0` stories (`US-101`–`US-105`) pass `pytest`, `vitest`, `tsc`, `mypy`/`pyright`, linter, and OpenAPI→TS schema drift check.
  - Pre-commit & CI PII/secret guards verify zero `.env*`, SQLite (`*.db*`, `*.sqlite*`), or `data/personal/` leakage.
  - Zero card/hub overlaps, strict `y_parent < y_child`, and valid connected edges pass programmatically across all **8 canonical topologies** (ordered `childIds` + soft cross-row spouse alignment on reciprocal collateral diamonds), with `< 250 ms` warm p95 verified in the `ADR-002` spike.
  - Lossless UUID-preserving JSON export → wipe → undoable import verified.
- **Milestone 2 Complete When:**
  - All `P0` stories (`US-201`–`US-205`) pass: canonical kinship path & bilingual `ta-IN` tests, loopback-only Ollama enforcement, same-model retry & manual degradation tests, Stage 2 deterministic compiler/re-compile tests, zero writes bypassing `US-204` diff approval, and `US-206` canary-PII log tests.
  - PR CI deterministic eval suite passes cleanly without GPU or external API calls.
  - Local GPU + offline cloud frontier baseline scorecard is committed to `evals/reports/` on the held-out **`test`** split (English + Romanized Tanglish), achieving **`100%` JSON schema validity (post-retry)**, **`≥ 0.75` English / `≥ 0.65` Tanglish Stage 1 F1**, **`≤ 5%` ungrounded hallucinated-edge rate**, and baseline-locked regression floors.
- **Release `v2.2.0` Complete When:**
  - **Codebase audit** completed before each slice (Slices 1–7); every meaningful UAT failure converted into an automated synthetic regression test (zero personal names).
  - **Model & Security Gates:** On updated local Ollama (forward-only, never downgraded), `gemma4:e4b` achieves **`100%` post-retry JSON validity**, **`≥ 0.75` EN / `≥ 0.65` Tanglish F1**, and **`≤ 5%` hallucinations** on frozen `evals/datasets/test.json` (or owner explicitly decides next step if still `> 5%` post-grounding); **`100%` zero-injection pass rate** on separate `evals/datasets/security.json`; **escaped graph error rate** measurable from local JSONL telemetry (`undone_after_apply`).
  - **Layout & Kinship Gates:** **0 overlaps** and strict `y_parent < y_child` across all 8 canonical topologies plus multi-step Gen-3 couple-order mutation-repro test (`UAT-05`); 100% Canvas–Finder parity with zero `kinship.json` drift.
  - **Contract, E2E & Release Hygiene:** PRD stories (`US-103`, `US-201`, `US-203`, `US-204`) and `ADR-003` amended alongside canonical `openspec/specs/`; OpenTelemetry `gen_ai.*` spans pass canary-PII tests; mocked Playwright UI tests pass in CI (`ubuntu-latest` & `windows-latest`); 15-minute manual UAT check completed; OpenSpec archived; Milestone `#6` closed and `v2.2.0` tagged.

### User-Outcome Metrics (Usability & Dogfooding Validation)
- **Manual Entry Efficiency (M1 Dogfooding):** Owner validates entering a synthetic or private local 50-person multi-generation family in **< 30 minutes** without layout glitches or data loss.
- **Ingestion Proposal Utility (M2 Local Telemetry):** Non-PII local counters (`US-206`) track approved vs. edited/rejected `MutationPlan` outcomes during dogfooding.
