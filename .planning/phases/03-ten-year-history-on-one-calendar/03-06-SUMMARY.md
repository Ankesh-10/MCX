---
phase: 03-ten-year-history-on-one-calendar
plan: 06
subsystem: pipeline
tags: [flags, breaks, cli, review]
requires: ["03-01", "03-02", "03-03"]
provides: [flag_large_moves, run_flags, SOURCE, breaks_cli.main]
key-files:
  created:
    - src/mcx_research/pipeline/flags.py
    - src/mcx_research/store/breaks_cli.py
    - tests/test_move_flags.py
requirements-completed: [DATA-02, DATA-04]
status: complete
commits: 0
plan_head_before: n/a (no-commit mode, orchestrator commits after the wave)
plan_head_after: n/a
actuals:
  tasks: 2
---

# Phase 3 Plan 06: Move flagger and breaks CLI Summary

A nightly flagger records moves above each series' review_move_pct as open flags (read-only on stored data, shared native_returns, active breaks already NaN), plus a breaks command line (list-flags, confirm, dismiss, list-breaks, deactivate-break) that is the only way a flag becomes a return_breaks row (D-07). Research tool for personal use, not investment advice.

## Files changed (no commits, per the no-commit rule)

Created: the three files above. Nothing else edited; STATE.md and ROADMAP.md untouched.

## Test results

`uv run --frozen pytest tests/test_move_flags.py tests/test_series_store.py tests/test_no_destructive_sql.py tests/test_no_live_db.py -q`: 27 passed. Full suite not run (parallel agents).

## Deviations from Plan

None. Notes:
- `run_flags` is not yet wired into pipeline/update.py STEPS (that file is outside this plan's files_modified); the orchestrator or a later plan must add `("move_flags", run_flags)`.
- Flags use thresholds stored on each series row (stock 20, index 10, FX 3, spot 10), strict greater-than.
- The CLI validates date and series before any write; confirming a non-existent flag errors with exit 1.

## Known Stubs

None.

## Threat Flags

None. All SQL is in store/series.py with bound parameters; the CLI only does one read-only SELECT for list-breaks; nothing deletes.

## Self-Check: PASSED

All three files exist and the tests above pass.
