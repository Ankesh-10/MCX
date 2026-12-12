---
phase: 01-source-spike-and-local-store
plan: 09
subsystem: data-sources
tags: [docs, data-notes, mcx, yahoo, rss, tests]
requires: [01-06, 01-07, 01-08, 01-11]
provides:
  - docs/sources/ with seven per-source data notes and an index README
  - tests/test_source_notes.py completeness check for every note
  - loaders package docstring listing the India-only v1 sources
affects: [phase-02]
actuals:
  tokens: 14100   # chars/4 over the 10 hand-written files (56,569 chars)
  tasks: 3
  commits: 0      # no-commit mode: commits made by orchestrator
plan_head_before: made by orchestrator
plan_head_after: made by orchestrator
commits: made by orchestrator
tech-stack:
  added: []
  patterns: [one note per source with identical seven sections, every fact cited to the capture or marked as unconfirmed research, completeness test over the notes]
key-files:
  created:
    - docs/sources/README.md
    - docs/sources/mcx_spot.md
    - docs/sources/mcx_bhavcopy.md
    - docs/sources/yahoo.md
    - docs/sources/google_news.md
    - docs/sources/rbi_rss.md
    - docs/sources/pib_rss.md
    - docs/sources/sebi_rss.md
    - tests/test_source_notes.py
  modified:
    - src/mcx_research/loaders/__init__.py
requirements-completed: [DATA-01]
key-decisions:
  - "Past-date MCX bhavcopy is recorded as 'untested at the likely-correct URL', not as 'does not work' or 'unavailable'; a retry needs Ankesh's go-ahead"
  - "PIB v1 source is the English all-ministry feed; the 01-06 probe found no Mines, Commerce and Industry or Finance feed listed"
duration: ~35 min
completed: 2026-12-12
status: complete
---

# Phase 1 Plan 09: Source data notes Summary

Seven data notes (MCX spot, MCX bhavcopy, Yahoo, Google News, RBI, PIB, SEBI) plus an index README, each with Columns, Units, Earliest date, Rows per day, Quirks, How to refetch and Raw sample, built from the 2026-12-12 live capture, the 01-06/01-08/01-11 summaries and the committed fixtures, and a 7-test completeness check.

Research tool for personal use, not investment advice.

## What was built

- `docs/sources/*.md`: the notes. Each carries the framing line, a "Captured:" line with `fetched_at_utc` from the manifest, the seven sections in order, and a Raw sample naming the committed fixture and the git-ignored raw file, with sha256 for both. Facts were checked against the raw captures with `python -I` (spot rows per date by era, weekend dates, location steps, sign-flag agreement, UTC/IST conversion over all 4,496 rows, bhavcopy columns and lot evidence, Yahoo weekend rows and Adj Close share, feed dates and counts).
- `tests/test_source_notes.py`: 7 tests, no network.
- `src/mcx_research/loaders/__init__.py`: docstring now lists mcx, yahoo, news, events and the helpers rate_guard and mcx_quirks; the FRED mention is gone.

## Task results

