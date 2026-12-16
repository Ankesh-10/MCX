---
phase: 02-nightly-futures-and-news-collection
reviewed: 2026-12-15T18:30:00Z
depth: standard
files_reviewed: 38
files_reviewed_list:
  - config/watchlist.toml
  - register_task.bat
  - update.bat
  - scripts/register_nightly_task.ps1
  - scripts/source_spike.py
  - src/mcx_research/filelock.py
  - src/mcx_research/paths.py
  - src/mcx_research/loaders/google_news.py
  - src/mcx_research/loaders/guards.py
  - src/mcx_research/loaders/http_fetch.py
  - src/mcx_research/loaders/mcx_bhavcopy.py
  - src/mcx_research/loaders/mcx_quirks.py
  - src/mcx_research/loaders/rate_guard.py
  - src/mcx_research/loaders/rss_feeds.py
  - src/mcx_research/pipeline/bhavcopy.py
  - src/mcx_research/pipeline/common.py
  - src/mcx_research/pipeline/feeds.py
  - src/mcx_research/pipeline/news.py
  - src/mcx_research/pipeline/rawstore.py
  - src/mcx_research/pipeline/runlog.py
  - src/mcx_research/pipeline/update.py
  - src/mcx_research/store/announcements.py
  - src/mcx_research/store/futures.py
  - src/mcx_research/store/news.py
  - src/mcx_research/store/runs.py
  - src/mcx_research/store/timeutil.py
  - src/mcx_research/store/upsert.py
  - src/mcx_research/store/watchlist.py
  - src/mcx_research/store/migrations/004_pipeline_core.sql
  - src/mcx_research/store/migrations/005_mcx_futures.sql
  - src/mcx_research/store/migrations/006_news.sql
  - tests/conftest.py
  - tests/test_bhavcopy_catchup.py
  - tests/test_bhavcopy_step.py
  - tests/test_rate_guard_concurrency.py
  - tests/test_update_concurrency.py
  - tests/test_no_live_db.py
  - tests/test_update_isolation.py
findings:
  critical: 2
  warning: 8
  info: 8
  total: 18
  necessity: 0
status: clean
rereviewed: 2026-12-16
fixreviewed: 2026-12-16
---

# Phase 2: Code Review Report

**Reviewed:** 2026-12-15
**Depth:** standard (read each file; exercised the parser, ran the offline suite and profiled the test fixture)
**Files Reviewed:** 38 (source, scripts, migrations and the tests that carry the risky behaviour; the remaining test modules were skimmed for pattern, not line by line)
**Status:** issues_found

## Summary

The phase is solid in the places that were hardest: the rate guard now does its read-modify-write under a cross-process byte lock (WR-02 of Phase 1 is genuinely fixed), the MCX request budget holds in every path I traced (worst case in one IST day is 3 stale fetches = 6 requests, or 2 stale + 1 new + 4 catch-up = 10, both under 12, and `acquire()` re-checks the cap anyway), per-step isolation works, migrations 004-006 are additive with delete guards, writes use parameterised SQL, raw file names are generated, redirects are allowlisted per hop, and the fill-only upsert is idempotent for re-fetched snapshots.

The two real problems are both in the past-date catch-up: it can write a **permanent** "this date has no data / is unusable" ledger row for a date that MCX never actually answered. Nothing in the code or the schema can ever retry such a date, and the manual CSV import that the docs name as the fallback does not exist yet. That is silent, unrecoverable-by-the-app loss of exactly the history this phase exists to protect, so both are BLOCKERs.

The test-suite slowdown (about 4.5 s to about 144 s measured) IS caused by the autouse `_redirect_live_paths` fixture, and the cause is a single line (`Path(file).resolve()` over every module in `sys.modules`). See WR-02 for the measured numbers and a cheap fix.

Offline run: `uv run --frozen pytest` gave 479 passed, 3 skipped in 144 s.

No necessity findings (the legacy-state carry-over and the single-host redirect checks all defend states that can occur here).

## Critical Issues

### CR-01: An MCX error or non-success envelope is stored as a permanent "holiday" (`no_data`), and the date is never asked again

**File:** `src/mcx_research/loaders/mcx_bhavcopy.py:253-269` (and `:296-297`), `src/mcx_research/pipeline/bhavcopy.py:490-495`, `src/mcx_research/store/futures.py:134-140`, `src/mcx_research/pipeline/bhavcopy.py:349-361`
**Issue:** `json_data_rows` returns `[]` for any dict that merely contains the key `"Data"` or `"IsSuccess"`, without looking at the value of `IsSuccess`. `parse_past_response` turns `[]` into `None` ("valid empty answer"), and `_catchup_one` then calls `record_no_data`, which writes a `no_data` ledger row. `catchup_candidates` skips every date that has a ledger row of any status, so the date is never requested again. I confirmed this by running the parser:

```
parse_past_response(b'{"IsSuccess": false, "Message": "Internal error", "Data": null}', requested=date(2026,12,10))  -> None
parse_past_response(b'{"IsSuccess": false, "Message": "Too many requests"}',            requested=date(2026,12,10))  -> None
```

Both come back as "holiday". The tests only cover `IsSuccess: true` with empty data (`tests/test_bhavcopy_catchup.py:82,242,272`), so this path is untested. MCX's own endpoints answer a transient server fault or an overloaded/limited state with exactly this kind of 200-with-envelope, and a status of "ok / no_data" is also logged as a success in `fetch_log`, so the run looks healthy.
**Failure scenario:** MCX has a bad minute during the catch-up. One real trading day in the 30-day window is stamped `no_data`, the run reports ok, the date is never retried, and that day of futures history is permanently missing from the database. The page endpoint cannot return it later (it holds one session) and the planned manual CSV import is not built.
**Fix:**
```python
# loaders/mcx_bhavcopy.py
def json_data_rows(obj):
    ...
    if isinstance(obj, dict):
        if obj.get("IsSuccess") is False:
            return None            # -> parse_past_response raises not_json/bad_envelope
        data = obj.get("Data", obj.get("data"))
        ...
```
and make `parse_past_response` raise `BhavcopyValidationError("bad_envelope", ...)` (a server-state reason that blocks the catch-up and writes no ledger row) when `IsSuccess` is present and not `True`. Only an envelope with `IsSuccess is True` and an empty `Data` should mean "no data". Add the two failing bodies above as tests. Optionally also require the empty answer to be for a weekday and keep `no_data` re-checkable (see WR-01).

