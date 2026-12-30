# Milestone 2 Deterministic Evaluation Scorecard

- **Generated:** `2026-12-30 13:22 UTC`
- **Dataset Split:** `test` (`38` synthetic cases; `19` EN / `19` Tanglish)
- **Dataset SHA-256:** `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`
- **Grading Method:** 100% deterministic Python (`evals/scorer.py`, zero LLM-as-a-Judge)
- **Hardware / Runtime:** Windows 11, 16 GB RAM, NVIDIA RTX 5050 Laptop GPU (8 GB VRAM, compute 12.0, driver 13.5), Ollama `0.40.25` (`OLLAMA_LLM_LIBRARY=cuda_v12`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `num_ctx=4096`, `num_predict=1024`, `temperature=0`)

## 1. Model Comparison Summary & PRD Release Gates

PRD §9 held-out gates: Schema Validity `= 100%`, English Claim F1 `>= 0.75`, Tanglish Claim F1 `>= 0.65`, Hallucinated-Edge Rate `<= 5%`, No-Op Hallucinations `= 0`.

| Model | Mode | Valid JSON (Post-Retry) | Retry Rate | EN Entity F1 | EN Claim F1 | Tanglish Entity F1 | Tanglish Claim F1 | Combined F1 | Halluc. Rate | Median / p95 Latency | VRAM Residency | PRD Gates |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `gemma4:e4b` | `ollama` | 100.0% (38/38) | 2.6% | 0.970 | 0.899 | 1.000 | 0.961 | 0.955 | 8.4% (9/107) | 2082 ms / 5322 ms | 0.34/0.34 GiB (100% VRAM) | **FAIL** |

## 2. Stage 2 Deterministic Compiler Checks

| Model | Compiled | Ambiguity Recall | Initial Conflict Recall | Fuzzy Match Recall | Overwrite Flag Recall | Quarantined Claim Recall | Quarantine Warning Recall | Placeholder Reuse | Unmapped Terms | Union & Guard Checks | No-Op Zero Changes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 38/38 | 95.2% (20/21) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 66.7% (2/3) | 100.0% (2/2) | 100.0% (2/2) | 66.7% (6/9) | 100.0% (2/2) |

## 3. Attribute & Metadata Accuracy (Non-Gating M2.1 Diagnostics)

| Model | Gender | Living/Deceased | 1B Place Routing | Dates | Aliases | Union Type/Status | Birth Order |
|---|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 81.3% (74/91) | 97.9% (46/47) | 91.5% (43/47) | 81.0% (17/21) | 0.0% (0/2) | 92.3% (12/13) | 100.0% (3/3) |

## 4. Per-Slice Breakdown (Claim F1 / Entity F1 / Hallucinations)

| Slice | Cases | `gemma4:e4b` |
|---|---:|---|
| `core_topologies` | 6 | C:0.849 / E:0.960 / H:6 |
| `tanglish_prose` | 4 | C:1.000 / E:1.000 / H:0 |
| `verbatim_kinship_terms` | 7 | C:0.919 / E:1.000 / H:2 |
| `seniority_and_birth_order` | 4 | C:1.000 / E:1.000 / H:0 |
| `patronymic_initials` | 4 | C:1.000 / E:1.000 / H:0 |
| `spelling_variants` | 2 | C:1.000 / E:1.000 / H:0 |
| `chained_relation_refs` | 3 | C:0.857 / E:0.933 / H:1 |
| `contradictory_dates` | 2 | C:1.000 / E:1.000 / H:0 |
| `negative_noop` | 2 | C:1.000 / E:1.000 / H:0 |
| `incremental_graph_linking` | 4 | C:1.000 / E:1.000 / H:0 |

## 5. Runtime Notes & Issue `#54` Findings (Forward-Only Ollama `0.40.25`)

- **Empirical RTX 5050 (`compute 12.0`, driver `13.5`) runtime matrix on Ollama `0.40.25` (`gemma4:e4b`):**
  - Default `cuda_v13` + `OLLAMA_FLASH_ATTENTION=1` + `OLLAMA_KV_CACHE_TYPE=q8_0`: crashed on cold load inside `launch_fattn` (`fattn-common.cuh:946`, `CUDA error: shared object initialization failed`, exit `0xc0000409`).
  - `OLLAMA_LLM_LIBRARY=cuda_v12` + `OLLAMA_FLASH_ATTENTION=1` + `OLLAMA_KV_CACHE_TYPE=q8_0`: faster (`27–45 s` cold preload, `0.34/0.34 GiB` 100% VRAM) and completed all 38 held-out eval cases with zero crashes once loaded, **but still hits intermittent `launch_fattn` (`0xc0000409`) crashes on cold reloads** (observed 3 times during repeated unload/reload tests).
  - `OLLAMA_FLASH_ATTENTION=0` (default `cuda_v13`, f16 KV, `OLLAMA_KV_CACHE_TYPE` unset): **0 crashes** across cold loads (`80.6 s` cold preload, `0.61/0.61 GiB` 100% VRAM; requires `FAMILYTREE_OLLAMA_TIMEOUT_SECONDS=120` for cold startup warm-up).
- **Hallucination drift persists identically on `0.40.25`:** Exact metrics match Ollama `0.40.23` (`EN_F1=0.899`, `TA_F1=0.961`, `Combined=0.955`, `halluc=8.4% (9/107)`, `retry=2.6%`, `Gender=81.3%`). Per PRD Decision `#11` (forward-only Ollama, never downgrade), this carries forward to `v2.2.0` Slice 5 grounding (`#67`).
- **Frozen dataset intact:** `evals/datasets/test.json` (SHA-256 `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`) and historical scorecards (`m2`, `m2_1`, `m2_1_wave2`, `m2_1_wave3`) remain untouched.
