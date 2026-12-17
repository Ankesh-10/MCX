---
phase: 03-ten-year-history-on-one-calendar
plan: 03
subsystem: loaders
tags: [mcx-spot, yfinance, ist-dating, fixtures, offline-tests]

requires:
  - phase: 02
    provides: mcx_quirks helpers (ist_date_from_epoch_ms, clean_symbol, to_float), fixture provenance rule
provides:
  - "loaders/mcx_spot.py: DUP_WINDOW_MS, SpotValidationError, parse_archive"
  - "loaders/yahoo.py: SYMBOL_RE, validate_symbol, YahooFetchError, YahooRateLimited, YahooNoData, fetch_daily, frame_to_rows"
  - "offline fixtures for the spot archive (pre-2016, known dates) and Yahoo actions"
affects: [03 history pipeline steps, store/spot, store/prices, flagger]

actuals:
  tokens: 21000
  tasks: 2
  commits: 0  # no-commit mode: the orchestrator commits grouped after the wave

tech-stack:
  added: []
  patterns:
    - "injectable ticker factory and tz cache for yfinance, lazy import"
    - "epoch-ms to IST dating with FormattedDate as a cross-check only"

key-files:
  created:
    - src/mcx_research/loaders/mcx_spot.py
    - src/mcx_research/loaders/yahoo.py
    - tests/fixtures/mcx_spot/pre2016_trimmed.json
    - tests/fixtures/mcx_spot/known_dates_trimmed.json
    - tests/fixtures/yahoo/actions_VEDL_NS.csv
    - tests/fixtures/yahoo/actions_HINDALCO_NS.csv
    - tests/test_spot_loader.py
    - tests/test_spot_known_dates.py
    - tests/test_yahoo_loader.py
  modified:
    - tests/fixtures/README.md

key-decisions:
  - "ist_time is stored as HH:MM:SS (derived from the epoch); formatted_time keeps MCX's HH:MM text"
  - "Duplicate collapse compares each row with the last kept row (same IST date, location, price, <= 10 s)"
  - "Yahoo repeated dates in one frame: the later row replaces the earlier, with a warning"
  - "Unknown yfinance exceptions are wrapped as YahooFetchError(reason fetch_failed)"

requirements-completed: [DATA-02, DATA-04]

duration: 25min
completed: 2026-12-17
status: complete
---

# Phase 3 Plan 03: Spot parser and Yahoo loader Summary

**MCX spot archive parser (IST dating from the epoch, ALUMINIUM only, 10 s duplicate collapse) and an injectable Yahoo daily loader (tz cache pre-seeded, raw Close plus dividends and splits from one request), proven offline on real and labelled-synthetic fixtures.**

## Accomplishments
- `parse_archive` dates every session from the `/Date(ms)/` epoch in IST, cross-checks `FormattedDate` (warning only), excludes ALUMINI, collapses repeated publications, and keeps every other session (including the 287.00 Saturday print for the flagger). Output keys match `store/spot.py` SESSION_KEYS + SESSION_VALUES exactly.
- `fetch_daily` asks for `auto_adjust=False, actions=True, repair=False, keepna=False, interval="1d"`, pre-seeds the tz cache, never reads `info`, `dividends`, `splits` or `actions`, drops the index tz without converting. `frame_to_rows` yields bars and actions with keys matching `store/prices.py`, never returns Adj Close, keeps dividends of NaN-Close rows, drops dates after today IST.
- Known dates verified offline from whole real rows: 2019-02-28 = 134.75 MUMBAI, 2019-03-01 = 152.30 THANE, 2021-03-01 = 175.10 RAIPUR, Sunday 2026-11-08 = 330.15 RAIPUR present, 2019-03-04 absent, the 2006-02-01 00:20 IST row dated 2006-02-01 (UTC date 2006-01-31). All expected values matched the real rows; no mismatch to report.

## Files Created/Modified
- `src/mcx_research/loaders/mcx_spot.py` - spot archive parser
- `src/mcx_research/loaders/yahoo.py` - Yahoo wrapper and frame conversion
- `tests/fixtures/mcx_spot/pre2016_trimmed.json` - 22 whole real rows (of 9,121)
- `tests/fixtures/mcx_spot/known_dates_trimmed.json` - 13 whole real rows (of 4,496)
- `tests/fixtures/yahoo/actions_VEDL_NS.csv`, `actions_HINDALCO_NS.csv` - SYNTHETIC action columns over real OHLC lines
- `tests/fixtures/README.md` - provenance entries with sha256 for the four new fixtures (synthetic ones labelled)
- `tests/test_spot_loader.py`, `tests/test_spot_known_dates.py`, `tests/test_yahoo_loader.py` - offline tests

No commits were made (no-commit mode); the files above are uncommitted in the working tree for the orchestrator to group.

## Decisions Made
See frontmatter key-decisions. The fixtures were cut by a throwaway script kept in the scratchpad (outside the repo) from the git-ignored raw spike files, read-only.

## Deviations from Plan

None - plan executed exactly as written. Small notes: the pre-2016 fixture's "ordinary Saturday" is 2010-09-18 (chosen as the middle of 606 Saturday rows); the 2009-12-22 day has two duplicate pairs (00:15 and 11:08), and 2010-09-18 itself holds one duplicate pair, all collapse as designed. The synthetic action CSVs use CRLF to match the real captures they were built from.

## Test results
- `uv run --frozen pytest tests/test_spot_loader.py tests/test_spot_known_dates.py tests/test_source_fixtures.py -q`: 58 passed, 3 skipped
- `uv run --frozen pytest tests/test_yahoo_loader.py tests/test_source_fixtures.py tests/test_no_network.py -q`: passed
- Combined run of all five files: 92 passed, 3 skipped (the 3 skips are pre-existing in test_source_fixtures)
- Full suite not run (other agents' files in flux), per instructions.

## Known Stubs
None.

## Threat Flags
None. T-03-04 (envelope check, price > 0, symbol equality, epoch dating), T-03-05 (tz cache pre-seed, banned accessors proven unused by raising fake) and T-03-06 (SYMBOL_RE before any call) are implemented and tested.

## Self-Check: PASSED
All listed files exist; all plan verify commands pass.