**Status: FIXED (2026-12-15).** `parse_past_response` raises `bad_envelope` when `IsSuccess` is present and not `true`; the catch-up records a block and writes no ledger row. Tests: `test_parse_past_failed_envelope_is_not_a_holiday`, `test_failed_envelope_date_is_asked_again_next_night`, server-state parametrisation.

### CR-02: A past-date HTTP 404 permanently marks the requested date `unusable`, although 404 is MCX's block signal

**File:** `src/mcx_research/pipeline/bhavcopy.py:403-417`, `src/mcx_research/store/futures.py:143-158`, `tests/test_bhavcopy_catchup.py:560-583`
**Issue:** In `_past_fetch_failure`, a 404 starts the long cooldown AND calls `record_unusable(day, reason="http_404")`. `http_fetch` and the docs both treat a 404 on `www.mcxindia.com` as the WAF block response (Phase 1 Pitfall 1: calls 3+ return 403, then 404), and the one 404 that was actually observed in Phase 1 (`docs/sources/mcx_bhavcopy.md:69-70`) was a wrong URL, not "no data for that date". So a 404 says something about the server state or the URL, never about the date. The 403 branch is handled correctly (date left alone, `tests/test_bhavcopy_catchup.py:test_403_blocks_without_marking_the_date`); the 404 branch contradicts it, and the test suite encodes the contradiction (`test_block_stops_catchup`, `test_404_date_does_not_hold_older_gaps`).
**Failure scenario:** Akamai blocks the nightly run, or MCX renames `GetDateWiseBhavCopy`. Every night one more recent weekday is burned to `unusable`; after about 21 nights the whole 30-day window is marked unusable, the catch-up goes silent ("no_candidates"), and fixing the URL afterwards cannot revive it because `catchup_candidates` excludes every date that has a ledger row. No code path ever clears the row.
**Fix:** Treat 404 exactly like 403: record the hard block, stop the run, write NO ledger row.
```python
if fetched.cooldown == "hard":
    reason = f"http_{status}" if status not in (None, 200) else "html_instead_of_json"
    mcx.record_block(reason)
    return _stop(ctx, _cresult(day, "blocked", reason, fetched.note, http_status=status))
```
Keep the raw 404 body (if any) in `data/raw` for diagnosis, but do not touch the ledger. Update the two tests accordingly.

## Warnings

**Status: FIXED (2026-12-15).** A past-date 404 is now a block like a 403: hard cooldown, raw body kept, no ledger row, the date is asked again on a later night. Tests changed: `test_block_stops_catchup`, `test_404_with_empty_body_has_no_raw_file`, `test_404_date_is_asked_again_next_night` (replaces `test_404_date_does_not_hold_older_gaps`).

### WR-01: `no_data` and `unusable` ledger rows are permanent: no retry, no expiry, no tool to clear them

**File:** `src/mcx_research/pipeline/bhavcopy.py:471-477`, `src/mcx_research/loaders/mcx_bhavcopy.py:48`, `src/mcx_research/store/futures.py:104-131`, `src/mcx_research/store/migrations/005_mcx_futures.sql:49`
**Issue:** Even after CR-01 and CR-02 are fixed, `PER_DATE_REASONS` (`date_mismatch`, `too_few_rows`, `missing_columns`, `duplicate_contract`) and `bad_value` all call `record_unusable`. `too_few_rows` is literally described as "truncated answer?" in its own message, and `missing_columns`/`bad_value` are far more likely to mean MCX changed the format (affecting every date) than to be a property of one date. After one bad night, every date asked that night is excluded for good. The schema allows source `manual_csv` but no importer exists in `src/`, so there is no route out except hand-written SQL.
**Fix:** Make `unusable` retryable: store an attempt counter or `first_fetched_at` in the ledger note and let `catchup_candidates` re-offer an `unusable` date after e.g. 3 days or up to 3 attempts; treat `too_few_rows`, `missing_columns` and `bad_value` as server-state (block, no ledger row) rather than per-date. Keep `no_data` re-checkable once for weekdays. Also add the manual CSV import (or a small `store.futures.reset_ledger_day()` guarded by an explicit CLI flag) before relying on "manual import is the fallback" in the log messages.

**Status: FIXED (2026-12-15), in part.** An unusable date is asked again after 3 days, up to 3 attempts in all (`retryable_unusable`, `UNUSABLE_RETRY_AFTER_DAYS`, `UNUSABLE_MAX_ATTEMPTS`). The attempt count and last date live in the ledger note (`"<reason>; attempts=N; last=<date>"`), so no migration was needed. Not done: per-date reasons stay per-date, because a block would stall the catch-up on one bad date until it leaves the window. Also not done: a `no_data` re-check and a manual CSV import or ledger reset tool. Tests: `test_record_unusable_counts_attempts`, `test_retryable_unusable_waits_and_gives_up`, `test_unusable_date_is_asked_again_after_three_days`, `test_unusable_retry_failing_again_counts_an_attempt`.

### WR-02: The suite is about 30x slower because of the autouse `_redirect_live_paths` fixture (measured), and it can be made nearly free

**File:** `tests/conftest.py:134-149` (`_watched_modules`), `tests/conftest.py:163-198`
**Issue:** Yes, the fixture is the cause. `_watched_modules()` runs for every one of the 479 tests and, for each of the ~1,470 modules in `sys.modules` that has a `__file__` (pandas, numpy, scipy, sklearn, curl_cffi, pytest, ...), it calls `Path(file).resolve()` just to check whether the module lives under `scripts/`. `resolve()` is a filesystem call on Windows. I measured 0.37 s per call with the stack loaded (`1534 modules, 1470 with __file__`), and the pytest `--durations` output shows a roughly 0.4 s "setup" on almost every test, including tests that are pure functions (`test_guards.py::test_make_guards_settings`, `test_rate_guard.py::test_block_cooldown_is_required`). 479 x ~0.3 s accounts for the ~140 s; the total of all "call" phases is only a few seconds (the slowest real test is 2.6 s). cProfile on three trivial tests attributes 0.66 s of 3.2 s to `_watched_modules` alone.
**Fix (cheapest first):**
1. Do not touch non-project modules at all: replace the second branch with a name check, no `resolve()`:
```python
_WATCHED_ROOTS = ("mcx_research", "source_spike")   # scripts/ modules loaded by name
def _watched_modules():
    for name, module in list(sys.modules.items()):
        if module is not None and name.split(".")[0] in _WATCHED_ROOTS:
            yield name, module
```
2. Better: compute the patch list once per session. A `scope="session"` fixture scans the project modules a single time and returns `[(module, attr, live_value)]` plus `[(func, defaults, kwdefaults)]` for the entries that actually hold a live path (a handful). The per-test autouse fixture then only does those few `monkeypatch.setattr` calls.
3. Best long term: stop rewriting `__defaults__` at all. Resolve paths inside the function (`path: Path | None = None` then `path or paths.DB_PATH`, the way `update.py` already does for `_default_connect`) and point the live paths at a temp folder with one `MCX_DATA_DIR` environment variable read by `paths.py`. The conftest then only sets that variable. Expected suite time back to well under 10 s.

