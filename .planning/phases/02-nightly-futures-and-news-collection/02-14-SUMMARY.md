---
phase: 02-nightly-futures-and-news-collection
plan: 14
subsystem: pipeline
tags: [first-live-run, update, backup, migration, upd-02, upd-03, upd-05]

requires:
  - phase: 02-nightly-futures-and-news-collection
    provides: update pipeline (02-05, 02-06), feeds (02-07), scheduler registration script (02-08), bhavcopy step and 30-day catch-up (02-10, 02-12), Google News step (02-11), offline isolation proofs (02-13)
key-decisions:
  - "Ankesh's go-ahead was recorded verbatim before any live request; exactly two update.bat runs; scheduler registration left to Ankesh"
actuals:
  tokens: 6000
  tasks: 2
  commits: 0
plan_head_before: 999fd69
plan_head_after: 999fd69
completed: 2026-12-15
status: complete
---

# Phase 2 Plan 14: First real collection on this PC Summary

**The first real collection ran through update.bat after Ankesh's go: database migrated from version 3 to 6 (backup taken first), 5 bhavcopy sessions (805 contracts), 70 announcements and 252 headlines stored with every source ok, and the second run made zero MCX requests and added nothing.**

## Decisions

**Task 1: go-ahead for the first live collection (blocking-human checkpoint)**

- Question put to Ankesh: "Run the first live collection now: back up the database, then run update.bat twice?" (shown at about 13:25 IST on 2026-12-15).
- Ankesh's reply, verbatim: "go (Recommended)"
- Reply given: 2026-12-15 at about 23:21 IST (Tuesday).
- Reading of the reply: "go". Task 2 may start.

Pre-flight facts, rechecked by the orchestrator at 2026-12-15 23:22 IST (Tuesday, an MCX trading weekday):

1. Date and time: Tuesday 2026-12-15, 23:22 IST.
2. data/mcx_research.db header user_version: 3.
3. data/rate_state.json MCX entry: ist_date 2026-12-15, count 2 of 12, no cooldown running.
4. Offline suite: 479 passed, 3 skipped (commit 999fd69). No python process running. Git tree clean.
5. What the two runs contact: MCX bhavcopy page (warm-up plus 1 request in run 1, none in run 2), up to 4 past-date MCX catch-up requests in run 1 only (built in plan 02-12), RBI press, RBI notifications, SEBI, PIB, and five Google News searches. They write: data/backups/mcx_research_pre_phase2_YYYYMMDD.db, migrations 004 to 006 on data/mcx_research.db, data/raw/mcx_bhavcopy/, logs/update.log.

No request was sent to any MCX, feed or Google host by Task 1.

## What was done (Task 2)

Precondition re-checked at 2026-12-15 23:23 IST (still Tuesday, same IST date): header user_version 3, MCX guard count 2 for 2026-12-15 with no cooldown (the stored `blocked_until` is long in the past), no python process, git tree clean apart from this SUMMARY, PC online.

**Backup:** `data/backups/mcx_research_pre_phase2_20261215.db`, made with the sqlite3 backup API from a read-only connection. It reports user_version 3, integrity_check ok, tables `events` (45 rows) and `value_revisions` (0 rows). Nothing was deleted or restored over the live file. Two empty side files (`.db-shm`, `.db-wal`) sit next to the backup; they are git-ignored and were left alone.

**Run 1:** `update.bat --started-by cli`, 23:23:21 to 23:24:54 IST, duration 92.8 s, **exit code 0**, run_id 1, status ok. The database moved from version 3 to 6 during this run.
**Run 2:** the same command right after, 23:25:01 to 23:25:43 IST, duration 41.6 s, **exit code 0**, run_id 2, status ok. No third run, no retry.

(My first attempt, `cmd.exe //c "update.bat ..."`, failed with "'update.bat' is not recognized" before Python started, so it was not a run and wrote nothing. The two runs above used `cmd.exe //c ".\update.bat --started-by cli"`. One more thing to disclose: while re-checking "online" I opened a bare TCP connection to www.mcxindia.com port 443 with no HTTP request. It is not counted by the MCX rate guard.)

