---
phase: 02-nightly-futures-and-news-collection
plan: 05
subsystem: pipeline
tags: [update, file-lock, exit-codes, logging, task-scheduler]
requires:
  - phase: 02-02
    provides: FileLock and paths.UPDATE_LOCK
provides:
  - "update entry point with a single-run lock, exit codes 0/1/2/3 and --started-by"
  - "runlog helpers: configure_logging, one_line, now_ist_text"
  - "update.bat that forwards arguments and logs a missing environment"
  - "D-07 closeout of the Phase 1 review ledger"
affects: [02-06, 02-14]
tech-stack:
  added: []
  patterns: ["run= injection plus call-time lookup of _default_run so tests never reach the live pipeline"]
key-files:
  created:
    - src/mcx_research/pipeline/runlog.py
    - tests/test_update_entry.py
  modified:
    - src/mcx_research/pipeline/update.py
    - update.bat
    - .planning/phases/01-source-spike-and-local-store/01-REVIEW-DISPOSITION.md
decisions:
  - "A run returning anything other than 0, 1 or 2 is logged and treated as failed (exit 2)"
  - "configure_logging replaces its own earlier handler instead of adding a second one, and turns propagation off so there is one writer of the log"
metrics:
  duration: "about 20 min"
  completed: 2026-12-15
status: complete
actuals:
  tokens: 9000
  tasks: 2
  commits: 0
plan_head_before: 3027aea
plan_head_after: 3027aea
---

# Phase 2 Plan 05: Run lock, exit codes and review closeout Summary

Single-run update entry point: a second run exits 3 at once while one holds `data/update.lock`, every run is bracketed by IST start and end lines, and the Phase 1 review ledger records which findings Phase 2 fixed.

commits: 0, no-commit mode (the orchestrator commits the files below afterwards).

## What was built

- `pipeline/runlog.py`: `configure_logging(stream=None, level=INFO)` (handler replaced, never duplicated; format `%(asctime)s %(levelname)s %(name)s: %(message)s`), `one_line(text_or_exc, limit=300)`, `now_ist_text()`.
- `pipeline/update.py`: `EXIT_OK/EXIT_PARTIAL/EXIT_FAILED/EXIT_LOCKED` (0/1/2/3), `build_parser()` with `--started-by cli|scheduler|ui`, `main(argv, *, lock_path, run, stream) -> int`, and `_default_run` (still the watchlist placeholder; plan 02-06 points it at the real pipeline). `main` takes `FileLock(lock_path, wait_s=0)` before any work, logs "another update is running ..." and returns 3 if it is held, otherwise writes the start line, the framing line and an end line (exit code, duration), catches crashes with a traceback (exit 2) and releases the lock in `finally`. No `input()` and no stdin.
- `update.bat`: creates `logs` first, forwards `%*`, appends a dated "update.bat: .venv missing, run run.bat once first" line to `logs\update.log` and exits 2 when the environment is missing, never syncs.
- `tests/test_update_entry.py`: 15 tests (17 cases) (second run exits 3 against a child-process lock holder, exit-code mapping, crash and lock release, start/end lines, `--started-by` validation, call-time `_default_run`, logging helpers, bat contents, no prompts). Every `main()` call passes `run=` or replaces `_default_run`; locks live in `tmp_path`.
- `01-REVIEW-DISPOSITION.md`: WR-01, WR-02, WR-03, WR-06, WR-09, WR-10, IN-01, IN-05 set to fixed with plan and test names; WR-04, WR-05, WR-07, WR-08 stay open with "Deferred by 02-CONTEXT (not touched in Phase 2)."; IN-03 left for plan 02-10; `updated: 2026-12-15`.

## Verification

- `uv run --frozen pytest -q`: 239 passed, 3 skipped (offline).
- Acceptance greps: `EXIT_LOCKED` count >= 2, one `def _default_run`, one `%*` in update.bat, ledger fixed rows = 8, "Deferred by 02-CONTEXT" = 4.
- update.bat and the update module were not run against the real data folder.

## Deviations from Plan

None - plan executed as written. Extra tests beyond the plan's list (unexpected run result, default `--started-by`, logging helpers, no-prompt scan) were added for coverage.

Note: Git warns that LF will become CRLF for `update.py` and `update.bat` on the next commit (existing autocrlf behaviour); no action taken.

## Known Stubs

`_default_run` is an intentional placeholder (prints the watchlist summary, returns 0) until plan 02-06.

## Threat Flags

None.

## Self-Check: PASSED

- FOUND: src/mcx_research/pipeline/runlog.py, src/mcx_research/pipeline/update.py, update.bat, tests/test_update_entry.py, 01-REVIEW-DISPOSITION.md
- Commits: none by design (no-commit mode).
