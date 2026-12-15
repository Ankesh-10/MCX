---
phase: 02-nightly-futures-and-news-collection
plan: 10
subsystem: pipeline
tags: [mcx, bhavcopy, pipeline, guard, raw-archive, data-03, upd-02, upd-03, upd-05]

requires:
  - phase: 02-nightly-futures-and-news-collection
    provides: parse_page and store_snapshot (02-09), fetch with MCX cooldowns (02-04), guards (02-02), StepResult/RunContext/STEPS (02-06), feeds step (02-07)
provides:
  - "pipeline/bhavcopy.py: run_bhavcopy, expected_session, possible_gap_days, BHAVCOPY_PAGE_URL, PAGE_HEADERS, PAGE_TIMEOUT_S, MAX_NO_NEW_DATE_FETCHES_PER_DAY, MIN_REQUESTS_LEFT"
  - "store/runs.py: count_fetches_since"
  - "update.py: STEPS = mcx_bhavcopy then feeds; Deps.mcx_session_factory and Deps.raw_root"
  - "RunContext: clock, raw_root, mcx_session_factory, mcx_stopped, mcx_session(), close_mcx_session()"
affects: [02-11 Google News step, 02-12 catch-up, 02-13 concurrency tests, 02-14 first real run]

tech-stack:
  added: []
  patterns:
    - "one StepResult per step run; every skip, block and error is a reason code in fetch_log"
    - "skip rule first, guard checks second, request last: each skip path is tested with a request counter"
    - "raw page saved gzipped before parse_page; raw_file recorded on the result even when the gate fails"

key-files:
  created:
    - src/mcx_research/pipeline/bhavcopy.py
    - tests/test_bhavcopy_step.py
  modified:
    - src/mcx_research/pipeline/update.py
    - src/mcx_research/pipeline/common.py
    - src/mcx_research/store/runs.py
    - tests/conftest.py
    - tests/test_pipeline_tracer.py
    - tests/test_rss_feeds.py
    - tests/test_seed_sync.py
    - .planning/phases/01-source-spike-and-local-store/01-REVIEW-DISPOSITION.md

key-decisions:
  - "A skipped result does not count as a source that ran when deciding failed vs partial: a run is failed only when every source that ran went wrong"
  - "A warm-up (session factory) failure is error/session_failed with a 120 s soft block, not a crash"
  - "Guard checks run daily_cap first, then cooldown, so 0 requests left reports daily_cap and not a midnight cooldown"
  - "raw_root and the clock travel on RunContext; Deps gets mcx_session_factory then raw_root (02-13 can pass either)"

requirements-completed: [DATA-03, UPD-03, UPD-05, UPD-02]

actuals:
  tokens: 25700
  tasks: 2
  commits: 0

plan_head_before: b66deb5ca9ad7877f5e2f140445fa0e959178921
plan_head_after: b66deb5ca9ad7877f5e2f140445fa0e959178921

duration: about 40 min
completed: 2026-12-15
status: complete
---

# Phase 2 Plan 10: The nightly MCX bhavcopy step Summary

**The update pipeline now collects the MCX bhavcopy first: once per expected session it makes one warm-up plus one page request, archives the raw page gzipped before parsing, stores all FUTCOM rows, logs weekdays that look missed, and costs MCX nothing on every later run that day.**

Commit mode: no-commit (the executor guard refuses commits on main), so `commits: 0` and `plan_head_before` equals `plan_head_after`. The files are uncommitted on purpose; the orchestrator commits them. STATE.md and ROADMAP.md were not touched.

## What was built

