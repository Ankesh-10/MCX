---
phase: 02-nightly-futures-and-news-collection
verified: 2026-12-18T09:00:00Z
status: human_needed
score: 4/4 must-haves verified (SC2 verified live for nightly unattended runs; only the optional "missed start is caught up" half has not been watched happen)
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
covered_digest: "v4:sha256:dfb98ee6cce5835b4f2d898e82a55e6fefb0f7d4b088726448a87e4410daa4b7"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 4/4
  gaps_closed: []
  gaps_remaining: []
  regressions: []
human_verification:
  - test: "Optional: let the PC sleep (or be switched off) through one scheduled start time (08:00, 14:00 or 20:30 IST), then wake it or sign in, and read logs\\update.log and Get-ScheduledTaskInfo for 'MCX Research nightly update'."
    expected: "The task runs as soon as it can after the missed time (StartWhenAvailable), waits for the network (up to 300 s), and a run with started_by=scheduler appears in logs\\update.log with its 'update end' line."
    why_human: "The 'catches up after a missed start' half of success criterion 2 depends on Windows Task Scheduler behaviour that cannot be exercised offline. The registered task has StartWhenAvailable True and RunOnlyIfNetworkAvailable True, and the run-start network wait is unit-tested, but no missed start has been watched yet (NumberOfMissedRuns is 0). This is the same item as UAT test 3 in 02-UAT.md, which Ankesh marked optional and still pending."
---

# Phase 02: Nightly Futures and News Collection Verification Report

**Phase Goal:** MCX futures bhavcopy data and Indian news and official announcements, the history that cannot be backfilled, start building up every night through the single update pipeline, with no one running it
**Verified:** 2026-12-18
**Status:** human_needed
**Re-verification:** Yes. The 2026-12-16 report went stale because Phase 3 changed covered files (`pipeline/update.py`, `config/watchlist.toml` and several tests). All must-haves were re-checked against the current tree (HEAD dce5dcd, no uncommitted change under `src/`, `tests/`, `config/` or `update.bat`; only `02-UAT.md` is modified) and against the live database and log.

## What changed since 2026-12-16

**Code (Phase 3 commits f65ab22 to e358176):** `pipeline/update.py` now has six steps instead of three: `STEPS` = `mcx_bhavcopy`, `mcx_spot`, `yahoo`, `move_flags`, `feeds`, `google_news`, plus a `--steps` option (validated before the lock). `config/watchlist.toml` gained the six Yahoo series. Re-read in the current `update.py`:

- The bhavcopy step is still first, on purpose, so its unrecoverable data is collected before anything else can fail or the PC sleeps.
- The run lock is unchanged: `main()` takes `data/update.lock` with `FileLock(wait_s=0)` before any work; a second run logs "another update is running" and returns 3; the lock is released in `finally`.
- Failure isolation is unchanged and now covers the new steps: every step runs in its own `try/except`, a crash becomes a `step_crashed` row, a failing `log_fetch` is caught and logged (WR-04), the run row is always closed by `finish_run` in `finally`, a stale `running` row from a killed run is closed by `reap_stale_runs` (this fixes the "run left as running after a kill" observation of the last report), and the network wait still runs before any source is asked.
- `run_bhavcopy` still runs the catch-up after a new snapshot and after a `snapshot_stored` skip, never after a failure, a block, `ctx.mcx_stopped`, or while the MCX guard cools down.

**Tests:** 538 passed (2026-12-16) became **848 passed, 3 skipped** (run again by this verifier, `uv run --frozen pytest -q`, 24.8 s). The six Phase 2 test files that target this phase's guarantees (`test_update_isolation`, `test_update_concurrency`, `test_bhavcopy_catchup`, `test_update_bat_behaviour`, `test_register_task_script`, `test_review_fixes_02`) were also run alone: 249 passed.

**Real data (read-only, `data/mcx_research.db`, user_version 8, integrity ok):**

