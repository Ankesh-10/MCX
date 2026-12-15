---
phase: 02-nightly-futures-and-news-collection
plan: 12
subsystem: pipeline
tags: [mcx, bhavcopy, catch-up, past-date, guard, ledger, data-03]

requires:
  - phase: 02-nightly-futures-and-news-collection
    provides: past_date.json fixture and the D-01 "works" outcome (02-01), parse_page and the futures store (02-09), run_bhavcopy, RunContext.mcx_session and mcx_stopped (02-10)
provides:
  - "loaders/mcx_bhavcopy.py: json_data_rows, parse_past_response, PER_DATE_REASONS (shared row checks factored out of parse_page)"
  - "store/futures.py: record_no_data, record_unusable (ledger-only rows, never downgrade a stored day)"
  - "pipeline/bhavcopy.py: CATCHUP_WINDOW_DAYS=30, CATCHUP_MAX_PER_RUN=4, CATCHUP_RESERVE=2, PAST_URL, catchup_candidates, run_catchup; run_bhavcopy returns [page, *catch-up]"
  - "tests/test_bhavcopy_catchup.py (54 tests)"
affects: [02-13 concurrency tests, 02-14 first real run]

actuals:
  tokens: 12900
  tasks: 2
  commits: 0

key-files:
  created:
    - tests/test_bhavcopy_catchup.py
  modified:
    - src/mcx_research/loaders/mcx_bhavcopy.py
    - src/mcx_research/store/futures.py
    - src/mcx_research/pipeline/bhavcopy.py
    - tests/test_bhavcopy_step.py

key-decisions:
  - "Catch-up built: the D-02 gate line 'Past-date bhavcopy: works' is in docs/sources/mcx_bhavcopy.md (retry of 2026-12-15, date 2026-11-30, HTTP 200, 168 rows, one Date value)"
  - "A valid empty envelope, including IsSuccess false with Data null, is a no_data day; only an unrecognised shape is not_json (a hard block)"
  - "A per-date answer problem stops the catch-up for the run but does not set ctx.mcx_stopped, since MCX itself answered"

requirements-completed: [DATA-03]

plan_head_before: 6a937fbc868485e5ccb8a15acc0b516bdbb490c3
plan_head_after: 6a937fbc868485e5ccb8a15acc0b516bdbb490c3

duration: about 45 min
completed: 2026-12-15
status: complete
---

# Phase 2 Plan 12: 30-day bhavcopy catch-up Summary

**After a night stores a new page snapshot, the update now asks MCX for up to four recently missed weekdays (newest first, inside the daily request budget), keeps every answer gzipped, and remembers holidays, 404 dates and unusable answers so one bad date never blocks older gaps.**

Commit mode: no-commit (the executor guard refuses commits on main), so `commits: 0` and `plan_head_before` equals `plan_head_after`. The files are uncommitted on purpose; the orchestrator commits them. STATE.md and ROADMAP.md were not touched. No network request was made and the live database was not opened.

## Branch taken (D-02)

The gate line `Past-date bhavcopy: works ...` is present in `docs/sources/mcx_bhavcopy.md`, so the works branch was built. Request shape as recorded: `GET https://www.mcxindia.com/market-data/bhavcopy/GetDateWiseBhavCopy?InstrumentName=FUTCOM&fromDate=dd/mm/yyyy`; envelope `{IsSuccess, Message, Data: [rows], Metadata}`; rows use the same 17 column names as the page, so no field mapping was needed.

## What was built

- **Parser.** `parse_past_response(body, *, requested, min_rows=MIN_FUTCOM_ROWS)` refuses HTML (`html_instead_of_json`) and non-JSON or unknown envelopes (`not_json`), returns `None` for a valid empty list (holiday), requires every FUTCOM row's Date to equal the requested day (`date_mismatch`, also for an unreadable Date), then applies the row floor, column, duplicate and conversion checks shared with `parse_page` (factored into `_check_row_floor`, `_check_columns`, `_build_rows`; `parse_page` behaves as before). `PER_DATE_REASONS` is exactly the four per-date reasons. `json_data_rows` moved in from the spike.
- **Ledger.** `record_no_data` and `record_unusable` insert a `past_date` ledger row with `ON CONFLICT DO NOTHING`; they return whether a row was added, never touch a stored day, and a later real snapshot upgrades them to stored (02-09 rule, tested).
- **Catch-up.** `catchup_candidates(today, stored, window_days=30)` gives weekdays from today minus 30 up to yesterday without a ledger row (any status), newest first. `run_catchup(ctx, today)` asks at most `min(4, requests left - 2)` of them, each once, through the warmed MCX session and the shared guard (10 s spacing, `max_hops=0`, `expect="json"`). Per answer:
  - 200 with rows for the day: raw saved first (`bhavcopy_past_<date>`, `.json.gz`), stored as `past_date`, continue.
  - 200 with no rows: `no_data` ledger row, continue with the next candidate.
  - per-date problem (`date_mismatch`, `too_few_rows`, `missing_columns`, `duplicate_contract`, `bad_value`): `unusable` ledger row with the reason as note, stop for the run.
  - 404: raw body kept if present, hard block (600 s), `unusable` / `http_404` row so later nights move on, stop.
  - 403, HTML 200, non-JSON 200: hard block, no ledger row (the date stays a candidate), stop.
  - 429, 5xx, timeout, connection error: soft block (120 s), no ledger row, stop.
  - raw save failure or parser crash: error result, nothing parsed or stored, stop.
