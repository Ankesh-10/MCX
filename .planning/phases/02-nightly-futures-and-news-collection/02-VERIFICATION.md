---
phase: 02-nightly-futures-and-news-collection
verified: 2026-12-15T18:30:00Z
status: human_needed
score: 4/4 must-haves verified (SC2 verified in code and tests, live scheduler run is a manual check)
covered_files:
  - ".planning/phases/02-nightly-futures-and-news-collection/02-01-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-01-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-02-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-02-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-03-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-03-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-04-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-04-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-05-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-05-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-06-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-06-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-07-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-07-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-08-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-08-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-09-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-09-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-10-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-10-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-11-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-11-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-12-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-12-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-13-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-13-SUMMARY.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-14-PLAN.md"
  - ".planning/phases/02-nightly-futures-and-news-collection/02-14-SUMMARY.md"
  - "config/watchlist.toml"
  - "register_task.bat"
  - "scripts/register_nightly_task.ps1"
  - "src/mcx_research/pipeline/bhavcopy.py"
  - "src/mcx_research/pipeline/feeds.py"
  - "src/mcx_research/pipeline/news.py"
  - "src/mcx_research/pipeline/update.py"
  - "src/mcx_research/store/announcements.py"
  - "src/mcx_research/store/futures.py"
  - "src/mcx_research/store/migrations/004_pipeline_core.sql"
  - "src/mcx_research/store/migrations/005_mcx_futures.sql"
  - "src/mcx_research/store/migrations/006_news.sql"
  - "src/mcx_research/store/news.py"
  - "src/mcx_research/store/watchlist.py"
  - "update.bat"
covered_digest: "v4:sha256:03e71dfabd9f3c0f2f9fd448698baceaefd7538e7bd0128f478acb9af797b56b"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "Double-click register_task.bat in the main folder (register_task.bat -DryRun shows the plan first)."
    expected: "It prints 'Registered the task MCX Research nightly update' with a NextRunTime at 08:00, 14:00 or 20:30 and State Ready."
    why_human: "Needs the real Windows Task Scheduler. Read-only check on 2026-12-15: Get-ScheduledTask finds no task of that name, so it is not registered yet (expected, not a failure)."
  - test: "In PowerShell run Start-ScheduledTask -TaskName 'MCX Research nightly update', wait a minute, then Get-ScheduledTask -TaskName 'MCX Research nightly update' | Get-ScheduledTaskInfo."
    expected: "LastTaskResult is 0, 1 or 3; logs\\update.log has a new 'update start ... started_by=scheduler' line and its matching 'update end' line."
    why_human: "Proves the task really launches update.bat under the scheduler (working directory, cmd quoting, no prompt). The script is statically tested only."
  - test: "The next morning (about 08:00 IST, with the PC on and Ankesh signed in), read logs\\update.log and the fetch log."
    expected: "A run with started_by=scheduler that nobody started; its bhavcopy line shows the previous session's date or snapshot_stored; new headlines and announcements are in the database."
    why_human: "Success criterion 2 (unattended nightly run, new rows by the next morning) can only be observed over real time. If 08:00 still shows an older date on several mornings, re-register with register_task.bat -Times 09:00,14:00,20:30 (RESEARCH assumption A1)."
  - test: "Optional: put the PC to sleep through one start time (or switch it off), then wake it / sign in."
    expected: "The task runs as soon as it can after the missed time (StartWhenAvailable), waits for the network (up to 300 s), and the run appears in logs\\update.log."
    why_human: "The 'catches up after a missed start' half of criterion 2 depends on Windows scheduler behaviour that cannot be exercised offline."
---

# Phase 02: Nightly Futures and News Collection Verification Report

**Phase Goal:** MCX futures bhavcopy data and Indian news and official announcements, the history that cannot be backfilled, start building up every night through the single update pipeline, with no one running it
**Verified:** 2026-12-15
**Status:** human_needed
**Re-verification:** No, initial verification

## Goal Achievement

