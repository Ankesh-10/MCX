---
phase: 03-ten-year-history-on-one-calendar
plan: 04
subsystem: pipeline
tags: [mcx-spot, backfill, rate-guard, resume, nightly-window]
requires: [03-01, 03-03]
provides: [run_spot, CHUNKS, SPOT_URL, NIGHTLY_WINDOW_DAYS, SOURCE, BACKFILL_SOURCE, SERIES_KEY]
key-files:
  created:
    - src/mcx_research/pipeline/spot.py
    - tests/test_spot_step.py
requirements-completed: [DATA-02]
status: complete
commits: 0
plan_head_before: n/a (no-commit mode, orchestrator commits after the wave)
plan_head_after: n/a
actuals:
  tasks: 2
---

# Phase 3 Plan 04: MCX spot step Summary

Ledgered two-chunk MCX spot backfill (2005-01-01..2015-12-31, 2016-01-01..today IST) plus a nightly 14-day archive window, all through the shared MCX RateGuard, raw gz saved before parsing, one transaction per chunk then a ledger row. Research tool for personal use, not investment advice.

## Files changed (no commits, per the no-commit rule)

- Created `src/mcx_research/pipeline/spot.py`
- Created `tests/test_spot_step.py`

No other file edited. STATE.md and ROADMAP.md untouched.

## Behaviour notes

- Cold run = warm-up + 2 archive GETs (3 guard-counted requests). Budget is checked first: blocked `daily_cap` or `guard_cooldown` with no request sent.
- Resume: a failed chunk 2 stops the step (`ctx.mcx_stopped`); next run asks chunk 2 only. Final data equals a clean run, `value_revisions` empty.
- Window (assumption A6): due when no successful window fetch today AND (latest stored date older than `expected_session(today)` at any hour, or IST time >= 18:30). Successful window results carry `reason="window_refreshed"`, which is what the once-a-day check counts via `count_fetches_since`. Not due gives skipped `not_due`. Empty Data gives status empty `empty_window`.
- Bad envelope (IsSuccess false), HTML or 403 gives blocked with the hard cooldown.
- Window and backfill wrapped in try/except giving `spot_crashed`.

## Deviations from Plan

- [Rule 3 - duplication] `_failure` is a private helper in bhavcopy.py with a hard-coded source, so a copy (source and label as arguments) lives in spot.py, as the plan allowed. `expected_session` is imported from pipeline.bhavcopy.
- Window skipped-result `label` is None.
- Window uses a 2-request budget when no session exists yet (warm-up plus GET), 1 otherwise, no reserve.

## Test results

`uv run --frozen pytest tests/test_spot_step.py tests/test_bhavcopy_step.py tests/test_bhavcopy_catchup.py -q`: 226 passed. Full suite not run (parallel agents).

## Known Stubs

None.

## Threat Flags

None. No new endpoints beyond GetSpotMarketArchive; raw file names are built from constants and ISO dates only (T-03-09).

## Self-Check: PASSED

Both files exist; verify commands pass.