## Results

**Database after both runs:** user_version **6**, integrity_check **ok**, fetch_runs rows 2.

| Run | started_at (UTC) | started_by | status | exit |
|-----|------------------|------------|--------|------|
| 1 | 2026-12-15T17:53:21Z | cli | ok | 0 |
| 2 | 2026-12-15T17:55:01Z | cli | ok | 0 |

**fetch_log, run 1** (every row status ok, reason empty):

| source | label | rows_fetched | rows_new | dates |
|--------|-------|--------------|----------|-------|
| mcx_bhavcopy | (page) | 161 | 161 | 2026-12-14 |
| mcx_bhavcopy_catchup | 2026-12-11 | 161 | 161 | 2026-12-11 |
| mcx_bhavcopy_catchup | 2026-12-10 | 161 | 161 | 2026-12-10 |
| mcx_bhavcopy_catchup | 2026-12-09 | 161 | 161 | 2026-12-09 |
| mcx_bhavcopy_catchup | 2026-12-08 | 161 | 161 | 2026-12-08 |
| rbi_press | rbi.org.in pressreleases_rss.xml | 10 | 10 | 2026-12-14 to 2026-12-15 |
| rbi_notifications | rbi.org.in notifications_rss.xml | 10 | 10 | 2026-12-10 to 2026-12-15 |
| sebi | sebi.gov.in sebirss.xml | 30 | 30 | 2026-12-09 to 2026-12-15 |
| pib_press | pib.gov.in RssMain (ModId=6) | 20 | 20 | no dates in feed |
| google_news | MCX aluminium | 20 | 20 | |
| google_news | aluminium price India | 58 | 53 | |
| google_news | India aluminium import duty | 40 | 32 | |
| google_news | India metal import duty policy | 64 | 57 | |
| google_news | RBI monetary policy | 90 | 90 | |

**fetch_log, run 2:**

| source | status | reason | rows_fetched | rows_new |
|--------|--------|--------|--------------|----------|
| mcx_bhavcopy | **skipped** | **snapshot_stored** ("snapshot for 2026-12-14 is stored (expected session 2026-12-14)") | none | none |
| rbi_press | ok | | 10 | 0 |
| rbi_notifications | ok | | 10 | 0 |
| sebi | ok | | 30 | 0 |
| pib_press | ok | | 20 | 0 |
| google_news x5 | ok | | 20 / 58 / 40 / 64 / 90 | 0 each |

No source failed in either run, so there is no UPD-03 failure to name on this collection (the failure isolation itself is proved offline by plan 02-13).

**Counts stored:**

- `mcx_futures_contracts`: 805 rows (5 sessions x 161 contracts), 805 distinct (trade_date, symbol, expiry) keys, so no duplicates.
- `mcx_bhavcopy_days`: 5 rows, all `stored`: 2026-12-14 (page snapshot), 2026-12-11, 2026-12-10, 2026-12-09 and 2026-12-08 (past-date catch-up).
- Catch-up days stored: 4 (2026-12-08 to 2026-12-11), all in run 1.
- `announcements`: 70 (10 + 10 + 30 + 20, equals run 1 rows_new).
- `news_headlines`: 252 (20 + 53 + 32 + 57 + 90, equals run 1 rows_new); `news_headline_hits`: 272.

**Aluminium near-month (`v_mcx_near_month`, symbol ALUMINIUM, expiry 2026-12-31):**

| trade_date | open | high | low | close | prev close | volume | open interest |
|------------|------|------|-----|-------|------------|--------|---------------|
| 2026-12-08 | 300.65 | 302.40 | 300.35 | 301.75 | 301.30 | 890 | 4400 |
| 2026-12-09 | 301.75 | 302.70 | 301.00 | 302.15 | 301.75 | 689 | 4395 |
| 2026-12-10 | 300.60 | 302.60 | 298.70 | 299.55 | 302.15 | 1108 | 4323 |
| 2026-12-11 | 297.15 | 300.25 | 295.00 | 297.90 | 299.55 | 1392 | 4199 |
| 2026-12-14 | 296.60 | 301.40 | 292.30 | 293.15 | 297.90 | 1671 | 3999 |