**Status: FIXED (2026-12-15).** `_watched_modules` resolves each module file once per session (`_in_scripts` cache), not before every test. The full suite went from about 97 s to about 22 s (491 passed, 3 skipped).

### WR-03: The whole run, including the irrecoverable MCX step, is gated on one probe host (`news.google.com:443`)

**File:** `src/mcx_research/pipeline/update.py:66,106-118,210-224`
**Issue:** `wait_for_network` succeeds only if a TCP connect to `news.google.com:443` works. If that one name does not resolve or is blocked (ISP/DNS hiccup, Google outage, a router filter), the run ends `failed / no_network` after 300 s and nothing else is attempted, although MCX, RBI, SEBI and PIB may be perfectly reachable. The page that is lost is the one that is only retrievable for about a day (catch-up covers 30 days, but only 4 per night and only after a new snapshot).
**Fix:** Probe several independent hosts and succeed on the first that connects, e.g. `("news.google.com", 443)`, `("www.rbi.org.in", 443)`, `("1.1.1.1", 443)`. All are bare TCP connects, so MCX is still not contacted.

**Status: FIXED (2026-12-16).** `default_network_probe` tries `NETWORK_PROBE_ADDRESSES` in order (news.google.com, www.rbi.org.in, www.sebi.gov.in; never MCX) and succeeds on the first connect. Tests: `test_probe_tries_the_next_host_when_one_fails`, `test_probe_is_false_only_when_every_host_fails`, `test_probe_hosts_never_include_mcx`.

### WR-04: A failing `log_fetch` aborts every remaining step (isolation hole)

**File:** `src/mcx_research/pipeline/update.py:234-245,259-267`
**Issue:** `record()` (which calls `log_fetch`) is not inside any `try`. If the DB is busy past the 5 s busy timeout or the disk is full while writing one result, the `OperationalError` escapes the `for name, step` loop, so the feeds and news steps never run, and the run row is closed as `failed` with no record of why. Step crashes are isolated; their logging is not.
**Fix:** Wrap the body of `record()` (and the seed-failure `record`) in `try/except Exception: log.exception(...)` so a logging failure is logged to the file and the loop continues. Keep the in-memory `results` list authoritative for the run status.

**Status: FIXED (2026-12-16).** `record()` catches a failing `log_fetch`, logs it with a traceback and carries on; the in-memory results still decide the run status. Test: `test_log_failure_does_not_stop_later_steps`.

### WR-05: `close_mcx_session()` closes mcx-data's process-wide singleton session

**File:** `src/mcx_research/pipeline/update.py:95-103,277`, `src/mcx_research/pipeline/common.py:85-92`
**Issue:** `mcxdata.session.get_session()` caches the session in a module global (`_SESSION`) and never rebuilds it. `RunContext.close_mcx_session()` closes that same object at the end of every run. In the CLI/Task Scheduler case (one process per run) that is harmless. Phase 4's in-app update button will call `run_update` repeatedly in one server process: the second run gets the already-closed session, every MCX request fails with a connection error, the guard records a 120 s soft block and nothing is stored, with no warm-up counted for that run. This is latent today but is certain to bite when the UI wires in.
**Fix:** Do not close the singleton (`close_mcx_session` should just drop the reference), or build the session via `mcxdata.session._build_session()` so each run owns its session and its warm-up is counted by `mcx.acquire()` as designed.

**Status: FIXED (2026-12-16).** `_default_mcx_session` calls `mcxdata.session.reset_session()` before and after `get_session()`, so every run builds and warms up its own session and no closed session stays cached in the process. Test: `test_each_run_gets_a_fresh_mcx_session`.

### WR-06: The catch-up only runs right after a new page snapshot, so most of the daily budget is never used and backlog drains 4 days per night

**File:** `src/mcx_research/pipeline/bhavcopy.py:184-202,216-220`
**Issue:** `run_bhavcopy` runs `run_catchup` only when the page step stored a NEW snapshot. The 14:00 / 20:30 / log-on runs skip with `snapshot_stored`, so a day normally spends 6 of the 12 allowed MCX requests, and a missed week is repaired at 4 days per night. If the new-snapshot run happens while MCX is blocked or the page step fails that day, no catch-up happens at all that day. With a 30-day window and 4 per night this still converges, but an outage of more than about 25 weekdays loses days to the window while budget sat unused.
**Fix:** Run the catch-up whenever MCX is not stopped and candidates exist (it already has its own budget and `CATCHUP_RESERVE`), independent of the page result; keep the "never after a page failure" rule via `ctx.mcx_stopped`. At minimum, let the later daily runs continue the backlog.

