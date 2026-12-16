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
status: issues_found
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

**Status: DEFERRED (2026-12-16): needs Ankesh's decision.** Running the catch-up on the later daily runs changes locked decision D-03 in 02-CONTEXT.md ("each night, after today's snapshot ... a few per night"). Proposal: when today's snapshot is already stored, let the 14:00/20:30/log-on runs continue the catch-up within the same budget and reserve (at most 4 per run, 12 per IST day).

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