- **Wiring.** `run_bhavcopy` returns `[page_result, *catchup_results]`, and calls the catch-up only when the page result is `ok` with a new trade date and `ctx.mcx_stopped` is False. A crash inside the catch-up is caught and recorded as `catchup_crashed`, so the page result survives. Catch-up results are `mcx_bhavcopy_catchup` rows in fetch_log with the requested date as label. When stored history has gaps older than 30 days, the first catch-up result's message says "gaps older than 30 days are left (D-03): ..." (at most 10 dates shown). When there is nothing to ask or no budget, one `skipped` result (`no_candidates` or `catchup_budget`) explains why.

## Deviations from Plan

**1. [Rule 3 - blocking] Existing step tests need the catch-up switched off**
- **Issue:** `tests/test_bhavcopy_step.py` runs `run_bhavcopy` with a fake MCX session that answers every GET with the page fixture and asserts exactly one result and exact GET counts. With the catch-up wired in, those tests would send past requests and see HTML.
- **Fix:** an autouse fixture `no_catchup` in that file patches `step.run_catchup` to return `[]`. The catch-up has its own tests. File modified: `tests/test_bhavcopy_step.py` (not in the plan's list).

**2. [Plan wording] `min_rows` keyword on `parse_past_response`**
- The fixture has 17 rows, below the plan's reused `MIN_FUTCOM_ROWS = 50` floor, yet the plan's test expects the fixture to parse. `parse_past_response` takes `min_rows` (default `MIN_FUTCOM_ROWS`); the fixture test passes 10, a separate test shows the default floor refuses it, and step-level tests pad the fixture with synthetic FUTCOM rows to 57.

**3. [Rule 2 - robustness] Small additions inside the plan's logic**
- Reasons the plan did not name: `bad_value` (unreadable expiry) is treated as a per-date answer problem; any other unknown validation reason is treated like a server-state reason (hard block, no ledger row).
- `skipped` results (`no_candidates`, `catchup_budget`) and a `catchup_crashed` guard, so a budget or crash is visible in fetch_log.
- Per-day exception guard inside `run_catchup`, so a database or disk error does not hide earlier results.

None of these changes MCX request behaviour beyond the plan's caps.

## Assumptions to confirm on the first real run

- A holiday answer was never observed. A valid envelope with no rows, or `IsSuccess: false` with `Data: null`, is recorded as `no_data` (matches the spike's `_json_data_rows`). If MCX answers holidays differently, such a date would be an `unusable` or blocked case instead; the raw answer is kept either way.
- History depth is still unknown (one recent date was tested). A 404 for an old date just marks that date `unusable` and stops that night.
- The expiry-day contract is present in past answers (7 per aluminium symbol on 2026-11-30), so the near-month view shows it on that day.

## Verification

- `uv run --frozen pytest -q`: 438 passed, 3 skipped (pre-existing skips). `tests/test_bhavcopy_catchup.py`: 54 tests, offline (fake sessions, `tmp_db`, tmp guard state and raw root).
- Acceptance greps: `def parse_past_response`, `def record_no_data`, `def record_unusable` 1 each; `CATCHUP_MAX_PER_RUN = 4` 1; `CATCHUP_WINDOW_DAYS = 30` 1; the gate line is present, so `tests/test_bhavcopy_catchup.py` exists as the works branch requires.
- Prohibitions covered by tests: nothing older than 30 days is requested (`test_old_gaps_logged_not_fetched`), no date is asked twice in a run and the budget is never exceeded (`test_budget`, `test_block_stops_catchup`), no past code when not "works" (gate checked above), no multi-year backfill (window constant).
- `ruff` is not installed in this environment, so no lint run.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-02-38 budget and stop-on-block, T-02-39 date equality gate, T-02-54 no_data/unusable rows including http_404, T-02-40 gate on the recorded outcome). No new endpoint beyond the one the plan names, no package added.

## Self-Check: PASSED

- FOUND: `tests/test_bhavcopy_catchup.py`; modified files listed above exist; full suite green.
- Commits: none by design (no-commit mode).
