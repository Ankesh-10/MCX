---
phase: 01-source-spike-and-local-store
plan: 05
subsystem: database
tags: [sqlite, migrations, triggers, wal, static-scan]
requires:
  - phase: 01-01
    provides: SQLite store, migration runner, events import
provides:
  - Migration 002 guard triggers (events cannot be deleted, blanked or have identity rewritten)
  - Tests proving migration runner atomicity, idempotency, race safety, WAL and newer-schema refusal
  - Static scan keeping destructive SQL and non-additive migrations out of src/
affects: [01-07 value_revisions, later phases adding migrations]
tech-stack:
  added: []
  patterns: [additive-only numbered migrations, defence in depth (triggers + static scan), bounded retry for first WAL switch]
key-files:
  created:
    - src/mcx_research/store/migrations/002_events_guards.sql
    - tests/test_db_guards.py
    - tests/test_db_migrations.py
    - tests/test_no_destructive_sql.py
  modified:
    - src/mcx_research/db.py
    - .planning/phases/01-source-spike-and-local-store/01-CONTEXT.md
key-decisions:
  - "N5: guard-triggers, add 002 (Ankesh confirmed)"
requirements-completed: [DATA-01]
status: complete
commits: made by orchestrator
duration: ~15 min
completed: 2026-12-12
---

# Phase 1 Plan 05: Event guards, migration tests and destructive-SQL scan Summary

The events table now refuses deletes, blanking and identity rewrites at database level (migration 002), the migration runner is proven atomic and race-safe, and a static scan fails the build if destructive SQL enters src/.

## Decisions

**N5 (Task 1, answered by Ankesh on 2026-12-12 via the coordinating chat):** resume signal "guard-triggers, add 002". Ankesh's words, verbatim: "Yes, block deletes". This confirms adding migration 002 in Phase 1, beyond the migration 001 named in D-04. Recorded as a dated sub-bullet under D-04 in 01-CONTEXT.md (D-04's own text unchanged, 1 line added, 0 deleted, outcome tag `[outcome: migration 002 added]`). The separate summary line under "Decisions recorded during execution" was left as it was.

Resulting schema version: **2** (migrations 001 events, 002 events guards).

## What was built

- `002_events_guards.sql`: triggers `events_no_delete` (BEFORE DELETE), `events_no_blank` (BEFORE UPDATE, category/source_url/notes from non-empty to NULL or ''), `events_identity_fixed` (BEFORE UPDATE OF event_key, date, title, origin, recorded_at when changed). With `recursive_triggers=ON` (already in connect()), INSERT OR REPLACE on an existing event_key also fails.
- `tests/test_db_guards.py` (14 cases): delete, blanking (3 columns x NULL/''), identity rewrite (date, title), REPLACE refusal, fill-a-blank allowed, re-import with blanks leaves the row identical, recursive_triggers pragma, triggers present. Written first and seen failing (11 failed, 3 passed) before the migration existed, then green.
- `tests/test_db_migrations.py` (9): fresh version, second connect no-op, failed migration rolls back, newer schema refused, trigger-body splitting, contiguous numbering, racing connects (Barrier), WAL reader not blocked, pragmas.
- `tests/test_no_destructive_sql.py` (4): destructive-SQL scan of src/ string literals (ast, docstrings excluded) and migration files, no to_sql replace / executescript, additive-only migrations, SQL only in db.py and store/.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] First WAL switch races when two connects start on a new database**
- **Found during:** Task 3 (test_racing_connects)
- **Issue:** `PRAGMA journal_mode=WAL` raised `sqlite3.OperationalError: database is locked` for one of two simultaneous connects on a new file (SQLite does not run the busy handler for that first journal-mode change). This is exactly the app plus update.bat start-up race (D-01).
- **Fix:** added `_enable_wal()` in `db.py`: bounded retry (50 ms sleeps, 5 s deadline) only on "locked" errors, then the error is re-raised. Also set `busy_timeout` before the WAL switch, and `connect()` now closes the connection when setup or migration fails (previously a refused newer-schema database left the connection open).
- **Files modified:** `src/mcx_research/db.py` (public signatures unchanged)
- **Verification:** 20 consecutive two-thread races on fresh files, no failure; test_racing_connects passes; full suite green.

**Total deviations:** 1 auto-fixed (1 bug). **Impact:** none on scope; db.py was listed as conditionally modified.

## Verification results

- `pytest tests/test_db_guards.py tests/test_events_import.py -q`: 21 passed
- `pytest tests/test_db_migrations.py -q`: 9 passed
- `pytest tests/test_no_destructive_sql.py -q`: 4 passed
- `pytest -q` (full suite, including other plans' concurrent files): 43 passed
- Note check: `grep -c 'D-04 note (.*plan 01-05'` = 1; `git diff --numstat` on CONTEXT: 1 added, 0 deleted; outcome tag matches on-disk 002 file.

## Static-scan mutation record

Temporarily appended `_BAD = "INSERT OR REPLACE INTO events(event_key) VALUES (1)"` to `src/mcx_research/store/events.py`: `test_no_destructive_sql_in_src` failed, listing `events.py:140: REPLACE INTO` and `OR REPLACE`. The mutation was reverted (file restored from a scratch backup; `git status` shows events.py unmodified) and the test passes again.

## Commit ordering note (for the orchestrator)

No git writes were made (no-commit mode). The plan's ordering rule needs three commits in this order: (1) 01-CONTEXT.md D-04 note alone, (2) tests/test_db_guards.py, (3) migration 002 (plus tests/test_db_migrations.py, tests/test_no_destructive_sql.py and the db.py fix may follow in any later commit). The plan's own "note commit precedes 002" verify check passes only if the note commit comes first and holds no migration file. Caveat: the CONTEXT.md file may carry other plans' edits; stage only the D-04 note hunk if so.

## Known Stubs

None.

## Threat Flags

None. T-01-10 and T-01-11 mitigations implemented and tested.

## Self-Check: PASSED

All created files exist; full suite passes; no git writes performed.
