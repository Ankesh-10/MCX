---
phase: 02-nightly-futures-and-news-collection
plan: 03
subsystem: testing
tags: [upsert, wr-09, pytest, offline-tests, fixtures]

requires:
  - phase: 02-nightly-futures-and-news-collection
    provides: "02-01 past-date retry, 02-02 shared rate state paths (RATE_STATE, UPDATE_LOCK, RAW_BHAVCOPY_DIR)"
provides:
  - "upsert_rows raises ValueError('duplicate key in batch for <table>') before any write (WR-09)"
  - "tests/conftest.py: autouse _block_network, autouse _redirect_live_paths, session guard _live_db_untouched, tmp_db fixture, allow_network marker"
  - "tests/test_no_live_db.py: static scan against naming the live database or calling connect() with its default"
affects: [02-05 review ledger, every later Phase 2 test]

actuals:
  tokens: 14000
  tasks: 2
  commits: 0

tech-stack:
  added: []
  patterns:
    - "Live data/ and logs/ paths, module globals and function defaults equal to a live path are redirected per test, generically (new paths are covered without naming them)"
    - "Redirect target is a sibling folder from tmp_path_factory, not a subfolder of tmp_path"

key-files:
  created:
    - tests/conftest.py
    - tests/test_no_network.py
    - tests/test_no_live_db.py
  modified:
    - src/mcx_research/store/upsert.py
    - tests/test_upsert_fill_only.py
    - tests/test_guards.py

key-decisions:
  - "Keys are cleaned and checked once before BEGIN IMMEDIATE; the cleaned key is reused in the write loop"
  - "Function defaults (not only db.connect's) that equal a live path are remapped, so guards.make_guards() defaults are safe too"

requirements-completed: [UPD-05]

plan_head_before: 6c6ad91
plan_head_after: 6c6ad91
duration: about 20 min
completed: 2026-12-15
status: complete
---

# Phase 2 Plan 03: Duplicate-key check and shared offline fixtures Summary

**A batch holding the same key twice now fails before anything is written, and every test runs with the network refused and the live data/ and logs/ paths (including the db.connect default) pointed into pytest's temp folder.**

Research tool for personal use, not investment advice.

## WR-09 tests (plan 02-05 updates the review ledger from these)

All in `tests/test_upsert_fill_only.py`:

- `test_duplicate_key_in_batch_raises`
- `test_duplicate_key_after_cleaning_raises` (whitespace and numpy-string forms)
- `test_duplicate_key_with_stored_row_changes_nothing`
- `test_duplicate_key_in_generator_batch_raises` (extra: generator input)
- `test_distinct_keys_still_upsert`

## Fixtures (tests/conftest.py)

- `_block_network` (autouse): refuses non-loopback `socket.connect`, `connect_ex`, `create_connection` and `getaddrinfo` with "network access in tests is blocked"; opt-out only with marker `allow_network` (registered, unused).
- `_redirect_live_paths` (autouse): maps every `mcx_research.paths` attribute at or under DATA_DIR / LOGS_DIR (except EVENTS_SEED) to a fresh folder; also remaps module globals and function/method defaults in `mcx_research.*` and `scripts/*` modules that equal a live path (covers `db.connect`, `events_cli.DB_PATH`, `guards.make_guards`).
- `_live_db_untouched` (session, autouse): compares exists/size/mtime of `data/mcx_research.db` and its `-wal` before and after the session using `os.stat` only.
- `tmp_db`: migrated database at `tmp_path / "test.db"`.

## Deviations from Plan

**1. [Rule 1 - Bug] Redirect folder is `tmp_path_factory.mktemp("live")`, not `tmp_path / "live"`**
- **Found during:** Task 2 first full run
- **Issue:** A `live` folder inside `tmp_path` broke `test_state_write_is_atomic` and `test_manifest_is_append_only`, which list `tmp_path` and expect only their own files.
- **Fix:** The redirect lives next to the test's `tmp_path` inside pytest's base temp. Tests assert it is under `tmp_path_factory.getbasetemp()`.

**2. [Rule 1 - Bug] `tests/test_guards.py::test_make_guards_ignores_out_dir`**
- **Issue:** It compared guard state paths with `RATE_STATE` imported at collection (the live path); with the redirect the guards correctly use the redirected path.
- **Fix:** Compare with `paths.RATE_STATE` at run time (2 lines).

**3. Header read of data/mcx_research.db not run**
The plan's last acceptance check (read user_version bytes from the live file) was blocked by the permission classifier, so it was not run or retried. Evidence instead: the `_live_db_untouched` session guard passed on the full run (the live file and its `-wal` were unchanged), and no test names or opens it. Ankesh may run the header check himself.

**Other:** `ruff` is not installed in the environment, so lint was not run.

## Verification

- `uv run --frozen pytest -q`: 189 passed, 3 skipped.
- Task 1 checks: `tests/test_upsert_fill_only.py`, `test_no_destructive_sql.py`, `test_db_migrations.py`: 48 passed.
- Acceptance greps: `duplicate key` in upsert.py = 1; `def tmp_db` = 1; `getaddrinfo` = 3; `_live_db_untouched` = 2; `__defaults__` = 2.

## Known Stubs

None.

## Threat Flags

None.

## Commits

0, no-commit mode (the orchestrator commits the files afterwards).

## Self-Check: PASSED

- FOUND: tests/conftest.py, tests/test_no_network.py, tests/test_no_live_db.py, src/mcx_research/store/upsert.py
- No commits to check (no-commit mode).

---
*Phase: 02-nightly-futures-and-news-collection*
*Completed: 2026-12-15*
