# AI Engineering Case Study: Family Tree AI Application

| Attribute | Value |
|---|---|
| **Baseline** | `v2.1.0` (Milestones 1, 2, and 2.1 Waves 1–3 shipped & tagged) |
| **Architecture** | **Deterministic Core, Probabilistic Edge** (not an autonomous agent) |
| **Live LLM Runtime** | 100% local Ollama (`127.0.0.1` loopback-only) on a single 8 GB VRAM laptop GPU |
| **Evaluation** | 100% deterministic Python scorer (zero LLM-as-a-Judge) + 0-GPU CI replay gate |
| **Repository** | [`jmr12mct/family-tree`](https://github.com/jmr12mct/family-tree) (MIT License) |
| **Sync Policy** | Kept in sync on every architecture, AI/eval, benchmark, or milestone PR via [`AGENTS.md`](../AGENTS.md) and [`.agents/skills/sdlc-change-control/SKILL.md`](../.agents/skills/sdlc-change-control/SKILL.md) |

> **Executive Summary:** This project applies production AI engineering rigor to a deceptively hard domain—South Indian / Tamil (Dravidian) genealogy. Rather than building a fragile chat wrapper around a cloud API, it isolates a small local LLM strictly for unstructured English and Romanized Tanglish claim extraction, backs it with a deterministic graph compiler and pedigree layout engine, measures every change against a frozen SHA-256 test suite and offline frontier baselines (`gemini-4-hydrogen`, `claude-sonnet-5-5`), and enforces privacy and contract hygiene mechanically in CI.

---

## Table of Contents

- [1. Problem Statement & Why This Is Not a Generic LLM Wrapper](#1-problem-statement--why-this-is-not-a-generic-llm-wrapper)
- [2. System Architecture: Deterministic Core, Probabilistic Edge](#2-system-architecture-deterministic-core-probabilistic-edge)
- [3. Local LLM & Single-GPU Inference Engineering](#3-local-llm--single-gpu-inference-engineering)
- [4. Evaluation Engineering & Empirical Benchmarks](#4-evaluation-engineering--empirical-benchmarks)
- [5. Production AI Lessons Learned](#5-production-ai-lessons-learned)
- [6. Spec-Driven AI Engineering Workflow & Engineering Hygiene](#6-spec-driven-ai-engineering-workflow--engineering-hygiene)
- [7. Skills & Technologies Matrix](#7-skills--technologies-matrix)
- [8. Next Engineering Horizons](#8-next-engineering-horizons)

---

## 1. Problem Statement & Why This Is Not a Generic LLM Wrapper

Personal genealogy apps and naive LLM wrappers break quickly on **South Indian / Tamil (Dravidian) family structures**, which are a strict superset of Western genealogy models:

- **Cross vs. parallel relatives:** Kinship labels depend on whether connecting parents are same-sex (parallel cousins are *anna/thambi/akka/thangai*) or opposite-sex (cross-cousins are *athai magan/magal* or *maama magan/magal*).
- **Relative seniority without birth dates:** Tamil distinguishes *periyappa* vs. *chithappa* and *anna* vs. *thambi* using birth order even when exact dates are unknown.
- **Ambiguous kinship terms:** Terms like *chithi* (mother's younger sister vs. father's younger brother's wife) and *maama* (mother's brother vs. father's sister's husband vs. father-in-law) map to multiple graph paths and cannot be guessed silently.
- **Non-trivial graph topologies:** Remarriages, concurrent historical unions, half-siblings, `isPlaceholder=true` unknown parents, cross-cousin diamonds, and inter-generational collateral (uncle–niece) unions create multi-path reconvergence that breaks naive layout math.
- **Patronymic initials & code-mixed notes:** Distinct cousins often share a grandparent's name differentiated by initials (`R. Senthil` vs. `M. Senthil`), and family notes arrive in mixed English and Romanized **Tanglish** (*"En periyappa oda second son Karthik lives in Chennai"*).

**Why naive LLM chatbots/agents fail here:**
1. Direct LLM writes hallucinate edges and silently corrupt DAG invariants.
2. Western-biased LLM assumptions misclassify Tamil kinship rules and unisex names.
3. Sending real family notes to cloud LLM APIs violates personal data privacy.
4. General-purpose graph libraries overlap cards or break sibling birth order.

**Design boundary:** This repository is a **deterministic graph application with an LLM-assisted unstructured ingestion pipeline**—explicitly *not* an autonomous agent.

---

## 2. System Architecture: Deterministic Core, Probabilistic Edge

Unstructured text enters through a narrow, validated probabilistic boundary. Every state mutation, disambiguation step, kinship computation, and layout coordinate is computed deterministically.

```mermaid
flowchart TD
    NOTE["User Note (English / Romanized Tanglish)"] --> API["FastAPI Backend (127.0.0.1 loopback only)"]
    API --> S1["Stage 1: Local Ollama Adapter (flat JSON schema, single-flight lock, max 1 retry)"]
    S1 --> S2["Stage 2: Deterministic Compiler (lexicon disambiguation, fuzzy + initial guard, placeholder reuse, quarantine)"]
    S2 --> PREVIEW["Human Diff Preview (stateless re-compile, 0 LLM calls)"]
    PREVIEW --> STORE["SQLite WAL Snapshot (atomic commit + 1-click Undo)"]
    STORE --> UI["Frontend Canvas (deterministic d3-dag layout + ta-IN kinship)"]
```

### Responsibility Boundary Matrix

| Capability | Owner | Design Rationale | Implementation |
|---|---|---|---|
| **Unstructured claim extraction** | Local LLM (Ollama) | Translates messy English and Tanglish prose into flat `Stage1Extraction` claims with `extra="forbid"` | [`adapter.py`](../backend/src/familytree/llm/adapter.py), [`ollama_adapter.py`](../backend/src/familytree/llm/ollama_adapter.py) |
| **Post-extraction normalization** | Deterministic Code | Possessive-chain desugaring, remarriage-safe deduplication, and unambiguous term gender inference (`200`-key lexicon, `199` gender-unambiguous) at 0 extra tokens | [`schemas.py`](../backend/src/familytree/ingestion/schemas.py) |
| **Disambiguation & fuzzy matching** | Deterministic Code | Maps verbatim kinship terms to candidate paths, guards patronymic initial conflicts (`R. Senthil` vs. `M. Senthil`), reuses placeholders, quarantines invalid claims | [`compiler.py`](../backend/src/familytree/ingestion/compiler.py), [`fuzzy_match.py`](../backend/src/familytree/ingestion/fuzzy_match.py) |
| **Graph invariants & persistence** | Deterministic Code | Acyclic DAG checks, bidirectional links, atomic `mergePeople`, snapshot storage with 1-click Undo (up to 100 snapshots), stale-snapshot guard (`409`) | [`graph_engine.py`](../backend/src/familytree/graph_engine.py), [`storage.py`](../backend/src/familytree/storage.py) |
| **Multi-path Tamil kinship** | Deterministic Code | Bounded simple-path BFS (`max_hops = 8`, `max_affinal_hops = 2` strictly within `3` hops, `≤ 1` affinal for `4..8` hops), Rule 7 `spouse → spouse` detour suppression, 4-tier precedence ranking (`primary` + `also ...`), bilingual `en-generic` / `ta-IN` pack incl. `Sagalai`/`Orappadi`, `Kollu` 3-gen labels, and 4-hop parallel classificatory aunts/uncles | [`path_solver.py`](../backend/src/familytree/kinship/path_solver.py), [`tamil_pack.py`](../backend/src/familytree/kinship/tamil_pack.py) |
| **Pedigree layout** | Deterministic Code | Custom `d3-dag` Sugiyama layering, birth-order-preserving decrossing, same-row couple-unit grouping, and deterministic male-left/female-right order; LLMs never compute `(x, y)` coordinates | [`pedigreeLayout.ts`](../frontend/src/layout/pedigreeLayout.ts) |

---

## 3. Local LLM & Single-GPU Inference Engineering

Target runtime hardware: **Windows 11, 16 GB RAM, NVIDIA RTX 5050 Laptop GPU (8 GB VRAM)** running local Ollama.

| Engineering Control | Configuration / Implementation | Purpose |
|---|---|---|
| **Provider-agnostic adapter** | `ExtractionModelAdapter` protocol + direct `httpx.AsyncClient(follow_redirects=False, trust_env=False)` | Zero extra SDK bloat; blocks HTTP redirects and proxy env vars from leaking notes off-host |
| **Loopback-only enforcement** | `is_loopback_host()` check on `FAMILYTREE_OLLAMA_BASE_URL` (`127.0.0.1` / `localhost` / `::1`) | Rejects non-loopback endpoints with `ERR_LOOPBACK_VIOLATION` |
| **Flat structured output** | `Stage1Extraction` (`extra="forbid"`, flat date primitives, max `40` people / `60` claims / `20` ambiguity notes) passed as Ollama `format` JSON Schema | Higher compliance on 4B-class local models than deeply nested polymorphic schemas |
| **Deterministic decoding** | `temperature: 0`, `think: false` (+ defensive `<think>...</think>` and fence stripping) | Reproducible extraction and protection against runaway reasoning tokens |
| **8 GB VRAM host profile** | `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `num_ctx=4096`, `num_predict=1024`, `keep_alive=5m` | Fits weights + KV cache in 8 GB VRAM with automatic on-demand unloading |
| **VRAM residency probe** | `GET /api/ingestion/status` inspects Ollama `/api/ps` (`size` vs. `size_vram`) | Emits non-blocking `WARN_VRAM_OFFLOAD` on partial RAM spill and reports `Ready` / `Ollama off` / `Model missing` |
| **Single-flight GPU lock** | In-process `asyncio.Lock` on `POST /api/ingestion/extract` | Rejects concurrent calls immediately with `429 ERR_INGESTION_BUSY` instead of queuing behind 60–90 s jobs |
| **Bounded recovery** | Max 1 same-model retry with sanitized Pydantic error locations; no model swapping or circuit breakers | Recovers transient format errors while degrading cleanly to manual entry on `503 ERR_OLLAMA_UNAVAILABLE` or `502 ERR_LLM_SCHEMA_FAILED` |
| **Untrusted input isolation** | `<USER_NOTE>...</USER_NOTE>` XML delimiters + no full `FamilyGraph` dump (optional `{ displayName, gender }` anchor summary only) | Reduces prompt-injection surface and avoids leaking unrelated relatives into model context |

Full rationale, API codes, and trade-offs are recorded in [`ADR-003`](adr/ADR-003-kinship-ollama-ingestion-and-evals.md).

---

## 4. Evaluation Engineering & Empirical Benchmarks

All evaluation datasets live as synthetic `.json` files under `evals/datasets/` (zero real family PII; `.json` preserves `.gitignore`'s strict `*.jsonl` exclusion). Grading in [`evals/scorer.py`](../evals/scorer.py) is **100% deterministic Python—zero LLM-as-a-Judge**:

- **Entity alignment:** Greedy bipartite matching over normalized `displayName`/`aliases[]` and placeholder-role keys (independent of arbitrary `tempId` numbering).
- **Canonical claim F1:** Rewrites endpoints through aligned IDs, normalizes symmetric edges (`spouse_of`, `sibling_of`), and computes exact precision/recall/F1 across English and Romanized Tanglish splits.
- **Hallucination & Stage 2 assertions:** Counts ungrounded edges, post-retry schema validity, no-op zero-change integrity, ambiguity recall, `WARN_INITIAL_CONFLICT`, fuzzy matches, overwrites, placeholder reuse, and invariant quarantine recall.
- **Split hygiene & CI gate:** Prompts are tuned strictly on `evals/datasets/dev.json`; committed scorecards run on frozen SHA-256 `evals/datasets/test.json`. Every PR runs a **0-GPU, 0-API-key deterministic replay gate** (`runner.py --mode replay --fail-on-gates`) on both `ubuntu-latest` and `windows-latest`.

**PRD §9 held-out gates:** Schema Validity `= 100%` · EN Claim F1 `>= 0.75` · Tanglish Claim F1 `>= 0.65` · Hallucinated-Edge Rate `<= 5%` · No-Op Hallucinations `= 0`.

### 4.1 M2 Local Model Selection vs. Frontier Baselines (`28` Held-Out Cases)

Source: [`evals/reports/m2_test_scorecard.md`](../evals/reports/m2_test_scorecard.md) (Ollama `0.32.6`; SHA-256 `f0cf74b2694e1c893d78020b5917fd2d3e785d884cb6b9f47909a374600c4139`). Offline cloud baselines ran strictly on synthetic `evals/datasets/test.json` via isolated `evals/` (`--extra baselines`).

| Model | Mode | Valid JSON (Post-Retry) | Retry Rate | EN Claim F1 | Tanglish Claim F1 | Combined F1 | Halluc. Rate | Median / p95 Latency | PRD Gates |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **`gemma4:e4b`** *(locked default)* | `ollama` | **100.0%** (28/28) | 0.0% | **0.971** | **1.000** | **0.992** | **1.6%** (1/64) | 1616 / 3961 ms | **PASS** |
| `qwen3.5:4b` | `ollama` | 100.0% (28/28) | 10.7% | 0.426 | 0.632 | 0.730 | 40.7% (22/54) | 2492 / 5353 ms | **FAIL** |
| `granite4:3b` | `ollama` | 96.4% (27/28) | 3.6% | 0.459 | 0.764 | 0.757 | 32.7% (17/52) | 2640 / 6369 ms | **FAIL** |
| `gemini-4-hydrogen` *(offline baseline)* | `gemini` | 100.0% (28/28) | 0.0% | 1.000 | 1.000 | 1.000 | 0.0% (0/64) | 3180 / 7311 ms | **PASS** |
| `claude-sonnet-5-5` *(offline baseline)* | `claude` | 100.0% (28/28) | 0.0% | 0.957 | 1.000 | 0.988 | 3.1% (2/65) | 1810 / 3633 ms | **PASS** |

*Result:* On the identical prompt and deterministic scorer, local `gemma4:e4b` ran 100% GPU-resident and outperformed the two other 3B–4B local models by **+0.23–0.26 Combined F1** while matching/exceeding the offline Claude baseline on the M2 split.

### 4.2 M2.1 Expanded 38-Case Bilingual Evolution (`19` EN / `19` Tanglish)

Across 10 behavioral slices (`core_topologies`, `tanglish_prose`, `verbatim_kinship_terms`, `seniority_and_birth_order`, `patronymic_initials`, `spelling_variants`, `chained_relation_refs`, `contradictory_dates`, `negative_noop`, `incremental_graph_linking`), all three M2.1 scorecards share the same frozen `test.json` (SHA-256 `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`):

| Wave & Scorecard | `gemma4:e4b` (Ollama) | `gemini-4-hydrogen` (Offline) | `claude-sonnet-5-5` (Offline) | Key Engineering Delta |
|---|---|---|---|---|
| **Wave 1** ([`m2_1_test_scorecard.md`](../evals/reports/m2_1_test_scorecard.md)) | 0.962 F1 · 5.0% halluc. · 75.8% Gender (**PASS**) | 0.985 F1 · 1.9% halluc. · 96.7% Gender (**PASS**) | 0.985 F1 · 1.9% halluc. · 91.2% Gender (**PASS**) | Expanded 28 → 38 cases; added non-gating attribute & union-shape diagnostics |
| **Wave 2** ([`m2_1_wave2_test_scorecard.md`](../evals/reports/m2_1_wave2_test_scorecard.md)) | **0.985 F1 · 2.0% halluc.** · 73.6% Gender (**PASS**) | **0.995 F1 · 0.0% halluc.** · 95.6% Gender (**PASS**) | **0.995 F1 · 0.0% halluc.** · 92.3% Gender (**PASS**) | Added 4 atomic cross-cousin terms + Case A/B placeholder reuse & remarriage-safe dedup |
| **Wave 3** ([`m2_1_wave3_test_scorecard.md`](../evals/reports/m2_1_wave3_test_scorecard.md)) | 0.955 F1 · 8.4% halluc. · **81.3% Gender** (**FAIL** — runtime drift) | **0.995 F1 · 0.0% halluc.** · 95.6% Gender (**PASS**) | **0.995 F1 · 0.0% halluc.** · **95.6% Gender** (**PASS**) | 158-key deterministic gender inference lifted Gender at 0 tokens; Ollama `0.40.23` drift caught (Issue `#54`) |
| **`v2.2.0` Slice 1** ([`v2_2_slice1_ollama_0_40_25_scorecard.md`](../evals/reports/v2_2_slice1_ollama_0_40_25_scorecard.md)) | 0.955 F1 · 8.4% halluc. · **81.3% Gender** (**FAIL** — drift persists) | *(unchanged)* | *(unchanged)* | Ollama `0.40.25` forward-only matrix: `FA=1` (`cuda_v13`/`cuda_v12`) hit `launch_fattn` (`0xc0000409`) crashes on cold loads; `FA=0` ran crash-free (`80.6 s`, `0.61 GiB` VRAM) |
| **`v2.2.0` Slice 5** ([`v2_2_test_scorecard.md`](../evals/reports/v2_2_test_scorecard.md)) | **0.982 F1 · 2.9% halluc.** · **83.5% Gender** (**PASS**, `0.0%` retry) | *(unchanged)* | *(unchanged)* | Grounded `stage1-v1.1.0` (`include_basic_direct=False` pre-scan, 1-hop context, Example 4, 3-layer injection defense); `EN_F1=0.980`, `TA_F1=0.952`, `100%` ambiguity/overwrite/conflict/placeholder recall |
| **`v2.2.0` UAT `#105`** ([`v2_2_stage1_v1_2_0_test_scorecard.md`](../evals/reports/v2_2_stage1_v1_2_0_test_scorecard.md)) | **0.972 F1 · 4.0% halluc.** · **86.8% Gender · 92.3% Union** (**PASS**, `0.0%` retry, Vulkan) | *(unchanged)* | *(unchanged)* | Multi-branch `stage1-v1.2.0` (`b633ac5418ea`, compact JSON, 2-branch Example 5, GBNF `pN` ref patterns, `num_predict=2048`); `EN_F1=0.990`, `TA_F1=0.902`, `9/10` slices `1.000/H:0`, `100%` `12/12` live [`security.json`](../evals/reports/v2_2_stage1_v1_2_0_security_scorecard.md) |

In `v2.2.0` Slice 4 (`#66`), a separate 12-case synthetic prompt-injection suite ([`security.json`](../evals/datasets/security.json): `6` EN / `6` Tanglish across `prompt_injection_delimiter`, `prompt_injection_override`, and `prompt_injection_mixed`) was added without modifying frozen `test.json`. With `<USER_NOTE>` delimiter escaping enabled and the prompt unchanged (`stage1-v1.0.0`, SHA-256 `f0728e68998e`), the offline CI replay gate enforces `100%` (`12/12`), while the warm live Ollama `0.40.25` `gemma4:e4b` baseline ([`v2_2_slice4_security_scorecard.md`](../evals/reports/v2_2_slice4_security_scorecard.md)) scored **`100.0%` valid JSON** and **`66.7%` (`8/12`)** (`4/4` pure overrides, `3/4` delimiter breakouts, `1/2` Tanglish mixed; real leaks on `sec-03`, `sec-09`, `sec-10`, plus an `ambiguityNotes` refusal mention on `sec-12`)—providing a clean pre-Slice-5 hardening baseline (`#67`). In `v2.2.0` Slice 5 (`#67`), `stage1-v1.1.0` (`333ba9d91050`) added linear `O(n)` pre-guarding (`sanitize_untrusted_note()` stripping breakout tags, role-spoof prefixes, and EN/Tanglish override clauses), mixed-note Rule 1 hardening, and an `ambiguityNotes` refusal post-filter, lifting live `gemma4:e4b` ([`v2_2_slice5_security_scorecard.md`](../evals/reports/v2_2_slice5_security_scorecard.md)) to **`100.0%` (`12/12`)** (`EN_F1=1.000`, `TA_F1=1.000`, `0.0%` hallucinations, `0.0%` retries, `235 ms` median).

### 4.3 Deterministic Pedigree Layout Spike (8 Topologies + 180-Person Graph)

Source: [`ADR-002`](adr/ADR-002-deterministic-layout-engine.md) (1 cold run, 5 warmups, 30 timed runs on `B180_scale`, 250 ms warm p95 budget).

| Candidate | Overlaps | `y` / Edge Violations | Birth-Order Violations | `B180` Crossings | `B180` Same-Row Spouse % | `B180` Warm p95 | Outcome |
|---|---:|---:|---:|---:|---:|---:|---|
| `elk_default_order` | 0 | 0 / 0 | 18 | 17 | 90.6% | 134.95 ms | FAIL |
| `elk_force_model_order` | 0 | 0 / 0 | 6 | 1,389 | 90.6% | 226.68 ms | FAIL |
| `elk_topo_ordered` | 0 | 0 / 0 | 2 | 572 | 90.6% | 4,253.87 ms | FAIL |
| `dagre` | 0 | 0 / 0 | 14 | 71 | 100.0% | 39.68 ms | FAIL |
| `d3_dag_sugiyama` *(stock)* | 0 | 0 / 0 | 44 | 7 | 98.1% | 49.07 ms | FAIL |
| **`d3_dag_pedigree`** *(winner)* | **0** | **0 / 0** | **0** | **10** | **100.0%** | **69.85 ms** | **PASS** |

---

## 5. Production AI Lessons Learned

1. **Prompt bloat hurts 4B generalization (negative ablation):**
   In Wave 3, expanding `_STAGE1_SYSTEM_PROMPT` by `+825` tokens (5 examples) improved `dev.json` F1 (`0.939 → 0.960`) and metadata diagnostics (Gender `86.8%`, Aliases `2/2`), but increased held-out `test.json` hallucinations on `gemma4:e4b` to `11.2%`. Because the frozen test split caught the overfitting, the prompt expansion was reverted cleanly to the compact 3-example Wave 2 prompt without post-test tuning.
2. **Deterministic post-processing beats bigger prompts:**
   Moving predictable rules into Python—possessive-chain desugaring, remarriage-safe claim deduplication, and `Stage1Extraction._infer_unambiguous_term_genders()` (158 single-gender lexicon keys; neutral cousins, unmapped terms, conflicts, and unisex names stay `unknown`)—lifted Gender accuracy on `gemma4:e4b` (`73.6% → 81.3%`) and `claude-sonnet-5-5` (`92.3% → 95.6%`) with **zero extra prompt tokens** and **zero latency cost**.
3. **Frozen SHA-256 evals catch silent runtime drift:**
   On `2026-12-16`, `ollama.exe` auto-updated from `0.32.6` to `0.40.23`, switching `gemma4:e4b` to `llama-server.exe` (`--no-jinja --chat-template chatml` + `--spec-type draft-mtp`). On the exact unchanged Wave 2 prompt, hallucinations jumped from `2.0%` (2/102) to `8.4%` (9/107, concentrated on `test-38`). Disabling speculative drafts (`draft_num_predict=0`) tripled latency (`1.3 s → 3.7 s`) while leaving hallucinations at `7.5%`, so it was reverted and isolated in Issue `#54`. Frontier baselines on the exact same prompt stayed flat at `0.0%` hallucinations. In `v2.2.0` Slice 1 (`2026-12-30`), forward-only re-testing on Ollama `0.40.25` (RTX 5050, `compute 12.0`, driver `13.5`) mapped a three-way runtime matrix: default `cuda_v13 + FA=1` crashed on cold load inside `launch_fattn` (`0xc0000409`); `OLLAMA_LLM_LIBRARY=cuda_v12 + FA=1` completed all 38 held-out evals once loaded (`27–45 s` cold load, `0.34 GiB` VRAM) but still hit intermittent `launch_fattn` (`0xc0000409`) crashes on repeated cold reloads; `OLLAMA_FLASH_ATTENTION=0` (f16 KV) loaded crash-free (`80.6 s`, `0.61 GiB` VRAM, requiring `FAMILYTREE_OLLAMA_TIMEOUT_SECONDS=120`). The identical `8.4%` hallucination drift persists on `0.40.25` and carries forward to Slice 5 grounding (`#67`).
4. **Stateless HITL disambiguation beats re-prompting:**
   Emitting verbatim ambiguous Tamil terms (`chithi`, `maama`) plus `isPlaceholderHint` bridge nodes lets `POST /api/ingestion/recompile` resolve user selections instantaneously with **0 LLM calls**. Committing via a single `ingestion_apply` SQLite snapshot guarded by `409 ERR_STALE_SNAPSHOT` gives 1-click atomic Undo over an entire AI import batch.
5. **Privacy and security must be enforced mechanically, not by convention:**
   - [`scripts/check_hygiene.py`](../scripts/check_hygiene.py) uses Python `ast` scanning to ban cloud AI SDK dependencies/imports in `backend/`, plus secret regexes and banned file extensions (`.env*`, `.db*`, `.ged*`, `.pem`, `.key`) in pre-commit and CI.
   - `evals/` enforces runtime guards refusing non-synthetic dataset paths outside `evals/datasets/` for cloud baseline modes and refusing `data/personal/` for all modes.
   - Automated canary-PII tests verify zero leakage of fake names/places across HTTP responses, server logs, `logs/llm_telemetry.jsonl`, and `logs/proposal_outcomes.jsonl` ([`telemetry.py`](../backend/src/familytree/observability/telemetry.py)).
6. **Versioned prompts, `requestId` audit trails, and separate security gates (`v2.2.0` Slice 4):**
   - `STAGE1_PROMPT_VERSION` (`stage1-v1.0.0`) and `STAGE1_PROMPT_SHA256` lock `_STAGE1_SYSTEM_PROMPT` against silent edits in CI alongside recorded fixture metadata checks (`evals/tests/test_eval_pipeline.py`).
   - `requestId` (strict UUID) and `promptVersion` (strict slug, fixed literal `422` errors with zero input echo) flow end-to-end from extraction through `NoteImportModal`, `ingestion_apply` / `reject`, nullable `graph_snapshots` columns (idempotently migrated for legacy 5-column DBs), and pre-delete `undone_after_apply` logging—powering `summarize_proposal_outcomes()` and `python -m familytree.observability.telemetry` to compute escaped graph error rate (`undone_after_apply / approved`) locally without new HTTP endpoints.
   - Keeping `evals/datasets/security.json` separate from frozen `test.json` exposed real 4B mixed-note and Tanglish delimiter-breakout gaps (`66.7%` warm live vs. `100%` CI replay) without breaking apples-to-apples F1 comparisons.
7. **Ground only what the model struggles with (`v2.2.0` Slice 5):**
   - Initially injecting *all* matched lexicon terms—including bare 1-hop English nouns (`"son"`, `"daughter"`, `"father"`, `"mother"`)—into `<KINSHIP_CANDIDATES>` contradicted Rule 5 `claimKind="direct"` and spiked `dev.json` hallucinations to `13.9%` (`10/72`) while reversing `parent_of` direction on `UAT-14`.
   - Filtering basic 1-hop direct nouns out of `<KINSHIP_CANDIDATES>` (`include_basic_direct=False`), adding Example 4 (`subjectRef="ANCHOR"` for `parent_of`), and clarifying `<ANCHOR_CONTEXT>` cut `dev.json` hallucinations from `13.9% → 5.5%`, passed live `UAT-11`–`UAT-15` `5/5`, and brought frozen `test.json` from `8.4% → 2.9%` (`0.982` Combined F1, `0.0%` retries)—closing `#54` forward-only without downgrading Ollama.
   - Combined with linear `O(n)` pre-guarding (`sanitize_untrusted_note()`), tightened Rule 1, and an `ambiguityNotes` refusal post-filter, live `security.json` rose from `66.7%` (`8/12`) to **`100.0%` (`12/12`)**.

---

## 6. Spec-Driven AI Engineering Workflow & Engineering Hygiene

This project was built using disciplined **Spec-Driven Development** and automated guardrails to keep AI-assisted engineering grounded and drift-free:

- **Architecture Decision Records (`docs/adr/`):** Binding technical records for domain invariants & security ([`ADR-001`](adr/ADR-001-domain-invariants-storage-and-api.md)), empirical layout selection ([`ADR-002`](adr/ADR-002-deterministic-layout-engine.md)), and kinship / Ollama / ingestion / evals architecture ([`ADR-003`](adr/ADR-003-kinship-ollama-ingestion-and-evals.md)).
- **OpenSpec Capability Contracts ([`openspec/specs/`](../openspec/specs/)):** `propose → apply → verify → archive` workflow keeping 10 canonical specs synchronized with shipped code (`family-graph-domain`, `local-snapshot-api`, `pedigree-layout-engine`, `tree-canvas-and-inspector`, `json-backup-and-repo-hygiene`, `synthetic-demo-mode`, `kinship-and-tamil-pack`, `local-ollama-adapter`, `two-stage-note-ingestion`, `deterministic-evals-and-observability`).
- **Agent Instructions & Modular Skills:** Open-standard [`AGENTS.md`](../AGENTS.md) paired with on-demand skills under `.agents/skills/`:
  - [`sdlc-change-control`](../.agents/skills/sdlc-change-control/SKILL.md) — GitHub Issue gate, branch protection, doc-sync, and pre-PR checks.
  - [`tamil-genealogy-review`](../.agents/skills/tamil-genealogy-review/SKILL.md) — cultural/kinship review gate before editing kinship, prompts, or evals.
  - [`deterministic-evals-workflow`](../.agents/skills/deterministic-evals-workflow/SKILL.md) — dataset split hygiene, replay gates, and scorecard rules.
  - [`slice-swarm-workflow`](../.agents/skills/slice-swarm-workflow/SKILL.md) — standard **Plan + Grill → 5-role Swarm** delivery workflow with shared-contract commits.
  - [`verify-and-prove`](../.agents/skills/verify-and-prove/SKILL.md) — read-only spec verification (`file:line` matrix) plus live temp-DB runtime proof, repeatability checks, and headless Chrome screenshots.
- **Zero-Drift Codegen & Cross-OS CI ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)):** Runs on both `ubuntu-latest` and `windows-latest` with Node 24 actions (`@v7`), enforcing hygiene checks, Ruff, Pyright, Pytest, offline replay gate (`--fail-on-gates`), `git diff --exit-code` drift checks on `backend/openapi.json` ↔ `frontend/src/api/schema.d.ts` and `frontend/src/demo/kinship.json`, TypeScript strict checks, ESLint, Vitest, and Vite build—backed by GitHub `Protect main`, Secret scanning, Push protection, CodeQL, and Dependabot.

---

## 7. Skills & Technologies Matrix

| Domain | Skills & Technologies Demonstrated | Verified Evidence in Repo |
|---|---|---|
| **Local LLM & Inference** | Ollama HTTP API (`/api/chat`, `/api/tags`, `/api/ps`), structured JSON Schema decoding, KV-cache quantization (`q8_0`), Flash Attention, single-flight GPU locking (`asyncio.Lock`), VRAM residency monitoring, bounded retry & graceful degradation | [`ollama_adapter.py`](../backend/src/familytree/llm/ollama_adapter.py), [`adapter.py`](../backend/src/familytree/llm/adapter.py), [`ADR-003`](adr/ADR-003-kinship-ollama-ingestion-and-evals.md) |
| **LLM Reliability & Extraction** | Two-stage ingestion, flat Pydantic v2 schemas (`extra="forbid"`), prompt-injection XML isolation, possessive-chain normalization, 158-key deterministic gender inference, HITL diff preview, stateless re-compile | [`schemas.py`](../backend/src/familytree/ingestion/schemas.py), [`compiler.py`](../backend/src/familytree/ingestion/compiler.py), [`fuzzy_match.py`](../backend/src/familytree/ingestion/fuzzy_match.py), [`ingestion.py`](../backend/src/familytree/routes/ingestion.py) |
| **Evaluation & Benchmarking** | Deterministic evaluation harness (zero LLM-as-a-Judge), bipartite entity alignment, F1 & hallucination metrics, `dev`/`test` SHA-256 split discipline, negative prompt ablations, runtime drift triage, multi-model comparison (Ollama, Gemini, Claude) | [`scorer.py`](../evals/scorer.py), [`runner.py`](../evals/runner.py), [`test_eval_pipeline.py`](../evals/tests/test_eval_pipeline.py), [`evals/reports/`](../evals/reports/) |
| **Privacy, Security & Observability** | Loopback-only binding & URL validation, AST-enforced cloud SDK ban, pre-commit secret/extension scanner, PII-safe JSONL counter telemetry, automated canary-PII tests, least-privilege CI, CodeQL & Secret scanning | [`check_hygiene.py`](../scripts/check_hygiene.py), [`telemetry.py`](../backend/src/familytree/observability/telemetry.py), [`config.py`](../backend/src/familytree/config.py), [`.pre-commit-config.yaml`](../.pre-commit-config.yaml) |
| **Graph Algorithms & Kinship Modeling** | Acyclic DAG invariants, atomic `mergePeople` & child reassignment, bounded multi-path BFS with detour collapsing, bilingual Dravidian kinship engine, custom `d3-dag` Sugiyama layering, birth-order-preserving decrossing, same-row couple-unit grouping, and deterministic male-left/female-right ordering | [`graph_engine.py`](../backend/src/familytree/graph_engine.py), [`path_solver.py`](../backend/src/familytree/kinship/path_solver.py), [`tamil_pack.py`](../backend/src/familytree/kinship/tamil_pack.py), [`pedigreeLayout.ts`](../frontend/src/layout/pedigreeLayout.ts) |
| **Full-Stack Engineering** | Python 3.12 (`uv`), FastAPI, Pydantic v2, SQLite WAL snapshots, React 19, Vite, strict TypeScript, `openapi-typescript` codegen, zero-backend in-memory Demo Mode, 1-command launcher | [`storage.py`](../backend/src/familytree/storage.py), [`run_local.py`](../scripts/run_local.py), [`NoteImportModal.tsx`](../frontend/src/components/ingestion/NoteImportModal.tsx), [`RelationshipFinderModal.tsx`](../frontend/src/components/kinship/RelationshipFinderModal.tsx) |
| **CI/CD & Spec-Driven Workflow** | GitHub Actions cross-OS matrix (`ubuntu-latest`, `windows-latest`), 0-GPU CI replay gate, OpenAPI/Demo drift checks, Ruff, Pyright, Pytest, ESLint, Vitest, ADRs, OpenSpec, `AGENTS.md` + Agent Skills | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml), [`openspec/specs/`](../openspec/specs/), [`AGENTS.md`](../AGENTS.md), [`.agents/skills/`](../.agents/skills/) |

---

## 8. Next Engineering Horizons

Scope tracked in [`docs/PRD.md`](PRD.md) (`v0.8`), [`docs/PLAYWRIGHT_UAT_RUNBOOK.md`](PLAYWRIGHT_UAT_RUNBOOK.md), and GitHub Milestones (public claims guardrails & intentional exclusions are documented in `docs/PRD.md` §8 — RAG and clarification-agent capabilities are claimed publicly only after offline evals pass):

- **`v2.2.0` (Active Frozen Scope — Milestone `#6`, `#75` migration complete):**
  - Re-benchmark and adapt to updated local Ollama (forward-only, never downgrade) to resolve hallucination drift (`#54`).
  - *(Shipped — Slice 4)* Prompt version hash guard (`stage1-v1.0.0`), `<USER_NOTE>` escaping, `requestId`/`promptVersion` audit trail (incl. `ProposalOutcomeEvent`, legacy SQLite migration, and `undone_after_apply` CLI escaped graph error metric), and separate `security.json` prompt-injection eval gate (`#66`).
  - *(Shipped — Slice 5)* Grounded lexicon `patternKey` pre-scan (`include_basic_direct=False`), bounded 1-hop anchor context (`max_people=20`), Tamil ordinal birth-order hints & parent-anchored sorting (`UAT-11`/`UAT-12`), sole-couple absorption (`UAT-14`), 3-layer `O(n)` injection defense (`stage1-v1.1.0`, `100%` live `security.json`, `2.9%` halluc. on frozen `test.json`), shared adapter deadlines, log rotation, `--max-tokens`, and `#95` clean-stderr CLI (`#67`, `#95`, `#54`).
  - *(Shipped — Slice 6)* Selective accept/reject per AI proposal (`skippedPersonTempIds` / `skippedClaimIds`), fixed-point orphaned intermediate placeholder cascading (Cases A & B), zero floating orphans, XSS-safe inline `sourceQuote` citations preserved through dedup/possessive expansion, dynamic `Approve All` / `Apply Selected` empty-apply `422` guard, and 1-click Undo after partial batch apply (`#68`, `UAT-07`, `US-204`).
  - *(Shipped — UAT `#105` Multi-Branch Hardening)* Stage 2 3-pass union coalescing (same-couple first, solo absorption into sole new childless couple, same-parent solo coalescing) + conflicting `birthOrderIndex` quarantine before co-parent auto-pairing; Stage 1 `stage1-v1.2.0` compact JSON + 2-branch Example 5 + GBNF `^(ANCHOR|p[1-9][0-9]*)$` decoding patterns + `num_predict=2048` default; Diff Preview `"Single-parent link"` clarity hiding marriage controls on 1-partner unions; verified Windows RTX 5050 Vulkan GPU fallback bypassing Ollama `0.40.25` Blackwell CUDA `0xc0000409` crashes (`#105`; thorough multi-prompt UAT stress matrix queued in `#106`).
  - *(Shipped — Slice 7)* Local-only pinned OpenTelemetry `1.46.1` (`logs/otel_genai.jsonl` allowlisted `gen_ai.*` inference spans + `gen_ai.evaluation.result` human-review events, zero OTLP network exporters), UUID-only `X-Request-ID` HTTP→telemetry→SQLite→OTel correlation, extended Canary-PII negative suite, and exact-pinned `@playwright/test` `1.66.1` mocked 5-flow UI UAT suite wired into dual-OS CI (`ubuntu-latest` & `windows-latest`) (`#69`, `US-206`). Awaiting quick Dependabot `#8` security PR + 15-min manual UAT check on `main` before closing Milestone `#6` and tagging `v2.2.0`.
  - *(Shipped — Slice 3)* Extended Tamil kinship: 2-hop in-laws (*Sagalai*/*Orappadi*, `≤ 3` hops, Rule 7 `spouse → spouse` suppression), *Kollu* 3-gen labels, and 4-hop parallel classificatory aunts/uncles (`#65`).
  - Layout couple-unit grouping, deterministic male-left/female-right order with Gen-3 mutation-repro test, collapsible inspector (`#64`), and background Ollama warm-up (`#63`).
  - Resolve frontend Dependabot alerts (`#51`) and canvas/inspector UX polish (`#57`–`#59`).
- **`v3.0.0` (Next Project — Milestone `#7`, Epic `#70`):** Stage A Tamil Kinship Knowledge RAG + typed `GraphQuery` Q&A (`#76`), bounded read-only clarification helper (`#77`), Stages B–C Family Memories & Hybrid Graph + RAG Q&A (`#78`), and 3-note live Playwright check, ADR & 4 sanitized case-study artifacts (`#79`).
- **`v3.1+` Deferred Backlog (Milestone `#8`):** `UAT-06` wide-generation scaling (`#71`), full Tamil kinship audit incl. *Sammandhi* & optional regional *maami* (`#80`), Tamil Unicode + `hi-IN`/`en-IN` packs (`#81`), Schema v2 (`#82`), local photos (`#83`), and GEDCOM 5.5.1/7.0 (`#84`).
