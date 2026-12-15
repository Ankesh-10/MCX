---
phase: 01
source: 01-REVIEW.md
updated: 2026-12-15
---

# Phase 01 review disposition

| Finding | Severity | Disposition | Note |
|---|---|---|---|
| WR-01 | warning | fixed | Rate-guard state lives under `--out-dir`, so a different out-dir bypasses the MCX cap and cooldown. Fixed in Phase 2 plan 02-02: one fixed shared state file `data/rate_state.json` for every runner, legacy file copied once; test `tests/test_guards.py::test_make_guards_ignores_out_dir`, `::test_carry_over_copies_legacy_once`, `tests/test_source_spike.py::test_two_out_dirs_share_the_cap` |
| WR-02 | warning | fixed | `RateGuard` read-modify-write is lock-free; a concurrent writer can erase a recorded block or another source's counters. Fixed in Phase 2 plan 02-02: sidecar `FileLock` around each load-decide-save; test `tests/test_rate_guard_concurrency.py::test_concurrent_acquires_respect_the_cap`, `::test_block_survives_a_concurrent_acquire` |
| WR-03 | warning | fixed | A backwards clock step makes `acquire()` sleep for hours. Fixed in Phase 2 plan 02-02: the wait is capped at `min_interval_s`; test `tests/test_rate_guard.py::test_clock_step_back_sleeps_at_most_min_interval` |
| WR-04 | warning | open | ISO week dates pass CSV validation and crash the import with an unhandled `IntegrityError`. Deferred by 02-CONTEXT (not touched in Phase 2). |
| WR-05 | warning | open | Editing a seed row's title or date creates a second, undeletable event. Deferred by 02-CONTEXT (not touched in Phase 2). |
| WR-06 | warning | fixed | Only 403/404/HTML failures set a persisted MCX cooldown; 429, 5xx, connection resets and timeouts do not. Fixed in Phase 2 plan 02-04: 429, 5xx and timeouts on MCX now record a short soft cooldown (120 s) that never shortens a hard one; test `tests/test_http_fetch.py::test_mcx_soft_blocks`, `tests/test_source_spike.py::test_mcx_429_leaves_guard_in_cooldown`, `::test_mcx_timeout_is_soft_block` |
| WR-07 | warning | open | The destructive-SQL static scan is line-based and misses multi-line statements and concatenated fragments. Deferred by 02-CONTEXT (not touched in Phase 2). |
| WR-08 | warning | open | `events_no_blank` guard treats whitespace-only values as non-blank. Deferred by 02-CONTEXT (not touched in Phase 2). |
| WR-09 | warning | fixed | Duplicate keys inside one upsert batch produce spurious revisions (last value silently wins). Fixed in Phase 2 plan 02-03: `upsert_rows` raises `ValueError` before any write; test `tests/test_upsert_fill_only.py::test_duplicate_key_in_batch_raises`, `::test_duplicate_key_after_cleaning_raises` |
| WR-10 | warning | fixed | RSS host allowlist is enforced only on the first URL; redirects are followed to any host. Fixed in Phase 2 plan 02-04: redirects are followed by hand, at most 3 hops, each checked against the allowlist; test `tests/test_http_fetch.py::test_redirect_to_other_host_is_refused`, `tests/test_source_spike.py::test_rss_redirect_off_allowlist_not_parsed` |
| IN-01 | info | fixed | `RateGuard.record_block` is a silent no-op when `block_cooldown_s` is left at its default. Fixed in Phase 2 plan 02-02: `block_cooldown_s` is a required keyword; every source gets an explicit value; test `tests/test_rate_guard.py::test_block_cooldown_is_required`, `tests/test_guards.py::test_make_guards_settings` |
| IN-02 | info | open | `tzdata` is used but not declared |
| IN-03 | info | partly fixed | Duplicate helpers, an unused variable and a brittle numeric parse. Phase 2 plan 02-09 made is_traded and the numeric converters tolerant of '1,234', '' and '-' (tests in tests/test_bhavcopy_loader.py); the spike's duplicate helpers and unused variable stay open. |
| IN-04 | info | open | `run.bat` mislabels an events rejection as an environment failure; the CLI lets other exceptions escape |
| IN-05 | info | fixed | `update.bat` has no overlap protection and no timestamps in the log. Fixed in Phase 2 plan 02-05: `pipeline/update.py` takes `data/update.lock` (second run exits 3), logs an IST start and end line per run, and `update.bat` forwards arguments; test `tests/test_update_entry.py::test_second_run_exits_3_while_locked`, `::test_start_and_end_lines`, `::test_crash_returns_2_and_releases_lock` |
| IN-06 | info | open | Asset extension is taken from an unsanitised path and can make the raw write fail after the request |
| IN-07 | info | open | Identifier regex uses `$` and unquoted identifiers in dynamic SQL |
| IN-08 | info | open | `upsert_rows` inserts all-blank rows; events import rejects any future-dated row for the whole file |
| IN-09 | info | open | Redundant `busy_timeout` setting (necessity) |
| IN-10 | info | open | Layout assumptions in `paths.py` and an interpreter-pinned test |