| Task | Result |
|------|--------|
| 1 test file | 7 tests collected. RED before any note existed: 4 failed (every_source_has_a_note, mcx_spot_facts, mcx_bhavcopy_facts, readme_records_policies) and 3 loop tests passed vacuously over zero notes |
| 2 MCX notes, README, docstring | selected tests pass; `grep -c '^Past-date bhavcopy:'` = 1; `grep -ci fred loaders/__init__.py` = 0 |
| 3 remaining notes | `tests/test_source_notes.py`: 7 passed; `grep -c '^PIB feed decision:'` = 1; full suite `uv run --frozen pytest -q`: 151 passed, 3 skipped (the 3 skips are plan 01-11's NaN-Close tests) |

## Stated answers (success criteria)

- **Past-date bhavcopy:** "untested" at the likely-correct URL. The probe hit `/GetDateWiseBhavCopy` and got MCX's own HTML 404; `data.js` builds URLs as `location.origin + location.pathname + MethodName`, so the likely endpoint is `/market-data/bhavcopy/GetDateWiseBhavCopy`. A retry (2 MCX requests, on or after 2026-12-13 IST) needs Ankesh's go-ahead, not given. The notes never say "does not work" or "unavailable".
- **ALUMINIUM vs ALUMINI:** ALUMINIUM is the standard contract, ALUMINI the mini; lot evidence from `Volume` against `VolumeInThousands` (factor 5 against factor 1), derived from observed values, not an MCX specification.
- **Spot:** one price per row (`todaysSpotPrice`), not OHLC; time field is a UTC instant; location steps MUMBAI to THANE on 2019-03-01 (+13.02%) and THANE to RAIPUR on 2021-03-01 (-5.02%); earliest row 2005-11-08.
- **PIB:** the decision line cites the 01-06 probe for Mines, Commerce and Industry and Finance: all "not listed".
- **MCX website 403:** both MCX notes and the README record that the MCX website pages returned 403 to a web tool in the plan 01-03 research while the `mcx-data` endpoints answered within the guard. (Plan 01-02's summary shows a 403 from indiabudget.gov.in, not from MCX, so the MCX 403 is cited to 01-03 only.)

## Facts marked "(research, not re-observed)"

MCX spot (`mcx_spot.md`):
- the `mcx-data` library renames the raw fields to `Commodity, Unit, Location, Spot Price (Rs.), Up/Down, Date` and drops `FormattedDate` and `FormattedTime`
- the library renders the `Date` column as UTC wall-clock text

MCX bhavcopy (`mcx_bhavcopy.md`):
- `mcx-data` 1.2.0 has no date parameter
- the library drops `sLTT` and `DateDisplay`
- prices are Rupees per kg (read from the size of the numbers; the response has no unit)
- `BhavCopy.js` content: the date picker minimum of 2003-01-01, the method `GetDateWiseBhavCopy` with `InstrumentName` and `fromDate`, and the commodity-wise range method `GetCommoditywiseBhavCopy`
- (not marked research, but derived rather than read from MCX: the lot sizes of 5 t and 1 t, the near-month rule, and `Value` in Rupees lakh)

Yahoo (`yahoo.md`):
- `Ticker.info` and `Tickers.calendar` risk spam-blocking (yfinance 1.8.0 release notes)
- FX trades on weekdays when India is closed
- 2,694 of 2,795 MCX spot dates coincide with `^NSEI` dates since 2016

Google News (`google_news.md`):
- the link for the same story differs between queries
- HTTP 429 on the fifth request in quick succession

RBI (`rbi_rss.md`):
- the `www.` press-release URL also works
- `https://www.rbi.org.in/Scripts/Rss.aspx` is an HTML page, not a feed
- the feed's dates are Indian time (an assumption: the feed has no zone)

SEBI (`sebi_rss.md`):
- `http://` timed out (https only)

PIB (`pib_rss.md`):
- the URL PIB itself lists redirects twice to a Hindi feed (`Lang=2&Regid=3&reg=48`)
- `Regid=0`, `1` and `2` return empty feeds
- ModId 8 and 18 are different modules, only ModId 6 is press releases
- the release page shows `Posted On: ...` with the true date

## Deviations from Plan

None - plan executed as written. Notes (not deviations):
- Per the orchestrator's instruction (no-commit mode), no git writes were made, the RED step was recorded by running the tests rather than by a commit, and STATE.md, ROADMAP.md, REQUIREMENTS.md and state.json were not touched. `events_seed.csv`, `test_seed_file.py` and `events.py` were not touched either.
- No network request was made. Raw files were read with `python -I` (T-01-23).
- Where the capture differs from RESEARCH it is stated in each note's Quirks: spot duplicate pairs are 100, nearly all in 2016 (the research said 2016 to 2018); Yahoo has no NaN Close rows this time and the three NSE stocks have three weekend rows since 2016 (the research said one); PIB did not redirect with `&reg=3`; the RBI press-release feed moved on to 11 December items.
- The README says `Raw retention (N4)` as a recommendation only, as the plan asks; whether Phase 2 keeps the daily bhavcopy raw file stays Ankesh's call.

## Known Stubs

None.

## Threat Flags

None. No new network surface; only data notes, a test and a docstring.

## Needs the orchestrator / Ankesh

1. **Past-date bhavcopy follow-up:** the line in `docs/sources/mcx_bhavcopy.md` stays "untested" until Ankesh allows one more MCX probe (command in the note). If he allows it, the line and the Earliest date and Quirks text must be updated afterwards.
2. Files to stage: `docs/sources/README.md`, `docs/sources/mcx_spot.md`, `docs/sources/mcx_bhavcopy.md`, `docs/sources/yahoo.md`, `docs/sources/google_news.md`, `docs/sources/rbi_rss.md`, `docs/sources/pib_rss.md`, `docs/sources/sebi_rss.md`, `tests/test_source_notes.py`, `src/mcx_research/loaders/__init__.py`, and this SUMMARY. Nothing under `data/` is staged.

## Self-Check: PASSED

- All 9 created files and the modified docstring exist (`git status` shows `docs/sources/` and `tests/test_source_notes.py` untracked and `loaders/__init__.py` modified; nothing else changed).
- `uv run --frozen pytest tests/test_source_notes.py -q`: 7 passed. `uv run --frozen pytest -q`: 151 passed, 3 skipped.
- Commit hashes: none (commits made by orchestrator).
