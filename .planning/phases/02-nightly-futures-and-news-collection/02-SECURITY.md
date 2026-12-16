---
phase: 02-nightly-futures-and-news-collection
slug: nightly-futures-and-news-collection
status: secured
verdict: SECURED
threats_total: 55
threats_closed: 55
threats_open: 0
threats_open_non_blocking: 0
asvs_level: 1
block_on: high
audited: 2026-12-16
---

# Phase 2 Security Audit: Nightly futures and news collection

Research tool for personal use, not investment advice.

Scope: every threat in the `<threat_model>` blocks of `02-01-PLAN.md` to `02-14-PLAN.md`
(54 numbered threats, T-02-01 to T-02-54, plus the supply-chain threat T-02-SC that every plan
repeats). `02-REVIEW.md` (written in parallel by the code reviewer) was read after the audit and
its security-relevant findings were cross-checked against the code. Method: each declared mitigation was looked for in the code, scripts, tests and config,
not taken from the SUMMARY files. ASVS level 1 (the mitigation is present at the cited place);
where it was cheap, the check also confirmed the mitigation sits at the right boundary.
Implementation files were read only. Nothing was fetched from the network, `data/mcx_research.db`
was never opened (the suite's guard only reads its size and mtime), and no task was registered.

## Verdict

**OPEN_THREATS, non-blocking only.** 54 of 55 threats closed (52 mitigations verified in code or by a
recorded gate, plus 2 accepted risks logged below). One medium threat, **T-02-32**, is open
non-blocking: its mitigation exists but a reproducible path (CR-01 of `02-REVIEW.md`, confirmed here by
running the parser) lets a failed MCX answer be recorded as a holiday without any warning. Medium is
below the `block_on: high` threshold, so `threats_open` is **0** and the ship gate passes. No high or
critical threat is open. Ten low or info advisories are listed at the end; none is an open threat.

Checks run during the audit:

| Check | Result |
|-------|--------|
| `uv run --frozen pytest -q` (offline) | 479 passed, 3 skipped, no live-database change |
| `register_nightly_task.ps1 -DryRun` | Runs as the current user, LogonType Interactive, RunLevel Limited, MultipleInstances IgnoreNew, ExecutionTimeLimit PT1H, RunOnlyIfNetworkAvailable True; registers nothing |
| Offline call of `parse_past_response` with `{"IsSuccess": false, ...}` bodies | Returns `None` (treated as a holiday): confirms the T-02-32 gap |
| Offline call of `to_float('inf')`, `to_float('1e999')` | Returns infinity (advisory A-9) |
| `Get-ScheduledTask 'MCX Research nightly update'` | Not registered (left to Ankesh, as the plan requires) |
| `git check-ignore` on data/mcx_research.db, -wal, -shm, data/rate_state.json, data/update.lock, data/backups/*, data/raw/mcx_bhavcopy/*, logs/update.log | All ignored (`.gitignore:11,14,18,23`) |
| `git ls-files` under data/ and logs/ | Only `data/events_seed.csv` and `.gitkeep` placeholders; `git status --porcelain` lists nothing under data/ or logs/ |
| `git log -- pyproject.toml uv.lock` | Last touched by Phase 1 commit 403be1c; no Phase 2 commit changes either |
| Scan of tracked files for secrets, tokens, personal paths | None. Only e-mail addresses are public RBI and Google contacts inside recorded feed fixtures |
| Scan of src/ and scripts/ for eval, exec, pickle, subprocess, shell=True, verify=False, XML parsers other than feedparser | None |

## Threat Register

Line numbers are in the files as they stand at HEAD d68c9d5.

### Plan 02-01 (past-date retry)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-01 | DoS | high | mitigate | `loaders/guards.py:80-82` (MCX: 10 s spacing, 12 per IST day, 600 s cooldown); `loaders/http_fetch.py:155-157,165-170` (403, 404, HTML-for-JSON are hard blocks); no retry anywhere in the fetch loop (`http_fetch.py:100-172`, only redirect hops loop; `tests/test_http_fetch.py:179` `test_no_retry_after_failure`); human gate and one-warm-up-plus-one-request outcome recorded in `02-01-SUMMARY.md` ("Decisions": verbatim "go", IST date check, guard 2 of 12 after) | CLOSED |
| T-02-02 | Tampering | medium | mitigate | Saved response read with `python -I` and json only (`02-01-SUMMARY.md`, "Step 2 facts"); no eval/exec/pickle/subprocess in src/ or scripts/; 20 MB cap and 30 s timeout apply (`http_fetch.py:83-84`, `scripts/source_spike.py:172-173,205-207`) | CLOSED |
| T-02-03 | Info disclosure | low | mitigate | `.gitignore:11,14` (`data/*`, `data/raw/*`) covers `data/raw/spike/` and the guard state; `git status --porcelain` lists nothing under data/ or logs/ | CLOSED |
| T-02-SC | Tampering | high | mitigate | No Phase 2 commit touches `pyproject.toml` or `uv.lock`; `update.bat` never syncs (see T-02-SC row below) | CLOSED |

### Plan 02-02 (rate guard)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-04 | Tampering | high | mitigate | `loaders/rate_guard.py:122-136` `_locked()` (sidecar `.lock`, fail closed) wraps load-decide-save in `acquire` (:155), `record_block` (:196), `remaining_today` (:210), `next_allowed_at` (:216); `filelock.py:36-55` (msvcrt byte-range lock); `tests/test_rate_guard_concurrency.py:116,130` | CLOSED |
| T-02-05 | DoS | high | mitigate | `loaders/guards.py:29-58` `carry_over_legacy_state`: copies only when the new state is absent and the legacy file exists, never unlinks, temp file plus `os.replace` under the lock; `guards.py:74-77` runs it once for the real path. On this PC both `data/rate_state.json` and the untouched `data/raw/spike/rate_state.json` exist, and the MCX count (8 on 2026-12-15) matches `02-14-SUMMARY.md` | CLOSED |
| T-02-06 | DoS | medium | mitigate | `rate_guard.py:171-179` (`elapsed = max(0, now - last)`, `wait = min(min_interval_s, min_interval_s - elapsed)`); `tests/test_rate_guard.py:150` | CLOSED |
| T-02-07 | DoS | low | mitigate | `filelock.py:1-6,57-67` (OS releases the lock on process death, lock file never deleted); `rate_guard.py:128-132` lock not obtained in `lock_wait_s` raises `GuardRefused`; `rate_guard.py:80-94` unreadable state refuses everything; `tests/test_rate_guard_concurrency.py:98` | CLOSED |
| T-02-SC | Tampering | high | mitigate | msvcrt is stdlib; lock files unchanged (see T-02-SC row below) | CLOSED |

### Plan 02-03 (test isolation)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-08 | Tampering | medium | mitigate | `store/upsert.py:117-135` keys cleaned and duplicates raise `ValueError` before `BEGIN IMMEDIATE` (:138); `tests/test_upsert_fill_only.py:243` | CLOSED |
| T-02-09 | DoS | high | mitigate | `tests/conftest.py:95-126` autouse `_block_network` refuses non-loopback `connect`, `connect_ex`, `create_connection`, `getaddrinfo`; `tests/test_no_network.py:17-36`. See advisory A-3: the blocker is Python-socket level; the libcurl MCX session is kept out of tests by every pipeline test injecting a fake `mcx_session_factory` (checked: none calls `_default_mcx_session`) | CLOSED |
| T-02-47 | Tampering | high | mitigate | `conftest.py:163-198` `_redirect_live_paths` (paths attributes, module globals, function defaults); `conftest.py:232-245` session guard `_live_db_untouched` (stat of db and -wal, never opens); `tests/test_no_live_db.py:41-49` static scan; `update.py:79-92` defaults resolved at call time | CLOSED |
| T-02-SC | Tampering | high | mitigate | pytest and stdlib only (see T-02-SC row below) | CLOSED |

### Plan 02-04 (shared fetcher)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-10 | Spoofing | high | mitigate | `http_fetch.py:105-107` `allow_redirects=False` on the only `session.get` in src/; `:124-143` Location resolved with `urljoin`, must be https and pass `allowed`, body cleared before the check (:128-129), `max_hops` (:135-139), `before_request` (rate guard) runs on every hop (:102-103); MCX calls pass `max_hops=0` (`pipeline/bhavcopy.py:269,452`); feeds `allowed=check_feed_url` (`feeds.py:59`), Google `allowed=is_google_news_url` (`news.py:79`); `tests/test_http_fetch.py:72,81,88,95,104,114,172` | CLOSED |
| T-02-11 | DoS | high | mitigate | `http_fetch.py:108-117,158-160` 429, 5xx, timeout, connection error set `cooldown="soft"` on MCX; `pipeline/bhavcopy.py:166-174,421-429` `record_block(..., cooldown_s=MCX_SOFT_COOLDOWN_S)` (120 s, `guards.py:25`), persisted in the shared state file; `tests/test_bhavcopy_step.py:343` `test_block_shapes` (429, 503, timeout, reset leave a cooldown and the next run makes no request); `tests/test_source_spike.py:288` | CLOSED |
| T-02-12 | DoS | medium | mitigate | `http_fetch.py:83-84,146-154` 30 s timeout, 20 MB `max_bytes`, body truncated, outcome `oversized`; page 120 s and past-date 60 s timeouts (`bhavcopy.py:84,105`); `tests/test_http_fetch.py:166`. See advisory A-1 | CLOSED |
| T-02-SC | Tampering | high | mitigate | requests and curl_cffi already locked (see T-02-SC row below) | CLOSED |

### Plan 02-05 (run lock and log)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-13 | Tampering | high | mitigate | `pipeline/update.py:320-333` `FileLock(lock_path, wait_s=0)` taken in `main()` before `run_update`, second run logs and returns `EXIT_LOCKED` (3); `tests/test_update_entry.py:51` | CLOSED |
| T-02-14 | DoS | medium | mitigate | `update.py:361-362` release in `finally`; OS drops the msvcrt lock on death (`filelock.py:1-6`); `tests/test_update_entry.py:86`, `tests/test_rate_guard_concurrency.py:98` | CLOSED |
| T-02-15 | Repudiation | low | mitigate | `update.py:338-360` start and end lines with IST time (`runlog.py:47-49`), `started_by`, pid, exit code, duration; `tests/test_update_entry.py:102` | CLOSED |
| T-02-16 | Info disclosure | low | accept | See Accepted Risks Log AR-1 | CLOSED (accepted) |
| T-02-SC | Tampering | high | mitigate | `update.bat:9-14` runs the venv python directly, no `uv sync` or `pip`; `tests/test_update_entry.py:160-167` | CLOSED |

### Plan 02-06 (RBI tracer, feed fetch)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-17 | Spoofing | high | mitigate | `loaders/rss_feeds.py:29-45` `check_feed_url` (https, five hosts, no userinfo); seed URL checked before any request (`pipeline/feeds.py:49-52`, reason `disallowed_url`); every redirect hop re-checked (`feeds.py:59` through `http_fetch.py:130`); `tests/test_pipeline_tracer.py:245-248,344,361` | CLOSED |
| T-02-18 | Tampering | high | mitigate | `rss_feeds.py:48-67` `classify_feed` checks status, empty body, HTML marker, feedparser `version`, entries; called before parsing (`feeds.py:70-79`, `news.py:96-104`); `tests/test_pipeline_tracer.py:279` (HTML page logged, no body in the log) | CLOSED |
| T-02-19 | Tampering | medium | mitigate | Every value reaches SQLite through `?` parameters (`store/announcements.py:48-66`, `store/news.py:49-75`, `store/watchlist.py:72-75`, `store/runs.py:54-76`, `store/futures.py:93-95,120-125`); the only f-string SQL uses validated identifiers (`store/upsert.py:72-92` regex plus `pragma_table_info` check; `store/events.py:206` constant column tuple; `db.py:94` `int()`); `tests/test_no_destructive_sql.py:126` (SQL only in db.py and store/) | CLOSED |
| T-02-20 | Tampering | high | mitigate | Triggers `watchlist_items_no_delete`, `watchlist_items_identity_fixed`, `announcements_no_delete` (`migrations/004_pipeline_core.sql:20-34,90-93`); `PRAGMA recursive_triggers=ON` so REPLACE fires them (`db.py:129-130`); insert-only `ON CONFLICT DO NOTHING` (`announcements.py:51`, `watchlist.py:74`); `tests/test_no_destructive_sql.py:86-96`; `tests/test_pipeline_tracer.py:258-276` (DELETE, REPLACE, identity rewrites all refused) | CLOSED |
| T-02-21 | Tampering | low | mitigate | `runlog.py:39-44` `one_line` (whitespace and CR/LF collapsed, 300 chars); `store/runs.py:60-67` label, reason, message cut before `fetch_log`; text-log sites use it (`feeds.py:130-136`, `news.py:151-157`, `update.py:254`); `tests/test_pipeline_tracer.py:369,394`. See advisory A-4 | CLOSED |
| T-02-22 | DoS | low | mitigate | `feeds.py:23` 30 s timeout with the 20 MB cap; `feeds.py:116-128` per-item try/except so one feed cannot stop the rest | CLOSED |
| T-02-46 | Tampering | high | mitigate | `update.py:79-92` `_default_connect` and `_default_guards` read `paths.DB_PATH` and `paths.RATE_STATE` at call time; `conftest.py:163-198,232-245`; `tests/test_pipeline_tracer.py:403` | CLOSED |
| T-02-SC | Tampering | high | mitigate | feedparser and requests already locked; `html.parser` is stdlib | CLOSED |

### Plan 02-07 (SEBI, PIB, RBI notifications, seed sync)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-48 | Tampering | medium | mitigate | `store/watchlist.py:72-75` `INSERT ... ON CONFLICT(item_key) DO NOTHING`; identity trigger `004_pipeline_core.sql:26-34`; `tests/test_seed_sync.py:77` | CLOSED |
| T-02-49 | DoS | medium | mitigate | `update.py:247-257` seed load and sync wrapped, logged as `watchlist_seed` with reason `seed_unreadable`, steps continue from the database; `tests/test_seed_sync.py:142`, `tests/test_pipeline_tracer.py:331` | CLOSED |
| T-02-50 | Tampering | low | mitigate | `rss_feeds.py:120-121,225-226` `FeedLanguageError`, mapped to `not_english` (`feeds.py:80-83`); `published_raw` kept verbatim with `date_precision` (`rss_feeds.py:162-165,200-203,239-242`); `tests/test_rss_feeds.py:101,132` | CLOSED |
| T-02-51 | Repudiation | low | mitigate | `feeds.py:95-101` "no overlap with stored items; items may have been missed"; three daily starts (`register_nightly_task.ps1:19`, dry-run shows 08:00, 14:00, 20:30); `tests/test_rss_feeds.py:173` | CLOSED |
| T-02-SC | Tampering | high | mitigate | See T-02-SC row below | CLOSED |

### Plan 02-08 (Task Scheduler registration)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-23 | Info disclosure | high | mitigate | `scripts/register_nightly_task.ps1:55` `-LogonType Interactive -RunLevel Limited`; no `-Password`, `-Credential`, `S4U`, `WakeToRun` anywhere in the .ps1 or .bat files (grep, and `tests/test_register_task_script.py:48-51`); dry-run confirms Interactive; the task is not registered on this PC (Claude never registered it) | CLOSED |
| T-02-24 | EoP | medium | mitigate | `register_nightly_task.ps1:55` `RunLevel Limited`; "Highest" absent (`tests/test_register_task_script.py:48-51`); dry-run prints RunLevel Limited | CLOSED |
| T-02-25 | Tampering | low | accept | See Accepted Risks Log AR-2 | CLOSED (accepted) |
| T-02-26 | DoS | low | mitigate | `register_nightly_task.ps1:52-53` `-MultipleInstances IgnoreNew`, `-ExecutionTimeLimit (New-TimeSpan -Hours 1)`; dry-run prints IgnoreNew and PT1H; Python run lock (T-02-13) | CLOSED |
| T-02-SC | Tampering | high | mitigate | ScheduledTasks module is built in; nothing installed | CLOSED |

### Plan 02-09 (futures parse and store)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-27 | Tampering | high | mitigate | `loaders/mcx_bhavcopy.py:102-119,189-250` gate: div present and JSON list of dicts, at least `MIN_FUTCOM_ROWS=50` (:40), required columns (:169-172), one row Date equal to day-first `hdnUCDate`, not future, not older than 10 days (:230-236), unique (symbol, expiry) (:175-186); the gate runs before any store (`bhavcopy.py:290-324`); `tests/test_bhavcopy_loader.py:103-179` one test per reason code | CLOSED |
| T-02-28 | Tampering | medium | mitigate | `pipeline/rawstore.py:41-51` name is `<stem>_<UTC time>_<secrets.token_hex(3)><suffix>` with a temp file and `os.replace`; callers pass constants or a `date.isoformat()` (`bhavcopy.py:391-396`), never response text; `tests/test_futures_store.py:217` | CLOSED |
| T-02-29 | Tampering | high | mitigate | `migrations/005_mcx_futures.sql:40-43,57-60` no-delete triggers; `recursive_triggers=ON` (`db.py:130`); static scan `tests/test_no_destructive_sql.py:86-96`; `tests/test_futures_store.py:189` | CLOSED |
| T-02-30 | DoS | low | mitigate | 20 MB fetch cap bounds `json.loads` (`http_fetch.py:84,146-154`; `mcx_bhavcopy.py:111`); any other parse exception, including recursion errors, is caught as `parse_error` (`bhavcopy.py:302-306`, `:484-488`) | CLOSED |
| T-02-SC | Tampering | high | mitigate | gzip, json, re, secrets are stdlib | CLOSED |

### Plan 02-10 (nightly MCX step)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-31 | DoS | high | mitigate | `pipeline/bhavcopy.py:213-220` skip when the expected session is stored; `:222-233` cap of 3 no-new-date fetches per IST day (`:87`); `:236-249` refuse below `MIN_REQUESTS_LEFT=2` or during cooldown; `:252-271` one warm-up and one page GET, `max_hops=0`, rate guard before each; failure records a hard or soft block and sets `mcx_stopped` (`:151-181`); `tests/test_bhavcopy_step.py:222,252,363,371,389` assert zero requests on every skip path. Live proof: run 2 of plan 02-14 made no MCX request (guard count stayed 8) | CLOSED |
| T-02-32 | Repudiation | medium | mitigate | `bhavcopy.py:326-331,137-144` possible-gap message after each new snapshot; a bad MCX result makes the run `partial` (`common.py:18,40-43`, `update.py:181-188`); `tests/test_bhavcopy_step.py:397,413,434` | CLOSED 2026-12-15 after the CR-01 fix (`bad_envelope`); see Open Threats section for the original finding |
| T-02-33 | Tampering | medium | mitigate | `bhavcopy.py:279-289` raw page saved before `parse_page` (:291); `raw_file` kept on gate failures (:297,:301,:305); `tests/test_bhavcopy_step.py:286,303` | CLOSED |
| T-02-SC | Tampering | high | mitigate | mcxdata already locked | CLOSED |

### Plan 02-11 (Google News)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-34 | DoS | medium | mitigate | `guards.py:83` gnews 8 s spacing and 600 s cooldown; `pipeline/news.py:85-89` 429 calls `record_block` (default 600 s) and returns True, `:138-140` remaining searches blocked as `stopped_after_429`; `tests/test_google_news.py:429,482` | CLOSED |
| T-02-35 | Spoofing | medium | mitigate | `news.py:79` `allowed=is_google_news_url` (`loaders/google_news.py:57-60`, https and `news.google.com` only); `tests/test_google_news.py:548` | CLOSED |
| T-02-36 | Tampering | medium | mitigate | `migrations/006_news.sql:11` `story_key UNIQUE`, `:34` hits primary key, `:28` `title_key` index is non-unique (no title merge), `:37-46` no-delete triggers; `store/news.py:52,73-74` `ON CONFLICT DO NOTHING`; `tests/test_google_news.py:288,325,360` | CLOSED |
| T-02-37 | Tampering | low | mitigate | Parameterised SQL (`store/news.py:49-75`); titles collapsed to one line (`google_news.py:71-72`); query URL-encoded and window `int()`-coerced (`google_news.py:48-54`); log text via `one_line` (`news.py:136,151-157`); `tests/test_google_news.py:273,614` | CLOSED |
| T-02-SC | Tampering | high | mitigate | feedparser already locked | CLOSED |

### Plan 02-12 (30-day catch-up)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-38 | DoS | high | mitigate | `pipeline/bhavcopy.py:529-530` budget `min(CATCHUP_MAX_PER_RUN=4, left - CATCHUP_RESERVE=2)`; each request through `mcx.acquire` (10 s spacing, `:453`); every failure returns `keep_going=False` (`:456-458,483,488`); catch-up only after a new page snapshot (`:192`, `:516-517`); holidays remembered (`:490-495`); `tests/test_bhavcopy_catchup.py:406,424,434,451,467,560` | CLOSED |
| T-02-39 | Tampering | high | mitigate | `loaders/mcx_bhavcopy.py:305-314` every FUTCOM row Date must equal the requested date (`date_mismatch`), `:315-317` row floor and duplicate checks reused; `bhavcopy.py:471-477` an unusable answer writes only a ledger note and its raw file; `store/futures.py:104-131` ledger-only insert is `DO NOTHING`; `tests/test_bhavcopy_catchup.py:278,299,524` | CLOSED |
| T-02-54 | DoS | medium | mitigate | `bhavcopy.py:346-361,520-522` any ledger status removes a date from the candidates; `:490-495` no_data; `:404-417` 404 recorded unusable with `http_404`; `:456-488` the run stops after one unusable or 404 answer; `tests/test_bhavcopy_catchup.py:504,578` | CLOSED (A-8 resolved 2026-12-15: a 404 is now a block, no ledger row) |
| T-02-40 | Tampering | medium | mitigate | Recorded gate line `docs/sources/mcx_bhavcopy.md:9` "Past-date bhavcopy: works ..." exists before the catch-up code (`bhavcopy.py:91-105` uses the endpoint the retry proved); `tests/test_bhavcopy_catchup.py:690` request shape matches the retry | CLOSED |
| T-02-SC | Tampering | high | mitigate | No package added | CLOSED |

### Plan 02-13 (network wait, isolation proofs)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-43 | DoS | medium | mitigate | `update.py:106-143` `wait_for_network` with a bare TCP probe (300 s deadline, 15 s interval, `:63-69`), `:207-224` a run still offline logs `no_network` and fetches nothing; `register_nightly_task.ps1:53` `-RunOnlyIfNetworkAvailable`; `tests/test_update_isolation.py:460,492,519` | CLOSED |
| T-02-44 | Tampering | high | mitigate | Run lock (T-02-13) plus database uniqueness: `announcements.py:51`, `news.py:52,73-74`, `watchlist.py:74`, contract primary key `005_mcx_futures.sql:35`; `tests/test_update_concurrency.py:246,268` | CLOSED |
| T-02-52 | Tampering | high | mitigate | `tests/test_update_concurrency.py:83-150` child processes take every path as an argument, patch socket connect themselves and self-check the refusal before running; `tests/test_update_isolation.py` `World` builds the whole fake outside world | CLOSED |
| T-02-SC | Tampering | high | mitigate | No package added | CLOSED |

### Plan 02-14 (first live collection)

| Threat | Category | Sev | Disp | Evidence | Verdict |
|--------|----------|-----|------|----------|---------|
| T-02-41 | Tampering | high | mitigate | Backup file `data/backups/mcx_research_pre_phase2_20261215.db` exists (49,152 bytes, git-ignored); `02-14-SUMMARY.md` records sqlite3 backup API, backup user_version 3 and integrity_check ok, after-run integrity_check ok; migrations are additive and atomic per file (`db.py:83-98`, `tests/test_no_destructive_sql.py:114`). See advisory A-5 | CLOSED |
| T-02-42 | DoS | high | mitigate | `02-14-SUMMARY.md`: recorded go-ahead before any request, exactly two runs, precondition on guard budget and cooldown; run 2 skipped MCX with `snapshot_stored` (code `bhavcopy.py:213-220`), and `data/rate_state.json` MCX count is still 8 for 2026-12-15 | CLOSED |
| T-02-45 | Info disclosure | low | mitigate | `.gitignore:11,14,18,23`; `git check-ignore` matches db, wal, shm, rate state, lock, backups, raw captures and `logs/update.log`; `git status --porcelain` lists nothing under data/ or logs/ | CLOSED |
| T-02-53 | EoP | medium | mitigate | `02-14-SUMMARY.md` "Task 1": blocking-human checkpoint, reply recorded verbatim ("go (Recommended)", 2026-12-15 about 23:21 IST) before Task 2; `02-CONTEXT.md` holds no standing approval for this run (D-01 covers only the 2026-12-15 past-date retry); scheduled task not registered | CLOSED |
| T-02-SC | Tampering | high | mitigate | No package added | CLOSED |

### T-02-SC (supply chain, repeated in all 14 plans)

| Evidence | Verdict |
|----------|---------|
| `git log -- pyproject.toml` shows only e2ee85e and 403be1c; `git log -- uv.lock` shows only 403be1c (all Phase 1 or earlier); `pyproject.toml` pins `mcx-data==1.2.0`, `uv.lock` pins feedparser 6.0.14; `update.bat:9-14` has no `uv sync` or `pip`; `run.bat` is the only place that syncs, and uses `uv sync --frozen`; `scripts/register_nightly_task.ps1` and `register_task.bat` download and install nothing | CLOSED |

## Open Threats (non-blocking, below the `high` threshold)

| Threat | Category | Sev | Mitigation expected | What is missing | Files searched | Closing action |
|--------|----------|-----|---------------------|-----------------|----------------|----------------|
| T-02-32 | Repudiation | medium | A missed trading day does not go unnoticed: possible-gap message after every new snapshot, run status `partial` on any MCX failure | The past-date parser treats any JSON object that merely has an `IsSuccess` or `Data` key as a valid envelope. `json_data_rows` returns `[]` at `loaders/mcx_bhavcopy.py:267-268` whatever `IsSuccess` says, so `parse_past_response` returns `None` (:296-297), `_catchup_one` calls `record_no_data` (`pipeline/bhavcopy.py:490-495`), the fetch_log row says `ok / no_data` ("holiday?"), no MCX failure is recorded, and `catchup_candidates` never asks for that date again (`bhavcopy.py:346-361,520-522`). Reproduced offline: `parse_past_response(b'{"IsSuccess": false, "Message": "Internal error", "Data": null}', requested=...)` and the "Too many requests" body both return `None`. Tests only cover `IsSuccess: true` with empty data. The page-step gap message still fires when a new snapshot follows a gap (`bhavcopy.py:326-331`), but a date in the older part of the window (and every date on the very first snapshot, where `previous` is None) is lost silently | `loaders/mcx_bhavcopy.py`, `pipeline/bhavcopy.py`, `store/futures.py`, `tests/test_bhavcopy_catchup.py`, `tests/test_bhavcopy_loader.py` | Treat `IsSuccess` present and not `True` as a server-state answer (raise a `BhavcopyValidationError` such as `bad_envelope`, so the catch-up records a block and writes no ledger row), allow `no_data` only for `IsSuccess is True` with empty `Data`, and add both failing bodies as tests |

Only blocking-open threats count toward `threats_open`; this one does not.

## Accepted Risks Log

| ID | Threat | Severity | Rationale | Check at audit |
|----|--------|----------|-----------|----------------|
| AR-1 | T-02-16 log content | low | `logs/update.log` stays on this PC and holds public headlines, feed names and error text; the project has no secrets, no account and no personal data to log | `.gitignore:23-24` ignores `logs/*`; secrets scan of tracked files found none; the only identifying value sent out is the User-Agent `mcx-research/0.2 (personal research tool)` (`update.py:63`) |
| AR-2 | T-02-25 `-ExecutionPolicy Bypass` | low | Bypass is applied for one committed, local, reviewed file, run by Ankesh once | `register_task.bat:7` runs `-File "%~dp0scripts\register_nightly_task.ps1"` with `-NoProfile` (arguments bind to typed script parameters, not to code); the .ps1 has no `Invoke-WebRequest`, `Invoke-Expression`, `DownloadString`, `curl`, `wget`, `-EncodedCommand`, `Set-ExecutionPolicy` or credential switch (grep) |

## Unregistered Flags

None. Every `## Threat Flags` section in the 14 SUMMARY files says "None" or maps to a registered
threat (02-13: the bare TCP probe to news.google.com:443 is the T-02-43 mitigation). One disclosed
procedural note: the 02-14 run opened one bare TCP connection to www.mcxindia.com:443 (no HTTP
request) to check the PC was online. It is not in the code and does not use the guard budget.

## Advisories (not open threats, no action required to ship)

| ID | Sev | Observation | Suggested hardening |
|----|-----|-------------|---------------------|
| A-1 | low | The 20 MB cap in `http_fetch.fetch` is applied after `resp.content` is fully read (no `stream=True`), and a requests timeout is per socket read, not a total deadline. A slow or huge answer from an official host would still be buffered. Bounded in practice by fixed official hosts over https, the 1 h task limit and the run lock | Stream with `iter_content` and stop at `max_bytes` when a user-editable source is added |
| A-2 | low | The MCX warm-up GET happens inside the third-party `mcxdata.session._warmup` (`.venv/.../mcxdata/session.py:99-109`), which follows redirects by default and is outside `http_fetch`'s allowlist. It is a fixed MCX URL, sends no credentials and discards the body | None needed; note it if the library is ever replaced |
| A-3 | low | The test network blocker patches Python sockets only; libcurl (curl_cffi, used by mcxdata) would bypass it. Safe today because every pipeline test passes a fake `mcx_session_factory` (`tests/test_google_news.py:152` raises if one is built) | Add an autouse fixture that patches `mcx_research.pipeline.update._default_mcx_session` to raise |
| A-4 | low | `log.exception` (`update.py:264,324,353`) writes full tracebacks with unsanitised exception text; all other log paths use `one_line`. The text comes from internal failures, not feed content | Add a log formatter that escapes CR and LF |
| A-5 | low | `db.connect()` migrates on every connect (`db.py:131`) with no automatic backup; the pre-migration backup was a one-time manual step in plan 02-14 | Take a backup automatically before migrations 007 and later |
| A-6 | info | `check_feed_url` and `is_google_news_url` do not restrict ports; `fetch()` itself trusts the caller to vet the first URL. The host allowlist still holds, and today every caller vets or builds a fixed URL | Validate the first URL inside `fetch()` when a generic or user-added source arrives |
| A-7 | info | `save_gz` trusts the caller for `subdir`, `stem`, `suffix` (stated in its docstring); all callers pass constants or a date. The MCX page regex `BHAV_DIV_RE` can be quadratic on adversarial text but is bounded by the 20 MB cap and the fixed host. Titles are stored as plain text; the later UI must escape them (a React front end does by default) | Keep in mind for Phase 3+ when a UI renders titles or when `save_gz` gets a new caller |
| A-8 | low | **Design caveat on T-02-54 (CR-02 and WR-01 in `02-REVIEW.md`).** The plan text requires a past-date 404 to write an `unusable/http_404` ledger row (`bhavcopy.py:404-417`), and that is what the code does, so the mitigation is present. But 404 is also MCX's block signal, and every ledger row is permanent (no retry, no importer in src/): a blocked night burns one date, about 21 nights burn the 30-day window. The offsetting fact: the long cooldown and the stop-after-one-request rule limit the burn to one date per night | Treat a past-date 404 like a 403 (block, no ledger row) and let `unusable` rows be retried after a few days; update `tests/test_bhavcopy_catchup.py:560,578` |
| A-9 | low | `to_float("inf")` and `to_float("1e999")` return infinity (verified), and nothing in `parse_page` or `parse_past_response` rejects non-finite or negative values on traded rows, so a corrupt cell could be stored as a REAL. The declared T-02-27 gate list (div, JSON, 50 rows, date, uniqueness, columns) is all present and does not promise numeric checks (IN-05 in the review) | Treat non-finite values as blank and add a warning when a traded row has a NULL or negative close |
| A-10 | low | Only MCX (all failures) and Google News (429 only) start a cooldown. A 403, 429 or 5xx from RBI, SEBI, PIB, or a 403 or 5xx from Google News, is logged and retried on the next run (WR-07 in the review). The `rss` guard keeps 3 s spacing, so volume stays low and no declared threat requires more | Call `record_block` for the `rss` and `gnews` guards on 403, 429 and 5xx |

## Sign-off

- Threats: 55 total, 54 closed, 1 open non-blocking (T-02-32, medium), 0 open blocking.
- `threats_open: 0` at `block_on: high`, ASVS level 1. The gate passes; fixing CR-01 closes T-02-32.
- Auditor wrote only this file; no implementation file was changed and no git state was altered.

## Update 2026-12-15

T-02-32 closed by the CR-01 fix (`IsSuccess` not true raises `bad_envelope`, handled as a block, no ledger row). Advisory A-8 resolved by the CR-02 fix (a past-date 404 is a block, no ledger row). 55/55 threats closed.

## Re-audit 2026-12-16 (State A, after the review fixes and WR-06)

Re-audited by gsd-security-auditor (Sonnet) at HEAD 578ff5f against the current code: **SECURED, 55/55 closed, threats_open 0**. Every evidence line was re-checked (current line numbers in the auditor's report); T-02-32 confirmed closed by running the parser; advisories A-8 and A-9 resolved, A-10 narrowed (feed-host 403/429 cooldown, Google 403 acts like 429). WR-06 (later daily runs continue the catch-up) keeps the MCX DoS controls: 12-per-IST-day hard cap in `acquire`, 10 s spacing, cooldown check before any request, stop on block, no catch-up after a failed or blocked page. T-02-38's wording ("only after a new page fetch") is relaxed by Ankesh's 2026-12-16 decision (02-CONTEXT D-03 amendment). The live scheduled task (registered 2026-12-16) matches T-02-23/24/26: Interactive, RunLevel Limited, no stored password, IgnoreNew, PT1H.

Unregistered flags raised by the re-audit, both now fixed:

| Flag | Severity | Finding | Fix |
|------|----------|---------|-----|
| F-1 (= 02-REVIEW CR-R1) | medium | On the WR-06 later-run path the MCX session's warm-up GET was made before `mcx.acquire()`: uncounted, unspaced, outside the reserve (worst case 13 real requests in a day) | FIXED d50e5ad: `acquire()` before building the session, warm-up taken out of the run budget, `session_failed` soft cooldown; tests count the warm-up and prove ≤ 12 real requests per IST day |
| F-2 | low | A malformed feed URL raised `ValueError` outside the per-item try and crashed the whole feeds step | FIXED 147bd98: `_host_of` returns "" and the item is `error/disallowed_url`; `tests/test_feeds_step_bad_url.py` |

New advisory A-11 (info): an envelope with no `IsSuccess` key and empty `Data` is still treated as a holiday (the Phase 1 spike shape); MCX's real envelope always carries `IsSuccess`. Left as is, noted in `parse_past_response`.

Suite after the fixes: 592 passed, 3 skipped.

## Security Audit 2026-12-16

| Metric | Count |
|---|---|
| Threats found | 55 |
| Closed | 55 |
| Open | 0 |
