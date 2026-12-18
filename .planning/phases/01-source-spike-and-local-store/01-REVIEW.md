---
phase: 01-source-spike-and-local-store
reviewed: 2026-12-18T00:00:00Z
depth: standard
files_reviewed: 3
files_reviewed_list:
  - README.md
  - docs/sources/mcx_bhavcopy.md
  - src/mcx_research/loaders/mcx_quirks.py
findings:
  critical: 0
  warning: 2
  info: 2
  total: 4
status: issues_found
---

# Phase 1: Code Review Report

**Reviewed:** 2026-12-18
**Depth:** standard
**Files Reviewed:** 3
**Status:** issues_found

## Summary

This is an incremental re-review of 3 files that changed after the last Phase 1 review (diff base 8df8dcb). It replaces the earlier Phase 1 review, which is preserved in git. I read `git diff 8df8dcb` for each file and then each file in full.

`mcx_quirks.py`: the new `parse_expiry`, `to_float`, `to_int` and the `is_traded` rewrite are correct. I traced the edge cases:
- `bool`, `None`, blank text, `"-"`, `"1e999"`, `"nan"`, a huge int (`OverflowError`) and a huge digit string all return `None`.
- `to_int` cannot reach `int(inf)` or `int(nan)`, because `to_float` blanks those first.
- `is_traded` no longer raises on blank, text or missing `Volume`.

I found no bugs. There is one shadowing smell, listed below.

README.md: every command, flag, path and number I checked exists in the code and matches it.
- `update.bat --steps mcx_spot,yahoo` matches `--steps` in `pipeline/update.py`, and the step names are valid.
- `register_task.bat -DryRun` and `-Remove` match `scripts/register_nightly_task.ps1`.
- The schedule (08:00, 14:00, 20:30 and at log-on), the task name "MCX Research nightly update", the 1-hour limit, the interactive logon and `IgnoreNew` all match.
- The exit-code table matches `update.bat`.
- `history_report` and the `breaks_cli` sub-commands (`list-flags`, `confirm --reason`, `dismiss --note`, `list-breaks`, `deactivate-break`) exist with those arguments.
- The three seeded breaks match migration 008, and the six Yahoo series match `config/watchlist.toml`.
- The 2 to 3 MCX requests figure matches the two chunks plus the warm-up.
- The framing line "Research tool for personal use, not investment advice" is present in all three files.

One README description of the nightly run is inaccurate (WR-01).

`docs/sources/mcx_bhavcopy.md`: the new retry-result section is consistent with the fixtures. The fixtures exist and the sha256 of `today_aluminium.json` matches. The catch-up constants in the "How to refetch" paragraph (4 past dates per run, `CATCHUP_MAX_PER_RUN = 4`; 12 MCX requests per IST day) match `pipeline/bhavcopy.py`. Two older statements were left stale and now contradict the new result (WR-02).

## Warnings

### WR-01: README describes the nightly run as MCX-once-per-day, later runs news and feeds only

**File:** `README.md:15-17`
**Issue:** Line 15 lists what one run collects as the bhavcopy, the RBI, SEBI and PIB announcements, and Google News. Line 17 says "The MCX part runs once per day; the later runs only refresh news and feeds." The code does more than that:
- `STEPS` in `pipeline/update.py` runs `mcx_bhavcopy`, `mcx_spot`, `yahoo`, `move_flags`, `feeds` and `google_news` on every run.
- Yahoo is fetched on every run (last 10 trading days).
- The MCX spot 14-day window is due after 18:30 IST (`WINDOW_DUE_AFTER` in `pipeline/spot.py`), so it normally runs on the 20:30 run, not the first one.
- The bhavcopy catch-up of past dates also runs on later daily runs (`later_run` in `pipeline/bhavcopy.py`, and the same note in `docs/sources/mcx_bhavcopy.md`).

A reader who trusts the README would think MCX is contacted once a day and Yahoo and spot are not part of the nightly run. That affects how the MCX request budget and the exit codes are read.
**Fix:** Reword both lines, for example:
```
One update run collects the MCX futures bhavcopy and MCX spot, six Yahoo series, announcements from RBI, SEBI and PIB, and Google News headlines.
...
**Schedule:** 08:00, 14:00 and 20:30 India time, and every time you sign in. Each run tries every source and skips the ones already up to date for the day. The MCX bhavcopy snapshot is fetched once per day; the MCX spot refresh is due after 18:30 (so the 20:30 run); later runs can still fill missed past bhavcopy days within the daily MCX cap.
```

### WR-02: bhavcopy doc keeps two statements the new retry result makes false

**File:** `docs/sources/mcx_bhavcopy.md:70, 72`
**Issue:** The document now says (lines 9, 51, 74-79) that the page-relative URL was tried and works and that `fromDate` is read as dd/mm/yyyy. Two bullets in "Past-date bhavcopy: the facts" still read as before the retry:
- Line 70 ends "That conclusion is an inference from the script; it has not been tried." The retry on 2026-12-15 tried exactly that URL and confirmed it.
- Line 72 says "The `fromDate` format is unknown." Line 75 states it is confirmed as dd/mm/yyyy.

This is a source-of-truth file that later plans cite. Two contradictory statements about the same fact is the kind of thing that sends someone to re-probe MCX, which is rate limited and has a cooldown.
**Fix:**
```
- ... So the 404 was a wrong URL, not "no history" (inference from the script, confirmed by the retry below).
- The `fromDate` format is dd/mm/yyyy (confirmed by the retry below; the date-format function was never located in the scripts read).
```
Or mark both bullets "(before the retry)".

## Info

### IN-01: `location_changes` loop variable shadows the newly imported `date`

**File:** `src/mcx_research/loaders/mcx_quirks.py:134` (import at line 25)
**Issue:** This diff adds `from datetime import date` for `parse_expiry`. `location_changes` already used `date` as a loop variable (`for (_, previous), (date, current) in ...`). It works, because the shadowing is function-local and `parse_expiry` is unaffected. But the module now has one name for two meanings, and a later edit inside `location_changes` that wants `date(...)` would fail with a confusing `TypeError`.
**Fix:** Rename the loop variable:
```python
for (_, previous), (when, current) in zip(ordered, ordered[1:]):
    if current != previous:
        changes.append((when, previous, current))
```

### IN-02: Duplicate month map and parser in `mcx_spot.py`

**File:** `src/mcx_research/loaders/mcx_spot.py:33, 51-62` and `src/mcx_research/loaders/mcx_quirks.py:72-87`
**Issue:** `mcx_spot.py` has its own `_MONTHS` dict and `_formatted_to_iso` ("01 Feb 2006", with the same explicit month map and no locale), and `mcx_quirks.py` now has an almost identical `_MONTHS` and `parse_expiry` ("31DEC2026"). The module docstring says quirks are shared so that "no loader misreads" a date. The two forms differ, so this is only a duplicated table, not a behavioural conflict.
**Fix:** Optional. Move the month map to one place, for example import `_MONTHS` from `mcx_quirks` (or expose it as `MONTHS`) in `mcx_spot.py`.

---

_Reviewed: 2026-12-18_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
