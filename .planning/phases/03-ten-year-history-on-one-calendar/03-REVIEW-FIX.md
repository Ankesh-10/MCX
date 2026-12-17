---
phase: 03-ten-year-history-on-one-calendar
review: 03-REVIEW.md
fix_scope: critical_warning
findings_in_scope: 5
fixed: 5
skipped: 0
iteration: 1
status: all_fixed
---

# Phase 3 code review fix report

Three Sonnet fixers worked in parallel on disjoint files; the orchestrator reviewed the diffs and made one commit. Full suite after the fixes: 848 passed, 3 skipped (was 836).

| Finding | Status | Change | Tests |
|---------|--------|--------|-------|
| WR-01 | fixed | `parse_archive` keeps one row per session_ms (last seen wins) and warns for each dropped row | tests/test_spot_parser_fixes.py |
| WR-02 | fixed | `parse_archive` skips rows with empty location or unit, or a non-finite price, with a warning; unit stored stripped | tests/test_spot_parser_fixes.py |
| WR-03 | fixed | `dismiss_flag` and `confirm_flag` act on open flags only and raise ValueError otherwise (a confirmed flag points to deactivate-break) | tests/test_series_flag_guards.py |
| WR-04 | fixed | `deactivate_break` matches active breaks only and raises ValueError when none matched | tests/test_series_flag_guards.py |
| WR-05 | fixed | `breaks_cli` refuses a `--db` path that does not exist, before connecting, and creates no file | tests/test_breaks_cli_db_path.py |

The CLI already caught ValueError from the store and exits 1 with the message, so WR-03 and WR-04 needed no CLI change.

Info items IN-01 to IN-04 were out of scope and stay open.
