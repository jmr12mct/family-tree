---
name: deterministic-evals-workflow
description: Run and maintain FamilyTree's deterministic golden evals for Stage 1 extraction and Stage 2 compiler outputs. Use when editing evals/, ingestion prompts or schemas, replay fixtures, Ollama benchmarks, cloud baselines, or scorecards.
---

# Deterministic Golden Evals Workflow

## 1. Privacy & Dataset Split Guardrails
- Run evals **solely on synthetic data** under `evals/datasets/` — never on `data/personal/`.
- Cloud baseline modes must refuse paths outside `evals/datasets/`.
- Tune prompts and schemas on **`evals/datasets/dev.json`** only. Keep **`evals/datasets/test.json`** frozen for committed scorecards under `evals/reports/`.
- Keep cloud frontier SDKs (`google-genai`, `anthropic`) strictly inside `evals/` via optional `uv sync --extra baselines`; never add them to `backend/`.
- Never commit API keys or raw `.env` files.

## 2. Grading Contract
- Score both Stage 1 extraction claims and Stage 2 compiler/ambiguity outputs **100% deterministically** (zero LLM-as-judge).
- Cover both English and Romanized Tanglish cases against the accuracy floors and hallucination ceilings defined in the canonical spec.

## 3. Commands (from `evals/`, copied from `README.md`)
```bash
cd evals

# 1. PR-blocking offline unit tests & recorded fixture replay (zero GPU, zero API keys)
uv run ruff check
uv run pyright
uv run pytest
uv run python runner.py --mode replay --dataset datasets/test.json --fixtures fixtures/recorded_stage1_responses.json --fail-on-gates

# 2. Local Ollama GPU benchmark on frozen test.json
uv run python runner.py --mode ollama --model gemma4:e4b,qwen3.5:4b,granite4:3b --dataset datasets/test.json --report-out reports/m2_test_scorecard.md

# 3. Optional offline cloud frontier baselines (synthetic evals/datasets/*.json ONLY; requires `uv sync --extra baselines`)
# GEMINI_API_KEY=... uv run python runner.py --mode gemini --model gemini-4-hydrogen --dataset datasets/test.json --json-out ../tmp/test_gemini.json
# ANTHROPIC_API_KEY=... uv run python runner.py --mode claude --model claude-sonnet-5-5 --dataset datasets/test.json --json-out ../tmp/test_claude.json
```
For local Ollama 8 GB VRAM host flags (`OLLAMA_KV_CACHE_TYPE`, `OLLAMA_FLASH_ATTENTION`, `OLLAMA_MAX_LOADED_MODELS`), see `README.md` ("Local Ollama Setup" under Quick Start & Local Runbook).

## 4. When to Update Fixtures & Scorecards
- **Replay fixtures (`evals/fixtures/recorded_stage1_responses.json`):** Re-record only when Stage 1 schema/prompt contracts intentionally change, and keep CI replay `--fail-on-gates` green.
- **Scorecards (`evals/reports/`):** Write a new versioned scorecard after local Ollama or baseline runs on frozen `test.json`; do not overwrite historical milestone scorecards silently.
- **Portfolio & Case Study sync:** When committing a new milestone/wave scorecard under `evals/reports/`, update headline metrics in `README.md` and benchmark tables/lessons in `docs/AI_ENGINEERING_CASE_STUDY.md` in the same PR.
- **Context hygiene:** Never read `evals/fixtures/*` or `evals/datasets/*` in full unless editing a specific targeted record.

## 5. Authoritative References
- Spec: `openspec/specs/deterministic-evals-and-observability/spec.md`
- Architecture & locked model rationale: `docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md`
- Scorecards: `evals/reports/`
