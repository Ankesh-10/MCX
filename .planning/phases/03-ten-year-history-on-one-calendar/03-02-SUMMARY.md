---
phase: 03-ten-year-history-on-one-calendar
plan: 02
subsystem: analysis
tags: [calendar, returns, pandas]
requires: []
provides: [mcx_calendar, land_on_calendar, land_dividends, land_breaks, align, align_many, daily_returns, native_returns, CARRY_LIMIT]
key-files:
  created:
    - src/mcx_research/analysis/calendar.py
    - src/mcx_research/analysis/returns.py
    - docs/calendar_and_returns.md
    - tests/test_calendar.py
    - tests/test_returns.py
requirements-completed: [DATA-02, DATA-04]
status: complete
commits: 0
---

# Phase 3 Plan 02: Calendar and returns Summary

Pure-pandas MCX calendar alignment (searchsorted landing on the next MCX day, carry limit 2 with fill_age flags) and one simple-return function with dividends and a single break-blanking point, documented in docs/calendar_and_returns.md.

No-commit mode: nothing committed; files changed are listed above (all new). STATE.md and ROADMAP.md untouched.

## Tasks
1. Tracer (align + daily_returns + tests): pass.
2. mcx_calendar, align_many, land helpers, native_returns, edge-case tests: pass.
3. docs/calendar_and_returns.md: pass.

## Test results
`uv run --frozen pytest tests/test_skeleton.py tests/test_source_notes.py tests/test_calendar.py tests/test_returns.py -q` : 20 passed. Full suite not run (per instructions).

## Deviations from Plan
Small additions: `land_dividends` and `land_breaks` helpers in calendar.py (so dividends and breaks use the identical landing mapping, as the plan intended). No deviations otherwise.

Doc break table reasons ("spot basis change", "demerger") are brief descriptions I wrote; verify wording against 03-CONTEXT if it matters.

## Known Stubs
None.

## Self-Check: PASSED
