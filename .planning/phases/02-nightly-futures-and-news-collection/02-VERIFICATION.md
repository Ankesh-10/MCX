---
phase: 02-nightly-futures-and-news-collection
verified: 2026-12-16T05:36:00Z
status: human_needed
score: 4/4 must-haves verified (SC2: task registered and launched update.bat for real; the first scheduler run was cut short, so a full unattended run is still a manual check)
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
  - "src/mcx_research/filelock.py"
  - "src/mcx_research/loaders/google_news.py"
  - "src/mcx_research/loaders/guards.py"
  - "src/mcx_research/loaders/http_fetch.py"
  - "src/mcx_research/loaders/mcx_bhavcopy.py"
  - "src/mcx_research/loaders/mcx_quirks.py"
  - "src/mcx_research/loaders/rate_guard.py"
  - "src/mcx_research/loaders/rss_feeds.py"
  - "src/mcx_research/paths.py"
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
  - "src/mcx_research/store/runs.py"
  - "src/mcx_research/store/watchlist.py"
  - "tests/test_bhavcopy_catchup.py"
  - "tests/test_register_task_script.py"
  - "tests/test_review_fixes_02.py"
  - "tests/test_update_bat_behaviour.py"
  - "tests/test_update_concurrency.py"
  - "tests/test_update_isolation.py"
  - "update.bat"
covered_digest: "v4:sha256:a3a352971590d5ae6d02d47feaba673dc6d3c651648ea7288885d31507dc964b"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 4/4
  gaps_closed: []
  gaps_remaining: []
  regressions: []
human_verification:
  - test: "Let a scheduler-started run finish without touching it: in PowerShell run Start-ScheduledTask -TaskName 'MCX Research nightly update', leave the console window alone for about 2 minutes, then Get-ScheduledTask -TaskName 'MCX Research nightly update' | Get-ScheduledTaskInfo and read the end of logs\\update.log."
    expected: "LastTaskResult is 0, 1 or 3 (not 3221225786); logs\\update.log has the 'update start ... started_by=scheduler' line AND its matching 'update end ... exit=N' line with feed and news lines between them; the run row in fetch_runs is finished, not 'running'."
    why_human: "The one scheduler run so far (2026-12-16 11:00 IST) started correctly and collected MCX data, then ended after about 25 seconds with LastTaskResult 3221225786 (0xC000013A, the console received a Ctrl+C or was closed), with no 'update end' line. The cause is not known from the files. A complete scheduler-launched run has not been seen yet."
  - test: "The next morning (about 08:00 IST on 2026-12-17, PC on and Ankesh signed in), read logs\\update.log and the fetch log."
    expected: "A run with started_by=scheduler that nobody started; its bhavcopy line shows the 2026-12-16 session (or snapshot_stored); new headlines and announcements are in the database."
    why_human: "Success criterion 2 (unattended nightly run, new rows by the next morning) can only be observed over real time. If 08:00 shows an older date on several mornings, re-register with register_task.bat -Times 09:00,14:00,20:30 (RESEARCH assumption A1). Evidence for A1 so far: the page showed the 2026-12-15 session by 11:00 IST on 2026-12-16; whether it already shows it at 08:00 is not yet known."
  - test: "Optional: put the PC to sleep through one start time (or switch it off), then wake it / sign in."
    expected: "The task runs as soon as it can after the missed time (StartWhenAvailable), waits for the network (up to 300 s), and the run appears in logs\\update.log."
    why_human: "The 'catches up after a missed start' half of criterion 2 depends on Windows scheduler behaviour that cannot be exercised offline."
---

# Phase 02: Nightly Futures and News Collection Verification Report

**Phase Goal:** MCX futures bhavcopy data and Indian news and official announcements, the history that cannot be backfilled, start building up every night through the single update pipeline, with no one running it
**Verified:** 2026-12-16
**Status:** human_needed
**Re-verification:** Yes, the 2026-12-15 report went stale because covered files changed after it (review fixes and WR-06). Passed items were re-checked against the current tree; the scheduler item was re-checked live and read-only.

## What changed since 2026-12-15