| | 2026-12-16 report | now (2026-12-18) |
|---|---|---|
| `mcx_futures_contracts` rows / distinct keys | 1127 / 1127 (7 dates) | 3625 / 3625 (22 dates, 2026-11-18 to 2026-12-17; 161 to 170 rows a date) |
| `mcx_bhavcopy_days` ledger | 7 stored | 22 stored (page snapshots 12-14 to 12-17 taken by the scheduler on the day, plus the 30-day past-date catch-up back to 11-18) |
| `news_headlines` / distinct `story_key` | 252 / 252 | 453 / 453; none with a missing published or first-fetched time; 493 hit rows |
| `announcements` | 70 | 198 (PIB 114, SEBI 48, RBI 36) |
| `fetch_runs` | 3 runs, run 3 stuck `running` | runs 3 to 11 all `scheduler`; run 3 closed as `failed` (interrupted, reaped); runs 4 to 11 finished (ok or partial) |
| `no_delete` guard triggers on Phase 1 and 2 tables | 8 | 8 (21 triggers in all with the Phase 3 tables) |

`v_mcx_near_month` gives ALUMINIUM 2026-12-17: expiry 2026-12-31, close 295.95, open interest 3407; ALUMINI stays a separate symbol.

**Scheduler (read-only check by this verifier):** task 'MCX Research nightly update' is registered, State Ready, daily triggers 08:00, 14:00, 20:30 plus a log-on trigger, StartWhenAvailable True, RunOnlyIfNetworkAvailable True, MultipleInstances IgnoreNew, 1 h time limit, action `cmd.exe /c ""C:\Users\Asus\Desktop\code\mcx\update.bat" --started-by scheduler"` in the project folder. LastRunTime 2026-12-18 14:00:01, LastTaskResult 0, NextRunTime 20:30, NumberOfMissedRuns 0.

## Goal Achievement

