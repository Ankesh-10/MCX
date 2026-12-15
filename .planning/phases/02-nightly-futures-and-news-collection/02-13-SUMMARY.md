---
phase: 02-nightly-futures-and-news-collection
plan: 13
subsystem: pipeline
tags: [update, network-wait, isolation, idempotence, concurrency, tests, upd-03, upd-05]

requires:
  - phase: 02-nightly-futures-and-news-collection
    provides: run lock and exit codes (02-05), run_update and Deps (02-06), feeds (02-07), bhavcopy step and catch-up (02-10, 02-12), Google News step (02-11), conftest guards (02-03)
provides:
  - "pipeline/update.py: wait_for_network, default_network_probe, Deps.network_probe, reason no_network (run ends failed, exit 2, before any source)"
  - "tests/conftest.py: autouse _online_probe"
  - "tests/test_update_isolation.py: 25-case isolation matrix (5 sources x 5 failure shapes), all-fail, skipped-is-not-failure, network-wait tests, reusable World fake"
  - "tests/test_update_concurrency.py: double-run, lock overlap, lock-bypassed overlap and end-to-end same-story tests, with child_run for child processes"
affects: [02-14 first real run]

tech-stack:
  added: []
  patterns:
    - "World: one fake outside world (MCX session, HTTP session, guard state, sim clock) built from explicit paths, shared by in-process and child-process tests"
    - "RefusingGuard wraps a real guard and refuses its Nth acquire(), to fail exactly one source with a guard refusal"
    - "Child processes get every path as an argument, refuse non-loopback sockets themselves, and self-check that refusal before running"
    - "File-based signalling (held / ready / go / release files) between parent and children instead of timing sleeps"

key-files:
  created:
    - tests/test_update_isolation.py
    - tests/test_update_concurrency.py
  modified:
    - src/mcx_research/pipeline/update.py
    - tests/conftest.py
    - tests/test_pipeline_tracer.py

key-decisions:
  - "The network wait sits right after start_run and before the session, the guards, the seed sync and every step; offline after 300 s writes one fetch_log row (source network, reason no_network) and nothing else"
  - "A probe that returns False or raises counts as offline; wait_for_network never raises. Defaults 300 s and 15 s give 21 probes and 20 sleeps"
  - "The failed run row is closed by run_update's existing finally block (status set to failed before the early return), not by a second explicit finish_run"
  - "In the lock-bypassed race the children switch the 30-day catch-up off: which past dates it asks for depends on what the other run has already recorded, so its row count depends on timing, not on duplicates"
  - "The lock-overlap test holds the first run with a release file instead of a fixed 3 s sleep, so the second run meets the lock however slow the machine is"
  - "Guard refusal in the matrix is a test guard refusing the Nth acquire (reason guard_refused for every source), so exactly one source is refused although feeds share one guard"

requirements-completed: [UPD-03, UPD-05]

actuals:
  tokens: 30000
  tasks: 2
  commits: 0

plan_head_before: fecb1e6
plan_head_after: fecb1e6

duration: about 40 min
completed: 2026-12-15
status: complete
---

# Phase 2 Plan 13: Network wait, isolation matrix and no-duplicate proofs Summary

**A run that starts before the network is back waits up to 300 s (a TCP probe every 15 s), then ends failed with reason `no_network` and writes no data. Offline tests now prove ROADMAP criteria 3 and 4 across every source: any one source failing in any of five ways leaves the others stored, and repeated or overlapping runs add no duplicate row.**

Commit mode: no-commit (the executor guard refuses commits on main), so `commits: 0` and `plan_head_before` equals `plan_head_after`. The files are uncommitted on purpose; the orchestrator commits them. STATE.md and ROADMAP.md were not touched. No network request was made, `data/mcx_research.db` was never opened, and `update.bat` was not run.

## What was built

- **`pipeline/update.py`.** `default_network_probe()` is a bare `socket.create_connection(("news.google.com", 443), timeout=5)` then close: True on success, False on `OSError`; no HTTP request, no MCX contact. `wait_for_network(probe, *, deadline_s=300, interval_s=15, clock, sleep)` probes, sleeps and retries, treats a probe that returns False or raises as offline, and never raises. `Deps.network_probe` (default None) is resolved as `deps.network_probe or default_network_probe` when the run starts (a module-global lookup, so the conftest fixture can replace it). `run_update` calls it right after `start_run`; if the network never comes it logs one `fetch_log` row (`source=network`, `status=error`, `reason=no_network`, message "no network after 300 s; nothing fetched"), the run row closes as `failed`, and the exit code is 2.
- **`tests/conftest.py`.** Autouse `_online_probe` replaces `update.default_network_probe` with a function returning True, so no pipeline test waits or opens a socket. The network blocker, the live-path redirect and the session guard are unchanged. Tests of the offline path pass `Deps.network_probe` explicitly.
- **`tests/test_update_isolation.py` (37 tests).**
  - `test_isolation_matrix`: **25 cases** = 5 sources (mcx_bhavcopy, rbi_press, sebi, pib_press, one Google search, the third) x 5 failure shapes (timeout, http_500, html_page, parser_exception, guard_refused). Each case checks the failing source's single `fetch_log` row (status and reason, one-line message), that every other row is `ok`, that every other source stored its fixture rows (74 contracts, 3/2/3/3 announcements per feed, 3 headlines with 3 hits per working search), exit code 1 and run status `partial`.
  - Also: `test_all_sources_fail` (exit 2, run `failed`, no data), `test_skipped_is_not_failure` (MCX skipped by `snapshot_stored` plus healthy feeds gives exit 0), a failed MCX night followed by a good one, `test_offline_run_fails_cleanly` (20 sleeps of 15 s, 21 probes, one `no_network` row, run `failed`, no GET, no MCX session, no data row, not even the seed sync), `test_network_comes_back` (two waits, then a normal run), the module-default-probe lookup, three `wait_for_network` unit tests, two `default_network_probe` unit tests.
  - `World` and its fakes are reusable: they take explicit paths and default to an always-online probe, so nothing depends on conftest.