**Status: FIXED (2026-12-16) by Ankesh's decision (YES to the proposal).** When today's page snapshot is already stored (page step skipped with `snapshot_stored`), the 14:00 / 20:30 / log-on runs continue the past-date catch-up within the same budget and reserve: at most 4 per run, never more than 12 MCX requests per IST day (the RateGuard cap), `CATCHUP_RESERVE`, the 10 s spacing and all cooldowns kept. No catch-up after a page failure or block, with `ctx.mcx_stopped`, while the guard is cooling down, or when the page step skipped for another reason. D-03 in 02-CONTEXT.md carries the amendment. Tests: `test_later_run_with_stored_snapshot_continues_the_catchup` (replaces the old `test_skipped_page_step_runs_no_catchup`), `test_day_total_never_exceeds_the_cap_across_runs`, `test_later_run_never_exceeds_the_cap_when_the_day_is_nearly_used`, `test_later_run_after_a_block_does_no_catchup`, `test_run_with_mcx_stopped_does_no_catchup_even_with_a_stored_snapshot`, `test_page_step_skipped_for_another_reason_runs_no_catchup`, `test_page_blocked_by_an_earlier_failure_then_a_later_run_does_no_catchup`, `test_failed_or_blocked_page_runs_no_catchup`, `test_no_candidates_means_no_request_on_a_later_run`. Two older tests changed with the rule: `test_server_state_answers_write_no_ledger_row` (the same-day cooldown check now runs one minute later, because a later run after the cooldown now catches up) and `test_skipped_is_not_failure` in test_update_isolation.py (the second run now asks 4 more past dates, still no second page).

### WR-07: Official-feed and Google 5xx/403 failures never start a cooldown

**File:** `src/mcx_research/pipeline/feeds.py:301-324`, `src/mcx_research/pipeline/news.py:217-226`, `src/mcx_research/loaders/guards.py:255-257`
**Issue:** Only `news.py` (HTTP 429) ever calls `record_block` for a non-MCX guard. The `rss` guard defines `block_cooldown_s=300` but nothing starts it: a 403/429/503 from RBI, SEBI or PIB is logged as an error and the next run (3 per day plus every logon) hits the same host again. Google News 5xx/403 is likewise not backed off. Not dangerous at this volume but it defeats the stated "lighter guards" and can get a home IP rate-limited.
**Fix:** In `feeds._run_item`, on `fetched.status in (403, 429)` or any 5xx call `ctx.guards["rss"].record_block(f"HTTP {status}")` and mark the remaining feeds of that host `blocked/stopped_after_...`, as `news.py` does. Same for Google 403/5xx.

**Status: FIXED (2026-12-16), narrowed.** A 403 or 429 from a feed host starts a persisted per-host cooldown (guard `rss:<host>`, 300 s), and that host's other feeds are not asked this run; other hosts go on. Google 403 now acts like 429 (cooldown, stop the remaining searches). 5xx stays an error for that one item, with no cooldown, because stopping a host's other feeds on one passing 5xx would break the UPD-03 isolation matrix. Tests: `test_feed_403_cools_down_its_host_only`, `test_feed_5xx_stays_a_single_error`, `test_google_403_stops_the_remaining_searches`.

### WR-08: Test reliability: tests lock in the flawed 404 behaviour, the live-DB session guard can fail spuriously, and the real HTTP session is never exercised

**File:** `tests/test_bhavcopy_catchup.py:560-583`, `tests/conftest.py:232-245`, `tests/test_no_live_db.py:15-30`
**Issue:**
- `test_block_stops_catchup` and `test_404_date_does_not_hold_older_gaps` assert that a 404 leaves an `unusable` ledger row (CR-02), so a correct fix will fail them and the next editor will be pushed toward the wrong behaviour. There is also no test for a non-success envelope (CR-01).
- `_live_db_untouched` fails the whole session if `data/mcx_research.db` or its `-wal` changed. After `register_task.bat` runs, the 08:00/14:00/20:30 task will change that file during a long test run (the suite now takes 2+ minutes), producing a failure unrelated to any test. It reports the possibility in its message but still fails.
- `test_no_live_db` is a regex scan on test source text; it will not see a path built from `paths.DB_PATH`, an f-string, or `connect(path=...)`.
- Every network-facing test uses a fake session; nothing checks that `curl_cffi`'s real `Session.get` accepts `allow_redirects=False` together with `params`/`headers`/`timeout` as `http_fetch.fetch` passes them, so a signature mismatch would only appear on the first live night.
**Fix:** Change the two tests with CR-02; add the envelope tests with CR-01; make `_live_db_untouched` a warning (`warnings.warn`) or skip it when the scheduled task is registered/running (check the update lock file); add one signature-level test that introspects `curl_cffi.requests.Session.get` (no network) for the keyword arguments `fetch` uses.

## Info

**Status: FIXED (2026-12-16), in part.** The 404 tests and the envelope tests changed with CR-01 and CR-02. `_live_db_untouched` now warns instead of failing when logs/update.log shows a `started_by=scheduler` run during the session. `test_curl_cffi_session_accepts_fetch_arguments` and `test_requests_session_accepts_fetch_arguments` bind the keyword arguments `fetch` passes against the real `Session.request` signatures, with no network. Not done: replacing the `test_no_live_db` regex scan; the runtime redirect in conftest and the live-DB session guard cover that gap.

### IN-01: `_failure` and `_past_fetch_failure` are near duplicates

**File:** `src/mcx_research/pipeline/bhavcopy.py:157-181,399-436`
**Issue:** The hard/soft/other mapping of a failed fetch is copied twice with small differences (the 404 special case in the second, which is CR-02). Duplicated mapping tables drift.
**Fix:** One `_classify_failure(fetched) -> (status, reason, cooldown_s)` helper used by both.

**Status: DEFERRED.** A refactor only; no behaviour change.

### IN-02: The "gaps older than 30 days" note is attached to the first result on every run

**File:** `src/mcx_research/pipeline/bhavcopy.py:371-381,549-550`
**Issue:** `_old_gap_days` is recomputed nightly and appended to the first catch-up row's message each time, so the same text is written to `fetch_log` every night forever.
**Fix:** Only note it when the set of old gaps changed, or log it once at INFO.

**Status: DEFERRED.** Cosmetic log repetition.

### IN-03: Stored feed text is unescaped after tags are stripped

**File:** `src/mcx_research/loaders/rss_feeds.py:105-117`
**Issue:** `html_to_text` strips tags and then runs `html.unescape`, so a summary containing `&lt;script&gt;` is stored as the literal text `<script>`. Harmless in the database; it becomes an XSS issue only if a future page renders summaries without escaping. Script/style element bodies are also kept as text.
**Fix:** Note in the Phase 5/8 UI work that these fields are plain text and must be rendered escaped (React does this by default; do not use `dangerouslySetInnerHTML`). Optionally skip data inside `script`/`style`.