The goal is achieved. Since 2026-12-16 the pipeline has been run by Task Scheduler alone: runs 4 to 11 are all `started_by=scheduler`, each with an `update start` and a matching `update end` line, and each stored new bhavcopy, headline and announcement rows with nobody present. The one remaining item is the optional missed-start catch-up half of criterion 2.

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Running `update.bat` adds that day's MCX aluminium bhavcopy (raw rows for every aluminium contract, near-month close and open interest), new Google News headlines for the Indian searches, and new RBI, PIB and SEBI announcements | VERIFIED | `update.bat` runs `.venv\Scripts\python.exe -X utf8 -m mcx_research.pipeline.update %*`, appends to `logs\update.log`, passes the exit code through, no `pause`, no PyPI sync, exit 2 with a log line if `.venv` is missing. Live: the page snapshot for each session 12-14 to 12-17 is in the ledger (`source=page`, `stored`), 3625 contract rows with 3625 distinct (trade_date, symbol, expiry) keys, gzipped raw file and sha256 on each ledger row, near-month close and open interest available through `v_mcx_near_month`. Run 11 (2026-12-18 14:00 IST) added 7+11+4+8+9 headlines over five searches, RBI +3, PIB +14. The Phase 3 steps run alongside and do not disturb it. |
| 2 | With `update.bat` registered in Task Scheduler, the update runs every night without the app open and catches up after a missed start; the new rows are in the database the next morning | VERIFIED for unattended nightly runs; the missed-start half is configured and offline-tested but not live-observed (human item, optional) | Registered and read back (see Scheduler above). `logs/update.log` and `fetch_runs` show eight scheduler-started runs with an end line: 2026-12-16 14:00 (exit 1, partial), 2026-12-17 08:00 (exit 0, "unattended morning run": page `snapshot_stored` for 12-16, catch-up stored 11-23, 11-20, 11-19, PIB +1, news +6/+7/+33/+21), 14:00, 20:30 (exit 1), 2026-12-18 08:00 (exit 1, Google 429), 14:00 (exit 0). Run 3, the 11:00 manual run killed by a console close, was reaped as `failed` (interrupted) by run 4, so the earlier cut-short run is explained and closed. Ankesh's human results in `02-UAT.md` (tests 1 and 2: pass) match what the log and database show. Not yet seen: the PC asleep or off through a start time and the task catching up. |
| 3 | When one source errors, returns nothing, or returns an HTML error page, the other sources still update and the failure and its reason are recorded in the fetch log | VERIFIED (offline and now live) | Live: run 10 (2026-12-18 08:00 IST) had Google News answer `http_429` on the first search; `fetch_log` records `google_news / blocked / http_429` and `stopped_after_429` for the four searches after it, while the same run stored bhavcopy page + catch-up, spot, Yahoo, move flags and PIB +3, and finished `partial` with exit 1. Across all runs `fetch_log` holds 13 `blocked` Google rows with reasons; nothing was lost by them. Offline: `tests/test_update_isolation.py` (5 sources x 5 failure shapes, all-sources-fail, skipped-is-not-failure, offline run fails cleanly, log failure does not stop later steps) pass in the 848-test run. Reason codes: `http_NNN`, `html_instead_of_page`, `no_bhavcopy_div`, `zero_entries`, `not_english`, `no_network`, `bad_envelope`, `step_crashed`. |
| 4 | Running the update twice, or two overlapping runs, creates no duplicate headlines or contract rows and corrupts nothing; a story found by two searches is stored once with both its published and first-fetched time | VERIFIED | Live: 3625 contract rows = 3625 distinct keys, 453 headlines = 453 distinct `story_key`, 0 headlines missing a time, `integrity_check` ok after 11 runs, one of them killed mid-way. Re-runs on the same session show `skipped / snapshot_stored` for the bhavcopy and 0 new rows for feeds already seen (runs 10 and 11). The database enforces it: composite primary key on contracts, `story_key UNIQUE`, `announcements.link_key UNIQUE`, `ON CONFLICT DO NOTHING`, no-delete triggers; the OS-level run lock (`update.lock`, exit 3 for a second run) is unchanged in `update.py`. Tests pass: `test_update_concurrency.py` (double run adds nothing, overlap meets the lock, overlap without lock adds no duplicates) and `test_same_story_two_searches_once_end_to_end`. Two-search stories are one row plus one hit row per search (493 hits over 453 headlines). |

**Score:** 4/4 truths verified (0 behavior-unverified). The scheduler's missed-start behaviour is outside the code under test and is listed as the one human item.

### Decisions D-01 to D-10 (02-CONTEXT)

