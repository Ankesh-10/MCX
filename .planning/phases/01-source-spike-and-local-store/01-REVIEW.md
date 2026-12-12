---
phase: 01-source-spike-and-local-store
reviewed: 2026-12-12T00:00:00Z
depth: standard
files_reviewed: 33
files_reviewed_list:
  - pyproject.toml
  - run.bat
  - update.bat
  - scripts/source_spike.py
  - src/mcx_research/__init__.py
  - src/mcx_research/db.py
  - src/mcx_research/loaders/__init__.py
  - src/mcx_research/loaders/mcx_quirks.py
  - src/mcx_research/loaders/rate_guard.py
  - src/mcx_research/store/__init__.py
  - src/mcx_research/store/events.py
  - src/mcx_research/store/events_cli.py
  - src/mcx_research/store/upsert.py
  - src/mcx_research/store/migrations/__init__.py
  - src/mcx_research/store/migrations/001_events.sql
  - src/mcx_research/store/migrations/002_events_guards.sql
  - src/mcx_research/store/migrations/003_value_revisions.sql
  - tests/test_db_guards.py
  - tests/test_db_migrations.py
  - tests/test_env_smoke.py
  - tests/test_events_import.py
  - tests/test_mcx_quirks.py
  - tests/test_no_destructive_sql.py
  - tests/test_rate_guard.py
  - tests/test_seed_file.py
  - tests/test_source_fixtures.py
  - tests/test_source_notes.py
  - tests/test_source_spike.py
  - tests/test_upsert_fill_only.py
  - src/mcx_research/config.py
  - src/mcx_research/paths.py
  - src/mcx_research/pipeline/update.py
  - tests/test_skeleton.py
findings:
  critical: 0
  warning: 10
  info: 10
  total: 20
  necessity: 1
status: issues_found
---

# Phase 01: Code Review Report

**Reviewed:** 2026-12-12
**Depth:** standard
**Files Reviewed:** 33
**Status:** issues_found

## Summary

Reviewed the Phase 01 source (db/migration runner, fill-only upsert, events import and CLI, rate guard, MCX quirks, source spike script, launchers) in full, and the tests that cover them. `test_events_import.py`, `test_mcx_quirks.py`, `test_seed_file.py`, `test_source_fixtures.py` and `test_source_notes.py` were skimmed for reliability problems rather than read line by line. `.planning/`, `docs/`, fixtures data files and `uv.lock` were excluded as instructed. The necessity rubric (`necessity-review.md`) was read. Several claims below were reproduced with small probe scripts kept in the scratchpad. No source files were modified.