**Status: DEFERRED to the UI phases.** Stored text is plain; render it escaped (React default, no `dangerouslySetInnerHTML`).

### IN-04: The watchlist schema is narrower than the "track anything" goal

**File:** `src/mcx_research/store/migrations/004_pipeline_core.sql:214,275`, `src/mcx_research/store/watchlist.py:221-228`
**Issue:** `announcements.publisher` is `CHECK IN ('RBI','PIB','SEBI')` and `watchlist_items.kind` is `IN ('instrument','search','feed')`; adding another feed publisher later needs a table rebuild, which the add-only migration policy discourages. `_params_for` keeps only `symbol` for instruments, so a Phase 3 Yahoo entry with `ticker = "INR=X"` in the TOML would silently lose its `ticker`. Items are also defaulted to source `mcx` when none is given.
**Fix:** Drop the publisher CHECK (validate in Python), and make `_params_for` copy all scalar keys of the entry except `enabled`/`source`.

**Status: DEFERRED to Phase 3.** Schema and watchlist shape changes are an architecture choice for Phase 3 (Yahoo/FRED entries).

### IN-05: Numeric conversion silently blanks garbage and accepts `inf`

**File:** `src/mcx_research/loaders/mcx_quirks.py:417-441`, `src/mcx_research/loaders/mcx_bhavcopy.py:130-158`
**Issue:** `to_float("N/A")` is `None`, so a traded row with a corrupt `Close` stores NULL without any validation error, and `to_float("inf")`/`"1e999"` returns infinity, which would be stored in a REAL column. There is no sanity check (volume >= 0, close > 0 on traded rows) in `parse_page` or `parse_past_response`.
**Fix:** Treat non-finite results as blank (`math.isfinite`), and warn (in `snapshot.warnings`) when a traded row has a NULL close or a negative value.

**Status: FIXED in part (2026-12-16).** `to_float` blanks NaN, inf and overflow (`math.isfinite`). Not done: the traded-row sanity warning. Test: `test_to_float_blanks_non_finite`.

### IN-06: Saturday special sessions are never caught up

**File:** `src/mcx_research/pipeline/bhavcopy.py:108-113,349-361`
**Issue:** `expected_session` and `catchup_candidates` only consider Monday to Friday, so a Saturday MCX session (these happen) is stored only if the page shows it and is never back-filled.
**Fix:** Acceptable for v1; record in the docs, or include Saturdays as low-priority candidates.

**Status: DEFERRED.** Accepted for v1. Saturday sessions are stored only if the page shows them.

### IN-07: Task registration script edge cases

**File:** `scripts/register_nightly_task.ps1:27-37,52-55,84-85`
**Issue:** `-Remove` is handled before `-DryRun`, so `register_task.bat -Remove -DryRun` removes the task. `New-ScheduledTaskTrigger -AtLogOn -User` and `Register-ScheduledTask` can fail with "Access is denied" without elevation on some machines; `$ErrorActionPreference = 'Stop'` then ends with a raw PowerShell error. The command line breaks if the project path contains `&`.
**Fix:** Check `-DryRun` first; wrap the register call in `try/catch` with a plain-language message; document that a path with `&` is unsupported.

**Status: FIXED (2026-12-16).** `-Remove -DryRun` changes nothing. A failed registration prints a plain message and the "Run as administrator" hint. A project path containing `&` is refused with an explanation. Test: `test_register_script_dry_run_wins_over_remove_and_explains_failures`. Both dry-run forms were run on this PC, and both left the task unregistered.

### IN-08: Small accuracy issues in logging and records

**File:** `src/mcx_research/pipeline/runlog.py:108-110`, `src/mcx_research/pipeline/update.py:238-245`, `src/mcx_research/pipeline/rawstore.py:193`
**Issue:** `LOG_FORMAT` timestamps are the PC's local time ("the PC runs in IST" is an assumption; the start/end lines are explicit IST, the rest are not). `rows_changed` records only `revised` and drops `filled`. The ledger's `raw_sha256` is the hash of the gzip output, which depends on the zlib build, not the page content, so it cannot be compared with the Phase 1 raw hashes.
**Fix:** Use an IST formatter (`logging.Formatter.converter`) or label the zone; log `revised + filled`; hash the uncompressed bytes (or store both).

**Status: FIXED in part (2026-12-16).** `rows_changed` now counts revised + filled. Deferred: an IST log formatter and hashing the uncompressed raw bytes (that would change the meaning of stored hashes).

---

_Reviewed: 2026-12-15_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_


## Re-review 2026-12-16 (incremental, after fixes)

**Depth:** standard. **Diff base:** `git diff cb0fe66 HEAD`. **Method:** read every changed hunk, read the unchanged code it depends on (`RunContext.mcx_session`, `RateGuard`, `mcxdata.session._build_session`), traced the WR-06 path, and ran the touched test modules offline (188 passed).

**Files reviewed:**
- `scripts/register_nightly_task.ps1`
- `src/mcx_research/loaders/mcx_bhavcopy.py`
- `src/mcx_research/loaders/mcx_quirks.py`
- `src/mcx_research/pipeline/bhavcopy.py`
- `src/mcx_research/pipeline/feeds.py`
- `src/mcx_research/pipeline/news.py`
- `src/mcx_research/pipeline/update.py`
- `src/mcx_research/store/events.py`
- `src/mcx_research/store/events_cli.py`
- `src/mcx_research/store/futures.py`
- `src/mcx_research/store/migrations/007_events_guards_trim.sql`
- `tests/conftest.py`, `tests/test_bhavcopy_catchup.py`, `tests/test_db_guards.py`, `tests/test_events_import.py`, `tests/test_no_destructive_sql.py`, `tests/test_review_fixes_02.py`, `tests/test_update_bat_behaviour.py`, `tests/test_update_isolation.py`

**Verdict on the earlier fixes:** CR-02, WR-01 (ledger attempt counting and retry), WR-02, WR-03, WR-04, WR-05, WR-07, WR-08, IN-05, IN-07, IN-08 and the Phase 1 fixes (events ISO date check, possible-duplicate report, whole-text destructive-SQL scan, migration 007) are correct as written; no regression found. CR-01 is correct for the shapes it handles but opens a new risk (WR-R1). WR-06 is NOT fully correct: the later-run catch-up skips the guard for the MCX warm-up request (CR-R1).