- **`pipeline/bhavcopy.py`** (`run_bhavcopy(ctx)` returns exactly one `StepResult`, source `mcx_bhavcopy`), in this order:
  1. no enabled `instrument` item with source `mcx` -> `skipped` / `no_enabled_mcx_item`;
  2. `latest_trade_date` (status stored only) on or after `expected_session(today IST)` -> `skipped` / `snapshot_stored` (D-09);
  3. three fetches with reason `no_new_date` since 00:00 IST -> `skipped` / `no_new_date_cap`;
  4. fewer than 2 requests left today -> `blocked` / `daily_cap`; guard cooling down -> `blocked` / `guard_cooldown`; no request in either case;
  5. `guards["mcx"].acquire()`, then `ctx.mcx_session()` (the warm-up), then `fetch(..., expect="html", timeout=120, allowed=is_mcx_url, max_hops=0, before_request=acquire)`; `GuardRefused` anywhere -> `blocked` / `guard_refused`;
  6. fetch failures: 403 and 404 record the 600 s block (`blocked` / `http_403`, `http_404`); 429, 5xx, timeout, connection error, an unfollowed redirect record the 120 s soft block (`error` / `http_429`, `http_503`, `timeout`, `connection_error`, `too_many_redirects`); other failures (`oversized`, `empty_body`, other HTTP codes) are `error` without a block;
  7. on 200: `save_gz` first (D-05), then `parse_page`; a page without the div records the 600 s block (`blocked` / `no_bhavcopy_div`); every other gate reason is `error` / `<reason>` with the raw file recorded and nothing stored;
  8. a page showing a stored date: `ok` / `no_new_date`, stored again idempotently (corrected values are picked up by N1);
  9. a new date: `ok` with `rows_fetched` = FUTCOM count, `rows_new`, `rows_changed`, `min_date` = `max_date` = trade date, `raw_file`, and a message joining the possible-gap text and parser warnings.
- **Possible gaps**: previous date P is the `latest_trade_date` read before storing, so it is always a real stored snapshot. `possible_gap_days` lists weekdays strictly between P and the new date, minus ledger dates with status `no_data`. Message: "possible missed trading days (weekday holidays included): d1, d2; manual bhavcopy CSV import is the fallback (D-02)" (at most 10 dates shown, then "and N more"). The first snapshot ever reports no gap.
- **`store/runs.py`**: `count_fetches_since(conn, *, source, reason, since_utc)`.
- **`pipeline/update.py`**: `STEPS = [("mcx_bhavcopy", run_bhavcopy), ("feeds", run_feeds)]`; `Deps.mcx_session_factory` (production default builds `mcxdata.session.get_session()`, imported lazily, same as the spike) and `Deps.raw_root`; the MCX session is closed at the end of the run.
- **IN-03** is recorded as `partly fixed` in `01-REVIEW-DISPOSITION.md` (the `updated:` date already was 2026-12-15).

## RunContext fields (plan 02-12 reads these)

`RunContext(conn, run_id, session, guards, started_by, log, clock=time.time, raw_root=None, mcx_session_factory=None, mcx_stopped=False)`.

- `ctx.mcx_session()` builds the session once per run and caches it. The warm-up GET happens inside the factory, so call `guards["mcx"].acquire()` before the first call. `run_bhavcopy` has already done both by the time it would call a catch-up, so catch-up reuses the same warmed session.
- `ctx.mcx_stopped` is True after any blocked or error MCX outcome (daily cap and cooldown refusals included). It stays False after a skip (no request was made).
- `ctx.raw_root` None means `paths.RAW_DIR`, looked up when the step saves (so the conftest redirect applies).
- `ctx.clock()` is epoch seconds, the same clock the guards use; the step derives today (IST) from it and passes it to `parse_page(today=...)` and to the raw file's month folder.
- The step returns the page result as a one-element list; 02-12 should return `[page_result, *catchup_results]`.
- `ctx.close_mcx_session()` is called by `run_update` in its `finally`.

## fetch_log reason codes the MCX step can write

- `skipped`: `no_enabled_mcx_item`, `snapshot_stored`, `no_new_date_cap`
- `ok`: none (new date; message carries gap text or warnings), `no_new_date`
- `blocked`: `daily_cap`, `guard_cooldown`, `guard_refused`, `http_403`, `http_404`, `no_bhavcopy_div`
- `error`: `session_failed`, `http_429`, `http_5xx`, `http_<other>`, `timeout`, `connection_error`, `too_many_redirects`, `disallowed_redirect`, `oversized`, `empty_body`, `raw_save_failed`, `parse_error`, and the gate reasons (`not_json`, `too_few_rows`, `missing_columns`, `bad_value`, `mixed_dates`, `no_page_date`, `date_mismatch`, `future_date`, `stale_date`, `duplicate_contract`); run level `step_crashed`

