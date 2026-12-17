---
phase: 03-ten-year-history-on-one-calendar
reviewed: 2026-12-17T00:00:00Z
depth: standard
files_reviewed: 17
files_reviewed_list:
  - config/watchlist.toml
  - src/mcx_research/analysis/calendar.py
  - src/mcx_research/analysis/history.py
  - src/mcx_research/analysis/returns.py
  - src/mcx_research/loaders/mcx_spot.py
  - src/mcx_research/loaders/yahoo.py
  - src/mcx_research/pipeline/common.py
  - src/mcx_research/pipeline/flags.py
  - src/mcx_research/pipeline/spot.py
  - src/mcx_research/pipeline/update.py
  - src/mcx_research/pipeline/yahoo.py
  - src/mcx_research/store/breaks_cli.py
  - src/mcx_research/store/history_report.py
  - src/mcx_research/store/migrations/008_history.sql
  - src/mcx_research/store/prices.py
  - src/mcx_research/store/series.py
  - src/mcx_research/store/spot.py
findings:
  critical: 0
  warning: 5
  info: 4
  total: 9
status: issues_found
---

# Phase 3: Code Review Report

**Reviewed:** 2026-12-17
**Depth:** standard
**Files Reviewed:** 17
**Status:** issues_found

## Summary

Offline test suite: 836 passed, 3 skipped. No network, no DB access. D-01..D-08 were treated as intentional. The calendar, returns and Yahoo loader logic held up under tracing. The real weaknesses are at the MCX spot parse-to-store boundary, where one odd row can wedge the backfill for good, and in the breaks CLI state handling.

## Warnings

### WR-01: Duplicate session_ms in one archive answer makes the whole backfill fail permanently

**File:** `src/mcx_research/loaders/mcx_spot.py:131-142` (consumer: `src/mcx_research/store/spot.py:42`, `src/mcx_research/store/upsert.py`)
**Issue:** The de-dup step only collapses rows with the same IST date, location AND price within 10 s of the previous row. The stored key is `(product, session_ms)`, and `upsert_rows` raises ValueError on a repeated key in a batch. I ran `parse_archive` on two ALUMINIUM rows with the same epoch but a different location (or a different price). It returns both rows, both with `session_ms=1700000000000`. `store_sessions` would then raise, `run_spot` would catch it as `spot_crashed`, and no ledger row would be written. The same raw answer comes back on every run, so the backfill never completes and the nightly window never runs. The error is not self-healing.
**Fix:** Make the parser guarantee key uniqueness. After sorting, keep one row per `session_ms`: the last one in input order, or the one with the highest price. Add a warning when two rows with the same `session_ms` disagree.
```python
by_ms: dict[int, dict] = {}
for row in rows:
    prev = by_ms.get(row["session_ms"])
    if prev is not None and (prev["price"], prev["location"]) != (row["price"], row["location"]):
        warnings.append(f"two different rows at session {row['session_ms']}; the later one is kept")
    by_ms[row["session_ms"]] = row
rows = sorted(by_ms.values(), key=lambda r: r["session_ms"])
```

### WR-02: One row with a blank unit or location (or an odd-typed field) poisons the whole chunk

**File:** `src/mcx_research/loaders/mcx_spot.py:108-121` (with `src/mcx_research/store/migrations/008_history.sql:50-51`)
**Issue:** The `mcx_spot_sessions.unit` and `location` columns are NOT NULL. The parser passes `raw.get("unit")` straight through, which may be None. It passes `location` through as `""` when it is missing. `clean_value` treats None and `""` as blank, so the upsert omits the column and the INSERT hits a NOT NULL IntegrityError. The batch is all-or-nothing, so one malformed row among about 2,800 stops the entire chunk. The same applies to `change_raw`, `change_sign`, `formatted_date` or `formatted_time` if MCX ever sends a dict or list: `clean_value` raises `TypeError("unsupported value type")`. The parser promises that "unusable rows are skipped with a warning, never raised", but this path breaks that promise one layer down.
**Fix:** In `parse_archive`, skip the row with a warning when `unit` or `location` is blank. Coerce `change_raw` with `to_float`, and coerce the other text fields with `str(...)`.

### WR-03: `dismiss_flag` overwrites a confirmed flag and leaves an active break behind