- **`tests/test_update_concurrency.py` (4 tests).**
  - `test_double_run_adds_nothing`: two `run_update` calls on one database, the second on a later IST day so MCX is asked again and answers `no_new_date`. Row counts of all six data tables are identical afterwards (including `value_revisions`), and every `rows_new` of the second run is 0.
  - `test_overlap_meets_the_lock`: child A holds the lock inside a step; child B started meanwhile exits 3; one `fetch_runs` row exists and no data row.
  - `test_overlap_without_lock_no_duplicates`: two children with separate lock files start their runs at the same moment (ready/go files); both exit 0 or 1; table counts equal those of one solo run; `PRAGMA integrity_check` is `ok`. A scratch measurement showed the two runs really overlapped (start 12 ms apart, each about 0.25 s long).
  - `test_same_story_two_searches_once_end_to_end`: two searches served the same `gnews.xml` give 3 headlines with 6 hits, each with `published_at` and `first_fetched_at` set.
  - `child_run(db_path, lock_path, raw_root, state_path, ...)` takes every path as an argument, refuses non-loopback sockets itself and self-checks that refusal (exit code 97 if it did not hold) before doing anything else.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Existing test pinned the `Deps` field list**
- **Found during:** full-suite run after Task 1
- **Issue:** `tests/test_pipeline_tracer.py::test_step_result_and_context_shapes` asserts the exact `Deps` dataclass fields; the new `network_probe` field broke it.
- **Fix:** added `"network_probe"` to the expected list with a plan 02-13 comment.
- **Files modified:** `tests/test_pipeline_tracer.py` (not listed in the plan's `files_modified`)

### Choices inside the plan

- The lock-overlap test uses a release file rather than the plan's fixed 3 s sleep, so it cannot flake on a slow start. The behaviour under test (the second process exits 3 while the first holds the lock) is the same.
- The race test's children disable the 30-day catch-up (see key decisions); the in-process double-run test runs with the catch-up on.
- The acceptance line that reads the live database header (`struct.unpack` on `data/mcx_research.db`) was **not run**: the instruction for this execution was never to open the live database. The conftest session guard (`_live_db_untouched`, size and mtime of the file and its `-wal`) passed in the full run.

None of Rules 1, 2 or 4 applied; production behaviour outside the network wait is unchanged.

## Verification

- `uv run --frozen pytest tests/test_update_isolation.py -q`: 37 passed (25 matrix cases, acceptance asks for at least 27).
- `uv run --frozen pytest tests/test_update_concurrency.py -q`: 4 passed.
- `uv run --frozen pytest -q`: **479 passed, 3 skipped** in about 119 s.
- Acceptance greps: `def wait_for_network` 1, `no_network` 2, `_online_probe` 1, `def child_run` 1.

**Suite time:** the full suite was about 100 s before this plan and is about 119 s now. The additions cost roughly 16 s: about 10.5 s for the isolation file (29 full pipeline runs) and about 5.5 s for the concurrency file (five child processes, each importing the project). If the suite needs to get faster, the matrix could share one run per source, but each case needs its own database, so it was left as is.

## Known Stubs

None.

## Threat Flags

None. `default_network_probe` opens a TCP connection to `news.google.com:443` and sends nothing; it is the mitigation for T-02-43, not new surface beyond what the plan's threat model lists. T-02-44 (duplicates from overlapping runs) is covered by `test_overlap_meets_the_lock` and `test_overlap_without_lock_no_duplicates`. T-02-52 (test children reaching the network or `data/`) is covered by `child_run` taking every path as an argument and refusing non-loopback sockets with a built-in self-check; no test deletes or rewrites a stored row.

## Self-Check: PASSED

- FOUND: `src/mcx_research/pipeline/update.py` (wait_for_network, default_network_probe, Deps.network_probe, no_network), `tests/conftest.py` (_online_probe), `tests/test_update_isolation.py`, `tests/test_update_concurrency.py`, `tests/test_pipeline_tracer.py` (one line).
- Full suite green (479 passed, 3 skipped); the live-database session guard passed.
- Commits: none by design (no-commit mode).
