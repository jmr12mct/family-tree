# v2.2.0 Slice 5 Frozen Test Evaluation Scorecard (Grounded stage1-v1.1.0)

- **Generated:** `2026-12-31 13:23 UTC`
- **Dataset Split:** `test` (`38` synthetic cases; `19` EN / `19` Tanglish)
- **Dataset SHA-256:** `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`
- **Prompt Version:** `stage1-v1.1.0` (`333ba9d91050`)
- **Grading Method:** 100% deterministic Python (`evals/scorer.py`, zero LLM-as-a-Judge)
- **Hardware / Runtime:** Windows 11, RTX 5050 Laptop GPU (8 GB VRAM, cuda_v12), Ollama 0.40.25 (FA=1, KV=q8_0, max_loaded=1, num_ctx=4096, num_predict=1024, temp=0, think=false)

## 1. Model Comparison Summary & PRD Release Gates

PRD §9 held-out gates: Schema Validity `= 100%`, English Claim F1 `>= 0.75`, Tanglish Claim F1 `>= 0.65`, Hallucinated-Edge Rate `<= 5%`, No-Op Hallucinations `= 0`.

| Model | Mode | Valid JSON (Post-Retry) | Retry Rate | EN Entity F1 | EN Claim F1 | Tanglish Entity F1 | Tanglish Claim F1 | Combined F1 | Halluc. Rate | Median / p95 Latency | VRAM Residency | PRD Gates |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `gemma4:e4b` | `ollama` | 100.0% (38/38) | 0.0% | 1.000 | 0.980 | 1.000 | 0.952 | 0.982 | 2.9% (3/103) | 1480 ms / 2795 ms | 0.34/0.34 GiB (100% VRAM) | **PASS** |

## 2. Stage 2 Deterministic Compiler Checks

| Model | Compiled | Ambiguity Recall | Initial Conflict Recall | Fuzzy Match Recall | Overwrite Flag Recall | Quarantined Claim Recall | Quarantine Warning Recall | Placeholder Reuse | Unmapped Terms | Union & Guard Checks | No-Op Zero Changes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 38/38 | 100.0% (21/21) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 66.7% (2/3) | 100.0% (2/2) | 0.0% (0/2) | 77.8% (7/9) | 100.0% (2/2) |

## 3. Attribute & Metadata Accuracy (Non-Gating M2.1 Diagnostics)

| Model | Gender | Living/Deceased | 1B Place Routing | Dates | Aliases | Union Type/Status | Birth Order |
|---|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 83.5% (76/91) | 95.7% (45/47) | 85.1% (40/47) | 81.0% (17/21) | 0.0% (0/2) | 76.9% (10/13) | 100.0% (3/3) |

## 4. Per-Slice Breakdown (Claim F1 / Entity F1 / Hallucinations)

| Slice | Cases | `gemma4:e4b` |
|---|---:|---|
| `core_topologies` | 6 | C:0.903 / E:1.000 / H:2 |
| `tanglish_prose` | 4 | C:1.000 / E:1.000 / H:0 |
| `verbatim_kinship_terms` | 7 | C:1.000 / E:1.000 / H:0 |
| `seniority_and_birth_order` | 4 | C:1.000 / E:1.000 / H:0 |
| `patronymic_initials` | 4 | C:1.000 / E:1.000 / H:0 |
| `spelling_variants` | 2 | C:1.000 / E:1.000 / H:0 |
| `chained_relation_refs` | 3 | C:0.933 / E:1.000 / H:1 |
| `contradictory_dates` | 2 | C:1.000 / E:1.000 / H:0 |
| `negative_noop` | 2 | C:1.000 / E:1.000 / H:0 |
| `incremental_graph_linking` | 4 | C:1.000 / E:1.000 / H:0 |