The pipeline half of the goal is achieved and proved on real data: two real `update.bat` runs filled the database with bhavcopy, headlines and announcements, and the second run added nothing. The "with no one running it" half needs the Windows scheduler, which Ankesh has not registered yet. That is the only open item, and it is a manual check, not a gap.

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `update.bat` adds that day's MCX aluminium bhavcopy (raw rows for every aluminium contract, plus near-month close and open interest), new Google News headlines for the Indian searches, and new RBI, PIB and SEBI announcements | VERIFIED | `update.bat` runs `.venv\Scripts\python.exe -X utf8 -m mcx_research.pipeline.update` and passes the exit code through; `STEPS` in `pipeline/update.py` = bhavcopy, feeds, google_news. Read-only query of `data/mcx_research.db` (user_version 6, integrity ok): `mcx_futures_contracts` 805 rows over 5 dates, 805 distinct (trade_date, symbol, expiry) keys; `ALUMINIUM` has six contract rows for 2026-12-14 (expiries 2026-12-31 to 2027-09-30, untraded far ones kept with `traded=0`), `ALUMINI` kept separate. `v_mcx_near_month` gives ALUMINIUM close/OI for 2026-12-08..14 (2026-12-14: close 293.15, OI 3999, expiry 2026-12-31). `news_headlines` 252 rows (5 searches), `announcements` RBI 20 + SEBI 30 + PIB 20. Gzipped raw archive of the page and the four past-date answers is in `data/raw/mcx_bhavcopy/2026-12/`. |
| 2 | With `update.bat` registered in Task Scheduler, the update runs every night without the app open and catches up after a missed start; new rows are in the database the next morning | PRESENT, LIVE PROOF PENDING (human_needed) | `scripts/register_nightly_task.ps1` (+ `register_task.bat`): daily triggers 08:00, 14:00, 20:30 plus at sign-in, `-StartWhenAvailable` (catch-up after a missed start), `-RunOnlyIfNetworkAvailable`, `-MultipleInstances IgnoreNew`, 1 h limit, no stored password, runs `update.bat --started-by scheduler`. `tests/test_register_task_script.py` (6 tests) checks the flags, the D-09 times, no credentials, ASCII and that the script parses; all pass. The run itself never prompts, waits up to 300 s for the network (`wait_for_network`, tested), and skips MCX once the session is stored. Not done: the task is not registered (`Get-ScheduledTask` returns nothing) and no scheduler-started run has happened. Registration and the 08:00 run are Ankesh's end-of-phase checks, so this is routed to human verification, not marked failed. |
| 3 | When one source errors, returns nothing, or returns an HTML error page, the other sources still update and the failure and reason are recorded in the fetch log | VERIFIED (offline) | Every step runs in its own try/except in `run_update`; a crash becomes a `step_crashed` fetch_log row; each feed item and each search is isolated; MCX failures set `ctx.mcx_stopped` only for MCX. `tests/test_update_isolation.py::test_isolation_matrix` is a 5 sources x 5 failure shapes matrix (error, empty, HTML page, and so on), `test_all_sources_fail`, `test_skipped_is_not_failure`, `test_offline_run_fails_cleanly` all pass (full suite 479 passed, 3 skipped, run by this verifier). Reason codes seen in code: `http_NNN`, `html_instead_of_page`, `no_bhavcopy_div`, `zero_entries`, `not_english`, `no_network`. `fetch_log` table (migration 004) has `status`, `reason`, `message`, `http_status` per source. Live note: no source failed in the two real runs (23 ok, 1 skipped), so the failure path is proved offline only. |
| 4 | Running the update twice, or two overlapping runs, creates no duplicate headlines or contract rows and corrupts nothing; a story found by two searches is stored once, with both published time and first-fetched time | VERIFIED | Live: run 2 logged `skipped / snapshot_stored` for MCX, every other source `ok` with 0 new rows; contracts still 805 = 805 distinct keys; headlines 252 = 252 distinct `story_key`. Run 2 made zero MCX requests (guard count stayed 8, per 02-14 SUMMARY). Database enforces it: `PRIMARY KEY (trade_date, symbol, expiry_date)`, `story_key UNIQUE`, `announcements.link_key UNIQUE`, `ON CONFLICT DO NOTHING` inserts, `data/update.lock` run lock (second run exits 3). Tests pass: `test_update_concurrency.py::test_double_run_adds_nothing`, `test_overlap_meets_the_lock`, `test_overlap_without_lock_no_duplicates`, `test_same_story_two_searches_once_end_to_end`. Two-search story: 18 headlines in the real database have 2 or more hit rows, e.g. "India: Domestic P1020 aluminium prices decline 2% w-o-w..." is one row with `published_at` 2026-12-11T18:31:57Z, `first_fetched_at` 2026-12-15T17:54:22Z and hits from "MCX aluminium" and "aluminium price India". All 252 rows carry both times. |

