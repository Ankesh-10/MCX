---
phase: 01-source-spike-and-local-store
plan: 08
subsystem: data-sources
tags: [mcx, fixtures, quirks, timezone, bhavcopy, tests]
requires: [01-06]
provides:
  - mcx_quirks helpers (IST date from epoch ms and from library UTC text, MM/DD/YYYY bhavcopy dates, padded symbols, ALUMINIUM vs ALUMINI, traded-row test, location switches), reusable by Phase 2 loaders
  - Trimmed committed MCX fixtures (spot archive, spot recent, bhavcopy) with provenance README
  - Offline tests holding the captured MCX behaviour
affects: [01-09, 01-11, phase-02]
actuals:
  tokens: 4500   # chars/4 over the 4 hand-written files (17,941 chars); fixtures excluded (trimmed captures)
  tasks: 2
  commits: 0     # no-commit mode: commits made by orchestrator
plan_head_before: made by orchestrator
plan_head_after: made by orchestrator
commits: made by orchestrator
tech-stack:
  added: []
  patterns: [pure helper module with no I/O, fixtures trimmed by dropping whole rows only, README provenance with sha256 checked by a test, tests assert observed behaviour]
key-files:
  created:
    - src/mcx_research/loaders/mcx_quirks.py
    - tests/test_mcx_quirks.py
    - tests/test_source_fixtures.py
    - tests/fixtures/README.md
    - tests/fixtures/mcx_spot/archive_trimmed.json
    - tests/fixtures/mcx_spot/recent.json
    - tests/fixtures/mcx_bhavcopy/today_aluminium.json
  modified: []
requirements-completed: [DATA-01]
key-decisions:
  - "Fixture README lists the fixture sha256 and the source sha256; a test checks that every fixture file has a README entry with its sha256 and is at most 50 KB (plan 01-11 must add its entries or that test fails)"
  - "past_date.json is not created; a test documents its absence"
duration: ~15 min
completed: 2026-12-12
status: complete
---

# Phase 1 Plan 08: MCX quirk helpers and MCX fixtures Summary

Pure, tested helpers for the MCX date, symbol and traded-row quirks (UTC instant to IST date, month-first bhavcopy dates, padded symbols, ALUMINIUM vs ALUMINI, zero-volume far months, location switches), plus three trimmed live-capture fixtures with sha256 provenance and 12 offline tests that hold what the captures showed.

Research tool for personal use, not investment advice.

## What was built

- `src/mcx_research/loaders/mcx_quirks.py`: `IST`, `ist_date_from_epoch_ms`, `ist_date_from_mcx_utc`, `parse_bhavcopy_date`, `clean_symbol`, `is_aluminium`, `is_traded`, `location_changes`. No network, no database.
- `tests/test_mcx_quirks.py`: 6 tests, written first (RED: module missing) then GREEN.
- `tests/fixtures/`: `mcx_spot/archive_trimmed.json` (31 of 4,496 rows, 9.6 KB), `mcx_spot/recent.json` (full 30-row response, 10.1 KB), `mcx_bhavcopy/today_aluminium.json` (12 ALUMINIUM/ALUMINI rows + 3 CARDAMOM rows, 6.2 KB), and `README.md` with provenance.
- `tests/test_source_fixtures.py`: 12 tests reading only `tests/fixtures/`.
- Fixtures were produced by a throw-away script kept outside the repository (scratchpad), which dropped whole rows only. Raw files were read with `python -I`.

## Task results

| Task | Result |
|------|--------|
| 1 mcx_quirks | `pytest tests/test_mcx_quirks.py -q`: 6 passed; `Asia/Kolkata` count 2, `%m/%d/%Y` count 1 |
| 2 fixtures | `pytest tests/test_source_fixtures.py -q`: 12 passed; `find tests/fixtures -type f -size +50k` prints nothing; no `pytest.skip` used; fixtures show as untracked and not git-ignored; full suite 121 passed offline; nothing under `data/` touched |

## Differences between the MCX captures and the RESEARCH expectations

Tests assert the captured behaviour in each case.

