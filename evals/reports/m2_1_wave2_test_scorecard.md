# Milestone 2.1 Wave 2 Deterministic Evaluation Scorecard

- **Generated:** `2026-12-14 16:04 UTC`
- **Dataset Split:** `test` (`38` synthetic cases; `19` EN / `19` Tanglish)
- **Dataset SHA-256:** `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`
- **Grading Method:** 100% deterministic Python (`evals/scorer.py`, zero LLM-as-a-Judge)
- **Hardware / Runtime:** Windows 11, 16 GB RAM, NVIDIA RTX 5050 Laptop GPU (8 GB VRAM), Ollama (OLLAMA_KV_CACHE_TYPE=q8_0, OLLAMA_FLASH_ATTENTION=1, OLLAMA_MAX_LOADED_MODELS=1, num_ctx=4096, num_predict=1024, temperature=0); offline frontier baselines via google-genai 3.9.0 and anthropic 2.20.0 on synthetic evals/datasets/test.json only

## 1. Model Comparison Summary & PRD Release Gates

PRD §9 held-out gates: Schema Validity `= 100%`, English Claim F1 `>= 0.75`, Tanglish Claim F1 `>= 0.65`, Hallucinated-Edge Rate `<= 5%`, No-Op Hallucinations `= 0`.

| Model | Mode | Valid JSON (Post-Retry) | Retry Rate | EN Entity F1 | EN Claim F1 | Tanglish Entity F1 | Tanglish Claim F1 | Combined F1 | Halluc. Rate | Median / p95 Latency | VRAM Residency | PRD Gates |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `gemma4:e4b` | `ollama` | 100.0% (38/38) | 2.6% | 1.000 | 0.971 | 1.000 | 0.971 | 0.985 | 2.0% (2/102) | 2041 ms / 5264 ms | 0.23/0.23 GiB (100% VRAM) | **PASS** |
| `gemini-4-hydrogen` | `gemini` | 100.0% (38/38) | 0.0% | 1.000 | 1.000 | 1.000 | 0.981 | 0.995 | 0.0% (0/102) | 3534 ms / 7487 ms | N/A | **PASS** |
| `claude-sonnet-5-5` | `claude` | 100.0% (38/38) | 0.0% | 1.000 | 1.000 | 1.000 | 0.981 | 0.995 | 0.0% (0/102) | 2198 ms / 5358 ms | N/A | **PASS** |

## 2. Stage 2 Deterministic Compiler Checks

| Model | Compiled | Ambiguity Recall | Initial Conflict Recall | Fuzzy Match Recall | Overwrite Flag Recall | Quarantined Claim Recall | Quarantine Warning Recall | Placeholder Reuse | Unmapped Terms | Union & Guard Checks | No-Op Zero Changes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 38/38 | 95.2% (20/21) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 66.7% (2/3) | 100.0% (2/2) | 100.0% (2/2) | 77.8% (7/9) | 100.0% (2/2) |
| `gemini-4-hydrogen` | 38/38 | 100.0% (21/21) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (2/2) | 88.9% (8/9) | 100.0% (2/2) |
| `claude-sonnet-5-5` | 38/38 | 100.0% (21/21) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (2/2) | 88.9% (8/9) | 100.0% (2/2) |

## 3. Attribute & Metadata Accuracy (Non-Gating M2.1 Diagnostics)

| Model | Gender | Living/Deceased | 1B Place Routing | Dates | Aliases | Union Type/Status | Birth Order |
|---|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 73.6% (67/91) | 85.1% (40/47) | 85.1% (40/47) | 81.0% (17/21) | 0.0% (0/2) | 100.0% (13/13) | 100.0% (3/3) |
| `gemini-4-hydrogen` | 95.6% (87/91) | 100.0% (47/47) | 100.0% (47/47) | 100.0% (21/21) | 100.0% (2/2) | 100.0% (13/13) | 100.0% (3/3) |
| `claude-sonnet-5-5` | 92.3% (84/91) | 97.9% (46/47) | 100.0% (47/47) | 100.0% (21/21) | 100.0% (2/2) | 100.0% (13/13) | 100.0% (3/3) |

## 4. Per-Slice Breakdown (Claim F1 / Entity F1 / Hallucinations)

| Slice | Cases | `gemma4:e4b` | `gemini-4-hydrogen` | `claude-sonnet-5-5` |
|---|---:|---|---|---|
| `core_topologies` | 6 | C:0.951 / E:1.000 / H:0 | C:0.968 / E:1.000 / H:0 | C:0.968 / E:1.000 / H:0 |
| `tanglish_prose` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `verbatim_kinship_terms` | 7 | C:0.919 / E:1.000 / H:2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `seniority_and_birth_order` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `patronymic_initials` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `spelling_variants` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `chained_relation_refs` | 3 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `contradictory_dates` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `negative_noop` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `incremental_graph_linking` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |

## 5. Benchmark Notes & Model Selection

- Milestone 2.1 Wave 2 (#40): added only the 4 atomic Tamil cross-cousin terms (athai magal, athai magan, maama magal, maama magan) to _STAGE1_SYSTEM_PROMPT Rule 5 alongside deterministic Stage1Extraction normalizers (Case A/B placeholder reuse in _expand_possessive_chain_claims and _deduplicate_redundant_claims preserving remarriages).
- Option 3A conservative extraction trade-off on test-35: models following the no-unstated-co-parent rule omit unstated grandfather parent_of edges when only each wife's maternity is stated, accounting for the remaining 2 Tanglish FN claims across frontier baselines (0.0% hallucination rate).
- Unmodified held-out evals/datasets/test.json (SHA-256 e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef), historical evals/reports/m2_test_scorecard.md, and Wave 1 evals/reports/m2_1_test_scorecard.md remain untouched.