**Score:** 4/4 truths verified in code and tests; truth 2's live scheduler proof is the human item below (0 behavior-unverified truths by the Step 3 definition, because the scheduler behaviour is outside the code under test).

### Decisions D-01 to D-10 (02-CONTEXT)

| Decision | Status | Evidence |
|----------|--------|----------|
| D-01/D-08 one past-date retry, outcome recorded | VERIFIED | `docs/sources/mcx_bhavcopy.md` line 9 and "Retry result": works for 2026-11-30, HTTP 200 JSON; UAT item 2 of `01-UAT.md` closed by 02-01. Fixture `tests/fixtures/mcx_bhavcopy/past_date.json` exists. |
| D-02/D-03 catch-up built because retry worked; 30-day window, a few per night | VERIFIED | `run_catchup` in `pipeline/bhavcopy.py`: window 30 days, max 4 per run, 2 requests reserved, newest first, stops on any block; four real days (2026-12-08 to 11) stored by run 1. |
| D-04 all FUTCOM rows, symbols exact, near-month rule | VERIFIED | 161 rows a day; `v_mcx_near_month` uses volume > 0, open interest > 0, expiry >= trade date, nearest expiry. ALUMINIUM and ALUMINI are separate symbols. |
| D-05 raw gzipped bhavcopy kept, saved before parsing | VERIFIED | `save_gz` called before `parse_page`; five `.gz` files exist; ledger rows carry `raw_file` and `raw_sha256`. |
| D-06 TOML seed + database truth, insert-only | VERIFIED | `watchlist_items` has 14 rows, all `origin=seed`; `sync_seed` uses `ON CONFLICT DO NOTHING`; run 2 synced 0 new. Pipeline reads `enabled_items` from the database. |
| D-07 review warnings fixed first | VERIFIED | `01-REVIEW-DISPOSITION.md`: WR-01, 02, 03, 06, 09, 10 and IN-01, IN-05 marked fixed with plan and test names; WR-04/05/07/08 left open as decided. |
| D-09 schedule 08:00, 14:00, 20:30, log-on | VERIFIED in script | `register_nightly_task.ps1` defaults; `test_default_times_are_d09`. |
| D-10 no-delete guard triggers on new tables | VERIFIED | Triggers present in the database: `announcements_no_delete`, `watchlist_items_no_delete`, `mcx_futures_contracts_no_delete`, `mcx_bhavcopy_days_no_delete`, `news_headlines_no_delete`, `news_headline_hits_no_delete` (plus identity guard on watchlist). |

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `update.bat` | venv python, no prompt, exit code passed through | VERIFIED | Exits 2 with a log line if `.venv` is missing; no `pause`; no PyPI sync. |
| `register_task.bat`, `scripts/register_nightly_task.ps1` | Registration, dry run, remove | VERIFIED (not yet run for real) | Substantive (about 100 lines), tested statically. |
| `src/mcx_research/pipeline/update.py` | Run lock, isolation, exit codes, network wait | VERIFIED | Wired to `update.bat` via `-m`. |
| `pipeline/bhavcopy.py`, `loaders/mcx_bhavcopy.py`, `store/futures.py` | Page and past-date steps, validation gate, ledger, near-month view | VERIFIED | Live data flows (805 rows). |
| `pipeline/news.py`, `loaders/google_news.py`, `store/news.py` | Five searches, dedupe, hits | VERIFIED | Live data flows (252 headlines, 272 hits). |
| `pipeline/feeds.py`, `loaders/rss_feeds.py`, `store/announcements.py` | RBI x2, SEBI, PIB | VERIFIED | Live data flows (70 announcements). |
| Migrations 004, 005, 006 | Additive schema with guards | VERIFIED | Applied; database at user_version 6; backup `data/backups/mcx_research_pre_phase2_20261215.db` exists. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `update.bat` | `pipeline.update.main` | `python -m mcx_research.pipeline.update %*` | WIRED | Proven by the real runs in `logs/update.log`. |
| `run_update` | the three steps | `STEPS` list, each in try/except | WIRED | Run 1 logged 14 results. |
| MCX steps | `RateGuard` | `mcx.acquire` before every request, `record_block` on failure | WIRED | Guard count went 2 to 8 in run 1, unchanged in run 2. |
| watchlist table | steps | `enabled_items(conn, kind, source)` | WIRED | Instrument, searches and feeds all read from the database. |
| Task Scheduler | `update.bat` | `cmd.exe /c ""...update.bat" --started-by scheduler"` | NOT YET EXERCISED | Human item 1 and 2. |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Produces Real Data | Status |
|----------|------|--------|--------------------|--------|
| `mcx_futures_contracts` | 161 contract rows a day | live MCX page and date-wise JSON | Yes, five real sessions, prices consistent between sessions (previous close of one day equals close of the day before) | FLOWING |
| `news_headlines` / hits | headlines | Google News RSS, 5 searches | Yes, 252 real rows, dates 2026-12-08 to 2026-12-15 | FLOWING |
| `announcements` | RBI, SEBI, PIB | official RSS | Yes, 70 rows; PIB has `published_date` NULL by design (feed has no dates, `first_seen_at` kept) | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full offline suite | `uv run --frozen pytest -q` | 479 passed, 3 skipped, 145 s | PASS |
| Database health | read-only `?mode=ro`: user_version, integrity_check | 6, ok | PASS |
| No duplicate contract keys | count vs count distinct | 805 / 805 | PASS |
| No duplicate headlines | count vs count distinct story_key | 252 / 252 | PASS |
| fetch_log outcomes | group by status, reason | ok 23, skipped (snapshot_stored) 1, no errors | PASS |
| Task registered | `Get-ScheduledTask` (read-only) | not found | EXPECTED (human item) |