### CR-R1: Later-run catch-up makes an uncounted, unspaced MCX warm-up request (WR-06 regression)

**File:** `src/mcx_research/pipeline/bhavcopy.py:482` (call site), `src/mcx_research/pipeline/bhavcopy.py:207-213` (new path), `src/mcx_research/pipeline/common.py:73-83` (contract)
**Issue:** `RunContext.mcx_session()` creates the session lazily, and creating it makes the warm-up GET to mcxindia.com (`mcxdata.session._build_session` calls `_warmup`; the docstring of `mcx_session()` says "call `guards["mcx"].acquire()` first, so the warm-up is counted and rate-limited"). On the new-snapshot path the page step does `mcx.acquire()` and then `ctx.mcx_session()`, so the warm-up is counted. On the new `later_run` path the page step returns early (`snapshot_stored`), so the session does not exist yet, and `_catchup_one` evaluates `ctx.mcx_session()` as an argument of `fetch(...)` BEFORE `before_request=mcx.acquire` runs. Result: every later run that asks at least one past date sends one real MCX request that is not counted against the 12/IST-day cap, is not spaced by the 10 s guard, and is not covered by the `CATCHUP_RESERVE` arithmetic (`budget = min(4, left - 2)` assumes every request is counted). The tests hide it: the fake session factory makes no warm-up, and `test_later_run_with_stored_snapshot_continues_the_catchup` even asserts "four past requests, no page, no warm-up" (`count == 4`), which is false for the real factory. Worst case on a busy day (several later runs plus manual runs) the real total is the counted 10 plus one warm-up per later run, above the 12/day rule and eating the reserve. A second defect on the same line: a failure while building the session (network down, curl_cffi error) is raised outside any `try`, so it reaches `run_catchup`'s generic handler as `catchup_crashed`, no `record_block` cooldown is written, and the next run repeats it, whereas `_run` records `session_failed` with the soft cooldown. `_build_session` can also try up to three warm-ups (curl_cffi, cloudscraper, requests) when the first one fails, all uncounted.
**Fix:** Count the warm-up before creating the session, and reserve it in the budget.
```python
# common.py
@property
def has_mcx_session(self) -> bool:
    return self._mcx_session is not None

# bhavcopy.py, run_catchup(): reserve one request for the warm-up when no session exists yet
needs_warmup = not ctx.has_mcx_session
budget = CATCHUP_MAX_PER_RUN if left is None else min(
    CATCHUP_MAX_PER_RUN, left - CATCHUP_RESERVE - (1 if needs_warmup else 0)
)

# bhavcopy.py, _catchup_one(): build the session through the guard, like _run does
if not ctx.has_mcx_session:
    try:
        mcx.acquire()                 # counts and spaces the warm-up
        session = ctx.mcx_session()
    except GuardRefused as exc:
        return _stop(ctx, _cresult(day, "blocked", "guard_refused", one_line(exc))), False
    except Exception as exc:
        mcx.record_block("session_failed", cooldown_s=MCX_SOFT_COOLDOWN_S)
        return _stop(ctx, _cresult(day, "error", "session_failed",
                                   one_line(f"{type(exc).__name__}: {exc}"))), False
else:
    session = ctx.mcx_session()
```
Make the test factory count a warm-up request through a fake session (as the real one does) and change the later-run tests to expect `count == 5` for the first later run, plus a test that a later run with `left == 3` asks nothing (3 - reserve 2 - warm-up 1 = 0).

**Status:** FIXED 2026-12-16 (commit d50e5ad): `_catchup_one` calls `mcx.acquire()` before `ctx.mcx_session()` when the session is not built (`RunContext.has_mcx_session`), and `run_catchup` takes one request off its budget for the warm-up, so warm-up + past dates <= min(4, left - 2): a later run asks 3 dates, not 4. A failing session build is `session_failed` with the soft cooldown and no past request. The test factory now counts a warm-up request. Tests in `tests/test_bhavcopy_catchup.py`: `test_budget_includes_the_warmup_when_no_session_exists`, `test_later_run_with_stored_snapshot_continues_the_catchup`, `test_later_run_with_three_left_asks_nothing`, `test_later_run_never_exceeds_the_cap_when_the_day_is_nearly_used`, `test_runs_across_a_full_ist_day_never_exceed_twelve_real_requests`, `test_later_run_session_build_failure_is_session_failed_with_a_cooldown`. The old "no warm-up" assertions (`test_later_run_with_stored_snapshot_continues_the_catchup`, `test_day_total_never_exceeds_the_cap_across_runs`, `test_skipped_is_not_failure` in `tests/test_update_isolation.py`) were corrected.

### WR-R1: CR-01 fix turns an unobserved holiday answer into a repeating hard block that stalls all older gaps

**File:** `src/mcx_research/loaders/mcx_bhavcopy.py:295-300`, `src/mcx_research/pipeline/bhavcopy.py:513-519`
**Issue:** `parse_past_response` now raises `bad_envelope` for any `IsSuccess` that is not exactly `true`, and `_catchup_one` answers every non-per-date validation reason with `mcx.record_block(...)` (600 s hard cooldown), no ledger row, `keep_going=False`. 02-12-SUMMARY.md says a real holiday answer was never observed and that MCX may answer one as `IsSuccess: false` with `Data: null` (the Phase 1 spike treated that exact shape as "no rows"). If that is how a weekday holiday (Republic Day, Diwali, Christmas: usually one or two inside the 30-day window) is answered, then every run (up to 4 a day) asks that date first among the older gaps, gets `bad_envelope`, starts a hard cooldown, records nothing, and stops. All older gaps behind that date are never reached until the holiday leaves the 30-day window, and each run is reported as `blocked`/partial. The same happens for any other date MCX answers with a failed envelope persistently. CR-01's intent (a failure must not become `no_data`) is right, but "block, never record" has no exit for a permanent answer.
**Fix:** Give a failed envelope the same bounded retry that WR-01 gave unusable days. When `IsSuccess` is false and `Data` is null or empty and the HTTP status was 200, do not start the hard cooldown; record the date with `record_unusable(..., reason="bad_envelope", attempted_on=today)`, so it is retried after 3 days at most 3 times (`retryable_unusable`) and then given up, and let the run keep going to the next older date only when the previous attempts for that date already exist (or stop for the run as today, but without the cooldown). Keep a block for the cases that are not a clean empty answer (`Data` carrying rows with `IsSuccess` false, an unknown `Message`). Add a test for a repeated `{"IsSuccess": false, "Data": null}` date that checks the older gaps are reached on a later night.