| Decision | Status | Evidence |
|----------|--------|----------|
| D-01/D-08 one past-date retry, outcome recorded | VERIFIED | Past dates keep answering: 17 `ok` catch-up fetches in `fetch_log`, ledger rows with `source=past_date` back to 2026-11-18. |
| D-02/D-03 catch-up, 30-day window, later runs continue it (WR-06 amendment) | VERIFIED | Run 4 stored 12-04, 12-03, 12-02; run 7 stored 11-23, 11-20, 11-19; run 10 stored 11-18 (the end of the 30-day window), so the window is drained. Run 11 correctly made no MCX request (`snapshot_stored`, and the window is full). |
| D-04 all FUTCOM rows, near-month rule | VERIFIED | Every date holds all rows; `v_mcx_near_month` ALUMINIUM and ALUMINI separate. |
| D-05 raw gzipped bhavcopy kept | VERIFIED | One raw file and sha256 per ledger row (unchanged by Phase 3). |
| D-06 TOML seed + database truth, insert-only | VERIFIED | `watchlist_items`: 6 Yahoo series, 5 MCX instruments (1 enabled, 4 switched off), 4 feeds, 5 searches; seed sync adds 0 on repeat runs, and the 6 new Yahoo series arrived as "6 new items" on 12-17 as designed. |
| D-09 schedule 08:00, 14:00, 20:30, log-on | VERIFIED | Triggers read back from the registered task. |
| D-10 no-delete guard triggers | VERIFIED | The Phase 2 tables all carry `*_no_delete` triggers. |

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `update.bat` | venv python, no prompt, exit code passed through | VERIFIED | Read; run for real by `test_update_bat_behaviour.py` and by the scheduler. |
| `register_task.bat`, `scripts/register_nightly_task.ps1` | Registration, dry run, remove | VERIFIED | Task registered with the designed settings. |
| `src/mcx_research/pipeline/update.py` | Run lock, isolation, exit codes, network wait, six steps | VERIFIED | Read in full; no debt markers. |
| `pipeline/bhavcopy.py`, `loaders/mcx_bhavcopy.py`, `store/futures.py` | Page and past-date steps, ledger, near-month view | VERIFIED | Live data flows (22 dates). |
| `pipeline/news.py`, `loaders/google_news.py`, `store/news.py` | Five searches, dedupe, hits | VERIFIED | Live data flows (453 headlines). |
| `pipeline/feeds.py`, `loaders/rss_feeds.py`, `store/announcements.py` | RBI x2, SEBI, PIB | VERIFIED | Live data flows (198 announcements). |
| Migrations 004, 005, 006 (and 007, 008) | Additive schema with guards | VERIFIED | user_version 8, integrity ok. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `update.bat` | `pipeline.update.main` | `python -m mcx_research.pipeline.update %*` | WIRED | Real runs in `logs/update.log`. |
| `run_update` | the steps | `STEPS` list, each in try/except | WIRED | Run 10 logged 20 results, run 11 18. |
| MCX steps | `RateGuard` | `mcx.acquire` before every request | WIRED | Page, catch-up and spot share the one MCX budget; spot runs after the bhavcopy. |
| watchlist table | steps | `enabled_items(conn, kind, source)` | WIRED | Instruments, searches and feeds read from the database. |
| Task Scheduler | `update.bat` | `cmd.exe /c ""...update.bat" --started-by scheduler"` | WIRED | Eight complete scheduler runs on record. |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Produces Real Data | Status |
|----------|------|--------|--------------------|--------|
| `mcx_futures_contracts` | about 161 rows a session | live MCX page and date-wise JSON | Yes, 22 real sessions | FLOWING |
| `news_headlines` / hits | headlines | Google News RSS, 5 searches | Yes, 453 rows, new rows each run | FLOWING |
| `announcements` | RBI, SEBI, PIB | official RSS | Yes, 198 rows | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full offline suite | `uv run --frozen pytest -q` | 848 passed, 3 skipped, 24.8 s | PASS |
| Phase 2 guarantee tests alone | isolation, concurrency, catch-up, update.bat, register script, review fixes | 249 passed | PASS |
| Database health | read-only: user_version, integrity_check | 8, ok | PASS |
| No duplicate contract keys | count vs count distinct | 3625 / 3625 | PASS |
| No duplicate headlines | count vs count distinct story_key | 453 / 453 | PASS |
| Headlines missing a time | published_at or first_fetched_at NULL | 0 | PASS |
| Failure recorded with reason | `fetch_log` for run 10 | google_news blocked, http_429 and stopped_after_429; other sources ok | PASS |
| Task registered with the D-09 design | `Get-ScheduledTask`, read-only | present, Ready, triggers and settings as designed, LastTaskResult 0 | PASS |

Not run, by rule: `update.bat`, `Start-ScheduledTask`, any network request, any write to `data/` or `logs/`.

### Probe Execution

