---
phase: 02-nightly-futures-and-news-collection
plan: 02
subsystem: infra
tags: [rate-guard, file-lock, msvcrt, mcx, politeness]

requires:
  - phase: 01-source-spike-and-local-store
    provides: RateGuard, scripts/source_spike.py make_guards, 01-REVIEW.md warnings
  - phase: 02-nightly-futures-and-news-collection
    provides: "02-01 past-date retry (ran through the unmodified guard; MCX count 2 of 12 on 2026-12-15)"
provides:
  - "FileLock: cross-process exclusive lock on a sidecar file, released by the OS on crash"
  - "RateGuard: locked read-modify-write, clamped wait, required block_cooldown_s, record_block(reason, cooldown_s=)"
  - "loaders/guards.py: make_guards on one fixed state file data/rate_state.json, carry_over_legacy_state"
  - "paths: RATE_STATE, LEGACY_RATE_STATE, UPDATE_LOCK, RAW_BHAVCOPY_DIR"
affects: [02-05 update run lock, 02-06 onward loaders, 02-12 futures catch-up, review ledger]

actuals:
  tokens: 14000
  tasks: 2
  commits: 0

tech-stack:
  added: []
  patterns:
    - "Lock a sidecar file (<state>.lock), never the data file; hold it across load-decide-sleep-save"
    - "Fail closed: a lock not obtained in lock_wait_s makes the guard refuse"

key-files:
  created:
    - src/mcx_research/filelock.py
    - src/mcx_research/loaders/guards.py
    - tests/test_guards.py
    - tests/test_rate_guard_concurrency.py
  modified:
    - src/mcx_research/loaders/rate_guard.py
    - src/mcx_research/paths.py
    - scripts/source_spike.py
    - tests/test_rate_guard.py
    - tests/test_source_spike.py

key-decisions:
  - "Holding the lock across the clamped sleep (at most min_interval_s) keeps the spacing logic obviously correct"
  - "record_block keeps the reason of the cooldown that decides blocked_until, so a shorter later block does not rewrite the reason"
  - "Spike make_guards keeps its (out_dir, clock, sleep) signature but ignores out_dir for the state path"

patterns-established:
  - "Tests that need the real default state pass a tmp state_path and carry_over=False; nothing in tests writes data/rate_state.json"

requirements-completed: [UPD-05]

plan_head_before: 64125e30bfcb9a3872b5d2380d1fb18576e4d058
plan_head_after: 64125e30bfcb9a3872b5d2380d1fb18576e4d058

duration: about 15 min
completed: 2026-12-15
status: complete
---

# Phase 2 Plan 02: Rate-guard hardening Summary

**Cross-process msvcrt file lock around the MCX/news rate guard, clamped waits, required cooldowns, and one shared state file data/rate_state.json carried over once from the spike's legacy file.**

Research tool for personal use, not investment advice.

## Accomplishments

- `FileLock` (msvcrt byte-range lock on a sidecar file; the OS releases it if the holder dies).
- `RateGuard` now takes the lock around every load-decide-save, and refuses (fail closed) when it cannot get the lock within `lock_wait_s` (default 120 s). `os.replace` is retried 5 times on `PermissionError`.
- All guards share `data/rate_state.json` through `loaders/guards.make_guards`; `scripts/source_spike.py` delegates to it.
- The legacy state with the D-01 retry's MCX count was copied once (legacy file kept).

## Review IDs fixed, with tests