**Status:** FIXED 2026-12-16 (commit d50e5ad): `parse_past_response` raises the new reason `empty_failed_envelope` for a clean empty failure (`IsSuccess` exactly false, a `Data` key holding null/[]/{}, and a Message that is empty or does not read like an error, limit or block). The catch-up records it with `record_unusable(..., attempted_on=today)` (retry after 3 days, 3 attempts at most), starts no cooldown, stops that night's catch-up on the first sighting, and carries on to older dates when the date failed this way before. Error-looking Messages, rows with a failure flag, a missing `Data` key and a null or string `IsSuccess` keep CR-01's `bad_envelope` hard block; CR-01's tests passed unchanged. Security note A-11 (no `IsSuccess` key and empty `Data` is a holiday) is left as is. Tests: `test_parse_past_clean_empty_failed_envelope_is_retryable_not_a_block`, `test_parse_past_server_looking_failed_envelopes_stay_a_block`, `test_server_looking_failed_envelope_still_blocks_and_writes_no_row`, `test_clean_empty_failed_envelope_is_unusable_with_an_attempt_and_no_cooldown`, `test_repeated_clean_empty_failed_date_does_not_stall_older_gaps`.

### IN-R1: `_live_db_untouched` excuse for a scheduled run is weaker than it looks

**File:** `tests/conftest.py:248-257`
**Issue:** `_scheduled_run_since` tests `b"update start" in tail and b"started_by=scheduler" in tail` as two independent substring checks, so a tail with a manual `started_by=cli` start line and any other `started_by=scheduler` text matches. A scheduled run that began before the pytest session (its start line is before the saved offset) and writes the database during the session is not excused, so the false failure the fix targets can still occur. Conversely, a real test that reached the live database during an overlapping scheduled run is now only a warning.
**Fix:** Match one line with a regex such as `rb"update start[^\n]*started_by=scheduler"`, and also look at the last start line before the offset together with its end line (`update end`) to see whether that run was still active.

**Status: FIXED 2026-12-16** (`eeb27d8`): `_scheduled_run_since` matches one `update start ... started_by=scheduler` line after the session start, and a new `_scheduled_run_active` also excuses a scheduler run that began before the session and is still running (last start line has no end line, started within 6 h, process alive). A stale start line from a dead run (the 11:00 line in the live log) does not excuse anything. Tests: `tests/test_scheduler_guard.py`.

### IN-R2: A broken stand-in venv turns into a skip in the update.bat test

**File:** `tests/test_update_bat_behaviour.py:80-83`
**Issue:** `test_python_exit_code_and_arguments_reach_the_caller` calls `pytest.skip` when the stub line is missing from the log. If `update.bat` stops forwarding output or the exit code reaches the log wrongly, the test skips instead of failing, so the guarantee Task Scheduler relies on is only tested where the cloned launcher happens to work.
**Fix:** Skip only on the `_fake_venv` precondition; if the log exists but lacks the stub line, fail with the captured output.

**Status: FIXED 2026-12-16** (`eeb27d8`): the only skip left is the `_fake_venv` precondition; a missing stub line in the log now fails the test with the captured stdout, stderr and log.

### IN-R3: Dead code left after the `to_float` change, and an unguarded huge-integer path

**File:** `src/mcx_research/loaders/mcx_quirks.py:96-118`
**Issue:** `to_float` never returns infinity now, so the `number in (float("inf"), float("-inf"))` test in `to_int` is dead. `float(value)` for a Python int with hundreds of digits (valid JSON) still raises `OverflowError` out of `to_float` (the string branch is guarded by the `ValueError` handler, the int branch is not); the catch-up would report it as a `parse_error` block for that night.
**Fix:** Drop the dead comparison and catch `OverflowError` in the numeric branch (`try: number = float(value) except OverflowError: return None`).
**Status:** FIXED 2026-12-16 (commit a57c44c): `to_float` catches `OverflowError` in the numeric branch and `to_int` lost the dead infinity test; a huge integer is blank. Test in `tests/test_mcx_quirks.py`.

### IN-R4: A retried unusable date drops the reference to its earlier raw file

**File:** `src/mcx_research/store/futures.py:189-194`
**Issue:** On a repeat failure `record_unusable` overwrites `raw_file` and `raw_sha256` with the newest answer. The earlier raw file stays on disk, but nothing in the ledger points to it any more. No stored data is lost, but the raw archive can no longer be traced from the ledger for the first failure.
**Fix:** Keep the first raw file (update only when `raw_file` is currently NULL), or append the earlier name to the note.
**Status:** FIXED 2026-12-16 (commit c4981bb): the first `raw_file`/`raw_sha256` stay (filled only when blank); the raw files of later attempts are listed in the note as `later raw files: ...`. Tests in `tests/test_futures_store.py`.

### Re-review summary

New findings: 1 critical (CR-R1), 1 warning (WR-R1), 4 info (IN-R1 to IN-R4). Open critical or warning findings after this pass: CR-R1 and WR-R1 (the items marked DEFERRED in the first review stay deferred). Overall status: `issues_found`.

_Re-reviewed: 2026-12-16_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard (incremental)_


## Fix review 2026-12-16

**Depth:** standard. **Diff base:** `git diff 46176be HEAD -- src tests` (commits a57c44c, eeb27d8, 147bd98, c4981bb, 76c41a1, d50e5ad). **Method:** read every changed hunk and the unchanged code it relies on (`RateGuard.acquire`, `FileLock`, `main()` lock order, `mcxdata.session._build_session/_warmup`, `_catchup_one`/`run_catchup` in full), checked the message regex against sample texts, and ran `uv run --frozen pytest -q`: 592 passed, 3 skipped. `data/` and `logs/` were not touched.