**File:** `src/mcx_research/store/series.py:214-229` (called from `src/mcx_research/store/breaks_cli.py:99`)
**Issue:** The module docstring says "a dismissed or confirmed flag is never reopened". `dismiss_flag` has no status guard: `UPDATE move_flags SET status='dismissed' WHERE series_key=? AND flag_date=?`. Running `dismiss` on a flag that was already confirmed sets it to `dismissed` while the `return_breaks` row stays active. The review list then says "not a break" while the return is still blanked. Nothing reconciles the two.
**Fix:** Restrict the UPDATE to `status = 'open'`. When `rowcount` is 0, raise a ValueError such as `flag is already confirmed_break; use deactivate-break`.

### WR-04: `deactivate-break` reports success for a break that does not exist

**File:** `src/mcx_research/store/series.py:119-130` (called from `src/mcx_research/store/breaks_cli.py:101-103`)
**Issue:** `deactivate_break` never checks `cursor.rowcount`. A mistyped date prints `deactivated break: ...` while nothing changed. The person doing the review believes a spike's return is un-blanked when it is still blanked. This is the same class of problem the `dismiss_flag` path already handles correctly, because it raises on `rowcount != 1`.
**Fix:** Capture the cursor and raise `ValueError(f"no break for {series_key} on {break_date}")` when `rowcount != 1`.

### WR-05: `breaks_cli` and `history_report` pick up a mistyped `--db` differently; the CLI silently creates and migrates a new database

**File:** `src/mcx_research/store/breaks_cli.py:51-52` (via `src/mcx_research/db.py:118-135`)
**Issue:** `connect()` calls `path.parent.mkdir(parents=True, exist_ok=True)` and `sqlite3.connect`, which creates the file, then runs all migrations, including the seed series and breaks. `breaks_cli list-flags --db datta/mcx_research.db` therefore creates a new directory and a fresh empty database, and prints "0 open flags". A `confirm` against the wrong path would also write a break into a database nothing else reads. The sibling `history_report.open_readonly` checks `is_file()` first and fails cleanly.
**Fix:** In `breaks_cli.main`, `if not args.db.is_file(): return _fail(f"database not found: {args.db}")` before `connect`. For the read-only commands (`list-flags`, `list-breaks`), consider reusing `open_readonly`.

## Info

### IN-01: Today's still-forming bar is stored and later revised

**File:** `src/mcx_research/loaders/yahoo.py:150-153`
**Issue:** Only bars dated after today (IST) are dropped. A run in the middle of the NSE session, or any run for `INR=X` (the bar for the current day is open until about 04:30 IST the next day), stores a partial Close for today. The next night's 10-row overlap revises it and writes a `value_revisions` row. The flagger can also record a flag on a partial-day move. The effect is churn in `value_revisions` and possible spurious flags, not wrong final data.
**Fix:** Drop the row dated today (IST) unless the market has closed, or accept the churn and document it in `docs/sources/yahoo.md`.

### IN-02: Redundant branch in `_defaults_for`

**File:** `src/mcx_research/store/series.py:49-56`
**Issue:** The `.endswith(".NS")` branch returns exactly what the fallthrough return does. `ensure_series` also uses a bare `assert found is not None`, which is stripped under `python -O`.
**Fix:** Delete the `.NS` branch, or keep it with a comment that says it is documentation. Replace the assert with `if found is None: raise RuntimeError(...)`.

### IN-03: `--reason` accepts an empty string

**File:** `src/mcx_research/store/breaks_cli.py:37`
**Issue:** `confirm ... --reason ""` stores a break with no explanation. D-06 requires every break to carry a documented reason.
**Fix:** After parsing, `if not args.reason.strip(): return _fail("--reason must not be empty")`.

### IN-04: A window that ends the backfill run skips that night's nightly refresh

**File:** `src/mcx_research/pipeline/spot.py:307-308`
**Issue:** `if ctx.mcx_stopped or fetched_count: return results` assumes a fetched chunk reaches today. That holds for chunk 2 but not for chunk 1 (to 2015-12-31). If chunk 1 is re-fetched while chunk 2 is already in the ledger, that night's window refresh is skipped. The next run catches up, so this is a one-day delay only.
**Fix:** Skip the window only when the chunk that was fetched has an open end (`end is None` in `CHUNKS`).

---

_Reviewed: 2026-12-17_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
