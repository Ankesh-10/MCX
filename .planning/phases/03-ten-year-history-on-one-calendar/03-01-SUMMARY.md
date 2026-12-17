---
phase: 03-ten-year-history-on-one-calendar
plan: 01
subsystem: store
tags: [sqlite, migration, spot, prices, breaks]
requires: []
provides:
  - migration 008 history schema (7 tables, v_mcx_spot_daily view, seeds)
  - store/spot.py, store/prices.py, store/series.py
affects: [03-02, 03-03, 03-04, 03-05, 03-06]
key-files:
  created:
    - src/mcx_research/store/migrations/008_history.sql
    - src/mcx_research/store/spot.py
    - src/mcx_research/store/prices.py
    - src/mcx_research/store/series.py
    - tests/test_history_migration.py
    - tests/test_spot_store.py
    - tests/test_prices_store.py
    - tests/test_series_store.py
key-decisions:
  - "corporate_actions.value is nullable (research sketch had NOT NULL) so a blank value from a loader skips the cell instead of failing the whole batch"
  - "history_backfill.run_id is TEXT and finished_at has a column default, so record_chunk need not pass a time"
status: complete
commits: 0
plan_head_before: n/a (no-commit mode, orchestrator commits after the wave)
plan_head_after: n/a
actuals:
  tasks: 2
---

# Phase 3 Plan 01: History schema and stores Summary

Migration 008 plus three store modules: raw MCX spot sessions with a one-row-per-IST-date view, Yahoo daily bars with corporate actions (no Adj Close), series metadata, the return-break list, the review-flag list and the backfill ledger. Research tool for personal use, not investment advice.

## Files changed (no commits made, per the no-commit rule)

Created: the four source files and four test files listed in the frontmatter. No other file was edited. STATE.md and ROADMAP.md untouched.

## Test results

`uv run --frozen pytest tests/test_prices_store.py tests/test_series_store.py tests/test_history_migration.py tests/test_spot_store.py tests/test_no_destructive_sql.py tests/test_db_migrations.py -q` : 47 passed. The full suite was not run (parallel agents).

## Deviations from Plan

- [Rule 1 - Design] `corporate_actions.value` made nullable instead of NOT NULL, as noted in key-decisions. No plan acceptance criterion depends on it.
- `history_backfill.run_id` stored as TEXT (the plan stores run_id as str elsewhere) rather than the research sketch's INTEGER.
- Otherwise executed as written. Task 1 was a tracer; its verify passed end to end before Task 2.

## Known Stubs

None.

## Threat Flags

None. All SQL values are bound parameters, dates are regex-validated, series keys are looked up, no function deletes, and every new table has a no-delete trigger.

## Self-Check: PASSED

All eight files exist and the 47 tests above pass.