Not run, by rule: `update.bat`, any network request.

### Probe Execution

Step 7c: SKIPPED. The phase declares no `probe-*.sh` scripts.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| DATA-03 | 02-01, 02-09, 02-10, 02-12 | Daily MCX aluminium futures from the bhavcopy (near-month close and open interest), each contract's raw rows kept | SATISFIED | 805 raw contract rows over five sessions, near-month view with close and OI, gzipped raw archive. History starts at collection start, as the requirement says (plus 4 catch-up days). |
| DATA-05 | 02-11 | Google News archive for Indian searches, deduplicated, published and fetched times kept | SATISFIED | 252 headlines, 5 searches (aluminium, import duty, metal policy, RBI), `story_key UNIQUE`, `published_at` and `first_fetched_at` on all rows, hit table records which searches found each story. |
| DATA-06 | 02-06, 02-07 | Archive of RBI, PIB and SEBI announcements from RSS | SATISFIED | 70 announcements, link-keyed, PIB stored unfiltered. |
| UPD-02 | 02-05, 02-08, 02-14 | `update.bat` can be scheduled nightly and runs without the app open | NEEDS HUMAN | Script, flags and `update.bat` all in place and tested statically; no registered task and no scheduler-started run yet. |
| UPD-03 | 02-04, 02-05, 02-13 and others | One failing source never stops the others, failure logged | SATISFIED | Offline 5x5 failure matrix passes; fetch_log reason codes. Not yet seen in a real failure. |
| UPD-05 | 02-02, 02-03, 02-05, 02-13 and others | Twice or overlapping never duplicates or corrupts | SATISFIED | Live double run, DB uniqueness, run lock, concurrency tests. |

