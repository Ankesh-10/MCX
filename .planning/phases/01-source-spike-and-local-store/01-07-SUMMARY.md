---
phase: 01-source-spike-and-local-store
plan: 07
subsystem: database
tags: [sqlite, upsert, value-revisions, events-import, validation]
requires:
  - phase: 01-05
    provides: migration 002 guard triggers, static destructive-SQL scan
provides:
  - store/upsert.py fill-only upsert helper (policy rec) for every later series loader
  - Migration 003 value_revisions append-only trail with no-delete/no-update triggers
  - Events importer with full validation, policy D merge and all-or-nothing transaction
affects: [Phase 2 price loaders, 01-10 events seed, Phase 9 event editing]
tech-stack:
  added: []
  patterns: [blank never overwrites, exact-equality compare, revision trail in same transaction, identifier allow-list plus pragma_table_info]
key-files:
  created:
    - src/mcx_research/store/upsert.py
    - src/mcx_research/store/migrations/003_value_revisions.sql
    - tests/test_upsert_fill_only.py
  modified:
    - src/mcx_research/store/events.py
    - src/mcx_research/store/events_cli.py
    - tests/test_events_import.py
    - .planning/phases/01-source-spike-and-local-store/01-CONTEXT.md
key-decisions:
  - "N1: rec, add migration. Events: first non-blank wins (policy D); prices/series: newest real value wins with every replaced value kept in value_revisions"
requirements-completed: [DATA-01, DATA-07]
status: complete
commits: made by orchestrator
plan_head_before: n/a (no-commit mode; orchestrator commits)
plan_head_after: n/a
actuals:
  tokens: 9400
  tasks: 3
  commits: 0
---

# Phase 01 Plan 07: Value-revision policy, fill-only upsert and events import Summary

One tested `upsert_rows` helper (blanks never overwrite, newest real value wins, every replaced value kept in an append-only `value_revisions` table from migration 003) plus an events importer that validates every field, applies "first value wins" and writes all-or-nothing.

## Decisions

- **N1 (Task 1, answered by Ankesh on 2026-12-12 via the coordinating chat):** resume signal `"rec, add migration"`. Ankesh's words, verbatim: "Events: first; prices: newest + history". He confirmed adding the value_revisions migration in Phase 1 (beyond the migration 001 that D-04's wording names). Outcome: events keep policy D (first non-blank wins, a differing value is reported as a conflict and not applied, a stored blank is filled); prices and other series take the newest real value and each replaced value goes into `value_revisions`. N5 was guard-triggers, so the trail also has no-delete and no-update triggers.
- The migration is `003_value_revisions.sql` (002 already existed). Final schema version: **3**.
- The dated D-04 sub-bullet ("D-04 note (2026-12-12, plan 01-07, N1)") was added under D-04 in `01-CONTEXT.md`; D-04's text and plan 01-05's note are unchanged (git numstat: 1 added, 0 deleted). The "Decisions recorded during execution" line for N1 already existed and was left as is.

## Commit order the orchestrator must follow

The plan requires the D-04 note to be committed on its own, before any commit that adds the migration:
1. `01-CONTEXT.md` alone ("docs(01-07): record Ankesh's N1 answer under D-04"). The file carries only my one added line relative to HEAD.
2. `tests/test_upsert_fill_only.py` (RED), and the events test changes may go with Task 3.
3. `src/mcx_research/store/upsert.py` + `src/mcx_research/store/migrations/003_value_revisions.sql` (GREEN).
4. `store/events.py`, `store/events_cli.py`, `tests/test_events_import.py`.
The plan's verify "note commit precedes the value_revisions migration commit and touches no migration file" passes only in this order.

## What was built

- **Task 2:** `upsert.py` with `REVISION_POLICY = "rec"`, `is_blank`, `clean_value`, `UpsertReport`, `upsert_rows`. Identifiers must match `^[a-z_][a-z0-9_]*$` and exist in `pragma_table_info(?)`; values only via `?`. Whole call is one `BEGIN IMMEDIATE` transaction (rolled back on any error, including revision rows). Only the chosen policy branch is coded. 30 test cases in `tests/test_upsert_fill_only.py` (blank in 5 forms, fill, idempotency, exact equality, revision row fields, revision chain, clean_value rules, bad identifiers x10, one-transaction, datetime TypeError, NaN never stored, numpy to Python, append-only trail).
- **Task 3:** `events.py` gains `EVENT_CATEGORIES`, `validate_row(row, today_ist)`, `import_events(..., *, today_ist=None)`; validation covers date bounds (2016-01-01 to today IST), category allow-list (strip/lower, blank allowed), title 1-300, notes <= 2000, source_url http(s) and <= 2000. Any rejected row means nothing is written. Merge is policy D using `is_blank`/`clean_value` from upsert.py. CLI prints `conflict: ...` and `rejected: ...` lines and exits 1 on any rejection (conflicts alone exit 0). `tests/test_events_import.py` now has 20 tests (7 original plus 13 new).

## Verification results

- `pytest tests/test_upsert_fill_only.py tests/test_no_destructive_sql.py tests/test_db_migrations.py -q`: 43 passed
- `pytest tests/test_events_import.py -q`: 20 passed
- `pytest -q` (full suite, includes plan 01-06 files present on the tree): 103 passed
- `grep -c REVISION_POLICY src/mcx_research/store/upsert.py` = 1; `ls migrations | grep -c _value_revisions.sql` = 1; D-04 note grep count = 1.
- The git-history ordering verify (note commit before the migration commit) cannot run until the orchestrator commits in the order above.

## Deviations from Plan

None - plan executed as written. Notes on judgement calls:
- `skipped_blank` counts blank incoming value cells not written (including on a fresh insert); `unchanged` counts stored rows where no cell was filled or revised.
- A non-numeric/non-str/non-bool value type passed to `clean_value` raises TypeError (a stricter reading of "other ints, floats and strings pass through").
- `ruff` is not installed in the project env, so lint was not run.

## Known Stubs

None.

## Threat Flags

None. T-01-16 to T-01-19 mitigations implemented and tested.

## Self-Check: PASSED

All created files exist, full suite passes, no git writes were made.
