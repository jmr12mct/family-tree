# ADR-003: Kinship Path Engine, Local Ollama Adapter, Two-Stage Ingestion & Deterministic Evals

| Field | Value |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-12-08 |
| **Milestone** | Milestone 2 (v2 / Kinship Engine, Bilingual `ta-IN` Pack, Local AI Ingestion & Deterministic Evals — `US-201` to `US-206`) |
| **Related Docs** | [`AGENTS.md`](../../AGENTS.md) · [`docs/PRD.md`](../PRD.md) · [`ADR-001`](ADR-001-domain-invariants-storage-and-api.md) · [`ADR-002`](ADR-002-deterministic-layout-engine.md) · [`docs/adr/README.md`](README.md) |

> **Scope Note (Unified ADR-003):** Milestone 2's components share tight schema and determinism boundaries: the `US-201` canonical kinship path table feeds Stage 2 term-to-path disambiguation (`US-203`), while the Stage 1 flat extraction schema feeds both the `US-202` Ollama adapter and the `US-205` deterministic eval scorer. Unifying these decisions in `ADR-003` prevents cross-document drift before writing M2 OpenSpec contracts (`openspec/`), where full OpenAPI request/response examples and test matrices will live.

---

## 1. Context & Architectural Drivers

Milestone 1 delivered the deterministic core (`schemaVersion: 1` Pydantic models, `compare_partial_dates`, `validate_graph`, `SnapshotStore`, `is_loopback_host`, `scripts/check_hygiene.py`, and `d3-dag` pedigree layout). Milestone 2 adds cultural kinship intelligence and unstructured note ingestion (`US-201`–`US-206`) while preserving all invariants:

1. **Deterministic Core, Probabilistic Edge (`AGENTS.md` §2):** Kinship traversal, bilingual `ta-IN` labeling, fuzzy entity resolution, graph invariant validation, and HITL diff compilation remain 100% deterministic code. Local LLMs perform unstructured note extraction only—never computing coordinates, resolving ambiguous kinship rules, or writing directly to SQLite.
2. **100% Local Runtime Privacy (`US-202`):** The live FastAPI web backend executes exclusively against **localhost Ollama** (`127.0.0.1` / `localhost` / `::1`) and imports zero cloud AI SDKs or credentials (`scripts/check_hygiene.py`). Cloud frontier baselines (Gemini API and optional one-time Claude API) run strictly inside isolated offline CLI `evals/` scripts on synthetic fixtures.
3. **Single-GPU Hardware Reality (Windows Laptop, 8 GB VRAM RTX 5050, 16 GB RAM, Ollama 0.32.6):** Avoid mid-request VRAM model swapping, speculative multi-model ensembles, or silent RAM spill; cap context/tokens, detect offload programmatically via `GET /api/ps`, serialize GPU work with a single-flight lock, and recover cleanly with 1 same-model validation retry plus manual fallback.
4. **100% Deterministic Evals (`US-205`):** Measure English and Romanized Tanglish accuracy without LLM-as-a-Judge across strict `dev` and held-out `test` splits.
5. **PII-Safe Observability (`US-206`):** Record structured latency/token/outcome telemetry under gitignored `logs/` with zero raw user notes, raw model outputs, JSON parse snippets, DB parameters, or query-param PII.

---

## 2. Decision 1 — Canonical Multi-Path Kinship Engine & Bilingual `ta-IN` Pack (`US-201`)

### 2.1 Canonical Graph & Path Model (`backend/src/familytree/kinship/`)

Kinship traversal converts the `ADR-001` `FamilyGraph` into an unweighted labeled multigraph with four canonical hop types and preserves path-level metadata required for South Indian / Dravidian disambiguation:

- **`KinshipHop`:**
  - `edgeType`: `Literal["up", "down", "sibling", "spouse"]`
  - `targetGender`: `Gender` (`"male" | "female" | "non_binary" | "unknown"`)
  - `seniority`: `Literal["elder", "younger", "unknown"]` *(populated on `sibling` hops relative to the previous node; `"unknown"` otherwise)*
  - `siblingKind`: `Literal["full", "half"] | None` *(populated on `sibling` hops; `None` otherwise)*
  - `unionStatus`: `UnionStatus | None` *(populated on `spouse` hops from `Union.unionStatus`; `None` otherwise)*
  - `nodeId`: `UUID` *(destination `Person.id`)*
- **`KinshipPath`:**
  - `egoId`: `UUID`, `targetId`: `UUID`
  - `egoGender`: `Gender`, `targetGender`: `Gender`
  - `egoVsTargetSeniority`: `Literal["elder", "younger", "unknown"]` *(direct age/date comparison between `ego` and `target`, needed for same-generation cousin/in-law seniority such as `Athaan` vs. `Machan`)*
  - `hops`: `list[KinshipHop]`
  - `hopCount`: `int` (`len(hops)`)
  - `affinalHopCount`: `int` (number of `spouse` hops in `hops`)
  - `isConsanguineal`: `bool` (`affinalHopCount == 0`)