Orphaned requirements: none. REQUIREMENTS.md maps exactly DATA-03, DATA-05, DATA-06, UPD-02, UPD-03, UPD-05 to Phase 2, and every one appears in at least one plan's `requirements`.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (none) | | No TBD, FIXME or XXX in `src/`, `scripts/`, `config/`, `update.bat`, `register_task.bat`. No SQL outside `db.py` and `store/`. | | |

Observations (not blockers):

- The scheduled task is registered with an Interactive logon: it runs only while Ankesh is signed in (a locked screen counts) and the PC is on. A PC that is off at 08:00, 14:00 and 20:30 runs nothing until the next wake or sign-in, then catches up. That matches the roadmap wording but is worth knowing.
- The 30-day catch-up runs only after a NEW page snapshot is stored, 4 days a night, newest first. Days from 2026-11-15 to 2026-12-07 are therefore filled over the next few nights, not at once. This follows D-03 and is not a gap.
- The go-ahead for the first live collection ("go (Recommended)", 2026-12-15 about 23:21 IST) is recorded only in 02-14-SUMMARY.md. The code cannot confirm it. The two runs stayed inside the MCX guard (8 of 12 requests that IST day, no cooldown).
- Bookkeeping, not code: `02-VALIDATION.md` is still `status: draft`, `nyquist_compliant: false`, and some test file names in its map (`test_pipeline_isolation.py`, `test_pipeline_idempotent.py`, `test_update_bat.py`) differ from the real ones (`test_update_isolation.py`, `test_update_concurrency.py`). ROADMAP.md and REQUIREMENTS.md still show Phase 2 as "In Progress" and the six requirements as Pending. The orchestrator updates these after the human checks. Phase 1 was not touched and is not marked complete.

### Human Verification Required

#### 1. Register the nightly task

**Test:** Double-click `register_task.bat` (optionally `register_task.bat -DryRun` first).
**Expected:** Prints "Registered the task 'MCX Research nightly update'" with a NextRunTime at 08:00, 14:00 or 20:30.
**Why human:** Needs the real Windows Task Scheduler. It is not registered today.

#### 2. Start it once by hand

**Test:** `Start-ScheduledTask -TaskName 'MCX Research nightly update'`, wait a minute, then `Get-ScheduledTask -TaskName 'MCX Research nightly update' | Get-ScheduledTaskInfo`.
**Expected:** LastTaskResult is 0, 1 or 3; `logs\update.log` shows `started_by=scheduler` start and end lines.
**Why human:** Proves the launch path (cmd quoting, working directory, no prompt) under the scheduler.

#### 3. The unattended 08:00 run

**Test:** Next morning, read `logs\update.log` and the fetch log.
**Expected:** A scheduler-started run; bhavcopy line shows the previous session or `snapshot_stored`; new headlines and announcements stored.
**Why human:** Success criterion 2 is about real nights passing. If 08:00 keeps showing an older date, move the time with `register_task.bat -Times 09:00,14:00,20:30`.

#### 4. Catch-up after a missed start (optional)

**Test:** Let the PC sleep through a start time, then wake it.
**Expected:** The task starts as soon as possible, waits for the network, and logs a run.
**Why human:** Depends on Windows scheduler behaviour.

### Gaps Summary

No gaps. All four roadmap success criteria are backed by code, passing tests (479 passed, 3 skipped) and real stored data, and all six requirements have evidence. The phase stays `human_needed` only because criterion 2 and requirement UPD-02 include "registered in Task Scheduler and runs unattended", which only Ankesh can do and watch. When items 1 to 3 pass, the phase can be marked complete.

---

_Verified: 2026-12-15_
_Verifier: Claude (gsd-verifier)_
