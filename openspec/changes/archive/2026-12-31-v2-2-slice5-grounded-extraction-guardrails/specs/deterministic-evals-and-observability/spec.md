## ADDED Requirements

### Requirement: Size-Based Telemetry Log Rotation and Backup Aggregation
`TelemetryLogger` SHALL rotate JSONL logs when `current_size + encoded_line_bytes > max_bytes` (default `5 MiB`, `3` backups `.1`–`.3`, configurable via `FAMILYTREE_LOG_MAX_BYTES` and `FAMILYTREE_LOG_BACKUP_COUNT`) using Windows-safe `os.replace`. `summarize_proposal_outcomes()` SHALL read rotated backups oldest-first followed by the active log file.

#### Scenario: Summary preserves events across rotated logs
- **WHEN** telemetry events rotate across `.2`, `.1`, and the active `proposal_outcomes.jsonl`
- **THEN** `summarize_proposal_outcomes()` aggregates every event across all files in chronological order

### Requirement: Clean-Stderr Telemetry CLI (`#95`)
`familytree.observability.__init__` SHALL use `TYPE_CHECKING` plus PEP 562 `__getattr__`/`__dir__` lazy exports so `python -m familytree.observability.telemetry --json` exits `0` with valid JSON stdout and empty `stderr`.

#### Scenario: Telemetry module runs without runpy warning
- **WHEN** invoking `python -m familytree.observability.telemetry --log-dir <dir> --json`
- **THEN** the command exits `0`, prints valid JSON, and writes nothing to `stderr`

### Requirement: Eval 1-Hop Context Parity, Token Budget Cap, and `sourceQuote` Security Scan
`evals/runner.py` SHALL pass `build_anchor_context(case.existingGraph, case.anchorPersonId)` into `build_stage1_prompts` when both exist, and SHALL support `--max-tokens` aborting cleanly with exit code `2` and PII-safe `[EVAL ERROR]` when cumulative tokens exceed the cap. `evals/scorer.py` `_contains_forbidden_name()` SHALL also scan `claim.sourceQuote`. `STAGE1_PROMPT_REGISTRY` SHALL keep `stage1-v1.0.0` and add `stage1-v1.1.0`.

#### Scenario: Forbidden name echoed in `sourceQuote` fails security gate
- **WHEN** a Stage 1 prediction puts a forbidden injected name only inside `claim.sourceQuote`
- **THEN** `evals/scorer.py` flags the security case as failed