**Code (git, 2026-12-15 18:30Z to HEAD 578ff5f):** the review fixes CR-01, CR-02, WR-01 (in part), WR-02 to WR-05, WR-07, WR-08 (in part) landed in `pipeline/bhavcopy.py`, `pipeline/update.py`, `pipeline/feeds.py`, `pipeline/news.py`, `loaders/mcx_bhavcopy.py`, `loaders/mcx_quirks.py`, `store/futures.py`, `scripts/register_nightly_task.ps1` and the tests. WR-06 landed today (be683a0, Ankesh's decision): once today's snapshot is stored, the later daily runs (14:00, 20:30, log-on) continue the catch-up, at most 4 per run and never over 12 MCX requests per IST day, with the same reserve, spacing and cooldowns. D-03 in 02-CONTEXT.md carries the amendment. IN-01, IN-02, IN-03, IN-04, IN-06 stay DEFERRED (no effect on the success criteria). Re-checked in code: `run_bhavcopy` runs the catch-up after a new snapshot or after a `snapshot_stored` skip, and not after a failure, a block, `ctx.mcx_stopped`, or while the guard cools down; `parse_past_response` raises `bad_envelope` when `IsSuccess` is not true (CR-01); `retryable_unusable` retries an unusable date after 3 days, up to 3 times (WR-01).

**Tests:** 479 passed, 3 skipped (2026-12-15) became 538 passed, 3 skipped, run again by this verifier (`uv run --frozen pytest -q`, 28.8 s, tree clean at 578ff5f). New `tests/test_update_bat_behaviour.py` runs the real `update.bat` against a stub (exit codes, `started_by` forwarded, logging, no prompt). `02-VALIDATION.md` is now `status: validated`, `nyquist_compliant: true`.

**Real data (read-only, `data/mcx_research.db`, user_version 7, integrity ok):**

| | 2026-12-15 report | now |
|---|---|---|
| `mcx_futures_contracts` rows / distinct keys | 805 / 805 (5 dates) | 1127 / 1127 (7 dates: 12-07, 08, 09, 10, 11, 14, 15; 161 rows each) |
| `mcx_bhavcopy_days` ledger | 5 stored | 7 stored (adds page 2026-12-15 and past date 2026-12-07) |
| `news_headlines` / distinct `story_key` | 252 / 252 | 252 / 252 (no new run completed) |
| `announcements` | 70 (RBI 20, SEBI 30, PIB 20) | 70 (same) |
| `fetch_log` | ok 23, skipped 1 | ok 23, skipped 1 (unchanged, see the scheduler run below) |
| delete-guard triggers on the Phase 2 tables | 6 | 6 (plus events and value_revisions from Phase 1, 8 in all) |

The two new contract dates came from the scheduler-started run below. `v_mcx_near_month` now gives ALUMINIUM 2026-12-15: close 293.15, open interest 3658, expiry 2026-12-31 (six ALUMINIUM contract rows for that date).

**Scheduler (the open human item, partly answered):** with Ankesh's approval the task was registered today (`register_task.bat` printed "Registered the task 'MCX Research nightly update'"). Read-only check by this verifier at 11:02 IST: `Get-ScheduledTask` finds it, State Ready, NextRunTime 2026-12-16 14:00, StartWhenAvailable True, RunOnlyIfNetworkAvailable True, MultipleInstances IgnoreNew, ExecutionTimeLimit 1 h, Interactive logon for user Ankesh, RunLevel Limited, Hidden False; triggers daily 08:00, 14:00, 20:30 plus at log-on; action `cmd.exe /c ""C:\Users\Asus\Desktop\code\mcx\update.bat" --started-by scheduler"` with WorkingDirectory the project folder. That is exactly the D-09 design, so the registration half of human item 1 is passed.

The first run, started by hand with `Start-ScheduledTask` at 11:00 IST, is NOT a clean pass (details under Truth 2). It proves the launch path, but it did not finish.

## Goal Achievement

The pipeline half of the goal is achieved and proved on real data, and still holds after the review fixes. The scheduler half is now registered and has launched `update.bat` once for real, but no scheduler-started run has reached "update end" yet, and the unattended morning run has not happened. These are manual, time-based checks, not code gaps found by this verification.

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `update.bat` adds that day's MCX aluminium bhavcopy (raw rows for every aluminium contract, plus near-month close and open interest), new Google News headlines for the Indian searches, and new RBI, PIB and SEBI announcements | VERIFIED | `update.bat` runs `.venv\Scripts\python.exe -X utf8 -m mcx_research.pipeline.update %*`, appends to `logs\update.log` and passes the exit code through (no `pause`, no PyPI sync, exit 2 with a log line if `.venv` is missing); `STEPS` = bhavcopy, feeds, google_news. Read-only database: `mcx_futures_contracts` 1127 rows over 7 dates, 1127 distinct (trade_date, symbol, expiry) keys; ALUMINIUM near-month close and OI available for 2026-12-07..15 through `v_mcx_near_month`; far untraded contracts kept with `traded=0`; ALUMINI kept separate. `news_headlines` 252 rows (5 searches), `announcements` RBI 20 + SEBI 30 + PIB 20. Raw gzipped archive: 7 files in `data/raw/mcx_bhavcopy/2026-12/` (two pages and five past dates), each ledger row carries `raw_file` and `raw_sha256`. The 2026-12-16 11:00 run added the 12-15 session page and the 12-07 past date by itself. Feeds and news were last collected in run 1 and 2 on 2026-12-15 (no complete run since). |
| 2 | With `update.bat` registered in Task Scheduler, the update runs every night without the app open and catches up after a missed start; new rows are in the database the next morning | PARTIAL: REGISTERED, LAUNCHED, NOT YET SEEN TO COMPLETE (human_needed) | Done and observed: the task is registered with the D-09 times, log-on trigger, `-StartWhenAvailable`, network wait, no stored password; `tests/test_register_task_script.py` (static) and `tests/test_update_bat_behaviour.py` (real `update.bat` against a stub: exit codes, `started_by` forwarded, logging, no prompt) pass. Live run 3, read from `logs/update.log`, `fetch_runs` and `Get-ScheduledTaskInfo`: `update start 2026-12-16 11:00:36 IST started_by=scheduler pid=34528`, `watchlist seed synced (0 new)`, then a bare `^C` line and nothing else. The database shows the run did real MCX work: ledger row for trade date 2026-12-15 from the page (first_fetched 05:30:47Z, raw file saved) and past date 2026-12-07 (05:30:57Z, raw file saved); `rate_state.json` shows the MCX counter at 3 requests for 2026-12-16 (warm-up, page, one past date). Then the run stopped: `fetch_runs` row 3 is still `status=running`, `finished_at` NULL, no `update end` line, no `fetch_log` rows for run 3 (feeds and news never ran), and `LastTaskResult` is 3221225786 (0xC000013A, the console received Ctrl+C or was closed) at LastRunTime 11:00:35. No python process was running at 11:01 to 11:02 and the task State was Ready, so the run was over, not still going. What this proves: the scheduler starts `update.bat` from the right folder, with `--started-by scheduler`, with no prompt, and the pipeline starts and collects. What it does not prove: a scheduler-started run finishing, exit code and "update end", and the morning run. Who or what sent the Ctrl+C is not shown by any file I may read (the task runs in a visible console window, Hidden False, so closing that window or a stray keystroke would give this result; the code itself has no Ctrl+C or self-termination path). Not a code failure on the evidence, but not a pass either. |
| 3 | When one source errors, returns nothing, or returns an HTML error page, the other sources still update and the failure and reason are recorded in the fetch log | VERIFIED (offline) | Unchanged design: every step in its own try/except in `run_update`, a crash becomes a `step_crashed` row, each feed item and search isolated; since the review fixes, a failing `log_fetch` is caught and logged and later steps still run (WR-04), a 403/429 from a feed host cools down that host only (WR-07), Google 403 acts like 429. `tests/test_update_isolation.py` 5 sources x 5 failure shapes, `test_all_sources_fail`, `test_skipped_is_not_failure` (changed for WR-06), `test_offline_run_fails_cleanly`, `test_log_failure_does_not_stop_later_steps` all pass in today's 538-test run. Reason codes: `http_NNN`, `html_instead_of_page`, `no_bhavcopy_div`, `zero_entries`, `not_english`, `no_network`, `bad_envelope`. Live note: still no real source failure observed (23 ok, 1 skipped), so the failure path is proved offline only. |
| 4 | Running the update twice, or two overlapping runs, creates no duplicate headlines or contract rows and corrupts nothing; a story found by two searches is stored once, with both published time and first-fetched time | VERIFIED | Live: run 2 on 2026-12-15 logged `skipped / snapshot_stored` for MCX and 0 new rows everywhere. Today, after a third (partial) run that was killed mid-way: contract keys 1127 = 1127 distinct, `story_key` 252 = 252 distinct, integrity_check ok, `news_headlines` with a NULL published or first-fetched time: 0. So an interrupted run left no duplicate and no corruption. Database enforces it: `PRIMARY KEY (trade_date, symbol, expiry_date)`, `story_key UNIQUE`, `announcements.link_key UNIQUE`, `ON CONFLICT DO NOTHING`, OS-level run lock `data/update.lock` (second run exits 3; a dead holder frees it). Tests pass: `test_update_concurrency.py` (`test_double_run_adds_nothing`, `test_overlap_meets_the_lock`, `test_overlap_without_lock_no_duplicates`), `test_same_story_two_searches_once_end_to_end`. Two-search story kept as one row with both times and one hit row per search (`news_headline_hits`, 272 hits over 252 headlines). |

**Score:** 4/4 truths verified in code, tests and real data; truth 2 additionally needs a complete scheduler-started run and the morning run observed by Ankesh (0 behavior-unverified truths by the Step 3 definition, because the scheduler behaviour is outside the code under test).

### Decisions D-01 to D-10 (02-CONTEXT)

| Decision | Status | Evidence |
|----------|--------|----------|
| D-01/D-08 one past-date retry, outcome recorded | VERIFIED | `docs/sources/mcx_bhavcopy.md` "Retry result": works for 2026-11-30, HTTP 200 JSON; UAT item 2 of `01-UAT.md` closed. Fixture `tests/fixtures/mcx_bhavcopy/past_date.json` exists. Past dates keep answering (12-07 stored today). |
| D-02/D-03 catch-up built because the retry worked; 30-day window, a few per night | VERIFIED, AMENDED | D-03 amended 2026-12-16 (WR-06): later daily runs continue the catch-up, at most 4 per run and 12 MCX requests per IST day. Code re-read in `run_bhavcopy` and `run_catchup`; tests `test_later_run_with_stored_snapshot_continues_the_catchup`, `test_day_total_never_exceeds_the_cap_across_runs`, `test_later_run_after_a_block_does_no_catchup` and the others listed in 02-REVIEW WR-06 pass. Live: today's run took 1 past date after the page (3 requests used of 12). |
| D-04 all FUTCOM rows, symbols exact, near-month rule | VERIFIED | 161 rows a day on all 7 dates; `v_mcx_near_month` uses volume > 0, open interest > 0, expiry >= trade date, nearest expiry; ALUMINIUM and ALUMINI separate. |
| D-05 raw gzipped bhavcopy kept, saved before parsing | VERIFIED | 7 `.gz` files, one per ledger row, saved before `parse_page`. |
| D-06 TOML seed + database truth, insert-only | VERIFIED | `watchlist_items` 14 rows, all seed origin; today's run synced 0 new. |
| D-07 review warnings fixed first | VERIFIED | Phase 1 disposition ledger lists WR-01, 02, 03, 06, 09, 10 and IN-01, IN-05 fixed (unchanged); Phase 1 WR-04, 05, 07, 08 were closed afterwards (commits fc4da12, f058cd5, 31f8793, 83ecd06). |
| D-09 schedule 08:00, 14:00, 20:30, log-on | VERIFIED (script and registered task) | Registered task triggers read back: 08:00, 14:00, 20:30 daily plus log-on. |
| D-10 no-delete guard triggers on new tables | VERIFIED | 8 `no_delete` triggers in the database: events, value_revisions (Phase 1) and watchlist_items, announcements, mcx_futures_contracts, mcx_bhavcopy_days, news_headlines, news_headline_hits (Phase 2). |

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `update.bat` | venv python, no prompt, exit code passed through | VERIFIED | Now also run for real against a stub by `test_update_bat_behaviour.py`, and launched by the scheduler today. |
| `register_task.bat`, `scripts/register_nightly_task.ps1` | Registration, dry run, remove | VERIFIED (registered for real today) | `-Remove -DryRun` changes nothing, failed registration prints a plain message (IN-07). Task read back with the right settings. |
| `src/mcx_research/pipeline/update.py` | Run lock, isolation, exit codes, network wait | VERIFIED | Network probe tries three hosts (never MCX); a failing log write does not stop the run. |
| `pipeline/bhavcopy.py`, `loaders/mcx_bhavcopy.py`, `store/futures.py` | Page and past-date steps, validation gate, ledger, near-month view | VERIFIED | Live data flows (1127 rows). |
| `pipeline/news.py`, `loaders/google_news.py`, `store/news.py` | Five searches, dedupe, hits | VERIFIED | Live data flows (252 headlines, 272 hits). |
| `pipeline/feeds.py`, `loaders/rss_feeds.py`, `store/announcements.py` | RBI x2, SEBI, PIB | VERIFIED | Live data flows (70 announcements). |
| Migrations 004, 005, 006 (and 007 from Phase 1 WR-08) | Additive schema with guards | VERIFIED | user_version 7; backup `data/backups/mcx_research_pre_phase2_20261215.db` exists. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `update.bat` | `pipeline.update.main` | `python -m mcx_research.pipeline.update %*` | WIRED | Real runs in `logs/update.log`, including the scheduler-started one. |
| `run_update` | the three steps | `STEPS` list, each in try/except | WIRED | Run 1 logged 14 results, run 2 logged 10. |
| MCX steps | `RateGuard` | `mcx.acquire` before every request, `record_block` on failure | WIRED | Counter 2 to 8 on 12-15 (run 1), 3 on 12-16 (run 3). |
| watchlist table | steps | `enabled_items(conn, kind, source)` | WIRED | Instrument, searches and feeds read from the database. |
| Task Scheduler | `update.bat` | `cmd.exe /c ""...update.bat" --started-by scheduler"` | WIRED, one run cut short | Registered; launched at 11:00 IST; log line `started_by=scheduler` and real MCX rows prove the launch. The run ended by Ctrl+C-class exit, not by a normal "update end". |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Produces Real Data | Status |
|----------|------|--------|--------------------|--------|
| `mcx_futures_contracts` | 161 contract rows a day | live MCX page and date-wise JSON | Yes, seven real sessions; the 12-15 session appeared on the page by 11:00 IST on 12-16 | FLOWING |
| `news_headlines` / hits | headlines | Google News RSS, 5 searches | Yes, 252 real rows | FLOWING |
| `announcements` | RBI, SEBI, PIB | official RSS | Yes, 70 rows; PIB `published_date` NULL by design | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full offline suite | `uv run --frozen pytest -q` | 538 passed, 3 skipped, 28.8 s | PASS |
| Database health | read-only `?mode=ro`: user_version, integrity_check | 7, ok | PASS |
| No duplicate contract keys | count vs count distinct | 1127 / 1127 | PASS |
| No duplicate headlines | count vs count distinct story_key | 252 / 252 | PASS |
| Headlines missing a time | published_at or first_fetched_at NULL | 0 | PASS |
| fetch_log outcomes | group by status | ok 23, skipped 1, no errors | PASS |
| Task registered with the D-09 design | `Get-ScheduledTask` + settings, read-only | present, State Ready, all settings as designed | PASS |
| Last scheduler run result | `Get-ScheduledTaskInfo` | LastTaskResult 3221225786, NumberOfMissedRuns 0 | NOT A PASS (human item 1) |

Not run, by rule: `update.bat`, `Start-ScheduledTask`, any network request, any write to `data/` or `logs/`.

### Probe Execution

Step 7c: SKIPPED. The phase declares no `probe-*.sh` scripts.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| DATA-03 | 02-01, 02-09, 02-10, 02-12 | Daily MCX aluminium futures from the bhavcopy (near-month close and open interest), each contract's raw rows kept | SATISFIED | 1127 raw contract rows over seven sessions, near-month view with close and OI, gzipped raw archive. |
| DATA-05 | 02-11 | Google News archive for Indian searches, deduplicated, published and fetched times kept | SATISFIED | 252 headlines, 5 searches, `story_key UNIQUE`, both times on every row, hits table. |
| DATA-06 | 02-06, 02-07 | Archive of RBI, PIB and SEBI announcements from RSS | SATISFIED | 70 announcements, link-keyed, PIB stored unfiltered. |
| UPD-02 | 02-05, 02-08, 02-10, 02-14 | `update.bat` can be scheduled nightly and runs without the app open | NEEDS HUMAN (partly proven) | Task registered; scheduler launched `update.bat` and the pipeline started and collected MCX rows with no prompt. Not yet seen: a scheduler run reaching "update end", and the unattended morning run. |
| UPD-03 | 02-04, 02-05, 02-06, 02-07, 02-10, 02-11, 02-13, 02-14 | One failing source never stops the others, failure logged | SATISFIED | Offline 5x5 failure matrix, fetch_log reason codes; not yet seen in a real failure. |
| UPD-05 | 02-02, 02-03, 02-04, 02-05, 02-06, 02-07, 02-09, 02-10, 02-11, 02-13, 02-14 | Twice or overlapping never duplicates or corrupts | SATISFIED | Live double run, DB uniqueness, run lock, concurrency tests; today's killed run left no duplicates or corruption. |

All six IDs from the PLAN frontmatter (`DATA-03`, `DATA-05`, `DATA-06`, `UPD-02`, `UPD-03`, `UPD-05`) are listed in REQUIREMENTS.md and mapped to Phase 2 there. Orphaned requirements: none. REQUIREMENTS.md still shows the six as Pending; the orchestrator updates that after the human checks.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (none) | | No TBD, FIXME or XXX in `src/`, `scripts/`, `config/`, `update.bat`, `register_task.bat`. | | |

Observations (advisory, not blockers):

- **Run left as `running` after a kill.** `store/runs.py` opens a `fetch_runs` row with `status='running'` and only the normal end path closes it. Nothing marks a row whose process died (run 3 is stuck at `running`, `finished_at` NULL). It does not block later runs, because the run lock is an OS file lock that a dead process frees, but a future runs page (Phase 4, UPD-04) would show a run that never ends. Worth a small cleanup rule ("a `running` row whose pid is gone is `interrupted`") when that page is built.
- **Visible console window.** The task has `Hidden False` and Interactive logon, so each run opens a console window on Ankesh's screen for about a minute or two. If that window is closed while it runs, the run dies the way run 3 did. Consider re-registering as hidden, or telling Ankesh not to close it. This is a hypothesis for run 3, not a confirmed cause.
- Interactive logon means the task runs only while Ankesh is signed in; a PC that is off at all start times runs nothing until the next wake or sign-in, then catches up (StartWhenAvailable). Matches the roadmap wording.
- The 30-day catch-up now also runs on the 14:00 and 20:30 runs (WR-06), 4 dates per run, so the backlog from 2026-11-15 to 2026-12-04 drains in a few runs instead of a few nights.
- Bookkeeping: ROADMAP.md and REQUIREMENTS.md still show Phase 2 as In Progress and the six requirements Pending. The orchestrator updates these after the human checks.

### Human Verification Required

#### 1. A scheduler-started run that finishes

**Test:** In PowerShell run `Start-ScheduledTask -TaskName 'MCX Research nightly update'`, leave the console window that appears alone for about 2 minutes, then `Get-ScheduledTask -TaskName 'MCX Research nightly update' | Get-ScheduledTaskInfo` and read the end of `logs\update.log`. (The 14:00 IST run today does the same job with no action at all, if the PC is on and signed in.)
**Expected:** LastTaskResult 0, 1 or 3 (not 3221225786); `update start ... started_by=scheduler` and a matching `update end ... exit=N` with feed and news lines between them; the `fetch_runs` row finished.
**Why human:** The 11:00 IST run started and collected MCX data but ended after about 25 seconds with 0xC000013A and no end line. Only a person can tell whether the window was closed or something sent Ctrl+C, and only a clean complete run closes this item.

#### 2. The unattended 08:00 run

**Test:** Next morning (about 08:00 IST, 2026-12-17), read `logs\update.log` and the fetch log.
**Expected:** A scheduler-started run nobody launched; the bhavcopy line shows the 2026-12-16 session or `snapshot_stored`; new headlines and announcements stored.
**Why human:** Success criterion 2 is about real nights passing. If 08:00 keeps showing an older date, move the time with `register_task.bat -Times 09:00,14:00,20:30`.

#### 3. Catch-up after a missed start (optional)

**Test:** Let the PC sleep through a start time, then wake it.
**Expected:** The task starts as soon as possible, waits for the network, and logs a run.
**Why human:** Depends on Windows scheduler behaviour.

### Gaps Summary

No code gaps. All four roadmap success criteria are backed by code, passing tests (538 passed, 3 skipped, re-run by this verifier) and real stored data, and all six requirements have evidence. The phase stays `human_needed` because criterion 2 and UPD-02 include "runs unattended every night", and the only scheduler run so far was cut short by a Ctrl+C-class exit after it had started and collected MCX data. If a complete scheduler run (item 1) still dies the same way with the window left alone, that would be a real defect to investigate (status would move to gaps_found); one cut-short manual run with an unknown cause is not enough to say that. When items 1 and 2 pass, the phase can be marked complete.

---

_Verified: 2026-12-16_
_Verifier: Claude (gsd-verifier)_
