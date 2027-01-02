# Tasks: Multi-Branch Ingestion Hardening (`#105`)

- [x] Add conflicting `birthOrderIndex` quarantine guard in `_attach_parent` and 3-pass `_coalesce_compatible_unions` in `backend/src/familytree/ingestion/compiler.py`
- [x] Update `_STAGE1_SYSTEM_PROMPT` and bump `STAGE1_PROMPT_VERSION` to `"stage1-v1.2.0"` in `backend/src/familytree/ingestion/schemas.py`
- [x] Inject GBNF `tempId`/`subjectRef`/`objectRef` decoding patterns in `_sanitize_ollama_format_schema` (`ollama_adapter.py`) and raise `DEFAULT_OLLAMA_NUM_PREDICT` to `2048` (`config.py`, `.env.example`)
- [x] Add compiler unit tests (`backend/tests/test_ingestion_compiler.py`), adapter pattern test (`backend/tests/test_ollama_adapter.py`), synthetic `dev-27` eval case (`evals/datasets/dev.json`), register SHA-256 in `evals/tests/test_eval_pipeline.py`, update replay fixture prompt header and E2E `PROMPT_VERSION`
- [x] Update `frontend/src/components/ingestion/DiffPreviewPanel.tsx` for single-parent link clarity and add unit test in `NoteImportModal.test.tsx`
- [x] Run live `gemma4:e4b` checks on the owner's synthetic prompt plus live `test.json` and `security.json` benchmarks (both **PASS**)
- [x] Sync `openspec/specs/two-stage-note-ingestion/spec.md` & `local-ollama-adapter/spec.md`, archive change, update `README.md`, `verify-and-prove/SKILL.md`, `openspec/config.yaml`, and `docs/AI_ENGINEERING_CASE_STUDY.md`
- [x] Run full automated checks, drift check, Playwright E2E, live temp-DB proof, and CDP screenshots