1. **Spot archive has several rows per date**, one per session (2 per date is typical, up to 6 on a date in the full capture; 4,496 rows over 2,795 dates). Rows are newest first. Phase 2 must reduce to one value per date by an explicit rule (not decided here).
2. **Spot "recent" response is a nested envelope** (`Data.Data` rows plus `Data.Summary`) holding all 30 commodity/location rows, including both ALUMINIUM and ALUMINI at RAIPUR; the library's single row came from filtering.
3. **Weekend-dated spot rows exist**: 6 in the full archive (for example 08 Nov 2026, a Sunday, RAIPUR, 16:00). Kept as the weekend-row sample.
4. **FormattedDate agrees with the IST date for every kept row** (31 of 31; 0 mismatches over all 4,496 rows in the full capture). The research concern about UTC vs IST dates did not produce a mismatch in this capture. The conversion is still needed in principle: IST evening sessions (for example 19:34 IST) fall on the same UTC date, but a 00:00 to 05:30 IST time would not.
5. **Spot rows have exactly one price field** (`todaysSpotPrice`, float) and a `change`/`_changeSign` pair; no open, high, low or close. Unit is `1 KGS` for every row.
6. **Location switches match**: 2019-03-01 MUMBAI to THANE, 2021-03-01 THANE to RAIPUR. The 2019-03-04 date has no rows in the capture (a market holiday, not a gap in the fixture).
7. **Bhavcopy `Volume` is an integer** in the capture, not a string; `is_traded` still accepts text. `VolumeInThousands` is text such as `"3519.000 KGS  "`.
8. **Bhavcopy dates** are MM/DD/YYYY as expected (`12/11/2026` is 2026-12-11), all 17,815 rows have the same date; `DateDisplay` carries `11 Dec 2026`.
9. **Bhavcopy symbols are right-padded** to a fixed width (`ALUMINIUM    `, `ALUMINI      `) as expected. Far months (31MAR2027, 30JUN2027, 30SEP2027) have zero volume, zero open/high/low and Close equal to PreviousClose, for both contracts.

## Past-date bhavcopy fixture (not created)

`tests/fixtures/mcx_bhavcopy/past_date.json` was not created. Plan 01-06's probe (`mcx-bhavcopy-past`, 2026-12-12T11:49:08Z) got MCX's own HTML 404 page (66,750 bytes), probably because the root-relative URL is wrong (the page JS prefixes the page path, so the likely endpoint is `/market-data/bhavcopy/GetDateWiseBhavCopy`). There were no rows to trim. No network request was made in this plan (MCX cooldown and daily cap). Plan 01-09 should record past-date bhavcopy as "untested, probably wrong URL", not "unavailable". README and a test document the absence.

## Skipped fixture assertions

None. No `pytest.skip` is used. The only absent item is the past-date fixture above.

## Deviations from Plan

None - plan executed exactly as written. Notes (not deviations):
- Added two tests beyond the plan list: a provenance test (every fixture has a README entry, matching sha256, at most 50 KB) and a test that `past_date.json` is absent.
- "First 5 rows of 2016" was read as the 5 earliest rows by date (01 to 04 Jan 2016); the archive is newest first, so "latest 5" is the first 5 in file order.
- The bhavcopy manifest `raw_file` is the HTML page; the README records both the HTML sha256 (from the manifest) and the sha256 of the extracted JSON that was trimmed.
- Per the orchestrator's instruction, STATE.md, ROADMAP.md, REQUIREMENTS.md and state.json were not touched, and no git writes were made.

## Known Stubs

None.

## Threat Flags

None. No network surface; raw files were read with `python -I` and parsed with `json` only (T-01-20).

## Files to stage

`src/mcx_research/loaders/mcx_quirks.py`, `tests/test_mcx_quirks.py`, `tests/test_source_fixtures.py`, `tests/fixtures/README.md`, `tests/fixtures/mcx_spot/archive_trimmed.json`, `tests/fixtures/mcx_spot/recent.json`, `tests/fixtures/mcx_bhavcopy/today_aluminium.json`, and this SUMMARY.

## Self-Check: PASSED

- All created files exist (git shows them untracked, not ignored).
- `uv run --frozen pytest -q`: 121 passed; `tests/test_mcx_quirks.py`: 6 passed; `tests/test_source_fixtures.py`: 12 passed.
- `find tests/fixtures -type f -size +50k`: empty.
- Commit hashes: none (commits made by orchestrator).
