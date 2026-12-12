---
phase: 01
source: 01-REVIEW.md
updated: 2026-12-12
---

# Phase 01 review disposition

| Finding | Severity | Disposition | Note |
|---|---|---|---|
| WR-01 | warning | open | Rate-guard state lives under `--out-dir`, so a different out-dir bypasses the MCX cap and cooldown |
| WR-02 | warning | open | `RateGuard` read-modify-write is lock-free; a concurrent writer can erase a recorded block or another source's counters |
| WR-03 | warning | open | A backwards clock step makes `acquire()` sleep for hours |
| WR-04 | warning | open | ISO week dates pass CSV validation and crash the import with an unhandled `IntegrityError` |
| WR-05 | warning | open | Editing a seed row's title or date creates a second, undeletable event |
| WR-06 | warning | open | Only 403/404/HTML failures set a persisted MCX cooldown; 429, 5xx, connection resets and timeouts do not |
| WR-07 | warning | open | The destructive-SQL static scan is line-based and misses multi-line statements and concatenated fragments |
| WR-08 | warning | open | `events_no_blank` guard treats whitespace-only values as non-blank |
| WR-09 | warning | open | Duplicate keys inside one upsert batch produce spurious revisions (last value silently wins) |
| WR-10 | warning | open | RSS host allowlist is enforced only on the first URL; redirects are followed to any host |
| IN-01 | info | open | `RateGuard.record_block` is a silent no-op when `block_cooldown_s` is left at its default |
| IN-02 | info | open | `tzdata` is used but not declared |
| IN-03 | info | open | Duplicate helpers, an unused variable and a brittle numeric parse |
| IN-04 | info | open | `run.bat` mislabels an events rejection as an environment failure; the CLI lets other exceptions escape |
| IN-05 | info | open | `update.bat` has no overlap protection and no timestamps in the log |
| IN-06 | info | open | Asset extension is taken from an unsanitised path and can make the raw write fail after the request |
| IN-07 | info | open | Identifier regex uses `$` and unquoted identifiers in dynamic SQL |
| IN-08 | info | open | `upsert_rows` inserts all-blank rows; events import rejects any future-dated row for the whole file |
| IN-09 | info | open | Redundant `busy_timeout` setting (necessity) |
| IN-10 | info | open | Layout assumptions in `paths.py` and an interpreter-pinned test |