## Deviations from Plan

**1. [Rule 3 - blocking] `_run_status` ignores skipped results when deciding "failed"**
- **Found during:** Task 2 (full run).
- **Issue:** with the MCX step first, a skipped MCX result (not bad, but a result) turned every "all feeds failed" run from `failed` (exit 2) into `partial` (exit 1), because `failed` meant `bad == len(results)`.
- **Fix:** `failed` now means every result that ran (status other than `skipped`) was bad. A run with no bad result is still `ok`.
- **Files modified:** `src/mcx_research/pipeline/update.py`.

**2. [Rule 3 - blocking] RunContext lives in `pipeline/common.py`, so that file changed**
- The plan lists `update.py` for the RunContext additions; the class is defined in `common.py` (02-06), so the new fields and methods went there. `update.py` re-exports it unchanged.

**3. [Rule 3 - blocking] Existing feed tests adapted**
- The MCX step now writes one more `fetch_log` row (`skipped`, `no_enabled_mcx_item`) in every run whose seed has no MCX instrument. The feed tests (`tests/test_pipeline_tracer.py`, `tests/test_rss_feeds.py`, `tests/test_seed_sync.py`) count feed rows and exit codes, so they now use a `feeds_only_steps` fixture (added to `tests/conftest.py`) that runs only the feeds step. The MCX step has its own tests. `test_step_result_and_context_shapes` now asserts the new RunContext and Deps fields; the step-order assertion moved to `tests/test_bhavcopy_step.py::test_steps_order`. `tests/test_seed_sync.py` gained `import pytest`.

**4. Small additions inside the plan's logic**
- A warm-up failure (the session factory raising) is `error` / `session_failed` with a 120 s soft block instead of an unhandled crash; `run_update`'s crash isolation still covers any other exception (`test_step_crash_inside_mcx_is_isolated`).
- The `daily_cap` check runs before the cooldown check, so a day with 0 requests left reports `daily_cap` rather than a cooldown that ends at midnight.
- `raw_save_failed` (disk error while archiving) is an error and nothing is parsed, keeping "never parse before the raw bytes are saved".
- Extra tests: unexpected parser crash, real gate failure through `parse_page` (date mismatch), warm-up failure, redirect not followed, same page stored twice changes nothing, consecutive days give no gap message, `count_fetches_since` filters, `possible_gap_days` rules, second-day cap reset.

## Verification

- `uv run --frozen pytest -q`: 354 passed, 3 skipped (the skips are pre-existing). `tests/test_bhavcopy_step.py`: 33 tests.
- Acceptance greps: `MAX_NO_NEW_DATE_FETCHES_PER_DAY = 3` 1; `possible missed trading days` 1; `def count_fetches_since` 1; `"mcx_bhavcopy", run_bhavcopy` in update.py 1; IN-03 ledger row `partly fixed` 1.
- Every skip path (`snapshot_stored`, `no_new_date_cap`, `daily_cap`, `guard_cooldown`, `no_enabled_mcx_item`) is asserted to make zero MCX requests (fake session GET counter, session factory call counter and the guard's persisted request count). Each block shape asserts exactly one page GET, the cooldown length in the guard state, and that the next run inside the cooldown makes no request.
- No network and no live database: fake MCX and HTTP sessions, `tmp_db` / `tmp_path`, the page fixture; `ruff` is not installed in the environment, so no lint run.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. T-02-31 (skip rule, cap of 3, guard checks, one warm-up plus one page, hard and soft blocks), T-02-32 (gap message, partial run on any MCX failure) and T-02-33 (raw first, `test_raw_saved_before_parse`) each have tests. No package was added.

## Self-Check: PASSED

- FOUND: `src/mcx_research/pipeline/bhavcopy.py`, `tests/test_bhavcopy_step.py`; modified files listed above exist and the full suite is green.
- Commits: none by design (no-commit mode).