**Verdict on the fixes:**
- CR-R1: correct and complete. The warm-up is counted through `mcx.acquire()` (so it is spaced and counted) before `ctx.mcx_session()` on the later-run path, and `run_catchup` takes one request off the budget, so warm-up + past dates <= min(4, left - 2) and the 12 per IST day cap and the reserve hold. A failing session build is `session_failed` with a soft cooldown and no past request. `_warmup` in mcx-data swallows its own GET errors, so the fallbacks in `_build_session` only run on import/construct failure before any GET: exactly one warm-up GET per session (no hidden 2nd/3rd warm-up). No catch-up after a block: the later-run path returns before asking while `next_allowed_at()` is in the future, and every block path goes through `_stop` (`ctx.mcx_stopped`).
- WR-R1: works as designed and is bounded (each date recorded `unusable`, retried after 3 days, 3 attempts at most, the first sighting ends the night's catch-up, only a date seen before continues; every request still passes the guard). One classification gap remains (WR-F1).
- IN-R1..IN-R4, F-2 (`_host_of`), `to_float` overflow, IN-R4 note format: correct. `record_unusable` keeps the first raw file/hash (CASE fills only when NULL), lists later raw files in the note, and the attempts regex still matches the end of the note. No regression found.
- Reaper: `main()` takes the `FileLock` (OS lock, released on process death) before `run_update`, and `reap_stale_runs` only touches rows with `run_id < current`, `status='running'`, `finished_at IS NULL`. The SQL is an UPDATE that fills `finished_at`, sets the status and appends to the note (nothing deleted, started_at/pid/earlier note kept). It runs inside `try/except` and never stops the run.
- Tests: the new tests use tmp databases, fake sessions and the network guard in conftest; no network or live DB access found.

### WR-F1: the "clean empty failure" test is a deny-list of error words, so common throttle/block messages are recorded as a retryable unusable date with no cooldown

**File:** `src/mcx_research/loaders/mcx_bhavcopy.py:52-58` (`_ERROR_MESSAGE_RE`), `src/mcx_research/loaders/mcx_bhavcopy.py:282-297` (`_is_clean_empty_failure`), `src/mcx_research/pipeline/bhavcopy.py:534-547`
**Issue:** An HTTP 200 envelope `{"IsSuccess": false, "Data": null, "Message": "..."}` is classed as a quiet `empty_failed_envelope` unless the Message matches the deny-list. The list misses messages that are plainly refusals. Checked with the actual regex (no match, so classed clean): "Request Rejected" (the standard Akamai block text), "Please try after some time", "Bad Request", "Not Found", "Unable to process your request", "Slow down", "Quota reached". For these the code records the date unusable, starts no cooldown and does not tell the guard, so the next run (up to 4 a day) asks the next older date into a server that is refusing us, and a run whose candidates were all seen before asks up to 3 dates (10 s apart) in one go. It is bounded (12/day cap, 3 attempts per date, one request per run on a first sighting), but it is the exact "rate-limit answer treated as a date's data" case the fix was meant to rule out, and a block signal gets no cooldown. Allow-listing is safer than deny-listing here because the real holiday shape was never observed.
**Fix:** Invert the test: treat the failure as clean only when the Message is empty/None or matches a short allow-list of "no data" wording; every other text keeps the `bad_envelope` hard block.
```python
_NO_DATA_MESSAGE_RE = re.compile(r"no (data|record|trade|bhav)|holiday|not available|no .* found", re.I)

# in _is_clean_empty_failure, replace the last line:
return not message.strip() or (
    _NO_DATA_MESSAGE_RE.search(message) is not None and _ERROR_MESSAGE_RE.search(message) is None
)
```
Add a test with "Request Rejected" and "Please try after some time" that expects `bad_envelope` and a block.

**Status: FIXED 2026-12-16 (baf1fdf).** The deny-list `_ERROR_MESSAGE_RE` is removed. `_is_clean_empty_failure` now returns true only for `IsSuccess` exactly false, an empty `Data`, and a Message that is empty/None/whitespace or, as the whole message (case-insensitive, optional trailing full stop), one of: "no data", "no record(s)", "no records", "no record found", "no data found/available", "data not found", "record(s) not found" (`_NO_DATA_MESSAGE_RE`, `fullmatch`). Every other text, including all seven listed above, stays `bad_envelope` (hard block). Tests: `test_parse_past_known_no_data_message_is_clean_empty`, `test_parse_past_any_other_message_stays_a_block` (parametrised over Data null/[]/{}); `CLEAN_EMPTY_FAILED` gained a whitespace Message. No existing test needed changing.

### IN-F1: `reap_stale_runs` is safe only because every current caller holds the run lock; nothing in `run_update` enforces or documents it

**File:** `src/mcx_research/pipeline/update.py:206-232`, `src/mcx_research/store/runs.py:101-134`
**Issue:** The reaper treats every older `running` row as dead. `main()` does take the lock first and `run_update` has no other caller in `src`, so today a live run cannot be reaped. But `run_update` is a public function (in `__all__`), its docstring does not say "call only under the run lock", and the planned UI "Update all data" button (CLAUDE.md) would be a second caller. A direct `run_update` call without the lock while a scheduled run is active would mark the live run `failed` with an "interrupted" note (the live run's own `finish_run` later overwrites the status, but the note stays and the run list is wrong in between). `fetch_runs.pid` is stored but not used to confirm the owner is gone. Low impact, hence Info.
**Fix:** Say in the `run_update` docstring that it must run under the update lock, or add a cheap liveness check to the reaper (skip rows whose `pid` is alive and, on Windows, whose process creation time is not later than `started_at`), or call the reaper from `main()` right after the lock is taken instead of from `run_update`.

**Status: FIXED 2026-12-16** (`530b5c6`): `reap_stale_runs` now reaps a row only when its stored pid is not the current process and an injectable liveness check (`pid_alive`: ctypes `OpenProcess` + `GetExitCodeProcess` on Windows, `os.kill(pid, 0)` on POSIX only; unsure means alive) says the process is gone, and `run_update`'s docstring says it must run under the update lock. A pid reused by an unrelated live process leaves its stale row open (conservative by design).

### Fix review summary

New findings: 0 critical, 1 warning (WR-F1), 1 info (IN-F1). Open critical or warning findings: WR-F1 only (the items marked DEFERRED stay deferred: IN-01, IN-02, IN-03, IN-04, IN-06; WR-05 of Phase 1 is out of scope; WR-06 is fixed). Overall status: `issues_found`.

_Fix-reviewed: 2026-12-16_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard (incremental)_
