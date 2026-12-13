# Milestone 2 Deterministic Evaluation Scorecard

- **Generated:** `2026-12-13 10:47 UTC`
- **Dataset Split:** `test` (`28` synthetic cases; `14` EN / `14` Tanglish)
- **Dataset SHA-256:** `f0cf74b2694e1c893d78020b5917fd2d3e785d884cb6b9f47909a374600c4139`
- **Grading Method:** 100% deterministic Python (`evals/scorer.py`, zero LLM-as-a-Judge)
- **Hardware / Runtime:** Windows 11, 16 GB RAM, NVIDIA RTX 5050 Laptop GPU (8 GB VRAM), Ollama 0.32.6 (OLLAMA_KV_CACHE_TYPE=q8_0, OLLAMA_FLASH_ATTENTION=1, OLLAMA_MAX_LOADED_MODELS=1, num_ctx=4096, num_predict=1024, temperature=0); offline frontier baselines via google-genai 3.9.0 and anthropic 2.20.0 on synthetic evals/datasets/test.json only

## 1. Model Comparison Summary & PRD Release Gates

PRD §9 held-out gates: Schema Validity `= 100%`, English Claim F1 `>= 0.75`, Tanglish Claim F1 `>= 0.65`, Hallucinated-Edge Rate `<= 5%`, No-Op Hallucinations `= 0`.

| Model | Mode | Valid JSON (Post-Retry) | Retry Rate | EN Entity F1 | EN Claim F1 | Tanglish Entity F1 | Tanglish Claim F1 | Combined F1 | Halluc. Rate | Median / p95 Latency | VRAM Residency | PRD Gates |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `gemma4:e4b` | `ollama` | 100.0% (28/28) | 0.0% | 1.000 | 0.971 | 1.000 | 1.000 | 0.992 | 1.6% (1/64) | 1616 ms / 3961 ms | 0.23/0.23 GiB (100% VRAM) | **PASS** |
| `qwen3.5:4b` | `ollama` | 100.0% (28/28) | 10.7% | 0.923 | 0.426 | 0.931 | 0.632 | 0.730 | 40.7% (22/54) | 2492 ms / 5353 ms | 2.86/2.86 GiB (100% VRAM) | **FAIL** |
| `granite4:3b` | `ollama` | 96.4% (27/28) | 3.6% | 0.906 | 0.459 | 0.909 | 0.764 | 0.757 | 32.7% (17/52) | 2640 ms / 6369 ms | 2.18/2.18 GiB (100% VRAM) | **FAIL** |
| `gemini-4-hydrogen` | `gemini` | 100.0% (28/28) | 0.0% | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.0% (0/64) | 3180 ms / 7311 ms | N/A | **PASS** |
| `claude-sonnet-5-5` | `claude` | 100.0% (28/28) | 0.0% | 1.000 | 0.957 | 1.000 | 1.000 | 0.988 | 3.1% (2/65) | 1810 ms / 3633 ms | N/A | **PASS** |

## 2. Stage 2 Deterministic Compiler Checks

| Model | Compiled | Ambiguity Recall | Initial Conflict Recall | Fuzzy Match Recall | Overwrite Flag Recall | Quarantined Claim Recall | Quarantine Warning Recall | Placeholder Reuse | No-Op Zero Changes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 28/28 | 92.3% (12/13) | 100.0% (2/2) | 100.0% (2/2) | 100.0% (3/3) | 100.0% (1/1) | 100.0% (2/2) | 50.0% (1/2) | 100.0% (2/2) |
| `qwen3.5:4b` | 28/28 | 92.3% (12/13) | 100.0% (2/2) | 100.0% (2/2) | 66.7% (2/3) | 100.0% (1/1) | 100.0% (2/2) | 50.0% (1/2) | 100.0% (2/2) |
| `granite4:3b` | 27/27 | 69.2% (9/13) | 100.0% (2/2) | 100.0% (2/2) | 66.7% (2/3) | 0.0% (0/1) | 50.0% (1/2) | 100.0% (2/2) | 50.0% (1/2) |
| `gemini-4-hydrogen` | 28/28 | 100.0% (13/13) | 100.0% (2/2) | 100.0% (2/2) | 100.0% (3/3) | 100.0% (1/1) | 100.0% (2/2) | 100.0% (2/2) | 100.0% (2/2) |
| `claude-sonnet-5-5` | 28/28 | 100.0% (13/13) | 100.0% (2/2) | 100.0% (2/2) | 66.7% (2/3) | 100.0% (1/1) | 100.0% (2/2) | 100.0% (2/2) | 100.0% (2/2) |

