---
phase: 03-ten-year-history-on-one-calendar
plan: 05
subsystem: pipeline
tags: [yahoo, overlap-refetch, split-rebase, rate-guard, watchlist]
requires: [03-01, 03-03]
provides: [run_yahoo, OVERLAP_ROWS, rebase_needed, RunContext.yahoo_history, six yahoo seed entries]
key-files:
  created:
    - src/mcx_research/pipeline/yahoo.py
    - tests/test_yahoo_step.py
  modified:
    - src/mcx_research/pipeline/common.py
    - config/watchlist.toml
    - tests/test_seed_sync.py
    - tests/test_pipeline_tracer.py
requirements-completed: [DATA-04]
status: complete
commits: 0
plan_head_before: n/a (no-commit mode, orchestrator commits after the wave)
plan_head_after: n/a
actuals:
  tasks: 2
---

# Phase 3 Plan 05: Yahoo step Summary

Yahoo pipeline step: six seeded tickers (usdinr, hindalco, nalco, vedanta, nifty_metal, nifty50), full history on first fetch, 10-trading-day overlap refetch after that with fill/revise logging, NaN safety, split re-base and rate-limit stop. Research tool for personal use, not investment advice.

## Files changed (no commits made)

- Created: `src/mcx_research/pipeline/yahoo.py`, `tests/test_yahoo_step.py`
- Modified: `src/mcx_research/pipeline/common.py` (one additive field `yahoo_history`, placed LAST in RunContext), `config/watchlist.toml` (six entries), `tests/test_seed_sync.py`, `tests/test_pipeline_tracer.py`

## Deviations from Plan

1. **[Rule 3 - blocking] Edited two tests outside files_modified.** Both pin facts this plan necessarily changes: `tests/test_seed_sync.py::test_seed_instruments_copied` asserts the exact set of seeded instruments (added the six new keys), and `tests/test_pipeline_tracer.py::test_step_result_and_context_shapes` pins RunContext field order (added `"yahoo_history"` at the end). One-line, additive edits each. The orchestrator should include them in the group commit.
2. `tests/test_seed_file.py` needed no change: it covers the events seed, not the watchlist. The "exactly six yahoo instruments" assertion lives in `tests/test_yahoo_step.py`.
3. The `series` rows for the six tickers are already seeded by migration 008, so `ensure_series` only matters for later additions.

## Notes for Ankesh

- A split re-base triggers a full re-fetch and a one-time burst of `value_revisions` rows for that ticker (every re-based past close is a revision). Accepted as rare.
- `rows_new` and `rows_changed` count price-bar cells as the upsert counts them (inserted rows; filled + revised cells), so one revised row with several changed fields counts more than 1. Dividends/splits are reported in the message, not in those counts.
- The yahoo guard has a 2 s spacing; the fetch is `ctx.yahoo_history` when set, otherwise `loaders.yahoo.fetch_daily` imported lazily. Plan 07 must pass `yahoo_history` from Deps and add `run_yahoo` to STEPS (update.py not touched here).

## Test results

`uv run --frozen pytest` on tests/test_yahoo_step.py, test_seed_file.py, test_seed_sync.py, test_yahoo_loader.py, test_prices_store.py, test_skeleton.py, test_no_live_db.py, test_bhavcopy_step.py, test_bhavcopy_catchup.py, test_pipeline_tracer.py, test_google_news.py, test_rss_feeds.py: 333 passed. Full suite not run (parallel agents).

## Known Stubs
None.

## Threat Flags
None. T-03-10 (guard before each ticker, stop at first rate limit, block recorded), T-03-11 (fill-only upsert with revisions, NaN never stored, re-base check), T-03-12 (validate_symbol before any call) are implemented and tested.

## Self-Check: PASSED
