---
phase: 01-source-spike-and-local-store
plan: 04
subsystem: infra
tags: [uv, run.bat, update.bat, utf8, smoke-tests, fresh-install-drill]
requires: [01-01]
provides:
  - run.bat that syncs .venv from uv.lock, imports the events seed and lists events
  - update.bat with UTF-8 console handling
  - README.md describing the uv workflow
  - tests/test_env_smoke.py (7 environment smoke tests)
affects: [01-05, 01-06, phase-02]
actuals:
  tokens: 1400   # chars/4 over run.bat, update.bat, README.md, tests/test_env_smoke.py
  tasks: 2
  commits: 0     # no-commit mode: commits made by orchestrator
plan_head_before: made by orchestrator
plan_head_after: made by orchestrator
commits: made by orchestrator
tech-stack:
  added: []
  patterns: [uv sync --frozen in launchers, PYTHONUTF8=1 plus -X utf8 on every Python call]
key-files:
  created:
    - tests/test_env_smoke.py
  modified:
    - run.bat
    - update.bat
    - README.md
key-decisions:
  - "N2 uv-required: run.bat has a :nouv exit and no pip fallback; test asserts requirements.lock.txt does not exist"
requirements-completed: [DATA-07, DATA-01]
duration: 8 min
completed: 2026-12-12
status: complete
---

# Phase 1 Plan 04: Launchers and environment smoke tests Summary

run.bat now installs exactly the committed lock (`uv sync --frozen --python 3.14`), imports the events seed and lists the stored events under the framing line, with both launchers forcing UTF-8; a fresh copy of the tree installs, passes all tests and runs run.bat on this PC.

## Accomplishments

- run.bat rewritten (CRLF): framing REM, `set PYTHONUTF8=1`, `where uv` check with a `:nouv` label (message, pause, exit 1), `uv sync --frozen --python 3.14`, `events_cli import`, `events_cli list`, an "app pages arrive in a later phase" line, `pause`. The old UI launch line is gone. `:error` now says "Setup failed. Check that uv and Python 3.14 are installed."
- update.bat rewritten (CRLF): keeps the ".venv missing" guard and logs folder, adds `set PYTHONUTF8=1`, runs `-X utf8 -m mcx_research.pipeline.update >> logs\update.log 2>&1`, ends with `exit /b %errorlevel%`. It does not sync the environment.
- README.md: Python 3.14 plus uv instructions, new folder layout (app/ marked unused, loaders list without FRED, new store/ line), development commands `uv sync --frozen --python 3.14` and `uv run --frozen pytest`. Framing sentence kept.
- tests/test_env_smoke.py: `test_python_is_314`, `test_core_imports`, `test_mcx_data_pinned`, `test_sqlite_fts5_and_wal`, `test_lock_and_python_version_committed`, `test_no_rejected_ui_dependency`, `test_launchers_use_locked_install`. The uv-plus-pip-fallback branch is dropped because N2 is uv-required (asserted instead that `requirements.lock.txt` is absent).
- app/ untouched (`git diff --quiet HEAD -- app/` exits 0).

## Verification

- `uv run --frozen pytest tests/test_env_smoke.py tests/test_skeleton.py -q`: 9 passed (7 new plus 2 skeleton).
- Acceptance greps: `uv sync --frozen --python 3.14` in run.bat 1; streamlit in run.bat 0; `set PYTHONUTF8=1` run.bat 1 and update.bat 1; `events_cli list` 1; `Python 3.11` in README 0; `FRED` in README 0; `uv run --frozen pytest` in README 1. CRLF checked in Python: run.bat 25 of 25 lines CRLF, update.bat 12 of 12 (the plan's `grep -c $'\r$'` form printed 0 under the tool's shell quoting, so the byte count was used instead).

### Fresh-install drill (success criterion 1)

- Folder: a `mktemp -d` folder under `C:\Users\Asus\AppData\Local\Temp\tmp.rGG6gk0vm4\x` (outside the repo, deleted afterwards).
- Contents: `git archive HEAD` extract, with this plan's four files overlaid from the working copy (see deviation 1).
- `uv sync --frozen --python 3.14`: 3 seconds (uv cache already warm; installed 40 packages from the lock, no errors).
- `uv run --frozen pytest -q`: `16 passed in 3.01s`.
- `run.bat < /dev/null` output:
  ```
  Setting up the Python environment from uv.lock...
  Checked 40 packages in 2ms
  read 0, inserted 0, unchanged 0, filled 0, conflicts 0, rejected 0
  Research tool for personal use, not investment advice.
  No events stored yet (0 events)

  The app pages arrive in a later phase. This window lists the curated events stored on this PC.
  Press any key to continue . . .
  ```
  Exit 0, and `grep -F "Research tool for personal use, not investment advice."` on that output matched. The events list is empty because `data/events_seed.csv` is header-only until plan 01-02/01-03 events are merged.
- Extra: that copy's `update.bat` exited 0 and wrote "Watchlist loaded (1 instruments enabled). Loaders not built yet." to `logs\update.log`.
- The drill left no files in the repo (`git status --porcelain` shows only other plans' files and this plan's four).

## Deviations from Plan

**1. [Process] Drill built from HEAD plus working-copy overlay.** No-commit mode means this plan's files are not in HEAD, and the plan's drill exports HEAD after committing. The drill used `git archive HEAD` then copied run.bat, update.bat, README.md and tests/test_env_smoke.py from the working tree. Other in-flight plans' files (01-05, 01-06) were deliberately left out, so the 16 tests are HEAD's 9 existing tests plus the 7 new smoke tests. The phase verifier re-runs the true committed drill at phase end, as the plan states.

**2. [Process] `cmd //c run.bat` needed the full Windows path.** From a Git Bash temp folder, `cmd //c run.bat` failed with "not recognized"; `cmd //c "<windows path>\run.bat"` works. Not a launcher bug; the phase verifier should use the full path form.

**Total deviations:** 2 (both process). **Impact:** none on the product code.

## Known Stubs

None. (update.bat runs the Phase 1 placeholder pipeline by design; the pipeline is Phase 2.)

## Threat Flags

None. T-01-08 mitigated (`--frozen` on the only install path), T-01-09 mitigated (`PYTHONUTF8=1` plus `-X utf8`), T-01-SC mitigated (drill installed only from uv.lock).

## Self-Check: PASSED

- run.bat, update.bat, README.md, tests/test_env_smoke.py exist.
- All acceptance criteria re-run and passing; commits: made by orchestrator.