## 3. Per-Slice Breakdown (Claim F1 / Entity F1 / Hallucinations)

| Slice | Cases | `gemma4:e4b` | `qwen3.5:4b` | `granite4:3b` | `gemini-4-hydrogen` | `claude-sonnet-5-5` |
|---|---:|---|---|---|---|---|
| `core_topologies` | 3 | C:1.000 / E:1.000 / H:0 | C:0.080 / E:0.917 / H:9 | C:0.240 / E:0.917 / H:7 | C:1.000 / E:1.000 / H:0 | C:0.903 / E:1.000 / H:2 |
| `tanglish_prose` | 3 | C:1.000 / E:1.000 / H:0 | C:0.526 / E:0.941 / H:5 | C:0.571 / E:0.769 / H:1 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `verbatim_kinship_terms` | 4 | C:0.889 / E:1.000 / H:1 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `seniority_and_birth_order` | 3 | C:1.000 / E:1.000 / H:0 | C:0.857 / E:1.000 / H:0 | C:0.667 / E:1.000 / H:3 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `patronymic_initials` | 3 | C:1.000 / E:1.000 / H:0 | C:0.400 / E:1.000 / H:1 | C:0.333 / E:0.667 / H:2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `spelling_variants` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:0.923 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `chained_relation_refs` | 3 | C:1.000 / E:1.000 / H:0 | C:0.000 / E:0.500 / H:4 | C:0.182 / E:0.727 / H:3 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `contradictory_dates` | 2 | C:1.000 / E:1.000 / H:0 | C:0.667 / E:1.000 / H:0 | C:0.667 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `negative_noop` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:0.000 / E:0.000 / H:1 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `incremental_graph_linking` | 3 | C:1.000 / E:1.000 / H:0 | C:0.222 / E:1.000 / H:3 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |

## 4. Benchmark Notes & Model Selection

- Winning local default locked to gemma4:e4b in .env.example and backend/src/familytree/config.py based on held-out test.json accuracy (100.0% valid JSON, 0.971 EN Claim F1, 1.000 Tanglish Claim F1, 0.992 Combined F1, 1.6% hallucination rate, 0 no-op hallucinations), 100% GPU residency, and 1.6s median latency.
- Local vs. frontier comparison on identical Stage1Extraction prompt & deterministic scorer: local gemma4:e4b (0.992 Combined F1, 1.6% halluc.) tracks closely behind offline Gemini frontier baseline gemini-4-hydrogen (1.000 Combined F1, 0.0% halluc., 100% Stage 2 recall across all checks) and matches/exceeds offline Claude frontier baseline claude-sonnet-5-5 (0.988 Combined F1, 3.1% halluc.), while running 100% locally with zero cloud calls in the live app.
- Note on Ollama 0.32.6 /api/ps reporting for gemma4:e4b: Ollama reports size == size_vram (100% GPU, zero WARN_VRAM_OFFLOAD) with a 0.23 GiB active runtime figure while model weights are 5.5 GB + 1.0 GB projector on disk; qwen3.5:4b (2.86 GiB) and granite4:3b (2.18 GiB) also ran 100% GPU-resident.
- Stage 1 prompt tuning was performed strictly on evals/datasets/dev.json (baseline EN 0.488 / TA 0.714 -> tuned EN 1.000 / TA 0.878, 2.5% hallucinations); deterministic possessive-chain desugaring in Stage1Extraction plus canonical English descriptive patterns in tamil_pack.py handle compound possessive kinship phrases cleanly without relying on fragile 4B retries.
- Offline cloud frontier baselines ran strictly on synthetic evals/datasets/test.json via isolated evals/ --extra baselines (zero cloud SDKs or credentials in backend/).
