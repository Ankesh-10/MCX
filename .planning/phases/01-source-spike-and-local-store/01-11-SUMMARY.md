---
phase: 01-source-spike-and-local-store
plan: 11
subsystem: data-sources
tags: [fixtures, yahoo, rss, google-news, rbi, sebi, pib, tests]
requires: [01-06, 01-08]
provides:
  - Six trimmed Yahoo CSV fixtures and five trimmed feed XML fixtures with sha256 provenance
  - Offline tests holding the captured Yahoo and feed behaviour
affects: [01-09, phase-02]
actuals:
  tokens: 4300   # chars/4 over the hand-written test additions (about 17,000 chars); fixtures excluded (trimmed captures)
  tasks: 2
  commits: 0     # no-commit mode: commits made by orchestrator
plan_head_before: made by orchestrator
plan_head_after: made by orchestrator
commits: made by orchestrator
tech-stack:
  added: []
  patterns: [Yahoo fixtures cut by whole lines on bytes, feed fixtures cut by bytes after a whole closing item tag, README provenance per fixture, skip-with-reason instead of invented quirks]
key-files:
  created:
    - tests/fixtures/yahoo/INR_X.csv
    - tests/fixtures/yahoo/HINDALCO_NS.csv
    - tests/fixtures/yahoo/NATIONALUM_NS.csv
    - tests/fixtures/yahoo/VEDL_NS.csv
    - tests/fixtures/yahoo/CNXMETAL.csv
    - tests/fixtures/yahoo/NSEI.csv
    - tests/fixtures/rss/rbi_press.xml
    - tests/fixtures/rss/rbi_notifications.xml
    - tests/fixtures/rss/sebi.xml
    - tests/fixtures/rss/pib.xml
    - tests/fixtures/rss/gnews.xml
  modified:
    - tests/fixtures/README.md
    - tests/test_source_fixtures.py
requirements-completed: [DATA-01]
key-decisions:
  - "NaN Close tests skip with a reason naming the capture rather than inventing a NaN row, and a separate test holds the captured fact that the latest close is a number"
duration: ~15 min
completed: 2026-12-12
status: complete
---

# Phase 1 Plan 11: Yahoo and feed fixtures Summary

Eleven small committed fixtures (six Yahoo CSVs, five feed XMLs, each 0.9 to 18.6 KB) trimmed from plan 01-06's live captures by dropping whole lines or whole items only, each with README provenance (raw_file, sha256, fetched_at_utc), plus 26 new offline tests that hold what the captures showed. Every v1 source now has a fixture (MCX from plan 01-08).

Research tool for personal use, not investment advice.

## What was built

- `tests/fixtures/yahoo/{INR_X,HINDALCO_NS,NATIONALUM_NS,VEDL_NS,CNXMETAL,NSEI}.csv`: header line as captured plus the last 30 data lines; VEDL_NS also holds the six lines from 2026-04-27 to 2026-05-05 (36 data lines). The rule for NaN Close lines matched none (no capture had one). Cut as bytes by whole lines, original line endings kept.
- `tests/fixtures/rss/{rbi_press (3 items), rbi_notifications (2), sebi (3), pib (3), gnews (3)}.xml`: bytes from the start through the closing `</item>` of the last kept item, then the capture's own closing channel and rss tags. Nothing re-serialised (RBI feeds keep their UTF-8 BOM). gnews is the first saved query (`MCX aluminium`).
- `tests/fixtures/README.md`: `## Yahoo` and `## Feeds` sections inserted after the MCX entries (before `## Not created`); MCX entries and the opening rule line untouched. Each entry has fixture sha256, source raw_file, source sha256 (matches the manifest), fetched_at_utc and what was kept.
- `tests/test_source_fixtures.py`: plan 01-08's tests unchanged; new `test_every_fixture_has_provenance`, `test_yahoo_columns` (x6), `test_inr_volume`, `test_nse_nan_close_rows` (x3, skipped), `test_nse_latest_close_is_a_number_in_the_capture` (x3), `test_vedl_step`, `test_feed_item_counts` (x5), `test_rbi_sebi_dates` (x3), `test_rbi_sebi_date_shapes`, `test_pib_undated`, `test_gnews_titles`.
- The trimming script was a throw-away kept in the session scratchpad, outside the repository. Raw files were read with `python -I`. No network request was made.

## Task results

