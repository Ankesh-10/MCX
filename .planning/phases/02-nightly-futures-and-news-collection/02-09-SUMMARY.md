---
phase: 02-nightly-futures-and-news-collection
plan: 09
subsystem: futures-storage
tags: [mcx, bhavcopy, sqlite, validation-gate, near-month, raw-archive]

requires:
  - phase: 02-nightly-futures-and-news-collection
    provides: upsert_rows with N1 revisions (02-03), paths.RAW_DIR (02-02), migration 004 and pipeline framework (02-06)
provides:
  - "loaders/mcx_bhavcopy.py: parse_page validation gate, BhavSnapshot, BhavcopyValidationError, MIN_FUTCOM_ROWS, MAX_AGE_DAYS"
  - "mcx_quirks helpers parse_expiry, to_float, to_int and a tolerant is_traded (IN-03, partly)"
  - "Migration 005: mcx_futures_contracts, mcx_bhavcopy_days (stored/no_data/unusable), v_mcx_near_month, D-10 delete guards"
  - "store/futures.py: store_snapshot, latest_trade_date, stored_days, near_month"
  - "pipeline/rawstore.py: save_gz atomic gzip raw archive"
  - "tests/fixtures/mcx_bhavcopy/page_trimmed.html (26,445 bytes) with README entry"
affects: [02-10 futures step wiring, 02-12 catch-up, Phase 6 near-month features]

actuals:
  tokens: 10574
  tasks: 2
  commits: 0

key-files:
  created:
    - src/mcx_research/loaders/mcx_bhavcopy.py
    - src/mcx_research/store/migrations/005_mcx_futures.sql
    - src/mcx_research/store/futures.py
    - src/mcx_research/pipeline/rawstore.py
    - tests/fixtures/mcx_bhavcopy/page_trimmed.html
    - tests/test_bhavcopy_loader.py
    - tests/test_futures_store.py
  modified:
    - src/mcx_research/loaders/mcx_quirks.py
    - tests/fixtures/README.md

key-decisions:
  - "Ledger upgrade writes note 'was <old status>[: <old note>]' only when the old row is not stored; a stored row is never rewritten by a ledger write"
  - "store_snapshot coerces run_id to text because value_revisions.run_id holds text"
  - "Two extra gate reason codes beyond the plan list: no_page_date (hdnUCDate missing) and bad_value (unreadable row Date or expiry)"

requirements-completed: [DATA-03, UPD-05]

plan_head_before: a7bfa485fa47a9098490d28451bda37fdf3afcb0
plan_head_after: a7bfa485fa47a9098490d28451bda37fdf3afcb0

duration: about 25 min
completed: 2026-12-15
status: complete
---

# Phase 2 Plan 09: Bhavcopy parser, futures store and raw archive Summary

**A validated MCX bhavcopy page now becomes 74 stored FUTCOM contract rows (in the fixture) keyed by (trade_date, symbol, expiry_date), with the near month one view away (ALUMINIUM 2026-12-31, close 297.9, OI 4199, volume 1392), the raw page gzipped atomically, and deletes refused.**

Commit mode: no-commit (the executor guard refuses commits on main), so `commits: 0` and `plan_head_before` equals `plan_head_after`. The files are uncommitted on purpose; the orchestrator commits them. STATE.md and ROADMAP.md were not touched.

## Accomplishments

- **Parser and gate (Task 1).** `parse_page(body, *, today)` extracts the `bhavcopy-data` div, requires a JSON list of rows, at least `MIN_FUTCOM_ROWS = 50` FUTCOM rows, all required columns by name, one `Date` (month first) equal to `hdnUCDate` read day first, not in the future, not older than `MAX_AGE_DAYS = 10`, and unique (symbol, expiry). A missing ALUMINIUM row is a warning only. Other instruments are counted, not kept (D-04).
- **IN-03 (partly).** `parse_expiry` (explicit month map), `to_float`, `to_int`, and `is_traded` that no longer raises on `"1,234"`, `""`, `"-"` or a missing key.
- **Trimmed fixture.** 79 whole rows cut verbatim from the 2026-12-12 capture (74 FUTCOM of 12 symbols, 3 OPTFUT, 2 FUTIDX) with the original div tag, close tag and hdnUCDate input; README entry with sha256, source file, fetch time.
- **Migration 005 (Task 2).** Tables, index, `v_mcx_near_month`, and `mcx_futures_contracts_no_delete` / `mcx_bhavcopy_days_no_delete` triggers (D-10). Header says why and that `first_fetched_at` is a column default only.
- **Store.** `store_snapshot` upserts contracts (fill-only, N1 revisions) then writes the ledger in a second short transaction; re-storing the same snapshot gives 74 unchanged, no new ledger row, no revision.
- **Raw archive.** `save_gz` writes `<root>/mcx_bhavcopy/YYYY-MM/bhavcopy_page_<UTC time>_<6 hex>.html.gz` through a temp file and `os.replace`; returns the POSIX relative path and sha256 of the compressed bytes.

