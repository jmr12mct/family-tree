# Milestone 2 Deterministic Evaluation Scorecard

- **Generated:** `2026-12-13 00:40 UTC`
- **Dataset Split:** `test` (`28` synthetic cases; `14` EN / `14` Tanglish)
- **Dataset SHA-256:** `f0cf74b2694e1c893d78020b5917fd2d3e785d884cb6b9f47909a374600c4139`
- **Grading Method:** 100% deterministic Python (`evals/scorer.py`, zero LLM-as-a-Judge)
- **Hardware / Runtime:** Windows 11, 16 GB RAM, NVIDIA RTX 5050 Laptop GPU (8 GB VRAM), Ollama 0.32.6 (OLLAMA_KV_CACHE_TYPE=q8_0, OLLAMA_FLASH_ATTENTION=1, OLLAMA_MAX_LOADED_MODELS=1, num_ctx=4096, num_predict=1024, temperature=0)

## 1. Model Comparison Summary & PRD Release Gates

PRD §9 held-out gates: Schema Validity `= 100%`, English Claim F1 `>= 0.75`, Tanglish Claim F1 `>= 0.65`, Hallucinated-Edge Rate `<= 5%`, No-Op Hallucinations `= 0`.

| Model | Mode | Valid JSON (Post-Retry) | Retry Rate | EN Entity F1 | EN Claim F1 | Tanglish Entity F1 | Tanglish Claim F1 | Combined F1 | Halluc. Rate | Median / p95 Latency | VRAM Residency | PRD Gates |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `gemma4:e4b` | `ollama` | 100.0% (28/28) | 0.0% | 1.000 | 0.971 | 0.966 | 0.949 | 0.972 | 3.2% (2/63) | 3003 ms / 4496 ms | 0.24/0.24 GiB (100% VRAM) | **PASS** |
| `qwen3.5:4b` | `ollama` | 100.0% (28/28) | 7.1% | 0.923 | 0.459 | 0.949 | 0.621 | 0.741 | 41.8% (23/55) | 3366 ms / 6306 ms | 2.92/2.92 GiB (100% VRAM) | **FAIL** |
| `granite4:3b` | `ollama` | 96.4% (27/28) | 3.6% | 0.839 | 0.483 | 0.949 | 0.702 | 0.746 | 33.3% (17/51) | 2909 ms / 5832 ms | 2.33/2.33 GiB (100% VRAM) | **FAIL** |

## 2. Stage 2 Deterministic Compiler Checks

| Model | Compiled | Ambiguity Recall | Initial Conflict Recall | Fuzzy Match Recall | Overwrite Flag Recall | Quarantined Claim Recall | Quarantine Warning Recall | Placeholder Reuse | No-Op Zero Changes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e4b` | 28/28 | 84.6% (11/13) | 100.0% (2/2) | 100.0% (2/2) | 100.0% (3/3) | 100.0% (1/1) | 100.0% (2/2) | 50.0% (1/2) | 100.0% (2/2) |
| `qwen3.5:4b` | 28/28 | 84.6% (11/13) | 100.0% (2/2) | 100.0% (2/2) | 66.7% (2/3) | 100.0% (1/1) | 100.0% (2/2) | 50.0% (1/2) | 100.0% (2/2) |
| `granite4:3b` | 27/27 | 84.6% (11/13) | 100.0% (2/2) | 100.0% (2/2) | 66.7% (2/3) | 0.0% (0/1) | 50.0% (1/2) | 100.0% (2/2) | 50.0% (1/2) |

## 3. Per-Slice Breakdown (Claim F1 / Entity F1 / Hallucinations)

| Slice | Cases | `gemma4:e4b` | `qwen3.5:4b` | `granite4:3b` |
|---|---:|---|---|---|
| `core_topologies` | 3 | C:1.000 / E:1.000 / H:0 | C:0.080 / E:0.917 / H:9 | C:0.300 / E:0.700 / H:2 |
| `tanglish_prose` | 3 | C:1.000 / E:1.000 / H:0 | C:0.526 / E:0.941 / H:5 | C:0.375 / E:0.941 / H:4 |
| `verbatim_kinship_terms` | 4 | C:0.889 / E:1.000 / H:1 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 |
| `seniority_and_birth_order` | 3 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:0.400 / E:1.000 / H:5 |
| `patronymic_initials` | 3 | C:1.000 / E:0.857 / H:0 | C:0.400 / E:1.000 / H:1 | C:0.333 / E:0.667 / H:2 |
| `spelling_variants` | 2 | C:1.000 / E:1.000 / H:0 | C:0.923 / E:1.000 / H:0 | C:0.923 / E:1.000 / H:0 |
| `chained_relation_refs` | 3 | C:0.769 / E:0.923 / H:1 | C:0.154 / E:0.615 / H:5 | C:0.462 / E:0.769 / H:3 |
| `contradictory_dates` | 2 | C:1.000 / E:1.000 / H:0 | C:0.667 / E:1.000 / H:0 | C:0.667 / E:1.000 / H:0 |
| `negative_noop` | 2 | C:1.000 / E:1.000 / H:0 | C:1.000 / E:1.000 / H:0 | C:0.000 / E:0.000 / H:1 |
| `incremental_graph_linking` | 3 | C:1.000 / E:1.000 / H:0 | C:0.222 / E:1.000 / H:3 | C:1.000 / E:1.000 / H:0 |

## 4. Benchmark Notes & Model Selection

- Winning local default locked to gemma4:e4b in .env.example and backend/src/familytree/config.py based on held-out test.json accuracy (100.0% valid JSON, 0.971 EN Claim F1, 0.949 Tanglish Claim F1, 3.2% hallucination rate, 0 no-op hallucinations), 100% GPU residency, and 3.0s median latency.
- Note on Ollama 0.32.6 /api/ps reporting for gemma4:e4b: Ollama reports size == size_vram (100% GPU, zero WARN_VRAM_OFFLOAD) with a 0.24 GiB active runtime figure while model weights are 5.5 GB + 1.0 GB projector on disk; qwen3.5:4b (2.92 GiB) and granite4:3b (2.33 GiB) also ran 100% GPU-resident.
- Stage 1 prompt tuning was performed on evals/datasets/dev.json (baseline EN 0.488 / TA 0.714 -> tuned EN 1.000 / TA 0.878, 2.5% hallucinations); deterministic possessive-chain desugaring in Stage1Extraction handles compound possessive kinship phrases (e.g., periyappa's wife, chithi oda son) without relying on fragile 4B retries.
- Offline cloud frontier baselines (--mode gemini with gemini-4-hydrogen; optional --mode claude with claude-sonnet-4-5) are implemented and unit-tested with mocked SDK clients in evals/tests/test_eval_pipeline.py; live cloud runs were not executed because GEMINI_API_KEY and ANTHROPIC_API_KEY were not set in the local environment. Run with --extra baselines and --merge-json when keys are configured.