Overall the store layer is solid: all SQL identifiers are validated against `pragma_table_info` before interpolation, values are always bound parameters, the migration runner is transactional and re-checks `user_version` under `BEGIN IMMEDIATE`, and the upsert/import paths are all-or-nothing. No SQL injection and no data-loss path through the supported code paths was found. The weaknesses are concentrated in the rate guard (which is the project's protection against an MCX block) and in guards that look stronger than they are (static SQL scan, whitespace blanking, event identity).

Key concerns: the MCX rate-guard state is tied to `--out-dir` and is a lock-free read-modify-write (a recorded block can be erased); an ISO week date such as `2026-W01-1` slips through CSV validation and crashes the import with an unhandled `IntegrityError`; editing an event title in the seed CSV creates an undeletable duplicate event.

## Warnings

### WR-01: Rate-guard state lives under `--out-dir`, so a different out-dir bypasses the MCX cap and cooldown

**File:** `scripts/source_spike.py:682, 410-418`
**Issue:** `make_guards(out_dir)` places `rate_state.json` in `<out-dir>/`. The daily cap (12/day), the 10 s interval and the 600 s cooldown are per-state-file, so `source_spike.py --out-dir other mcx-spot` starts with a zero count and no block, even seconds after MCX returned 403 from the default directory. MCX blocks by IP, not by output folder, so the guard's protection does not hold. `status` also reads the guard from the same out-dir and would report "next allowed" from the wrong file.
**Fix:** Keep the guard state at a fixed location independent of the capture folder, for example `DATA_DIR / "rate_state.json"` (add `RATE_STATE = DATA_DIR / "rate_state.json"` to `paths.py`), and let `make_guards` take that path. Keep tests passing a tmp path explicitly. Add a test that two different `--out-dir` values share the cap.

### WR-02: `RateGuard` read-modify-write is lock-free; a concurrent writer can erase a recorded block or another source's counters

**File:** `src/mcx_research/loaders/rate_guard.py:246-289`
**Issue:** `acquire()` loads the whole state dict, may sleep up to `min_interval_s`, then writes the whole dict back with `os.replace`. `record_block()` does the same. Nothing serialises two processes (a second spike run, or in Phase 2 the nightly `update.bat` plus a UI-triggered update). Reproduced: process B calls `record_block("403")`; process A, which loaded before that, then finishes `acquire()` and saves its stale entry. Result: `blocked_until` is back to 0 and the next `acquire()` is allowed, so the cooldown is silently lost. The same overwrite clobbers other sources' entries (`gnews`, `rss`, `yahoo`) because the whole file is rewritten, and two simultaneous acquirers both pass the interval/cap check. On Windows, `os.replace` can also raise `PermissionError` if another process has the target open at that instant, which would surface as an unhandled error in `acquire`.
**Fix:** Take an exclusive lock around load-sleep-save (a sibling `rate_state.lock` file with `msvcrt.locking` on Windows, or an `O_EXCL` lock-file with bounded retry), do the sleep outside the lock, then re-load inside the lock before saving and merge only this source's entry. Alternatively keep the guard counters in the SQLite database, which already provides `BEGIN IMMEDIATE`. Add a two-instance interleaving test (the existing tests only use one instance at a time).

### WR-03: A backwards clock step makes `acquire()` sleep for hours

**File:** `src/mcx_research/loaders/rate_guard.py:267-272`
**Issue:** `wait = min_interval_s - (now - last)`. If the system clock moves back (NTP correction, manual change, VM resume), `now - last` is negative and the guard sleeps for `min_interval_s + skew`. Reproduced: a 1 h backwards step with `min_interval_s=10` gives `sleep(3610)`. The same clock dependence makes `blocked_until` and the IST day compare against a skewed value.
**Fix:** Clamp the wait: `wait = min(self.min_interval_s, self.min_interval_s - (now - last))` (and treat `last > now` as "just requested"). Add a test with `ft.now -= 3600`.

### WR-04: ISO week dates pass CSV validation and crash the import with an unhandled `IntegrityError`

**File:** `src/mcx_research/store/events.py:257-259` (also `events_cli.py:433`)
**Issue:** Date validation is `len(date_text) != 10` followed by `date.fromisoformat`. On Python 3.11+, `fromisoformat` accepts week dates, and `2026-W01-1` is exactly 10 characters (reproduced: parses to 2025-12-29). `validate_row` uses the same check, so the row is accepted. The INSERT then violates `CHECK (date GLOB '[0-9]...')` and raises `sqlite3.IntegrityError` mid-transaction. The transaction rolls back (no corruption), but the "all-or-nothing, with a per-line rejection report" contract is broken: the user gets a traceback instead of `line N: bad date`, and `events_cli.main` only catches `FileNotFoundError` and `ValueError`.
**Fix:** Validate the shape explicitly, in both `read_events_csv` and `validate_row`:
```python
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}\Z", re.ASCII)
if not _ISO_DATE.match(date_text): raise ValueError
date.fromisoformat(date_text)
```
Add a test row `2026-W01-1`.

### WR-05: Editing a seed row's title or date creates a second, undeletable event

**File:** `src/mcx_research/store/events.py:235-238, 345`; `migrations/002_events_guards.sql:5-8, 29-34`
**Issue:** `event_key = sha1(date | normalised title)`. The CSV is the editing surface, but any correction to a title (typo fix, wording change beyond case/punctuation) or a date yields a new key, so the import inserts a new event and keeps the old one. Reproduced: importing `Budget cut` then `Budget cut duty` for the same date leaves 2 rows. Triggers `events_no_delete` and `events_identity_fixed` then make the stale row impossible to remove or correct through the app, so a typo permanently doubles an event on every chart marker and list. Only a new numbered migration or manual SQL could remove it.
**Fix:** Give each seed row a stable id column in the CSV (or key on `(date, source_url)` when a URL exists), and add an explicit supported path to retire an event (for example a nullable `retired_at` column added by a new migration, with the guard allowing only that column to change). At minimum, have the import report "possible duplicate: same date, similar title" so it is visible. Document in `data/` README that titles in the seed are identities.

### WR-06: Only 403/404/HTML failures set a persisted MCX cooldown; 429, 5xx, connection resets and timeouts do not

**File:** `scripts/source_spike.py:235-242, 365-381`
**Issue:** `fetch_once` classifies only 403, 404 and HTML-for-JSON on `www.mcxindia.com` as `blocked`. A 429, 503, `ConnectionReset` or timeout becomes `http_error`/`timeout`, sets only the in-memory `mcx_stopped`, and `record_block` is never called. The next invocation (seconds later) is allowed after the 10 s interval and hits MCX again, which is the burst pattern the guard exists to stop. Rate-limit and reset responses are the typical early signs of a block on a WAF-protected site.
**Fix:** Treat 429 and 5xx on the MCX host, and connection/timeout errors, as soft blocks: call `record_block` with a shorter cooldown (for example 60-120 s), or at least a cooldown after two consecutive non-ok outcomes. Add a test that a 429 response leaves the guard in cooldown.

### WR-07: The destructive-SQL static scan is line-based and misses multi-line statements and concatenated fragments

**File:** `tests/test_no_destructive_sql.py:223-228, 231-241`
**Issue:** `_scan` runs each regex per line after `splitlines()`. `DELETE\nFROM events` (a normal way to format SQL in a triple-quoted string or a .sql file) does not match `\bDELETE\s+FROM\b` on any single line (reproduced: whole string matches, per-line check is `[False, False]`). Python literals built as `"DELETE " + "FROM x"` are two separate `ast.Constant` nodes and also evade it. `test_migrations_are_additive_only` also lets `INSERT INTO` through unchecked, and a trigger body containing `UPDATE` is not flagged. The test gives false assurance for the D-03/D-04 "no destructive SQL" rule.
**Fix:** Scan the whole text of each literal / each comment-stripped migration (not per line) with `re.DOTALL`-free `\s+` patterns, and flag `BinOp` string concatenation of constants. For migrations, additionally forbid `UPDATE`/`DELETE` keywords inside statement bodies. Add a test that proves the scan catches a multi-line fixture string.

### WR-08: `events_no_blank` guard treats whitespace-only values as non-blank

**File:** `src/mcx_research/store/migrations/002_events_guards.sql:11-15`
**Issue:** The trigger blocks setting `category`/`source_url`/`notes` to `NULL` or `''`, but `UPDATE events SET category = ' '` is accepted (reproduced). The application treats whitespace-only as blank everywhere else (`is_blank`, `clean_value`), so the DB guard is weaker than the stated policy ("stored event values are never blanked"). Migrations are never edited, so the fix has to be a new migration.
**Fix:** Add `004_events_guards_trim.sql` that creates a second trigger using `trim(NEW.col) = ''` (checking `OLD` non-blank via `trim(OLD.col) <> ''`), and add a parametrised test for `' '` and `'\t'`.

### WR-09: Duplicate keys inside one upsert batch produce spurious revisions (last value silently wins)

**File:** `src/mcx_research/store/upsert.py:117-160`
**Issue:** Rows are processed sequentially against the live table, so two rows with the same key in one batch behave as insert-then-revise (reproduced: `close` 1.0 then 2.0 in one call gives `inserted 1, revised 1` and a `value_revisions` row for a change that never existed in storage). Phase 2 will feed the MCX spot archive, which returns several locations per date (MUMBAI, THANE, RAIPUR per `mcx_quirks`); if the loader forgets to pick one location per date, the trail fills with noise and the "stored" value depends on source row order. Nothing in the function warns about duplicates.
**Fix:** Detect duplicate keys in the batch before writing and raise `ValueError` (or collect and report them), or require the caller to de-duplicate. Add a test for the duplicate-key case.

### WR-10: RSS host allowlist is enforced only on the first URL; redirects are followed to any host

**File:** `scripts/source_spike.py:198-200, 602-604, 66`
**Issue:** `check_rss_url` validates scheme and host of the requested URL, but `fetch_once` calls `session.get(..., allow_redirects=True)` and never validates `final_url` (it only records it). A feed that redirects (or an `--url` pointing at an open redirect on an allowed host) will be fetched from a non-allowlisted host, and over plain `http`. The `is_mcx` classification also uses the original host, so an MCX request redirected elsewhere is still judged by MCX rules. The allowlist is the only control over what the script fetches.
**Fix:** Pass `allow_redirects=False` for RSS and handle 301/302 by re-checking `Location` with `check_rss_url` (one hop), or after the response verify `check_rss_url(resp.url)` and mark the outcome `disallowed_redirect` without parsing the body.

## Info

### IN-01: `RateGuard.record_block` is a silent no-op when `block_cooldown_s` is left at its default

**File:** `src/mcx_research/loaders/rate_guard.py:190-191, 282-289`
**Issue:** `block_cooldown_s` defaults to `0.0`, so `record_block()` sets `blocked_until = now` and the next `acquire()` is allowed (reproduced). `make_guards` gives `rss` and `yahoo` no cooldown, so a block on those sources is recorded and then ignored. Easy to miss when Phase 2 constructs guards.
**Fix:** Require `block_cooldown_s` explicitly (no default), or make a default of 0 raise/warn when `record_block` is called.

### IN-02: `tzdata` is used but not declared

**File:** `pyproject.toml:9-17`; `src/mcx_research/loaders/rate_guard.py:160`, `mcx_quirks.py:342`, `events.py:326`, `scripts/source_spike.py:39`
**Issue:** `ZoneInfo("Asia/Kolkata")` is evaluated at import time in several modules, and Windows has no system tz database. It currently works only because pandas pulls in `tzdata` transitively. If that dependency changes, importing the rate guard and the events importer fails with `ZoneInfoNotFoundError` on this machine.
**Fix:** Add `"tzdata"` to `dependencies` (CLAUDE.md already lists it as the Windows source of truth for `Asia/Kolkata`).

### IN-03: Duplicate helpers, an unused variable and a brittle numeric parse

**File:** `scripts/source_spike.py:265-269, 548`; `src/mcx_research/loaders/mcx_quirks.py:386-388`
**Issue:** `_ms_to_ist_date` re-implements `mcx_quirks.ist_date_from_epoch_ms`, and `IST` is defined in three places. `source = f"yahoo:{ticker}"` (line 548) is assigned and never used. `is_traded` calls `float(row["Volume"])` and raises `ValueError` on `""`, `"-"` or `"1,234"`, which the docstring says "may be text".
**Fix:** Import the shared helpers in the spike, delete the unused variable, and have `is_traded` strip commas and treat unparseable text as not traded (or raise a clear error), with a test for `"1,234"` and `""`.

### IN-04: `run.bat` mislabels an events rejection as an environment failure; the CLI lets other exceptions escape

**File:** `run.bat:11-12, 24-25`; `src/mcx_research/store/events_cli.py:431-435`
**Issue:** `events_cli import` exits 1 when rows are rejected (a data problem), and `run.bat` then prints "Setup failed. Check that uv and Python 3.14 are installed." The CLI only catches `FileNotFoundError` and `ValueError`; `csv.Error`, `sqlite3.Error` and the `RuntimeError` for a too-new schema produce a raw traceback in a window that closes on `pause`.
**Fix:** Print the importer's own message and point to the events CSV on a non-zero exit, and catch `(csv.Error, sqlite3.Error, RuntimeError)` in `events_cli.main` with a one-line error and exit code 1.

### IN-05: `update.bat` has no overlap protection and no timestamps in the log

**File:** `update.bat:9-11`
**Issue:** A slow scheduled run overlapping the next one, or a manual run, starts two concurrent updaters (this makes WR-02 reachable). Output is appended to `logs\update.log` with no run header, so runs cannot be told apart. (Currently harmless because `pipeline/update.py` is a placeholder.)
**Fix:** When Phase 2 wires in real loaders, take a lock file (`2>nul ( >lock.file ( ... ) )` idiom or a Python-side lock) and write a start/end timestamp line per run.

### IN-06: Asset extension is taken from an unsanitised path and can make the raw write fail after the request

**File:** `scripts/source_spike.py:487-491, 502, 93-102`
**Issue:** `valid_asset_path` rejects `..`, `//`, `?`, `#`, `\`, `:` but allows `*`, `<`, `>`, `|`, `"`, spaces and `%2e%2e`. `ext = Path(path).suffix` goes straight into the raw file name, and those characters are illegal in Windows file names, so `raw_path.write_bytes` raises `OSError` after the guarded request was already made: the response is lost, no manifest entry is written, and a traceback is printed.
**Fix:** Restrict with an allowlist regex, for example `^/assets/[A-Za-z0-9._/-]+$`, and sanitise `ext` the way `safe` is sanitised in `new_raw_path`.

### IN-07: Identifier regex uses `$` and unquoted identifiers in dynamic SQL

**File:** `src/mcx_research/store/upsert.py:24, 78-80, 111-112`
**Issue:** `^[a-z_][a-z0-9_]*$` also matches a trailing newline (`"close\n"`). It is not exploitable today because the later `pragma_table_info` membership test rejects it, but the safety then rests on a second check. Identifiers are also interpolated unquoted, so a legitimate column named like a SQL keyword (`order`, `group`) would produce a syntax error.
**Fix:** Use `re.fullmatch`, and quote identifiers (`f'"{col}"'`) after validation.

### IN-08: `upsert_rows` inserts all-blank rows; events import rejects any future-dated row for the whole file

**File:** `src/mcx_research/store/upsert.py:126-135`; `src/mcx_research/store/events.py:288-292`
**Issue:** A row whose value cells are all blank (for example a holiday NaN row from Yahoo) is inserted as a key-only row (reproduced), which downstream code may count as an observed date. Separately, one event dated after today (a scheduled RBI meeting, a budget date) rejects the entire seed import, and the user only sees "date outside range".
**Fix:** Decide explicitly: skip rows with no non-blank value (counting them as `skipped_blank`), and either allow future dates for scheduled events or say in the rejection text that future dates are not accepted.

### IN-09: Redundant `busy_timeout` setting (necessity)

**Category:** necessity
**File:** `src/mcx_research/db.py:123-126`
**Issue:** `sqlite3.connect(path, timeout=5.0)` already sets SQLite's busy timeout to 5000 ms, so the following `PRAGMA busy_timeout=5000` repeats the same setting (the stdlib `timeout` argument is documented as the busy timeout). Harmless, but there are two places that must be kept in step.
**Fix:** Keep one (the pragma, if the 5000 literal is wanted for the test), and remove the other or define a single `BUSY_TIMEOUT_MS` constant used by both.

### IN-10: Layout assumptions in `paths.py` and an interpreter-pinned test

**File:** `src/mcx_research/paths.py:7`; `tests/test_env_smoke.py:12-13`
**Issue:** `ROOT = Path(__file__).resolve().parents[2]` is the repository root only for an editable (`src/`) install; a regular wheel install resolves it to `.venv\Lib`, putting `data/` and the DB inside the venv. `uv sync` installs editable today, so it works. `test_python_is_314` fails on any other interpreter even though `requires-python` is `>=3.12`, which is intentional per the lock but will read as a code failure on CI or another machine.
**Fix:** Allow an override (`MCX_HOME` environment variable) or assert in one place that the install is editable. For the test, compare against `.python-version` instead of a literal.

---

_Reviewed: 2026-12-12_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