## Interface for plans 02-10 and 02-12

Fixture: `tests/fixtures/mcx_bhavcopy/page_trimmed.html`, 26,445 bytes, sha256 `84d56701408ae1b760348f75328c41ef8fd62e811b0864ed3bb692525d5d7998` (CRLF between the wrapper lines).

`BhavSnapshot` (frozen dataclass): `trade_date` (ISO), `page_date_text` (hdnUCDate text, DD/MM/YYYY), `rows` (list of dict), `futcom_count`, `other_count`, `warnings` (list of str).

Row dict fields: `trade_date`, `symbol`, `expiry_date`, `open`, `high`, `low`, `close`, `previous_close`, `volume`, `quantity_thousands`, `value`, `open_interest`, `traded`, `instrument_name`, `raw_symbol`, `raw_date`, `raw_expiry`, `raw_volume_text`, `date_display`, `sltt`, `strike_price`, `option_type`.

`BhavcopyValidationError(reason, message)` reason codes: `no_bhavcopy_div`, `not_json`, `too_few_rows`, `missing_columns`, `bad_value`, `mixed_dates`, `no_page_date`, `date_mismatch`, `future_date`, `stale_date`, `duplicate_contract`.

Store: `store_snapshot(conn, snapshot, *, raw_file, raw_sha256, source="page", run_id=None) -> UpsertReport`; `latest_trade_date(conn, *, source=None)`; `stored_days(conn, since, *, statuses=None)`; `near_month(conn, symbol, start=None, end=None)`. Ledger statuses: `stored`, `no_data`, `unusable`; a `past_date` snapshot from plan 02-12 can use the same row dicts after its own envelope parsing (the gate here is page-specific because it checks hdnUCDate).

Findings for later plans:

- `quantity_thousands` for ALUMINIUM 2026-12-31 is 6960.0 (1,392 lots x 5 t), not 1392; `volume` holds the lot count.
- In the fixture LEAD 2026-12-31 traded (volume 92), so the zero-volume near-month case is tested synthetically (ALUMINIUM near volume set to 0 rolls to 2027-01-29, close 296.15), with `expiry_date` shown so a roll is visible.
- `parse_page` takes bytes and does not itself accept the past-date JSON envelope; plan 02-12 needs its own envelope parse that reuses `_contract_row`-style conversions (not exported yet; it can be promoted if wanted).

## Deviations from Plan

None in the plan's logic. Small choices inside it: two extra reason codes (`no_page_date`, `bad_value`) for failure shapes the plan's list did not name; `parse_page` raises `too_few_rows` for an empty list (the plan's "non-empty list" check folds into the floor check); the fixture's wrapper lines use CRLF so its sha256 matches the Windows checkout (repo has `text=auto`).

## Verification

- `uv run --frozen pytest -q`: 321 passed, 3 skipped (the skips are pre-existing).
- Acceptance greps: `page_trimmed.html` in README 1; `def parse_expiry` 1; `MIN_FUTCOM_ROWS = 50` 1; `v_mcx_near_month` and `mcx_futures_contracts_no_delete` in migration 1 each; `first_fetched_at` in `store/futures.py` 0; fixture 26,445 bytes (limit 51,200) with `id="hdnUCDate"`.
- No network, no live database touched: the fixture was cut from `data/raw/spike` bytes with a throwaway `python -I` script kept outside the repo; tests use `tmp_db` and `tmp_path`.

## Issues Encountered

None.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-02-27 gate with a test per reason code, T-02-28 generated file names, T-02-29 D-10 triggers). No new endpoint or auth path.

## Self-Check: PASSED

All created files exist; migration 005 applied in `tmp_db` (user_version equals the highest migration); full suite green. No commits were made by design (no-commit mode).
