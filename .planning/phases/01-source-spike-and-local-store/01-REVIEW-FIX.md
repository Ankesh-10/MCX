---
phase: 01
fixed_at: 2026-12-16T00:00:00+05:30
review_path: .planning/phases/01-source-spike-and-local-store/01-REVIEW.md
iteration: 1
findings_in_scope: 4
fixed: 4
skipped: 0
status: all_fixed
---

# Phase 1: Code Review Fix Report

**Fixed at:** 2026-12-16
**Source review:** .planning/phases/01-source-spike-and-local-store/01-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 4 (WR-04, WR-05, WR-07, WR-08; the rest of the review was already fixed in Phase 2 or is not in this run's scope, see 01-REVIEW-DISPOSITION.md)
- Fixed: 4 (WR-05 only at the review's stated minimum, see below)
- Skipped: 0

**Verification ran in:** the main checkout (`workflow.use_worktrees` is `false`), with `uv run --frozen pytest -q`: 526 passed, 3 skipped. Tests use temp databases and never touch the network, `data/` or `data/mcx_research.db`.

## Fixed Issues

### WR-04: ISO week dates pass CSV validation and crash the import with an unhandled `IntegrityError`

**Files modified:** `src/mcx_research/store/events.py`, `tests/test_events_import.py`
**Commit:** fc4da12
**Applied fix:** Added `parse_iso_date`, which checks the ASCII shape `^\d{4}-\d{2}-\d{2}\Z` before `date.fromisoformat`. `read_events_csv` and `validate_row` both use it, so `2026-W01-1` becomes a normal `line N: bad date` rejection (the CLI prints it and exits 1, nothing is stored). `events_cli.py` needed no change. Test: `test_iso_week_date_is_a_line_rejection_not_a_crash` (confirmed to fail without the fix).
**Status:** fixed

### WR-05: Editing a seed row's title or date creates a second, undeletable event

**Files modified:** `src/mcx_research/store/events.py`, `src/mcx_research/store/events_cli.py`, `tests/test_events_import.py`, `README.md`
**Commit:** f058cd5
**Applied fix:** Minimum fix from the review only. `import_events` now fills `ImportReport.possible_duplicates` for each newly inserted row that shares its date with an event stored before this import and has a similar normalised title (difflib ratio >= 0.6) or the same source_url. The CLI prints these as `possible duplicate: ...`; the import is not blocked and the exit code is unchanged. Rows that arrive together in one fresh file are not compared with each other, to avoid noise. The root `README.md` has a short "Events seed" section saying seed date and title are the identity (`data/*` is git-ignored except `events_seed.csv`, so a `data/README.md` would not be tracked). Test: `test_edited_seed_title_is_reported_as_possible_duplicate`.
**Not done, left for a decision by Ankesh:** a retire or correct path (a stable id column in the CSV, or a `retired_at` column added by a new migration with the guard allowing only that column to change). No schema change was made.
**Status:** fixed (minimum fix; the retire path awaits a decision)

### WR-07: The destructive-SQL static scan is line-based and misses multi-line statements and concatenated fragments

**Files modified:** `tests/test_no_destructive_sql.py`
**Commit:** 31f8793
**Applied fix:** The scan now runs on the whole text of each Python literal and each comment-stripped migration (line number computed from the match offset). `+` chains of string constants and f-strings are joined and scanned. A new test forbids `UPDATE` and `DELETE` in migration statements, after removing string literals and, for `CREATE TRIGGER`, the trigger's own event clause (`BEFORE|AFTER|INSTEAD OF DELETE|INSERT|UPDATE [OF cols] ON`). Migrations 001-007 contain these words only in event clauses (`BEFORE DELETE ON ...`, `BEFORE UPDATE [OF ...] ON ...`), and that is the single allow-listed form, explained in a comment; no bodies or WHEN conditions use them. Tests: `test_scan_catches_multiline_and_concatenated_statements` (includes the `DELETE\nFROM events` fixture), `test_migration_body_check_flags_bodies_but_not_event_clauses`, `test_migration_bodies_have_no_update_or_delete`.
**Status:** fixed: requires human verification (the allow-list for trigger event clauses is a judgement call worth a glance)

### WR-08: `events_no_blank` guard treats whitespace-only values as non-blank

**Files modified:** `src/mcx_research/store/migrations/007_events_guards_trim.sql` (new), `tests/test_db_guards.py`
**Commit:** 83ecd06
**Applied fix:** Migration 002 is untouched. New migration `007_events_guards_trim.sql` (the review suggested `004_`, which is taken) adds trigger `events_no_blank_trim` for category, source_url and notes, with 002's condition (old value non-blank, new value NULL or blank) using `trim(col, ' ' || char(9, 10, 11, 12, 13))`, so space, tab, LF, VT, FF and CR are all treated as blank. A stored whitespace-only value counts as blank and can still be filled. The migration runner picks the file up by name; no test pinned a schema version (they compare with the highest migration number). Existing databases, including the live one, migrate to version 7 the next time the app connects; this run did not touch the live DB. Tests: `test_whitespace_blanking_is_refused` (3 columns x 3 whitespace values, including `' '` and `'\t'`), `test_trim_guard_migration_is_applied`, `test_stored_whitespace_counts_as_blank_and_can_be_filled`.
**Status:** fixed: requires human verification (trigger logic)

---

_Fixed: 2026-12-16_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
