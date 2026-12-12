---
phase: 01-source-spike-and-local-store
plan: 06
subsystem: data-sources
tags: [spike, mcx, rate-limit, yahoo, rss, google-news, manifest]
requires: [01-01]
provides:
  - RateGuard (persistent per-source throttle, IST-day cap, block cooldown; reusable by Phase 2 loaders)
  - scripts/source_spike.py (throttled per-source capture runner with append-only manifest)
  - Live raw capture of every v1 India-only source under data/raw/spike (git-ignored, main checkout)
affects: [01-08, 01-09, 01-11, phase-02]
actuals:
  tokens: 13100   # chars/4 over the 4 hand-written files (52,280 chars)
  tasks: 3
  commits: 0      # no-commit mode: commits made by orchestrator
plan_head_before: made by orchestrator
plan_head_after: made by orchestrator
commits: made by orchestrator
tech-stack:
  added: []
  patterns: [persistent JSON guard state with temp file + os.replace, fail-closed on unreadable state, raw-bytes-first capture, textual append-only manifest, injected session/guard/clock for offline tests]
key-files:
  created:
    - src/mcx_research/loaders/rate_guard.py
    - tests/test_rate_guard.py
    - scripts/source_spike.py
    - tests/test_source_spike.py
  modified:
    - scripts/README.md
requirements-completed: [DATA-01]
key-decisions:
  - "MCX warm-up is recorded as its own manifest entry (source mcx-warmup, outcome warmup) because mcxdata.get_session() performs it internally and counts against the 12-per-day cap"
  - "mcx-asset --path is repeatable so one warm-up serves several asset fetches (saves MCX budget)"
  - "mcx-bhavcopy-past gets an --endpoint option (root-relative or page-relative) after the first live probe 404'd"
duration: ~40 min (writing + live run)
completed: 2026-12-12
status: complete
---

# Phase 1 Plan 06: Throttled source spike Summary

A tested, persistent rate guard (10 s spacing, 12 MCX requests per IST day, 600 s block cooldown shared across runs) and a per-source spike runner, used to capture every v1 India-only source live: MCX spot, MCX bhavcopy, Yahoo (6 tickers), Google News (3 queries), RBI, SEBI and PIB feeds. `status --require-all` exits 0. The one open point is that the past-date bhavcopy probe hit a 404 at what is probably the wrong URL (see below).

Research tool for personal use, not investment advice.

## What was built

- `src/mcx_research/loaders/rate_guard.py`: `RateGuard`, `GuardRefused`. State in one JSON file shared by guard names; IST-day cap (rolls over at 18:30 UTC); cooldown persisted across runs; unreadable state file refuses everything; atomic temp-file + `os.replace` writes; read-only `next_allowed_at()` (used by `status`).
- `scripts/source_spike.py`: sub-commands `mcx-spot`, `mcx-bhavcopy`, `mcx-asset`, `mcx-bhavcopy-past`, `yahoo`, `gnews`, `rss`, `status`. Single request per call (no library retries), raw bytes saved before parsing, append-only `manifest.json` (existing text is never rewritten), non-MCX 403 is `http_error`, MCX 403/404/HTML-for-JSON is `blocked`, 20 MB cap, 30 s timeout. Importing it opens no socket.
- Tests: `tests/test_rate_guard.py` (8) and `tests/test_source_spike.py` (9), all offline. Full suite: 103 passed.

## Task results

| Task | Result |
|------|--------|
| 1 RateGuard | 8 passed; `Asia/Kolkata` and `os.replace` present |
| 2 Spike runner | 9 passed; `--help` works; all grep criteria >= 1 (`mcx next allowed:`, `rss-extra`, `source_spike.py` in README, `GetDateWiseBhavCopy`, `daily_cap=12`); full suite passes |
| 3 Live capture | All sources captured; `status --require-all` exits 0; manifest is git-ignored (`git check-ignore` ok) and `git status --porcelain` lists nothing under `data/` |

## Status output (final, `status --require-all`, exit 0)

```
gnews ...q=India+aluminium+import+duty...: ok rows=100
gnews ...q=MCX+aluminium...: ok rows=82
gnews ...q=aluminium+price+India...: ok rows=100
mcx-asset .../assets/customjs/data.js: ok          mcx-asset .../assets/js/market-data.js: ok
mcx-bhavcopy: ok rows=17815
mcx-bhavcopy-past: blocked (HTTP 404)
mcx-spot-archive: ok rows=4496    mcx-spot-pre2016: ok rows=9121    mcx-spot-recent: ok rows=30
mcx-warmup: warmup (4 entries)
rss RBI press releases: ok 10   rss RBI notifications: ok 10   rss SEBI: ok 30   rss PIB (reg=3): ok 20
rss-extra PIB ViewRss.aspx listing: empty (HTML page, 0 feed entries)
yahoo INR=X 5974 | HINDALCO.NS 7766 | NATIONALUM.NS 6896 | VEDL.NS 7766 | ^CNXMETAL 3780 | ^NSEI 4719: all ok
status: all required sources captured
```