(The 2026-12-14 row is the page snapshot; the other four are the catch-up sessions. Values are as read from the view.)

**MCX rate guard (data/rate_state.json):** MCX count for 2026-12-15 went from 2 to 8 in run 1 (6 requests: the page plus warm-up, and 4 past-date catch-up requests). A copy taken between the runs showed 8, and the file still shows 8 after run 2, so **run 2 made zero MCX requests**. No cooldown was set. Run 2 added zero rows to every table (all rows_new 0).

**Raw archive** `data/raw/mcx_bhavcopy/2026-12/`: `bhavcopy_page_20261215T175322_b19f80.html.gz` plus four `bhavcopy_past_2026-12-DD_*.json.gz` files (08, 09, 10, 11).

**logs/update.log, run 1:** start `2026-12-15 23:23:21,443 INFO mcx_research: === update start 2026-12-15 23:23:21 IST started_by=cli pid=33836 ===`, end `2026-12-15 23:24:54,270 INFO mcx_research: === update end 2026-12-15 23:24:54 IST exit=0 duration=92.8s ===` (also "watchlist seed synced (14 new item(s))" and "run 1 finished: ok (14 result(s))").
**logs/update.log, run 2:** start `2026-12-15 23:25:01,805 INFO mcx_research: === update start 2026-12-15 23:25:01 IST started_by=cli pid=31980 ===`, end `2026-12-15 23:25:43,422 INFO mcx_research: === update end 2026-12-15 23:25:43 IST exit=0 duration=41.6s ===` (also "watchlist seed synced (0 new item(s))" and "run 2 finished: ok (10 result(s))").

**Automated verify** (user_version 6, integrity ok, at least 2 fetch_runs): passed. **git status --porcelain** lists nothing under data/ or logs/; the only change is this SUMMARY.

## Deviations from Plan

None in substance. The MCX log lines for run 1 are not printed in logs/update.log (only the fetch_log rows hold them); that is how the pipeline logs the bhavcopy step today. The scheduled task was not registered, started or changed, as the plan requires.

## Scope notes

- Commits: 0 (no-commit mode; the orchestrator commits). plan_head_before and plan_head_after are both 999fd69.
- Nothing under data/ or logs/ was staged or committed. STATE.md and ROADMAP.md were not touched.
- No stubs introduced; no files other than this SUMMARY were created in the repo.

## End-of-phase checks for Ankesh

These need the real Windows scheduler and are left to you (D-09, UPD-02). Nothing was registered for you.

1. Double-click `register_task.bat`. Confirm it prints the task "MCX Research nightly update" with a NextRunTime at 08:00, 14:00 or 20:30. (`register_task.bat -DryRun` shows what it would do first.)
2. In PowerShell run `Start-ScheduledTask -TaskName 'MCX Research nightly update'`, wait a minute, then run `Get-ScheduledTask -TaskName 'MCX Research nightly update' | Get-ScheduledTaskInfo` and confirm LastTaskResult is 0, 1 or 3.
3. Confirm `logs\update.log` has a new "update start ... started_by=scheduler" line and its end line.
4. The next morning confirm a run at about 08:00 in `logs\update.log` with started_by=scheduler, started by nobody, and that its bhavcopy line shows the previous session's date (or snapshot_stored). If 08:00 still shows an older date on several mornings, move the time with `register_task.bat -Times 09:00,14:00,20:30` (RESEARCH assumption A1).

Today's database already holds the 2026-12-14 snapshot and the four catch-up sessions, so the first scheduled run should mostly report `snapshot_stored` or add only the next session.

## Self-Check: PASSED

- Backup file exists, reports user_version 3 and integrity ok.
- data/mcx_research.db: user_version 6, integrity ok, 2 fetch_runs rows.
- Two update.bat runs only, both exit 0; run 2 counted no MCX request.
- Scheduled task not registered; nothing committed (no-commit mode).
