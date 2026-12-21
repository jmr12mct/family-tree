# Milestone 2.1 Wave 3 Deterministic Evaluation Scorecard

- **Generated:** `2026-12-21 18:38 UTC`
- **Dataset Split:** `test` (`38` synthetic cases; `19` EN / `19` Tanglish)
- **Dataset SHA-256:** `e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef`
- **Grading Method:** 100% deterministic Python (`evals/scorer.py`, zero LLM-as-a-Judge)
- **Hardware / Runtime:** Windows 11, 16 GB RAM, NVIDIA RTX 5050 Laptop GPU (8 GB VRAM), Ollama 0.40.23 (OLLAMA_KV_CACHE_TYPE=q8_0, OLLAMA_FLASH_ATTENTION=1, OLLAMA_MAX_LOADED_MODELS=1, num_ctx=4096, num_predict=1024, temperature=0); offline frontier baselines via google-genai 3.9.0 and anthropic 2.20.0 on synthetic evals/datasets/test.json only

## 1. Model Comparison Summary & PRD Release Gates

PRD §9 held-out gates: Schema Validity `= 100%`, English Claim F1 `>= 0.75`, Tanglish Claim F1 `>= 0.65`, Hallucinated-Edge Rate `<= 5%`, No-Op Hallucinations `= 0`.

| Model | Mode | Valid JSON (Post-Retry) | Retry Rate | EN Entity F1 | EN Claim F1 | Tanglish Entity F1 | Tanglish Claim F1 | Combined F1 | Halluc. Rate | Median / p95 Latency | VRAM Residency | PRD Gates |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `gemma4:e4b` | `ollama` | 100.0% (38/38) | 2.6% | 0.970 | 0.899 | 1.000 | 0.961 | 0.955 | 8.4% (9/107) | 1291 ms / 4503 ms | 0.35/0.35 GiB (100% VRAM) | **FAIL** |
| `gemini-4-hydrogen` | `gemini` | 100.0% (38/38) | 0.0% | 1.000 | 1.000 | 1.000 | 0.981 | 0.995 | 0.0% (0/102) | 3053 ms / 5151 ms | N/A | **PASS** |
| `claude-sonnet-5-5` | `claude` | 100.0% (38/38) | 0.0% | 1.000 | 1.000 | 1.000 | 0.981 | 0.995 | 0.0% (0/102) | 2028 ms / 5456 ms | N/A | **PASS** |

## 2. Stage 2 Deterministic Compiler Checks

| Model | Compiled | Ambiguity Recall | Initial Conflict Recall | Fuzzy Match Recall | Overwrite Flag Recall | Quarantined Claim Recall | Quarantine Warning Recall | Placeholder Reuse | Unmapped Terms | Union & Guard Checks | No-Op Zero Changes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 38/38 | 95.2% (20/21) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 66.7% (2/3) | 100.0% (2/2) | 100.0% (2/2) | 66.7% (6/9) | 100.0% (2/2) |
| `gemini-4-hydrogen` | 38/38 | 100.0% (21/21) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (2/2) | 88.9% (8/9) | 100.0% (2/2) |
| `claude-sonnet-5-5` | 38/38 | 100.0% (21/21) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (3/3) | 100.0% (2/2) | 100.0% (2/2) | 88.9% (8/9) | 100.0% (2/2) |

## 3. Attribute & Metadata Accuracy (Non-Gating M2.1 Diagnostics)

| Model | Gender | Living/Deceased | 1B Place Routing | Dates | Aliases | Union Type/Status | Birth Order |
|---|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 81.3% (74/91) | 97.9% (46/47) | 91.5% (43/47) | 81.0% (17/21) | 0.0% (0/2) | 92.3% (12/13) | 100.0% (3/3) |
| `gemini-4-hydrogen` | 95.6% (87/91) | 100.0% (47/47) | 100.0% (47/47) | 100.0% (21/21) | 100.0% (2/2) | 100.0% (13/13) | 100.0% (3/3) |
| `claude-sonnet-5-5` | 95.6% (87/91) | 97.9% (46/47) | 100.0% (47/47) | 100.0% (21/21) | 100.0% (2/2) | 100.0% (13/13) | 100.0% (3/3) |

## 4. Per-Slice Breakdown (Claim F1 / Entity F1 / Hallucinations)

| Slice | Cases | `gemma4:e4b` | `gemini-4-hydrogen` | `claude-sonnet-5-5` |
|---|---:|---|---|---|
| `core_topologies` | 6 | C:0.849 / E:0.960 / H:6 | C:0.968 / E:1.000 / H:0 | C:0.968 / E:1.000 / H:0 |
| `tanglish_prose` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `verbatim_kinship_terms` | 7 | C:0.919 / E:1.000 / H:2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `seniority_and_birth_order` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `patronymic_initials` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `spelling_variants` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `chained_relation_refs` | 3 | C:0.857 / E:0.933 / H:1 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `contradictory_dates` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `negative_noop` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `incremental_graph_linking` | 4 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |

## 5. Benchmark Notes & Model Selection

- Milestone 2.1 Wave 3 (#52): added deterministic Stage1Extraction._infer_unambiguous_term_genders() (158 single-gender lexicon keys; neutral cousin, unmapped terms, conflicts, and unisex names stay unknown; Gate A approved by Tamil Genealogy Expert), lifting Gender accuracy on gemma4:e4b (73.6% -> 81.3%) and claude-sonnet-5-5 (92.3% -> 95.6%) with zero extra prompt tokens.
- Ollama 0.40.23 runtime drift (tracked in #54): ollama.exe auto-updated on 2026-12-16 to 0.40.23, switching gemma4:e4b to llama-server.exe (--no-jinja --chat-template chatml + --spec-type draft-mtp). On the exact unchanged Wave 2 prompt, gemma4:e4b hallucinations rose from 2.0% (2/102) to 8.4% (9/107, concentrated on test-38) while Living (97.9%) and Place Routing (91.5%) improved; disabling draft_num_predict=0 tripled latency (1.3s -> 3.7s) and still yielded 7.5%, so was reverted. Both frontier baselines stayed at 0.0% hallucinations (1.000 EN / 0.981 Tanglish F1).
- Prompt-expansion negative ablation: expanding _STAGE1_SYSTEM_PROMPT by +825 tokens (5 examples) improved dev.json F1 (0.939 -> 0.960) and metadata (Gender 86.8%, Aliases 2/2) but increased test.json hallucinations to 11.2% on gemma4:e4b; reverted cleanly to the compact 3-example Wave 2 prompt without post-test tuning.
- Unmodified frozen evals/datasets/test.json (SHA-256 e89d1c4c09dc4666223e8d2568b971718fceea2fc9ff7fc6e8c442774a2c89ef) and historical scorecards (m2, m2_1, m2_1_wave2) remain untouched.