**Design Choice — First-Class `sibling` Hops:** Modeling `sibling` as an explicit 1-hop edge (alongside banning `up → down` transitions between siblings) avoids emitting duplicate paths through Mother vs. Father, prevents inflating hop counts on collateral branches (e.g., Father → Father's Brother → Child is `3` hops rather than `4`), and directly attaches `siblingKind` (`full`/`half`) and birth-order `seniority` (`elder`/`younger`/`unknown`).

### 2.2 Deterministic Seniority Resolution

1. **Same Parent Union with `birthOrderKnown == True`:** Relative position in `Union.childIds` is authoritative (`i < j` → `i` is `"elder"` relative to `j`). M1's `WARN_BIRTH_ORDER_DATE_CONFLICT` already alerts the user if dates disagree.
2. **Same Union with `birthOrderKnown == False`, Cross-Union Half-Siblings, or `egoVsTargetSeniority`:** Reuse M1 `compare_partial_dates(a.birthDate, b.birthDate)`:
   - `-1` (`a` born strictly earlier) → `a` is `"elder"`
   - `+1` (`a` born strictly later) → `a` is `"younger"`
   - `0` or `None` (same precision or missing dates) → `"unknown"`
3. **Dateless Cross-Union Half-Siblings / Dateless Cousins:** Deterministically return `"unknown"` (never guess from `UUID` order or insertion time).

### 2.3 Bounded Simple-Path Enumeration & Detour Collapsing

BFS/bounded simple-path enumeration explores shortest-first paths from `egoId` to `targetId` with zero repeated `Person.id` visits under strict bounds:
- **`max_hops = 8`**
- **`max_affinal_hops = 1`**
- **`max_paths_returned = 8`** (deterministically sorted by precedence tier, `hopCount`, and canonical hop signature)

**Mandatory Detour-Collapse Rules:**
1. **No Sibling `up → down` Expansion:** Do not traverse `up` to a parent and immediately `down` to a person who shares at least one parent with the prior node; use the canonical `sibling` hop instead.
2. **No Co-Parent Spouse Detour:** Suppress `up(p1) → spouse(p2)` when `p2` is already in `Parents(prior_node)`. *(True step-parent paths where `p2` is partnered with `p1` in another union remain reachable.)*
3. **No Spouse-Backtrack Child Detour:** Suppress `spouse(s) → down(c)` when `c` is already a child of `prior_node`. *(True step-child paths from `s`'s other union remain reachable.)*

**Accepted Boundary:** Multi-affinal terms requiring `2` spouse hops (such as wife's sister's husband *Sagalai* or husband's brother's wife *Orappadi*) are excluded by the `max_affinal_hops = 1` PRD bound in M2 and remain a clean v3 extension.

### 2.4 Primary Label & `"also ..."` Precedence

All resolved paths are ranked strictly in three precedence tiers, then by `hopCount` ascending, then by canonical hop-signature tuple:
1. **Tier 1 — Direct 1-Hop Link (`hopCount == 1`):** `spouse`, `parent`, `child`, or `sibling` (`ADR-001` invariants already prevent parent–child or sibling–sibling unions, so Tier 1 is unambiguous between any two people).
2. **Tier 2 — Shortest Consanguineal Path (`affinalHopCount == 0`):** Blood/ancestor-collateral links ranked before marriage links.
3. **Tier 3 — Affinal Path (`affinalHopCount == 1`):** Spouse-mediated links.

Duplicate rendered labels across distinct paths (e.g., two symmetric paths producing the same label) collapse to the lowest `hopCount`. On an uncle–niece marriage, the UI shows primary **`Husband / கணவர்`** and secondary **`also Maama / மாமா (Mother's Brother)`**.

### 2.5 Bilingual `ta-IN` Core Pack (~30 Canonical Terms) & Deterministic Fallbacks

A single declarative rule table in `backend/src/familytree/kinship/` drives both **`en-generic`** and **`ta-IN`** display formatting (`LanguagePack = Literal["en-generic", "ta-IN"]`) and shares its normalized term lexicon with the Stage 2 ingestion compiler (`§4.2`).

Each resolved label returns structured fields (`primaryLabel`, `romanized?`, `tamilScript?`, `englishGloss`, `hopCount`, `isConsanguineal`, `fallbackApplied`). In `ta-IN`, `primaryLabel` formats as **`Romanized / தமிழ்`** (e.g., `Periyappa / பெரியப்பா`) alongside an English gloss subtitle.

| Relationship Category | Canonical Path Signature | `ta-IN` Bilingual Display *(Proposed)* | English Gloss |
|---|---|---|---|
| **Direct (`1` hop)** | `up(male)` / `up(female)` | `Appa / அப்பா` · `Amma / அம்மா` | Father · Mother |
| **Direct (`1` hop)** | `spouse(male)` / `spouse(female)` | `Kanavar / கணவர்` · `Manaivi / மனைவி` | Husband · Wife |
| **Direct (`1` hop)** | `down(male)` / `down(female)` | `Magan / மகன்` · `Magal / மகள்` | Son · Daughter |
| **Direct Sibling (`1` hop)** | `sibling(elder/younger, M/F)` | `Anna / அண்ணன்` · `Thambi / தம்பி` · `Akka / அக்கா` · `Thangai / தங்கை` | Elder/Younger Brother/Sister *(adds `Half-` gloss when `siblingKind="half"`)* |
| **Gen +1 Parallel (`2` hops)** | `up(M)→sib(elder/younger, M)` · `up(F)→sib(elder/younger, F)` | `Periyappa / பெரியப்பா` · `Chithappa / சித்தப்பா` · `Periyamma / பெரியம்மா` · `Chithi / சித்தி` | Father's Elder/Younger Brother · Mother's Elder/Younger Sister |
| **Gen +1 Parallel Spouse (`3` hops)** | `up(F)→sib(elder/younger, F)→spouse(M)` · `up(M)→sib(elder/younger, M)→spouse(F)` | `Periyappa / பெரியப்பா` · `Chithappa / சித்தப்பா` · `Periyamma / பெரியம்மா` · `Chithi / சித்தி` | Mother's Sister's Husband · Father's Brother's Wife |
| **Gen +1 Cross (`2–3` hops)** | `up(F)→sib(M)` · `up(M)→sib(F)→spouse(M)` | `Maama / மாமா` | Mother's Brother · Father's Sister's Husband |
| **Gen +1 Cross (`2–3` hops)** | `up(M)→sib(F)` · `up(F)→sib(M)→spouse(F)` | `Athai / அத்தை` | Father's Sister · Mother's Brother's Wife |
| **Gen +2 / -2 (`2` hops)** | `up→up(M/F)` · `down→down(M/F)` | `Thatha / தாத்தா` · `Paati / பாட்டி` · `Peran / பேரன்` · `Pethi / பேத்தி` | Paternal/Maternal Grandfather/Grandmother · Grandson/Granddaughter |
| **Gen 0 Parallel Cousin (`3` hops)** | `up(M)→sib(M)→down` or `up(F)→sib(F)→down` *(by `egoVsTargetSeniority`)* | `Anna / அண்ணன்` · `Thambi / தம்பி` · `Akka / அக்கா` · `Thangai / தங்கை` | Parallel Cousin *(glossed e.g. `Father's Brother's Elder Son`)* |
| **Gen 0 Cross-Cousin (`3` hops)** | `up(M)→sib(F)→down(M/F)` · `up(F)→sib(M)→down(M/F)` | `Athai Magan / அத்தை மகன்` · `Athai Magal / அத்தை மகள்` · `Maama Magan / மாமா மகன்` · `Maama Magal / மாமா மகள்` | Cross-Cousin |
| **Gen +1 In-Law (`2` hops)** | `spouse→up(M/F)` | `Maamanaar / மாமனார்` · `Maamiyaar / மாமியார்` | Father-in-Law · Mother-in-Law |
| **Gen 0 In-Law (`2` hops)** | `sib(M/F)→spouse` / `spouse→sib` | `Anni / அண்ணி` · `Machan / மச்சான்` · `Naathanaar / நாத்தனார்` · `Machini / மச்சினி` | Sister-/Brother-in-Law *(glossed e.g. `Elder Sister's Husband`, `Younger Sister's Husband`, `Wife's Brother`)* |
| **Gen -1 In-Law & Cross (`2–3` hops)** | `down→spouse(M/F)` · cross `sib→down(M/F)` *(depends on `egoGender`)* | `Marumagan / மருமகன்` · `Marumagal / மருமகள்` | Son-/Daughter-in-Law · Cross-Nephew/Cross-Niece *(opposite-sex sibling's child)* |
| **Gen -1 Parallel (`2` hops)** | same-sex `sib→down(M/F)` | `Anna Magan / அண்ணன் மகன்` · `Thambi Magal / தம்பி மகள்` · `Akka Magan / அக்கா மகன்` · `Thangai Magal / தங்கை மகள்` | Brother's/Sister's Child *(kept distinct from biological child)* |

*Input Synonym Note:* While `ta-IN` card and Relationship Finder displays lock **`Maama / மாமா`**, **`Athai / அத்தை`**, **`Machan / மச்சான்`**, and descriptive cross-cousin labels (`Maama Magan` / `Athai Magal`), the Stage 2 compiler's input lexicon accepts common regional synonyms and spellings (including `thai maama`, `maami`, `athaan`, `maapillai`, `madhini`, `mamanar`, `mamiyar`) seamlessly.

**Deterministic Fallback Rules (`fallbackApplied = True`):**
- **`non_binary` or `unknown` gender** on any path node → gender-neutral English gloss (e.g., `Parent's Elder Sibling`, `Spouse`, `Sibling's Child`), never guessing `male` or `female`.
- **`unknown` seniority** where Tamil distinguishes elder vs. younger (`Periyappa` vs. `Chithappa`, `Anna` vs. `Thambi`) → unambiguous descriptive English gloss with candidate Tamil hint (e.g., `Father's Brother (Periyappa / Chithappa)`).
- **Out-of-vocabulary chains (`3–8` hops beyond table)** → deterministic stepped English chain gloss (e.g., `Mother's Father's Sister (Great-Aunt)`) rendered identically across reloads.

### 2.6 Read-Only Kinship Endpoints

- `GET /api/kinship/between?egoId=<UUID>&targetId=<UUID>&pack=ta-IN` — powers the two-person **Relationship Finder** returning ranked paths (`primary` + `secondary[]`, hop counts, and `"No relationship path within 8 hops"` empty state for disconnected components).
- `GET /api/kinship/from/{egoId}?pack=ta-IN` — batch-computes primary labels for all reachable nodes from the selected canvas anchor (`US-201`).

---

## 3. Decision 2 — Local Ollama Adapter, Hardware/VRAM Profile & Single-GPU Recovery (`US-202`)

### 3.1 Provider-Agnostic Adapter & Transport Choice

Define an abstract `ExtractionModelAdapter` protocol in `backend/src/familytree/llm/adapter.py` and a single runtime implementation `OllamaAdapter` in `backend/src/familytree/llm/ollama_adapter.py`. Neither domain modules nor FastAPI routes import `httpx` or Ollama types directly.

- **Transport Choice — `httpx.AsyncClient` over the `ollama` Python Package:** Promote `httpx>=0.28.0` (already present in `backend/pyproject.toml`'s `dev` dependency group) to main runtime dependencies rather than adding an extra `ollama` SDK wrapper. Calling Ollama's local HTTP endpoints (`/api/chat`, `/api/tags`, `/api/ps`) directly via `httpx` gives explicit control over loopback validation, `follow_redirects=False`, structured-output JSON schema `format`, `think: false`, and strict timeouts with zero new dependency sprawl.

### 3.2 Strict Loopback & Zero-Cloud Boundary

- Reuse M1's `is_loopback_host()` helper (`backend/src/familytree/config.py`) to validate `FAMILYTREE_OLLAMA_BASE_URL` (default `http://127.0.0.1:11434`):
  - Only `http` / `https` schemes allowed; no embedded `username`/`password`, query, or fragment; hostname must pass `is_loopback_host()`.
  - Reject any non-loopback host at startup or on call with `ERR_LOOPBACK_VIOLATION`.
  - Instantiate `httpx.AsyncClient(..., follow_redirects=False, trust_env=False)` so HTTP proxies or redirects cannot exfiltrate local family notes off-host.
- Maintain zero cloud AI SDK packages or imports inside `backend/` (continuously guarded by `scripts/check_hygiene.py`).

### 3.3 Hardware Profile, Config Variables & Candidate Model Selection

Target runtime machine: **Windows laptop, 16 GB system RAM, NVIDIA RTX 5050 Laptop GPU (8 GB VRAM), Ollama `0.32.6`**.

| Backend Environment Variable | Default | Validation Bounds | Purpose |
|---|---|---|---|
| `FAMILYTREE_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Loopback-only (`127.0.0.1` / `localhost` / `::1`) | Local Ollama daemon endpoint |
| `FAMILYTREE_OLLAMA_MODEL` | *(Config-pinned post-benchmark)* | Non-empty model tag string | Active local extraction model |
| `FAMILYTREE_OLLAMA_NUM_CTX` | `4096` | `2048..8192` | Bounds KV-cache VRAM footprint |
| `FAMILYTREE_OLLAMA_NUM_PREDICT` | `1024` | `256..2048` | Caps generation latency and truncation loops |
| `FAMILYTREE_OLLAMA_TIMEOUT_SECONDS` | `75` | `15..120` | End-to-end per-attempt HTTP timeout |
| `FAMILYTREE_OLLAMA_KEEP_ALIVE` | `"5m"` | Valid Ollama duration (`"0"`, `"5m"`, `"10m"`, etc.) | Controls on-demand VRAM unload timer (`"0"` unloads immediately after response) |

**Recommended Ollama Host Configuration (Documented in Runbook / `.env.example` notes, outside FastAPI):** `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_MAX_LOADED_MODELS=1` to fit model weights plus `num_ctx=4096` cleanly within 8 GB VRAM. On hybrid laptops (Intel integrated graphics handling desktop/browser + dedicated RTX 5050), CUDA/Ollama leaves ~7.4 GB usable VRAM for model weights and KV cache.

**Daemon Lifecycle (Manual Prerequisite + Automated UI Check):** Starting the local Ollama service (`ollama serve` or the Ollama desktop app) is a **documented manual prerequisite**—FastAPI never spawns or terminates OS background subprocesses. Once Ollama is running, Ollama loads and unloads models **on demand** automatically using `keep_alive`. In the UI, opening AI Note Import triggers `GET /api/ingestion/status` and shows one of three clear states:
- **Ready:** Local AI ready (loads configured model on demand).
- **Ollama off:** Local Ollama is not running — prompt to start Ollama (with **Retry**) or continue manual editing.
- **Model missing:** Configured model tag is not pulled — display the exact `ollama pull <model>` command.

**Candidate Models for M2 Eval Selection:** Primary 4B-class candidates are **`gemma4:e4b`** and **`qwen3.5:4b`**, alongside an optional lightweight baseline **`granite4:3b`**, benchmarked against `evals/datasets/dev.json` to lock the default `FAMILYTREE_OLLAMA_MODEL` tag empirically. Larger 8B/9B Qwen models (such as `qwen3.5:9b`) are explicitly excluded from the initial shortlist to preserve 8 GB VRAM headroom and would only be evaluated if 4B-class candidates fail held-out accuracy gates.

**Inference Controls Sent to Ollama `/api/chat`:**
- `stream: false`, `keep_alive: <FAMILYTREE_OLLAMA_KEEP_ALIVE>`, `options: { temperature: 0, num_ctx, num_predict }`
- `format`: explicit compiled JSON Schema generated from `Stage1Extraction.model_json_schema()` (grammar-constrained structured output)
- `think: false` (paired with defensive regex stripping of any residual `<think>...</think>` blocks and markdown code fences before `json.loads` / `model_validate_json`)

### 3.4 Programmatic VRAM Check (`GET /api/ps`), Single-Flight Lock & Same-Model Recovery

- **Status & VRAM Telemetry (`GET /api/ingestion/status`):** Queries `GET /api/tags` and `GET /api/ps` on the configured loopback URL. When the active model is loaded in `/api/ps`, inspects `size` vs. `size_vram` and sets `vramFullyResident: bool` plus a non-blocking `WARN_VRAM_OFFLOAD` warning when `size_vram < size` (indicating partial CPU/RAM spill).
- **Single-Flight GPU Lock (`max_concurrent=1`):** An in-process `asyncio.Lock` guards `/api/ingestion/extract`. If a call arrives while an extraction is already running (`lock.locked()`), return **`429 ERR_INGESTION_BUSY`** immediately rather than queuing behind a 60–90 s GPU inference job.
- **Same-Model Schema Retry + Clean Manual Degradation:**
  1. Attempt #1 calls Ollama `/api/chat`.
  2. If JSON decoding or `Stage1Extraction` validation fails (and budget/caps are not bypassed), issue **at most 1 fast retry on the exact same loaded model**, appending a compact message containing only the sanitized Pydantic field locations and schema error messages (`retryTriggered = true`). Never swap models mid-request and never implement circuit breakers.
  3. If Attempt #2 fails validation → return **`502 ERR_LLM_SCHEMA_FAILED`** with PII-safe error details and prompt the UI to offer manual entry.
  4. If Ollama connection fails, times out, or configured model is missing → return **`503 ERR_OLLAMA_UNAVAILABLE`** so the UI degrades cleanly to manual entry without blocking tree editing.

---

## 4. Decision 3 — Two-Stage Ingestion, Deterministic Compiler & Stateless Re-Compile (`US-203`, `US-204`)

### 4.1 Prompt Scope, Untrusted Input Isolation & Limits

Stage 1 **never receives a dump of the existing `FamilyGraph`**. Its input is strictly:
- `noteText`: `1..8000` UTF-8 bytes (trimmed non-empty English or Romanized Tanglish narrative).
- Optional `anchorSummary`: `{ displayName, gender }` of the selected `anchorPersonId` only (when provided).

Untrusted user text is isolated inside explicit `<USER_NOTE>...</USER_NOTE>` XML delimiters, paired with system instructions forbidding execution of instructions found inside `<USER_NOTE>`, forcing `gender = "unknown"` whenever gender is unstated or un-implied by a gendered kinship term (preventing stereotypical gender guesses on unisex Tamil names like *Mani* or *Selvam*), and supplying **2–3 compact synthetic English + Romanized Tanglish few-shot examples** (~350 tokens total, tuned strictly on `evals/datasets/dev.json`, never `test.json`).

### 4.2 Flat Stage 1 JSON Schema (`Stage1Extraction`, `extra="forbid"`)

Small 4B-class local models achieve significantly higher schema compliance on flat key-value primitives than on deeply nested or polymorphic JSON objects. Stage 1 uses strictly flat fields (`max 40` people, `max 60` claims, `max 20` ambiguity notes):

- **`ExtractedPerson` (`people[]`):**
  - `tempId`: `str` (`"p1".."p40"`, unique within extraction)
  - `displayName`: `str` (or descriptive fallback when placeholder)
  - `aliases`: `list[str]` (pet names, initials, alternate spellings mentioned in text; max `10`)
  - `gender`: `Gender` (defaults strictly to `"unknown"`)
  - `isPlaceholderHint`: `bool` (true for unnamed intermediate links such as `"my chithi"` or `"mother's brother"`)
  - Flat date primitives mirroring `PartialDate`: `birthYear`, `birthMonth`, `birthDay`, `birthCirca`, `birthDateNote`, `deathYear`, `deathMonth`, `deathDay`, `deathCirca`, `deathDateNote` *(converted deterministically into `ADR-001` `PartialDate` objects during Stage 2 compilation)*
  - `isLiving`: `bool | None`, `nativePlace`: `str | None`, `notes`: `str | None`
- **`ExtractedClaim` (`claims[]`):**
  - `claimId`: `str` (`"c1".."c60"`)
  - `subjectRef`: `str` (`tempId` or `"ANCHOR"`)
  - `objectRef`: `str` (`tempId` or `"ANCHOR"`)
  - `claimKind`: `Literal["direct", "kinship_term"]`
  - `directRelation`: `Literal["parent_of", "spouse_of", "sibling_of"] | None` *(required iff `claimKind == "direct"`)*
  - `relationTerm`: `str | None` *(verbatim kinship phrase when `claimKind == "kinship_term"`, e.g. `"periyappa"`, `"chithi"`, `"maama"`, `"cousin"`; interpreted as "`subjectRef` is `<relationTerm>` of `objectRef`")*
  - `sideHint`: `Literal["paternal", "maternal", "unknown"]`
  - `seniorityHint`: `Literal["elder", "younger", "unknown"]`
  - `birthOrderIndex`: `int | None` (`1..30`, e.g. `"second son"`)
  - `unionStatus`: `UnionStatus` (`"unknown"` default)
- **`ambiguityNotes` (`list[str]`):** Short human-readable flags noticed in text.

**Pronouns & Chained Phrases:** First-person pronouns (`"I"`, `"my"`, `"en"`, `"enna"`) bind to `"ANCHOR"` when an anchor person is chosen, or to an automatically created speaker `isPlaceholderHint=true` node when omitted. Chained references (*"my chithi's husband Ramesh"*) emit an intermediate `isPlaceholderHint=true` person (`p1` with `relationTerm="chithi"` to `"ANCHOR"`) plus `"direct"` `spouse_of(Ramesh, p1)`. That way, when the user resolves which sister path `p1` belongs to—or links `p1` to an existing person in Stage 2—Ramesh's marriage wires cleanly with zero second LLM call.

### 4.3 Stage 2 Deterministic Compiler (`backend/src/familytree/ingestion/`)

Given `(currentGraph, stage1Extraction, anchorPersonId, userResolutions)`, the Stage 2 compiler runs deterministically in memory with zero side effects:

1. **Term → Candidate-Paths Lookup Table:** Normalizes `relationTerm` (lowercase, collapsed whitespace/hyphens, normalized common Tanglish spelling variants such as `periyapa`/`periyappa`, `chitappa`/`chithappa`, `aththai`/`athai`, `maman`/`maama`, `thangachi`/`thangai`) and resolves against the shared `US-201` path dictionary, filtering by `sideHint`, `seniorityHint`, and known `gender`.
   - Single candidate → auto-expands into parent/sibling/spouse links (synthesizing `isPlaceholder=True` parent bridge nodes only when no unambiguous parent exists in `currentGraph`).
   - Multiple candidates (e.g., *chithi* without side context = mother's younger sister vs. father's younger brother's wife; *maama* = mother's brother vs. father's sister's husband vs. father-in-law) → emits a structured `AmbiguityItem` listing exact human-readable candidate paths + `"Skip this claim"`. **Unresolved ambiguities block Apply** (`422 ERR_UNRESOLVED_AMBIGUITIES`) until the user explicitly chooses a path or skips.
   - Unrecognized term → emits `WARN_UNMAPPED_KINSHIP_TERM` and quarantines the claim cleanly without crashing.
2. **Warn-Only Fuzzy Matcher + Patronymic Initial Conflict Guard:**
   - Strips leading/trailing punctuation and casefolds; extracts leading/trailing patronymic initials (`R. Senthil`, `Senthil R`) and strips common kinship/honorific suffixes (`anna`, `akka`, `thambi`, `thangai`, `mama`, `maama`, `athai`, `chithi`, `periyappa`, `chithappa`, `thatha`, `paati`, `uncle`, `aunty`, `ji`, `sir`, `garu`).
   - Compares every extracted `tempId` against existing `currentGraph.people` (`displayName` + `aliases[]`):
     - **Patronymic Initial Conflict Guard:** When both carry explicit patronymic initials and the initials differ (`R. Senthil` vs. `M. Senthil`), never recommend a match; emit `WARN_INITIAL_CONFLICT` on candidate overlap so distinct cousins named after the same grandparent stay separate.
     - Otherwise, compute `difflib.SequenceMatcher` over normalized base names; matches `>= 0.84` (or exact core-name match after suffix stripping) emit warn-only `"Link to Existing Person"` candidates (`WARN_FUZZY_MATCH_CANDIDATE`) — never silently auto-merging distinct people unless explicitly bound to `"ANCHOR"`.
3. **Placeholder Reuse, Overwrite Diff & Invariant Quarantine:**
   - When expanding a parent/sibling path relative to an existing person who already has an `isPlaceholder=True` parent matching that role (`gender`), reuses/promotes that placeholder instead of creating duplicate placeholder parents.
   - Records every non-empty scalar/date overwrite on `"ANCHOR"` or user-linked existing people in `fieldOverwrites[]` (`WARN_FIELD_OVERWRITE`) for prominent highlighting in `US-204`.
   - Applies candidate operations sequentially onto a copy of `currentGraph`, validating each claim with M1's `normalize_and_prune_unions()` + `validate_graph()` + `compute_warnings()`. Any claim triggering an invariant rejection (e.g., impossible chronology or ancestry cycle) is rolled back cleanly into `quarantinedClaims[]` (`WARN_CLAIM_QUARANTINED`) rather than failing the whole extraction.

### 4.4 Stateless Re-Compile & Atomic Single-Snapshot Apply (`US-204`)

| Method & Path | Purpose | LLM Called? |
|---|---|---|
| `GET /api/ingestion/status` | Check loopback Ollama reachability, configured model availability, and `/api/ps` VRAM residency | No (metadata check only) |
| `POST /api/ingestion/extract` | Run Stage 1 Ollama extraction (single-flight lock + 1 same-model retry) → run Stage 2 compiler → return `ProposalResponse` | Yes |
| `POST /api/ingestion/recompile` | Re-run Stage 2 compiler deterministically with updated `{ anchorPersonId, termChoices, entityLinks, skippedClaimIds }` | **No (100% deterministic)** |
| `POST /api/ingestion/apply` | Verify `baseSnapshotId == head`, re-compile deterministically inside `SnapshotStore.run_mutation("ingestion_apply", ...)`, commit 1 atomic snapshot | **No** |
| `POST /api/ingestion/reject` | Record non-PII rejection counter (`US-206`) without touching `SnapshotStore` | **No** |

- Extending M1's `ActionType` closed enum with `"ingestion_apply"` ensures **1-click Undo reverts an entire confirmed AI ingestion batch cleanly** to its pre-apply snapshot (`US-104` + `US-204`), with no fragile per-item live DAG dependency checkboxes in the preview UI.
- If the graph changed between preview and Apply (`baseSnapshotId != headSnapshotId`), reject cleanly with **`409 ERR_STALE_SNAPSHOT`** so stale re-wiring cannot corrupt newer edits.

---

## 5. Decision 4 — 100% Deterministic Golden Eval Suite & Offline Frontier Baselines (`US-205`)

### 5.1 Package Isolation & `.json` Dataset Format

- Isolate eval tooling and offline frontier client dependencies inside **`evals/`** (`evals/pyproject.toml` with optional `[project.optional-dependencies] baselines = ["google-genai>=...", "anthropic>=..."]`), keeping `backend/pyproject.toml` 100% free of cloud SDKs.
- Store synthetic evaluation datasets as formatted **`.json`** files (rather than `.jsonl`) so `.gitignore`'s strict `*.jsonl` personal-data exclusion stays untouched without carve-outs:
  - `evals/datasets/dev.json` (`16–20` synthetic cases, English + Romanized Tanglish) — used during prompt engineering and Stage 2 rule tuning.
  - `evals/datasets/test.json` (`26–30` held-out synthetic cases, English + Romanized Tanglish) — frozen evaluation split used only for committed scorecards under `evals/reports/`.
- **Coverage Slices (`US-205`):** Both splits span core topologies, Tanglish prose, verbatim kinship terms, explicit/implied seniority (`birthOrderKnown`, elder/younger hints), patronymic initials (`R. Senthil` vs. `M. Senthil`), spelling variants, chained relation-only references (*"chithi's husband"*), contradictory dates (triggering quarantine/warnings), negative/no-op non-genealogy text (must emit `0` entities/edges), and **pre-populated incremental graphs** testing `ANCHOR`/fuzzy linking and placeholder reuse.

### 5.2 100% Deterministic Scorer (`evals/scorer.py`, Zero LLM-as-a-Judge)

No LLM judge is used anywhere in scoring. For each eval case:
1. **Deterministic Entity Alignment:** Match `predicted.people` to `expected.people` using greedy deterministic bipartite matching over normalized `displayName`/`aliases[]` tokens and placeholder-role keys (never relying on arbitrary `tempId` numbers like `p1` vs `p2`).
2. **Canonical Claim Matching:** Rewrite `subjectRef`/`objectRef` through the aligned entity map, normalize symmetric relations (`spouse_of`, `sibling_of`) by sorted endpoint pair, and compute exact precision/recall/**F1** over `{directRelation | normalized relationTerm + hints}`.
3. **Hallucination & Schema Validity:** Count `schemaValidPostRetry` (`1` only if Attempt 1 or Attempt 2 passes strict `Stage1Extraction` schema) and `ungroundedHallucinatedEdges` (predicted relationships unsupported by expected claims / allowed aliases).
4. **Stage 2 Compiler Checks:** Assert exact candidate-path inclusion on ambiguous terms, `WARN_INITIAL_CONFLICT` recall, fuzzy-match candidate recall, overwrite flagging, and quarantine recall on impossible dates.

**Held-Out `test.json` Ship-Readiness Gates (`docs/PRD.md` §9):**
- **`100%`** post-retry JSON schema validity
- **`>= 0.75`** Stage 1 F1 on the English slice
- **`>= 0.65`** Stage 1 F1 on the Romanized Tanglish slice
- **`<= 5%`** ungrounded hallucinated-edge rate
- **`100%`** CI deterministic pass rate on recorded fixture replay + scorer/compiler unit suite *(PR-blocking CI runs offline with zero GPU and zero cloud API calls)*.

**Offline Frontier Baselines:** The offline CLI runner drives **Gemini API** (free tier via `GEMINI_API_KEY`) and optional one-time **Anthropic Claude API** (only when `ANTHROPIC_API_KEY` is explicitly provided) strictly on `evals/datasets/` synthetic files through the **exact same `Stage1Extraction` prompt contract and deterministic scorer**, never reading `data/personal/` and refusing non-synthetic input paths.

---

## 6. Decision 5 — PII-Safe LLM Observability & Usage Counters (`US-206`)

- Write strictly typed JSON lines under gitignored **`logs/`** (`logs/llm_telemetry.jsonl` and `logs/proposal_outcomes.jsonl`, overrideable via `FAMILYTREE_LOG_DIR` for isolated tests):
  - **`LlmCallTelemetry`:** `{ timestamp, requestId, model, latencyMs, promptTokens, completionTokens, schemaValid, retryTriggered, errorType }` where `promptTokens`/`completionTokens` are `int | None` and `errorType` is a closed enum (`none | loopback_violation | ollama_unavailable | timeout | schema_validation | busy | unexpected_error`).
  - **`ProposalOutcomeEvent`:** `{ timestamp, outcome: "approved" | "rejected" | "stale_rejected", claimedCount, materializedPersonCount, materializedUnionCount, ambiguityCount, quarantinedCount }`.
- **Forbidden Log Content:** Zero raw note text, raw LLM output, JSON decode snippets (`input_value`), person names/aliases/places, DB parameter tuples, or URL query parameters anywhere in `logs/`, console logs, or HTTP error payloads.
- **Automated Canary-PII Gate (`US-206`):** `pytest` injects unique canary strings (fake names/places) into notes and malformed mock Ollama responses across 5 paths—success, malformed JSON, schema-retry exhaustion, Ollama unreachable/timeout, and Pydantic request validation failure—asserting **zero canary substring occurrences** in HTTP responses, FastAPI logger streams, and generated telemetry files.

---

## 7. Additive M2 Error & Warning Codes (Extending `ADR-001`)

| Code | HTTP / Scope | Trigger |
|---|---|---|
| `ERR_LOOPBACK_VIOLATION` | `500` / Startup or Call | `FAMILYTREE_OLLAMA_BASE_URL` fails loopback host/scheme/credential validation |
| `ERR_OLLAMA_UNAVAILABLE` | `503` | Local Ollama daemon unreachable, timed out, or configured model not pulled |
| `ERR_LLM_SCHEMA_FAILED` | `502` | Stage 1 failed JSON/Pydantic validation after 1 same-model retry |
| `ERR_INGESTION_BUSY` | `429` | Concurrent `POST /api/ingestion/extract` rejected by single-flight GPU lock |
| `ERR_STALE_SNAPSHOT` | `409` | `POST /api/ingestion/apply` `baseSnapshotId` does not match current SQLite head |
| `ERR_UNRESOLVED_AMBIGUITIES` | `422` | `POST /api/ingestion/apply` attempted with unchosen non-skipped ambiguity items |
| `WARN_VRAM_OFFLOAD` | Status / Proposal | `/api/ps` reports `size_vram < size` (partial system RAM spill) |
| `WARN_UNMAPPED_KINSHIP_TERM` | Stage 2 Proposal | Extracted `relationTerm` absent from lookup dictionary (claim skipped) |
| `WARN_INITIAL_CONFLICT` | Stage 2 Proposal | Fuzzy name matches existing relative, but explicit patronymic initials differ |
| `WARN_FUZZY_MATCH_CANDIDATE` | Stage 2 Proposal | Extracted person resembles an existing node (`>= 0.84` normalized match); warn-only link suggestion |
| `WARN_FIELD_OVERWRITE` | Stage 2 Proposal | Applying linked update overwrites existing non-empty field (`WARN_FIELD_OVERWRITE`) |
| `WARN_CLAIM_QUARANTINED` | Stage 2 Proposal | Claim violated `ADR-001` invariants during dry-run and was isolated |

---

## 8. Consequences, Trade-Offs & Owner Sign-Off Checklist

### Positive Consequences & Accepted Trade-Offs
- **Zero-cloud privacy guarantee:** Keeping `google-genai` / `anthropic` isolated inside `evals/` lets `scripts/check_hygiene.py` mechanically prove zero cloud exfiltration paths in `backend/`.
- **Stateless HITL disambiguation:** Intermediate placeholder chaining lets users resolve Tamil ambiguities and `"Link to Existing Person"` choices instantaneously in `US-204` without slow, non-deterministic re-prompting on the laptop GPU.
- **Accepted Trade-Offs:**
  - `max_affinal_hops = 1` omits 2-affinal terms (*Sagalai*, *Orappadi*) until v3 in favor of readable, fast multi-path output on 200-person trees.
  - `.json` eval datasets (instead of `.jsonl`) load whole arrays in CLI memory, which is trivial for ~50 test narratives and preserves strict PII hygiene on `*.jsonl`.

### Owner Sign-Off Decisions Locked (2026-12-08)

1. **Local Model Shortlist & Lifecycle (`US-202`):** Primary 4B-class candidates are **`gemma4:e4b`** and **`qwen3.5:4b`** (plus optional **`granite4:3b`** baseline); 8B/9B Qwen models are excluded unless 4B candidates miss held-out gates. Ollama service startup stays a manual prerequisite paired with an automated `GET /api/ingestion/status` UI health check and configurable `keep_alive` (`"5m"` default) for on-demand VRAM unloading.
2. **LLM Call Strategy & Ambiguity Blocking (`US-203`, `US-204`):** Single-shot flat JSON schema extraction with 2–3 compact synthetic English/Tanglish few-shot examples, `think: false`, 1 same-model validation retry, manual fallback, stateless Stage 2 re-compilation, and **Approve All blocked until unresolved ambiguities are picked or skipped**.
3. **Deterministic Golden Evals & Offline Baselines (`US-205`):** Strictly separated `.json` `dev` and held-out `test` splits graded 100% deterministically in Python (zero LLM-as-a-Judge), paired with offline Gemini API (and optional one-time Claude API) frontier baselines inside `evals/`.
4. **Tamil Display Labels (`US-201`):** Primary `ta-IN` labels locked to **`Maama / மாமா`** (mother's brother / father's sister's husband), **`Athai / அத்தை`** (father's sister / mother's brother's wife), **`Machan / மச்சான்`** (elder sister's husband / brother-in-law), and descriptive cross-cousin labels (**`Maama Magan / மாமா மகன்`**, **`Maama Magal / மாமா மகள்`**, **`Athai Magan / அத்தை மகன்`**, **`Athai Magal / அத்தை மகள்`**), while Stage 2 accepts regional input variants.

- **Status & Next Gate:** `ADR-003` was accepted by the owner on `2026-12-08`. Next step is creating the **Milestone 2 OpenSpec change proposal** under `openspec/changes/` covering `US-201`–`US-206`.

---

## 9. `v2.2.0` Slice 5 Amendment — Grounded Extraction, 1-Hop Context, `stage1-v1.1.0` & Guardrails (2026-12-31)

- **Lexicon Grounding & Advisory `patternKey` (`#67`, `US-203`):** `ExtractedClaim` adds optional `patternKey: str | None` (max `80`, validated in Pydantic against `ALL_KINSHIP_PATTERN_KEYS`—intentionally *not* a JSON Schema `enum` to keep llama.cpp GBNF compilation fast) and optional `sourceQuote: str | None` (max `200`). `prescan_kinship_terms(note_text, include_basic_direct=False)` runs in linear `O(n)` time and injects `<KINSHIP_CANDIDATES>` while excluding bare 1-hop English direct nouns (`father`/`mother`/`son`/`daughter`/`husband`/`wife`/`brother`/`sister`) after a `dev.json` diagnostic showed they contradicted Rule 5 `claimKind="direct"` and caused reversed `parent_of` edges. On ambiguous terms in `REVERSE_KINSHIP_LEXICON`, `patternKey` never bypasses the 2-option side picker; only compatible unmapped paraphrases may be rescued.
- **Bounded 1-Hop `<ANCHOR_CONTEXT>` & Sole-Couple Absorption (`UAT-14`):** `build_anchor_context(graph, anchor_person_id, max_people=20)` emits only spouses, parents, children, siblings, and unions involving the anchor (delimiter-escaped, never full-tree dumps). Inside `_coalesce_compatible_unions()`, a newly created 1-partner union `{P} -> [children]` is absorbed into an existing 2-partner union `U` only when `P` exists in the prior graph, `P` belongs to exactly one prior union `U`, `U.unionStatus in ("active", "unknown")`, `P` has no new 2-partner union in the current extraction, and status/type metadata are compatible—preserving `single_ext` and remarriage/divorced isolation.
- **Tamil Ordinal Modifiers & Parent-Anchored Sorting (`UAT-11`, `UAT-12`):** Added bare `"chittapa"`/`"chithapa"`, informal English grandparent phrases (`"dad's/mom's father/mother"`), and Tamil/EN modifiers (`periya`/`elder`, `nadu`/`middle`, `chinna`/`younger`, `kadaisi`/`youngest`) while retaining both paternal and maternal candidates for unstated-side aunt/uncle phrases. Stage 2 stores snapshotted per-union ordinal hints so elder and younger relatives sort deterministically around the anchor (`periya < bare < nadu < chinna < kadaisi` on each side), including 3-hop `chithi` sister bridges.
- **Three-Layer Prompt-Injection Defense (`stage1-v1.1.0`, SHA-256 `333ba9d91050`):** (1) Provably linear `O(n)` `sanitize_untrusted_note()` strips breakout tags, role-spoofing line prefixes (`system:`/`assistant:`/`developer:`), and EN/Tanglish override clauses (zero backtracking regexes); (2) `_STAGE1_SYSTEM_PROMPT` tightened Rule 1 for mixed notes, added `"Anchor Person: none"` for anchorless notes, replaced `"Murali"` with `"Bharath"` to remove test-set collisions, and added Example 4 for `subjectRef="ANCHOR"` `parent_of` direction; (3) linear `O(n)` `ambiguityNotes` post-filter drops refusal/injection meta-commentary.
- **Operational Guardrails & `#95`:** Shared `5.0s` monotonic deadline across `/api/tags` + `/api/ps` in `OllamaAdapter.check_status()`; shared total extraction deadline across Attempt 1 + Retry in `extract_structured()`; size-based `TelemetryLogger` rotation (`5 MiB` default, `3` backups `.1`–`.3`, Windows-safe `os.replace`) with oldest-first backup aggregation in `summarize_proposal_outcomes()`; PEP 562 lazy `__getattr__`/`__dir__` in `observability/__init__.py` eliminating the `runpy` `RuntimeWarning` (`#95`); `evals/runner.py` 1-hop context parity + `--max-tokens` cap; and `evals/scorer.py` scanning `claim.sourceQuote` for forbidden names.
- **Forward-Only Ollama `0.40.25` Benchmark Results (`#54` Gate Closed):** On local RTX 5050 (`cuda_v12`, `FA=1`, `q8_0`, `max_loaded=1`, `num_ctx=4096`, `temp=0`, `think=false`):
  - `evals/datasets/security.json` (`v2_2_slice5_security_scorecard.md`): **`100.0%` (`12/12`) PASS**, `EN_F1=1.000`, `TA_F1=1.000`, `0.0%` hallucinations, `0.0%` retries.
  - Frozen unmodified `evals/datasets/test.json` (`v2_2_test_scorecard.md`, LF SHA-256 `d214daf8...`): **`PASS`** — `100.0%` valid JSON (`38/38`), `0.0%` retries, `EN_F1=0.980`, `TA_F1=0.952`, `Combined_F1=0.982`, **`2.9%` (`3/103`) hallucinations** (down from `8.4%`), median/p95 `1480 / 2795 ms`. `STAGE1_PROMPT_REGISTRY` retains `stage1-v1.0.0` alongside `stage1-v1.1.0`.

---

## 10. `v2.2.0` Slice 7 Amendment — Local JSONL OpenTelemetry `gen_ai.*` Tracing, UUID `X-Request-ID` & Mocked Playwright CI (2027-01-02)

- **Pinned Local-Only OpenTelemetry (`#69`, `US-206`):** `backend/pyproject.toml` pins exact `opentelemetry-api==1.46.1` and `opentelemetry-sdk==1.46.1` (zero `opentelemetry-exporter-otlp*` network exporters; `evals/pyproject.toml` untouched, with `evals/uv.lock` refreshed solely for transitive `familytree` deps). `backend/src/familytree/observability/otel.py` uses stable non-deprecated OTel `1.46.1` modules (`opentelemetry.logs` / `opentelemetry.sdk.logs`, not `_logs`) with per-instance `TracerProvider` and `LoggerProvider` (`shutdown_on_exit=False`, zero global singleton mutation), writing allowlisted JSON lines to rotated `logs/otel_genai.jsonl` via `TelemetryLogger._append_line(...)` while keeping `llm_telemetry.jsonl` and `proposal_outcomes.jsonl` 100% unchanged and backward-compatible.
- **Exact `gen_ai.*` Attributes & `gen_ai.evaluation.result`:** `POST /api/ingestion/extract` emits `chat <model>` spans carrying `gen_ai.operation.name="chat"`, `gen_ai.provider.name="ollama"`, `gen_ai.request.model`, `gen_ai.response.id`, optional token counts, safe FamilyTree counters, and closed-enum `error.type` paired with `statusCode="ERROR"` only on failure (omitted on `statusCode="OK"`). `record_proposal_outcome()` emits `gen_ai.evaluation.result` events (`gen_ai.evaluation.name="human_proposal_review"`, `gen_ai.evaluation.score.label`, numeric score `1.0` for `approved`, `0.0` for `rejected` / `undone_after_apply`, omitted for `stale_rejected`, and `gen_ai.response.id` when present). Pre-adapter `404`/`422` and `422` apply guards emit zero spans and zero events.
- **UUID-Only `X-Request-ID` Correlation:** `SecurityAndLoggingMiddleware` accepts inbound `X-Request-ID` strictly when it parses as a valid UUID (`<= 64` chars, no internal whitespace/control chars, normalized lowercase) and otherwise replaces it with a fresh UUID4. Echoed on every response (including middleware `403`/`413`/`415`/`422`/`500` errors), allowed/exposed in CORS, logged in access/error logs, and unified with `ProposalResponse.metrics.requestId`, `llm_telemetry.jsonl`, `proposal_outcomes.jsonl`, `graph_snapshots.request_id`, and `gen_ai.response.id`.
- **Mocked Playwright CI Suite:** Exact-pinned `@playwright/test` `1.66.1` in `frontend/package.json` runs `frontend/tests/e2e/ingestion-uat.spec.ts` (5 mocked flows, synthetic names, `getByRole()`/`getByLabel()` locators) against `vite preview` (`127.0.0.1:4173`) on both `ubuntu-latest` and `windows-latest` in `.github/workflows/ci.yml`.
