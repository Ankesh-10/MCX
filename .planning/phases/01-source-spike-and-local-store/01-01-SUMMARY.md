---
phase: 01-source-spike-and-local-store
plan: 01
subsystem: database
tags: [sqlite, uv, migrations, events, walking-skeleton]
requires: []
provides:
  - Locked Python 3.14 environment (uv.lock, .python-version, trimmed pyproject.toml)
  - db.connect() with WAL, busy_timeout, foreign_keys, recursive_triggers and an atomic numbered-migration runner
  - Migration 001 (events table + date index)
  - Idempotent events CSV importer and ordered listing
  - Events CLI (python -m mcx_research.store.events_cli import|list)
  - mcx_research.FRAMING_LINE constant
affects: [01-02, 01-04, 01-05, 01-07, phase-02]
actuals:
  tokens: 3900   # chars/4 over the 10 hand-written files (uv.lock excluded)
  tasks: 3
  commits: 0     # no-commit mode: commits made by orchestrator
plan_head_before: made by orchestrator
plan_head_after: made by orchestrator
commits: made by orchestrator
tech-stack:
  added: [pandas, numpy, scikit-learn, "mcx-data==1.2.0", yfinance, requests, feedparser, "pytest>=9 (dev group)"]
  patterns: [PRAGMA user_version numbered migrations, BEGIN IMMEDIATE with inside-lock re-check, stdlib sqlite3 with ? placeholders only, importlib.resources for packaged SQL]
key-files:
  created:
    - .python-version
    - uv.lock
    - src/mcx_research/store/__init__.py
    - src/mcx_research/store/migrations/__init__.py
    - src/mcx_research/store/migrations/001_events.sql
    - src/mcx_research/store/events.py
    - src/mcx_research/store/events_cli.py
    - tests/test_events_import.py
  modified:
    - pyproject.toml
    - src/mcx_research/__init__.py
    - src/mcx_research/db.py
key-decisions:
  - "N2: uv required, committed uv.lock, .python-version 3.14, no pip fallback"
  - "Package list approved in full, mcx-data pinned ==1.2.0"
requirements-completed: [DATA-07, DATA-01]
duration: 20 min
completed: 2026-12-12
status: complete
---

# Phase 1 Plan 01: Walking skeleton Summary

A locked Python 3.14 environment (uv) plus a SQLite store with atomic numbered migrations, an idempotent events importer and a CLI that lists events under the "Research tool for personal use, not investment advice." line.

## Decisions

Both checkpoints were answered by Ankesh before execution (2026-12-12) and are recorded in 01-CONTEXT.md ("Decisions recorded during execution"; not duplicated there):

- **Task 1, N2 install tool:** resume signal `uv-required`. Ankesh's words: "Require uv". uv only, committed `uv.lock`, `.python-version` = 3.14, no pip fallback, no `requirements.lock.txt` (not created).
- **Task 2, package legitimacy:** resume signal `approved`. Ankesh's words: "Approve all": pandas, numpy, scikit-learn, mcx-data==1.2.0 (pinned), yfinance, requests, feedparser, pytest (dev).

Both were recorded before the first lock or install.

## Accomplishments

- `uv lock --python 3.14` printed "Using CPython 3.14.3 interpreter ... Resolved 40 packages"; `uv sync --frozen --python 3.14` built `.venv` (Python 3.14.3) from the lock.
- `pyproject.toml`: requires-python >=3.12, streamlit and plotly removed, mcx-data pinned, `[dependency-groups] dev`, package-data for `mcx_research.store.migrations`.
- `db.py`: `connect`, `Migration`, `split_statements`, `load_migrations`, `schema_version`, `migrate` (refuses a schema newer than the code; each migration in BEGIN IMMEDIATE with ROLLBACK on error).
- `store/events.py`: `normalise_title`, `event_key` (sha1 of date + normalised title), `read_events_csv`, `import_events` (INSERT ... ON CONFLICT DO NOTHING, blanks stored as NULL), `list_events` (date, event_id order).
- `store/events_cli.py`: `import` and `list`, UTF-8 safe stdout, return 1 on missing file or bad header.

## Verification

- `uv run --frozen pytest -q`: 9 passed (7 new in tests/test_events_import.py, 2 existing skeleton tests).
- `events_cli import` on the header-only seed: "read 0, inserted 0, unchanged 0, filled 0, conflicts 0, rejected 0".
- `events_cli list` prints the framing line then "No events stored yet (0 events)"; grep for the framing line passes.
- `git check-ignore` passes for `data/mcx_research.db` and `data/mcx_research.db-wal`.
- All acceptance greps pass (mcx-data pin 1, streamlit/plotly 0, requires-python 1, package-data 1, uv.lock mcx-data 3, .python-version 1, recursive_triggers 1, BEGIN IMMEDIATE 1, importlib resources used, FRAMING_LINE 1).

## Deviations from Plan

**1. [Process] No per-task commits, no commit guard.** The coordinator ordered NO-COMMIT mode (the orchestrator makes grouped commits), so the Step 0 guard and the task commits were skipped. The first attempt halted because HEAD is on the protected branch `main` and the guard has no override configured. The orchestrator then chose no-commit mode. `commits: made by orchestrator`.

**2. [Process] TDD order not shown in history.** The plan marks the tracer `tdd="true"`; with no commits there is no separate RED commit. Tests and implementation were written in the same pass, and all pass.

**Total deviations:** 2 process-only. **Impact:** none on the code.

## Known Stubs

None.

## Threat Flags

None. All SQL uses `?` placeholders; the only f-string SQL is `PRAGMA user_version = {int}` in `db.migrate`.

## Next Phase Readiness

Ready for 01-02. Note: the working tree has uncommitted changes for the orchestrator to stage by name. `data/mcx_research.db` (+ WAL/SHM) exists locally and is git-ignored.

## Self-Check: PASSED

All created files exist on disk; tests pass. Commit-hash checks are not applicable (orchestrator commits).
