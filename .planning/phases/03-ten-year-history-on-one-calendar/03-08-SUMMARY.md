---
phase: 03-ten-year-history-on-one-calendar
plan: 08
subsystem: store, docs
tags: [history-report, backfill, readme, checkpoint]
requires: ["03-07"]
provides: [history_report CLI, README backfill guide, first live backfill approved]
key-files:
  created:
    - src/mcx_research/store/history_report.py
    - tests/test_history_report.py
  modified:
    - README.md
requirements-completed: [DATA-02, DATA-04]
status: complete
commits: 0
plan_head_before: n/a (no-commit mode, orchestrator commits)
plan_head_after: n/a
actuals:
  tasks: 3
---

# Phase 3 Plan 08: History report and first live backfill Summary

A read-only report (`python -m mcx_research.store.history_report [--db PATH]`) shows what the database holds per series: first and last date, day counts, spot locations, open review flags and active breaks. The README now has a "History backfill and checks" section. Ankesh ran the first real backfill (`update.bat --steps mcx_spot,yahoo`), checked the report, re-ran it, and approved on 2026-12-17. Research tool for personal use, not investment advice.

## What was built

- **Task 1, history_report.py**: opens the database read-only (SQLite `mode=ro` URI), never writes; prints one block per series plus flags and breaks. Tests cover an empty DB, a seeded DB, and that the file is unchanged after a run.
- **Task 2, README.md**: how to run the first backfill, what to expect (about 3 MCX requests 10 s apart plus 6 Yahoo calls), what to do on a block or the daily cap (wait and re-run; it resumes), how to read the report, and how to review flags with `breaks_cli`.
- **Task 3, checkpoint (human-action)**: live backfill run by Ankesh on his PC. Outcome: "approved". The exact row counts were checked by Ankesh against the plan's pass criteria (spot from 2005-11-08 with well over 2,500 days and MUMBAI/THANE/RAIPUR locations, six Yahoo series current, second run adding no old-date rows) and are not copied here.

## Test results

`uv run --frozen pytest -q`: **836 passed, 3 skipped** after tasks 1 and 2.

## Deviations from Plan

None.

## Known Stubs

None.

## Threat Flags

None. The report cannot modify the database (read-only URI, tested).

## Self-Check: PASSED
