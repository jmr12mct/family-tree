# Milestone 2.1 Deterministic Evaluation Scorecard

- **Generated:** `2026-12-14 12:22 UTC`
- **Dataset Split:** `test` (`38` synthetic cases; `19` EN / `19` Tanglish)
- **Dataset SHA-256:** `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`
- **Grading Method:** 100% deterministic Python (`evals/scorer.py`, zero LLM-as-a-Judge)
- **Hardware / Runtime:** Windows 11, 16 GB RAM, NVIDIA RTX 5050 Laptop GPU (8 GB VRAM), Ollama (OLLAMA_KV_CACHE_TYPE=q8_0, OLLAMA_FLASH_ATTENTION=1, OLLAMA_MAX_LOADED_MODELS=1, num_ctx=4096, num_predict=1024, temperature=0); offline frontier baselines via google-genai 3.9.0 and anthropic 2.20.0 on synthetic evals/datasets/test.json only

## 1. Model Comparison Summary & PRD Release Gates

PRD §9 held-out gates: Schema Validity `= 100%`, English Claim F1 `>= 0.75`, Tanglish Claim F1 `>= 0.65`, Hallucinated-Edge Rate `<= 5%`, No-Op Hallucinations `= 0`.

| Model | Mode | Valid JSON (Post-Retry) | Retry Rate | EN Entity F1 | EN Claim F1 | Tanglish Entity F1 | Tanglish Claim F1 | Combined F1 | Halluc. Rate | Median / p95 Latency | VRAM Residency | PRD Gates |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `gemma4:e4b` | `ollama` | 100.0% (38/38) | 2.6% | 0.990 | 0.913 | 1.000 | 0.951 | 0.962 | 5.0% (5/100) | 2053 ms / 5496 ms | 0.23/0.23 GiB (100% VRAM) | **PASS** |
| `gemini-4-hydrogen` | `gemini` | 100.0% (38/38) | 0.0% | 1.000 | 1.000 | 0.989 | 0.952 | 0.985 | 1.9% (2/103) | 3547 ms / 5525 ms | N/A | **PASS** |
| `claude-sonnet-5-5` | `claude` | 100.0% (38/38) | 0.0% | 1.000 | 1.000 | 0.989 | 0.952 | 0.985 | 1.9% (2/103) | 2305 ms / 7432 ms | N/A | **PASS** |

## 2. Stage 2 Deterministic Compiler Checks

| Model | Compiled | Ambiguity Recall | Initial Conflict Recall | Fuzzy Match Recall | Overwrite Flag Recall | Quarantined Claim Recall | Quarantine Warning Recall | Placeholder Reuse | Unmapped Terms | Union & Guard Checks | No-Op Zero Changes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 38/38 | 85.7% (18/21) | 100.0% (3/3) | 100.0% (3/3) | 33.3% (1/3) | 100.0% (2/2) | 66.7% (2/3) | 100.0% (2/2) | 100.0% (2/2) | 77.8% (7/9) | 100.0% (2/2) |
| `gemini-4-hydrogen` | 38/38 | 100.0% (21/21) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (2/2) | 77.8% (7/9) | 100.0% (2/2) |
| `claude-sonnet-5-5` | 38/38 | 100.0% (21/21) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (2/2) | 77.8% (7/9) | 100.0% (2/2) |

## 3. Attribute & Metadata Accuracy (Non-Gating M2.1 Diagnostics)

| Model | Gender | Living/Deceased | 1B Place Routing | Dates | Aliases | Union Type/Status | Birth Order |
|---|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 75.8% (69/91) | 85.1% (40/47) | 83.0% (39/47) | 76.2% (16/21) | 0.0% (0/2) | 92.3% (12/13) | 100.0% (3/3) |
| `gemini-4-hydrogen` | 96.7% (88/91) | 100.0% (47/47) | 100.0% (47/47) | 100.0% (21/21) | 100.0% (2/2) | 100.0% (13/13) | 100.0% (3/3) |
| `claude-sonnet-5-5` | 91.2% (83/91) | 97.9% (46/47) | 100.0% (47/47) | 100.0% (21/21) | 100.0% (2/2) | 100.0% (13/13) | 66.7% (2/3) |

## 4. Per-Slice Breakdown (Claim F1 / Entity F1 / Hallucinations)

| Slice | Cases | `gemma4:e4b` | `gemini-4-hydrogen` | `claude-sonnet-5-5` |
|---|---:|---|---|---|
| `core_topologies` | 6 | C:0.881 / E:1.000 / H:1 | C:0.921 / E:0.980 / H:2 | C:0.921 / E:0.980 / H:2 |
| `tanglish_prose` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `verbatim_kinship_terms` | 7 | C:0.865 / E:1.000 / H:3 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `seniority_and_birth_order` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `patronymic_initials` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `spelling_variants` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `chained_relation_refs` | 3 | C:0.857 / E:0.933 / H:1 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `contradictory_dates` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `negative_noop` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `incremental_graph_linking` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |

## 5. Benchmark Notes & Model Selection

- Milestone 2.1 Wave 1 (Issues #26-#30, #32, #36): expanded 38-case synthetic Tamil genealogy test split (19 EN / 19 Tanglish) with non-gating Stage 1 attribute and Stage 2 union-shape diagnostics.
- Local vs. frontier comparison on identical Stage1Extraction prompt and deterministic scorer: local gemma4:e4b (0.962 Combined F1, 5.0% hallucination rate, 2.05 s median latency) meets all PRD §9 gates while trailing offline frontier baselines gemini-4-hydrogen and claude-sonnet-5-5 (both 0.985 Combined F1, 1.9% hallucination rate, 100.0% 1B place routing, alias, ambiguity, overwrite, and quarantine warning recall).
- Offline cloud frontier baselines ran strictly on synthetic evals/datasets/test.json via isolated evals/ --extra baselines (zero cloud SDKs or credentials in backend/). Historical Milestone 2 scorecard preserved untouched at evals/reports/m2_test_scorecard.md.