Step 7c: SKIPPED. The phase declares no `probe-*.sh` scripts.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| DATA-03 | 02-01, 02-09, 02-10, 02-12 | Daily MCX aluminium futures from the bhavcopy (near-month close and open interest), each contract's raw rows kept | SATISFIED | 3625 raw contract rows over 22 sessions, near-month view, gzipped raw archive. |
| DATA-05 | 02-11 | Google News archive for Indian searches, deduplicated, published and fetched times kept | SATISFIED | 453 headlines, 5 searches, `story_key UNIQUE`, both times on every row. |
| DATA-06 | 02-06, 02-07 | Archive of RBI, PIB and SEBI announcements from RSS | SATISFIED | 198 announcements, link-keyed. |
| UPD-02 | 02-05, 02-08, 02-10, 02-14 | `update.bat` can be scheduled nightly and runs without the app open | SATISFIED for unattended nightly runs (eight scheduler runs); missed-start catch-up not live-observed (optional human item) | Registered task, scheduler logs and `fetch_runs`. |
| UPD-03 | 02-04, 02-05, 02-06, 02-07, 02-10, 02-11, 02-13, 02-14 | One failing source never stops the others, failure logged | SATISFIED | Offline 5x5 matrix, and live Google 429 on 2026-12-18 08:00 with every other source still stored. |
| UPD-05 | 02-02, 02-03, 02-04, 02-05, 02-06, 02-07, 02-09, 02-10, 02-11, 02-13, 02-14 | Twice or overlapping never duplicates or corrupts | SATISFIED | Repeated live runs, DB uniqueness, run lock, concurrency tests. |

All six IDs from the PLAN frontmatter (`DATA-03`, `DATA-05`, `DATA-06`, `UPD-02`, `UPD-03`, `UPD-05`) are listed in REQUIREMENTS.md and mapped to Phase 2 there. Orphaned requirements: none. REQUIREMENTS.md still shows the six as Pending and ROADMAP.md shows Phase 2 unchecked; the orchestrator updates both after this verification.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (none) | | No TBD, FIXME or XXX in `src/`, `scripts/`, `config/`, `update.bat`, `register_task.bat`. | | |

Observations (advisory, not blockers):

- **Skipped steps are not written to `logs/update.log`.** A step that skips (for example `mcx_bhavcopy skipped / snapshot_stored`) appears only in the `fetch_log` table, so reading the log file alone shows no bhavcopy line on later runs of the day. The data is in `fetch_log`; a future runs page (Phase 4, UPD-04) should read the table.
- **The previous "run left as running after a kill" observation is resolved** by `reap_stale_runs` (run 3 is now `failed`, interrupted).
- **Visible console window.** The task has `Hidden False` and Interactive logon, so each run shows a console window for about a minute and closing it kills the run (this is what ended run 3). Consider re-registering as hidden or telling Ankesh not to close it.
- Interactive logon means the task runs only while Ankesh is signed in; a missed start runs after the next wake or sign-in (StartWhenAvailable). Matches the roadmap wording.
- Google News rate-limits often (13 `blocked` rows so far, 2 of the last 4 runs hit it). The design (cooldown, retry on the next run, other sources unaffected) handled it, but the news archive for a given day may arrive at the 14:00 or 20:30 run instead of 08:00.

### Human Verification Required

#### 1. Missed start is caught up (optional)

**Test:** Let the PC sleep or be off through a scheduled start time (08:00, 14:00 or 20:30 IST), then wake it or sign in. Read `logs\update.log` and `Get-ScheduledTask -TaskName 'MCX Research nightly update' | Get-ScheduledTaskInfo`.
**Expected:** The task starts as soon as possible after the missed time, waits for the network (up to 300 s), and a run with `started_by=scheduler` and a matching `update end` line appears.
**Why human:** Depends on Windows Task Scheduler behaviour that cannot be exercised offline. This is UAT test 3 in `02-UAT.md`, marked optional and pending by Ankesh. The two earlier human items (a scheduler-started run that finishes, and the unattended morning run) are closed as pass in `02-UAT.md` and confirmed here against `logs/update.log` and `fetch_runs`.

### Gaps Summary

No gaps. All four roadmap success criteria hold against the current code (Phase 3 changes included), the 848-test suite and the live database and log, and all six requirements have evidence. The phase is `human_needed` only because the "catches up after a missed start" half of criterion 2 has not been watched happen; it is an optional check that does not block Phase 3 or later work. If Ankesh accepts it as optional (or records an override for it), the phase can be marked complete.

---

_Verified: 2026-12-18_
_Verifier: Claude (gsd-verifier)_