| ID | Fix | Tests |
|----|-----|-------|
| WR-01 (state tied to --out-dir) | One fixed state path, shared by every runner; legacy file copied once, never deleted | `tests/test_guards.py::test_make_guards_ignores_out_dir`, `::test_carry_over_copies_legacy_once`, `::test_carry_over_without_legacy_is_a_noop`, `::test_carried_state_keeps_the_cap`, `::test_make_guards_carries_over_when_asked`, `::test_make_guards_settings`; `tests/test_source_spike.py::test_two_out_dirs_share_the_cap` |
| WR-02 (lock-free read-modify-write) | Sidecar `FileLock` around load-decide-sleep-save in acquire, record_block, remaining_today, next_allowed_at | `tests/test_rate_guard_concurrency.py::test_concurrent_acquires_respect_the_cap`, `::test_block_survives_a_concurrent_acquire`, `::test_lock_wait_limit_refuses`, `::test_filelock_excludes_a_second_holder`, `::test_filelock_released_when_holder_crashes`, `::test_filelock_context_manager_releases` |
| WR-03 (backwards clock step) | `wait = min(min_interval_s, min_interval_s - max(0, now - last))` | `tests/test_rate_guard.py::test_clock_step_back_sleeps_at_most_min_interval` |
| IN-01 (silent no-op cooldown) | `block_cooldown_s` is a required keyword; rss and yahoo get 300 s, mcx and gnews 600 s | `tests/test_rate_guard.py::test_block_cooldown_is_required`, `tests/test_guards.py::test_make_guards_settings` |
| WR-06 groundwork | `record_block(reason, *, cooldown_s=None)`; a shorter cooldown never shortens a running longer one | `tests/test_rate_guard.py::test_record_block_custom_cooldown`, `::test_shorter_cooldown_never_shortens_a_longer_one` |

## data/rate_state.json after the carry-over

`mcx` entry (identical to the legacy file's, checked with `python -I`):

- count: 2
- ist_date: 2026-12-15
- blocked_until: 1797076748.1701686 (in the past, 2026-12-12; no cooldown running)
- last_block_reason: "404 from https://www.mcxindia.com/GetDateWiseBhavCopy" (from the earlier root-relative probe)
- last_request_at: 1797315868.603119

So 2 of 12 MCX requests are used on 2026-12-15 IST, as the D-01 retry left it. The legacy `data/raw/spike/rate_state.json` is untouched. Both `data/rate_state.json` and `data/rate_state.json.lock` are git-ignored (`git check-ignore` exits 0).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug in existing test] `test_state_write_is_atomic` listed the folder and expected only `state.json`**
- **Found during:** Task 1
- **Issue:** The new sidecar `state.json.lock` is now (correctly) in the folder.
- **Fix:** The assertion now expects `["state.json", "state.json.lock"]` (still proves no temp file is left).
- **Files modified:** tests/test_rate_guard.py

**2. [Rule 3 - Plan ordering] Task 1's interim `make_guards` edit in the spike (rss/yahoo `block_cooldown_s=300`) was skipped**
- The spike's `make_guards` body is replaced by the delegation in Task 2 and both tasks were done in one pass, so the interim edit never existed.

Both tasks were done together; no per-task commits (no-commit mode).

**Total deviations:** 2 minor, no scope change.

## Issues Encountered

None. The concurrency tests ran 3 times in a row without a flake (about 1.4 s each).

## Known Stubs

None.

## Threat Flags

None. No new network surface. T-02-04 to T-02-07 are mitigated by the tests above; T-02-05 additionally verified on this PC (mcx entry equal, legacy file kept).

## Verification

- `uv run --frozen pytest -q`: 174 passed, 3 skipped.
- Acceptance greps: `msvcrt` in filelock.py = 7; `block_cooldown_s: float = 0.0` in rate_guard.py = 0; `FileLock` in rate_guard.py = 2; `RATE_STATE` in paths.py = 3; `def carry_over_legacy_state` = 1; old `Path(out_dir) / "rate_state.json"` in the spike = 0.
- The one-time carry-over was run with `uv run --frozen python -X utf8 scripts/source_spike.py status` (no network request).
- Tests are offline and never touch data/rate_state.json (tmp state paths, `carry_over=False`, or a monkeypatched legacy path).

## Commits

0, no-commit mode (the orchestrator commits the files afterwards).

## Next Phase Readiness

- Plan 02-05 can reuse `FileLock` for the update run lock (`paths.UPDATE_LOCK`).
- Later loaders get their guards from `loaders.guards.make_guards()` and can pass `cooldown_s=MCX_SOFT_COOLDOWN_S` to `record_block` (WR-06).
- Plan 02-05 updates the review ledger from the table above.

## Self-Check: PASSED

- FOUND: src/mcx_research/filelock.py, src/mcx_research/loaders/guards.py, tests/test_guards.py, tests/test_rate_guard_concurrency.py, data/rate_state.json
- No commits to check (no-commit mode).

---
*Phase: 02-nightly-futures-and-news-collection*
*Completed: 2026-12-15*