## MCX requests used per IST day

- 2026-12-12 IST (one session, 17:17 to 17:19 IST): 11 of 12. Warm-ups 4 (one per MCX sub-command run) + mcx-spot 3 + mcx-bhavcopy 1 + mcx-asset 2 + mcx-bhavcopy-past 1 = 11. Only one block (the 404 on the past-date probe, the last request); MCX is in cooldown until 2026-12-12 17:29 IST and the cap leaves 1, so MCX is finished for 2026-12-12. No MCX 403 occurred anywhere, so the earlier web-fetch 403 did not recur via mcx-data's curl_cffi session.

## Past-date bhavcopy result (RESEARCH Open Question 1)

- URL requested: `GET https://www.mcxindia.com/GetDateWiseBhavCopy?InstrumentName=FUTCOM&fromDate=01%2F03%2F2019` (params `InstrumentName=FUTCOM`, `fromDate=01/03/2019`, i.e. dd/mm/yyyy because `convertDateFormat` could not be located).
- Outcome: **blocked** by the runner's rule (HTTP 404). Rows: none. Raw response saved: `mcx_bhavcopy/mcx-bhavcopy-past_20261212T114908_770314.json` (66,750 bytes, actually MCX's own HTML "404" page, content-type text/html, not an Akamai access-denied page).
- Important finding: the saved `data.js` shows the page helper `GetData(MethodName, ...)` builds the URL as `location.origin + location.pathname + MethodName`. On the page `/market-data/bhavcopy` that means the real endpoint is most likely **`/market-data/bhavcopy/GetDateWiseBhavCopy`**, not the root-relative `/GetDateWiseBhavCopy` that the plan (and the plan's interface notes) used. So this 404 most likely says "wrong URL", not "history unavailable". The question is therefore still untested at the right URL.
- `convertDateFormat` is not defined in `BhavCopy.js`'s page-level scripts that were read: it is not in `/assets/customjs/data.js` or `/assets/js/market-data.js` (the 2 asset fetches allowed). Other candidates listed on the bhavcopy page: `/assets/js/global.js`, `/assets/customjs/Developer.js`, `/assets/js/header.js`. The format remains unknown (dd/mm/yyyy is the best guess; the page date input is `type=date` with min 2003-01-01).
- Why not retried: the plan forbids retrying after a block, MCX is in a 600 s cooldown, and 11 of 12 daily requests are used (a new process needs warm-up + request = 2).
- Suggested follow-up (not done, needs a decision, see "Needs the orchestrator"): one more probe on or after 2026-12-13 IST, `mcx-bhavcopy-past --date 2019-03-01 --date-format dd/mm/yyyy` (the script now defaults to the page-relative endpoint).

## Pre-2016 depth probe (RESEARCH Open Question 2)

`GetSpotMarketArchive` Product=ALUMINIUM, 01/01/2005 to 31/12/2015: HTTP 200, **9,121 rows, 2,983 distinct dates, earliest 2005-11-08, latest 2015-12-31, all MUMBAI** (all `ALUMINIUM`). So MCX spot history goes back to 2005-11-08, not 2016. Row density is about 3.1 rows per date (several sessions per day in that era).

## PIB ministry feeds (RESEARCH Open Question 6)

PIB's own listing page `https://www.pib.gov.in/ViewRss.aspx?reg=3&lang=1` (HTTP 200, 131,928 bytes) lists exactly **three** feeds, none per ministry: Press Releases (`ModId=6`), Photos (`ModId=8`), Features (`ModId=18`), all `Lang=1&Regid=3`. The only mentions of Commerce and Finance are footer links to external ministry websites (`commerce.gov.in`, `dea.gov.in`), not feeds; "Mines" does not occur. No ministry feed was invented or fetched, so 0 of the 3 allowed extra requests were used.

| Ministry | URL | Outcome | Entries | Language of first title |
|----------|-----|---------|---------|-------------------------|
| Mines | not listed | n/a | n/a | n/a |
| Commerce and Industry | not listed | n/a | n/a | n/a |
| Finance | not listed | n/a | n/a | n/a |

For reference, the default all-ministry feed `.../RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3` responded ok with 20 entries, English first title ("India's Alang Ship Recycling Yards Move Towards EU-Approved List, a First for non-OECD country"), no item dates (`published_parsed` None), no redirect this time (final URL equals the request).

## Differences from the RESEARCH expectations

- **MCX spot** archive matched exactly: 4,496 rows, 2,795 distinct dates, 2016-01-01 to 2026-12-11, locations MUMBAI/THANE/RAIPUR. `GetSpotMarketPrice` (recent) returns **30 rows for all commodities** (one per commodity/location, including ALUMINIUM and ALUMINI); the library's "1 row" was after filtering to ALUMINIUM.
- **Bhavcopy** matched: 17,815 rows; 12 FUTCOM rows for ALUMINIUM + ALUMINI (6 + 6 contracts).
- **Yahoo**: all six tickers returned rows with **zero NaN Close rows** this time (RESEARCH saw a NaN Close on the latest day for the three NSE stocks; captured after the close). Row counts and first dates match RESEARCH (INR=X 5,974 from 2003-12-01; HINDALCO.NS 7,766 from 1996-01-01; NATIONALUM.NS 6,896 from 1999-04-28; VEDL.NS 7,766 from 1996-01-01; ^CNXMETAL 3,780 from 2011-07-12; ^NSEI 4,719 from 2007-09-17). Zero-volume rows: INR=X 5,974 (all), HINDALCO 120, NATIONALUM 64, VEDL 339, ^CNXMETAL 981, ^NSEI 1,333. INR=X last row 2026-12-12 (a Saturday, as before).
- **Google News**: counts 82 / 100 / 100 as expected; `published_parsed` parses; no 429 at 8 s spacing.
- **RBI/SEBI/PIB**: 10 / 10 / 30 / 20 entries as expected; RBI and SEBI `published_parsed` None, RBI dates have no time zone, SEBI `11 Dec, 2026 +0530`, PIB undated. PIB no longer redirected to the Hindi feed with `reg=3`.

## Deviations from Plan

### Auto-fixed / adapted

**1. [Rule 3 - Blocking] mcx-asset path argument made repeatable**
- **Found during:** Task 3 planning of the MCX budget (each run pays a warm-up).
- **Fix:** `--path` may be given more than once, so one warm-up serves two asset fetches (saved 1 MCX request). Single `--path` still works.
- **Files:** `scripts/source_spike.py`.

**2. [Rule 1 - Bug in plan input] Past-date endpoint URL**
- **Found during:** Task 3 step 7 (live 404) and reading `data.js` afterwards.
- **Issue:** the plan's `GET /GetDateWiseBhavCopy` is probably wrong; MCX's page JS prefixes the page path.
- **Fix:** `mcx-bhavcopy-past` has `--endpoint {/GetDateWiseBhavCopy, /market-data/bhavcopy/GetDateWiseBhavCopy}`, default now the page-relative form. The recorded first attempt keeps the root-relative URL. Not retried (cap and no-retry rule).
- **Files:** `scripts/source_spike.py`.

**3. [Rule 2 - Missing critical] MCX stop rule widened**
- A non-block failure on MCX (timeout, http_error, oversized, parse_error) also stops further MCX requests in that run, and a bhavcopy page without the `#bhavcopy-data` div starts the cooldown like a block (possible challenge page). Not exercised live.

**4. Warm-up manifest entry.** `mcx-warmup` entries (outcome `warmup`, no raw file) were added so the manifest shows the real MCX request count (4 warm-ups). Not in the plan's field list, harmless to later plans.

**5. Git Bash path mangling.** `--path /assets/...` passed from Git Bash was rewritten to `C:/Program Files/Git/assets/...`; the script refused it before any request (the validator worked). Re-run with `MSYS_NO_PATHCONV=1`. Anyone re-running from Git Bash needs the same.

**Total deviations:** 5 (1 blocking, 1 plan-input bug, 1 safety, 2 notes). **Impact:** none on the success criteria; the open point is the untested past-date endpoint.

## Known Stubs

None.

## Threat Flags

None. No new network surface beyond the plan's threat model; requests only go to the planned hosts; `rss --url` and `mcx-asset --path` are allow-listed; raw files read with `python -I`.

## Needs the orchestrator / Ankesh

1. **Past-date bhavcopy is still untested at the likely-correct URL.** Plan 01-09 should record it as "blocked, untested" (not "does not work") unless a follow-up probe is run. Decision for Ankesh: spend 2 MCX requests on 2026-12-13 IST or later to try `/market-data/bhavcopy/GetDateWiseBhavCopy`? If yes, a short follow-up session is needed before 01-09 finalises the line in `docs/sources/mcx_bhavcopy.md`. `status --require-all` already exits 0, so 01-08, 01-09 and 01-11 are not blocked by it.
2. Files to stage (by name): `src/mcx_research/loaders/rate_guard.py`, `tests/test_rate_guard.py`, `scripts/source_spike.py`, `tests/test_source_spike.py`, `scripts/README.md`, and this SUMMARY. Nothing under `data/` is staged (git-ignored).
3. STATE.md, ROADMAP.md and REQUIREMENTS.md were not touched (parallel override).

## Self-Check: PASSED

- Created files exist: rate_guard.py, test_rate_guard.py, source_spike.py, test_source_spike.py (all FOUND); README line present.
- `uv run --frozen pytest -q`: 103 passed. `pytest tests/test_rate_guard.py`: 8 passed; `tests/test_source_spike.py`: 9 passed.
- `status --require-all`: exit 0. `git check-ignore -q data/raw/spike/manifest.json`: ignored. No git writes were made (commits made by orchestrator).