| Task | Result |
|------|--------|
| 1 Yahoo fixtures | 6 CSV files; all Yahoo tests pass; `find tests/fixtures -type f -size +50k` prints nothing |
| 2 Feed fixtures | 5 XML files; feed tests pass; `tests/test_source_fixtures.py`: 35 passed, 3 skipped; full suite `uv run --frozen pytest -q`: 144 passed, 3 skipped |

## Differences between the captures and the RESEARCH expectations

Tests assert the captured behaviour in each case.

1. **No NaN Close rows in any Yahoo capture.** RESEARCH saw a NaN Close on the latest day for the three NSE stocks; these captures (taken after the NSE close) have none in the full history. The latest close for HINDALCO.NS, NATIONALUM.NS and VEDL.NS is dated 2026-12-11 and is a number. Data note for 01-09: the NaN-Close hazard is real only for captures taken during or before the session; the loader still needs to handle it.
2. **VEDL.NS step on 2026-04-30 is present and large**: Close 773.60 on 2026-04-29 to 271.55 on 2026-04-30 (a fall of about 65%). Adj Close (with `auto_adjust=False`) does not smooth it either (758.51 to 266.25), so the step is a price discontinuity, not a data error, and it is visible in both columns. 2026-05-01 has no row (holiday).
3. **INR=X Volume is 0 on every row** (all 5,974 in the full capture), and the last row is dated 2026-12-12, a Saturday, so Yahoo dates rows on weekends for FX.
4. **PIB items have only `title` and `link`**: no date of any kind (`published`, `updated`, `published_parsed` all absent), as expected.
5. **RBI and SEBI `published_parsed` is None**, as expected; the raw strings are `Fri, 11 Dec 2026 19:10:00` (no time zone) for RBI and `11 Dec, 2026 +0530` for SEBI. The SEBI feed also has a channel-level `pubDate` and `lastBuildDate`; only the item dates are in the fixture tests.
6. **Google News**: `published_parsed` parses (GMT), every title ends with ` - <outlet>` where the outlet equals `source.title`, and `source` is a dict with `href` and `title`.
7. **Feed counts kept**: 3, 2, 3, 3, 3 of 10, 10, 30, 20, 82 items; no capture had fewer items than asked for.

## Skipped fixture assertions

Three, all `test_nse_nan_close_rows` (HINDALCO_NS, NATIONALUM_NS, VEDL_NS), each with a reason naming its raw file (for example "capture yahoo/VEDL-NS_20261212T114653_72aabe.csv had no NaN Close row (captured after the NSE close)"). No NaN row was invented. The captured fact is held by `test_nse_latest_close_is_a_number_in_the_capture` instead.

## Deviations from Plan

None - plan executed exactly as written. Notes (not deviations):
- Added a few tests beyond the plan list: `test_nse_latest_close_is_a_number_in_the_capture`, `test_rbi_sebi_date_shapes`, and extra assertions inside `test_yahoo_columns` and `test_inr_volume` (Saturday row, step size, Adj Close).
- The new `test_every_fixture_has_provenance` overlaps plan 01-08's `test_every_fixture_has_a_readme_entry_with_matching_sha256` (which also checks each sha256 matches); both are kept.
- Per the orchestrator's instruction, STATE.md, ROADMAP.md, REQUIREMENTS.md and state.json were not touched, no git writes were made, and `events_seed.csv` and `test_seed_file.py` were not touched.

## Known Stubs

None.

## Threat Flags

None. No network surface; feeds parsed only with `feedparser.parse` from local bytes, Yahoo CSV only with pandas `read_csv`; text inside headlines was treated as data (T-01-26, T-01-27).

## Files to stage

`tests/fixtures/yahoo/*.csv` (6), `tests/fixtures/rss/*.xml` (5), `tests/fixtures/README.md`, `tests/test_source_fixtures.py`, and this SUMMARY. Nothing under `data/` is staged.

## Self-Check: PASSED

- All 11 fixtures exist and show as untracked and not git-ignored; none exceeds 50 KB.
- `uv run --frozen pytest -q`: 144 passed, 3 skipped (offline). `tests/test_source_fixtures.py`: 35 passed, 3 skipped.
- Acceptance counts: 6 yahoo CSVs, 5 rss XMLs; every skip reason names its capture.
- Commit hashes: none (commits made by orchestrator).
