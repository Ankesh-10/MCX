---
phase: 03-ten-year-history-on-one-calendar
plan: 07
subsystem: pipeline, analysis
tags: [update, steps, history, aligned, returns, known-dates]
requires: ["03-02", "03-04", "03-05", "03-06"]
provides: [STEPS six-step order, run_update(steps=), --steps, Deps.yahoo_history, load_series_obs, load_calendar, load_aligned, load_returns]
key-files:
  created:
    - src/mcx_research/analysis/history.py
    - tests/test_history_run.py
    - tests/test_history_end_to_end.py
  modified:
    - src/mcx_research/pipeline/update.py
    - tests/test_update_isolation.py
    - tests/test_bhavcopy_step.py
    - tests/test_google_news.py
    - tests/test_pipeline_tracer.py
    - tests/test_update_concurrency.py
    - tests/test_feeds_step_bad_url.py
requirements-completed: [DATA-02, DATA-04]
status: complete
commits: 0
plan_head_before: n/a (no-commit mode, orchestrator commits after the wave)
plan_head_after: n/a
actuals:
  tasks: 3
---

# Phase 3 Plan 07: Pipeline wiring and history loaders Summary

The nightly update now runs mcx_bhavcopy, mcx_spot, yahoo, move_flags, feeds, google_news in that order, each isolated. `--steps a,b` runs a validated subset under the same lock, and `analysis/history.py` serves any stored series set aligned on the MCX calendar or as one wide returns table. Research tool for personal use, not investment advice.

## Files changed (no commits made, per the no-commit rule)

In files_modified:
- `src/mcx_research/pipeline/update.py` (STEPS, Deps.yahoo_history, run_update steps, --steps, _default_run)
- `src/mcx_research/analysis/history.py` (new)
- `tests/test_history_run.py`, `tests/test_history_end_to_end.py` (new)
- `tests/test_bhavcopy_step.py`, `tests/test_google_news.py`, `tests/test_update_isolation.py`

Out of plan (existing tests that had to change because the step list or the Deps fields changed):
- `tests/test_pipeline_tracer.py`: the Deps field-order pin gains `"yahoo_history"` at the end (as the handoff note anticipated).
- `tests/test_update_concurrency.py`: the child process and one test now run the original three steps (`world.steps`), or all of STEPS when STEPS is monkeypatched.
- `tests/test_feeds_step_bad_url.py`: sets `world.steps = None` because `feeds_only_steps` already limits STEPS.

STATE.md and ROADMAP.md untouched.

## What was built

- **update.py**: six-entry STEPS with a rewritten order comment; `Deps.yahoo_history` (None means the real fetch, resolved lazily by the Yahoo step) passed into `RunContext`; `run_update(..., steps=None)` filters STEPS at call time in STEPS order and raises ValueError for unknown names before opening anything; `--steps` is validated by an argparse `type` against STEPS at parse time (exit 2, before the lock); `main` calls `runner(started_by)` when `--steps` is absent (one-argument runners and the `run_update` spy keep working) and `runner(started_by, steps=names)` otherwise. `_default_run` only passes `steps` when given. The spot step's `reason="window_refreshed"` still reaches fetch_log unchanged.
- **history.py**: store readers only, no SQL text (a test scans the source). `load_series_obs` (spot via the spot view reader, others via bars; dividends only for close_plus_dividends), `load_calendar` (spot dates plus stored bhavcopy days with status stored), `load_aligned`, `load_returns` (dividends and active breaks landed with the same rule as values). `DEFAULT_CARRY_LIMIT` passes through the calendar's CARRY_LIMIT. Never reads the futures near-month view.
- **Tests**: tracer run with fakes (spot, six Yahoo series, flags in one run, no feed or bhavcopy rows), `--steps` parsing and forwarding, Deps to RunContext threading, known-date checks (Sunday session 2026-11-08 on the calendar, INR Saturday landing on the synthetic Monday, VEDL 2026-04-30 price 271.55 with blank return and finite neighbours, spot 2019-03-01 and 2021-03-01 returns blank with prices 152.30 and 175.10, 2019-02-28 = 134.75), wide returns frame, and a second ingestion inserting 0 rows with identical output.
- **Isolation**: the original matrix is unchanged; `World.run` restricts to the original three steps via `steps` (documented in the module docstring). New tests: spot crash, Yahoo rate limit, spot HTML block, each proving the other sources still store and the run ends partial. `World` gained `spot_answer`, `yahoo_history` and `steps`; `McxSession` answers the spot archive URL only when given a `spot_answer`.

## Test results

`uv run --frozen pytest -q`: **831 passed, 3 skipped** (baseline 806 passed, 3 skipped; +25 new tests). No assertion in the original isolation matrix was changed or removed.

## Deviations from Plan

- [Rule 3 - blocking] Three existing test files outside files_modified were edited (listed above), all one-line restrictions of old tests to their original steps, or the Deps field pin.
- `test_steps_order` in test_bhavcopy_step.py keeps its meaning but now checks bhavcopy first and feeds present (the old check was `names[:2]`, which the new order makes false by design).
- In the tracer run the Yahoo fake serves the Hindalco frame for NATIONALUM.NS (no NALCO fixture exists); flagged in the test module's mapping comment.
- Synthetic spot sessions (labelled SYNTHETIC in test_history_end_to_end.py) supply the MCX days needed for the INR Saturday and VEDL break checks.

## Notes

- The trimmed spot fixture jumps across its gaps, so the tracer's flagger raises open flags (for example spot 2026-11-08); these are fixture artifacts in tmp databases only.
- Observations before `start` are dropped by the loaders so a stale value cannot land on a window's first day (documented in history.py).

## Known Stubs

None.

## Threat Flags

None. T-03-15 (--steps validated against STEPS names at parse time, before the lock) and T-03-16 (new isolation tests) are implemented and tested.

## Self-Check: PASSED

All created files exist and the full suite passes (831 passed, 3 skipped).
