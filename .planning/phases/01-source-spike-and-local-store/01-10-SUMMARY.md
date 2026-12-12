---
phase: 01-source-spike-and-local-store
plan: 10
subsystem: database
tags: [events, seed, review, import, idempotent]

requires:
  - phase: 01-02
    provides: policy events draft (20 rows)
  - phase: 01-03
    provides: market events draft (26 rows)
  - phase: 01-07
    provides: events importer with validation and idempotent merge
provides:
  - "data/events_seed.csv: 45 events approved by Ankesh, each with a primary-source URL"
  - "tests/test_seed_file.py: 5 checks on the real seed (header, validity, sources, no duplicate keys, re-import adds zero)"
affects: [run.bat events import, Phase 9 event study]

actuals:
  tokens: 0
  tasks: 3
  commits: 0  # commits made by orchestrator

key-files:
  created:
    - data/events_seed.csv (was header-only; now 45 rows)
    - tests/test_seed_file.py
    - data/raw/events_review/events_draft.csv (git-ignored)
    - data/raw/events_review/events_review.md (git-ignored)
  modified:
    - data/events_seed.csv

key-decisions:
  - "N3 (global events): not taken up; default India-only kept. No 'global' category added, so src/mcx_research/store/events.py and tests/test_events_import.py are unchanged"
  - "Row 21 (DGFT NFMIMS notification, sourced only from the Ministry of Mines copper page) dropped by Ankesh"
  - "Notes stay verbatim from the drafts, including the stray leading 'general.' wording on ten Budget rows; Ankesh did not ask for rewording"

requirements-completed: [DATA-07]

duration: ~40min
completed: 2026-12-12
status: complete
---

# Phase 01 Plan 10: Reviewed Events Seed Summary

**45 Ankesh-approved Indian events (13 Budgets, 24 RBI repo-rate decisions, 6 aluminium QCO orders, 1 DGTR foil finding, 1 demonetisation notice) are committed in data/events_seed.csv; the seed imports into the local database and a second import inserts 0.**

## Ankesh's review reply (Task 2), verbatim

> approved except 21

Interpretation applied: all 46 proposed rows approved except No. 21 (dropped), giving 45 rows. N3 (global events): no answer given, so the default (India-only, none included) applied. No self-verified rows were added. Notes were not reworded.

## Accomplishments

- Task 1: merged the 20 policy and 26 market draft rows into `data/raw/events_review/events_draft.csv` (46 rows, no duplicates) with a numbered review file listing each row's source and proof quote, plus the unverified, global, MCX-browser-check and out-of-range lists. A throw-away import reported `rejected 0`.
- Task 3: wrote `data/events_seed.csv` (UTF-8, no BOM, LF, csv module, sorted by date then category) and `tests/test_seed_file.py`.
- Row counts per category in the seed: budget 13, rbi 24, quality_order 6, trade_remedy 1, other_india 1 (total 45). No `mcx`, `duty` or `global` rows.
- The no-commit-mode CLI run against this checkout's own database: first import `read 45, inserted 45, unchanged 0, filled 0, conflicts 0, rejected 0`; second import `read 45, inserted 0, unchanged 45, filled 0, conflicts 0, rejected 0`.
- `events_cli list`: first line after the framing line is `2016-02-29 | budget | Union Budget 2016-17 presented | https://www.indiabudget.gov.in/budget2016-2017/ub2016-17/bs/bs.pdf`; last event line is `2026-12-04 | rbi | RBI MPC raises policy repo rate by 50 bp to 6.00% | https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64116`; footer `45 events`.

## Verification

- `uv run --frozen pytest tests/test_seed_file.py tests/test_events_import.py -q`: 25 passed. `tests/test_seed_file.py` alone: 5 passed.
- Full suite `uv run --frozen pytest -q`: 156 passed, 3 skipped.
- Acceptance: `wc -l data/events_seed.csv` is 46 (> 1); header is exactly `date,category,title,source_url,notes`; no path under `data/` other than `data/events_seed.csv` changes in `git status`.

## Deviations from Plan

**1. [Rule 1 - Bug] Test helper misuse.** Found during Task 3: my first draft of `test_seed_reimport_adds_zero` called `load_migrations(conn)`, but `connect()` already applies migrations and `load_migrations()` takes no argument. Removed the call; tests then passed. Files: `tests/test_seed_file.py`. No other deviations.

## Known notes for later (not stubs)

- Ten Budget rows (2018-02-01, 2019-02-01, 2019-07-05, 2021-02-01, 2022-02-01, 2023-02-01, 2024-02-01, 2024-07-23, 2025-02-01, 2026-02-01) carry notes that begin with a stray "general." (text truncated in the draft). Left verbatim per Ankesh's reply; policy D means a stored note is never rewritten by re-import, so any later wording fix needs an explicit edit.
- The 2026-02-01 Budget source URL is the "current Budget" path and will point to a later Budget once 2027-28 is published.
- The 2021-03-31 DGFT NFMIMS row and all unverified candidates stay out of the seed. The MCX circular items (2019-03-01 and 2021-03-01 spot-location changes, Raipur delivery centre) still need a browser check by Ankesh.
- Human-check outstanding: Ankesh runs `run.bat` in the main folder and sees the events listed, then `inserted 0,` on a second run.

## Threat model

T-01-24 (spoofing): mitigated; only rows Ankesh approved were written, each with an opened primary source, and the tests require a source URL on every row. T-01-25 (tampering on import): mitigated by plan 01-07 validation and all-or-nothing import; the seed re-import changed nothing.

## Commits

Made by orchestrator.

## Self-Check: PASSED

- `data/events_seed.csv`, `tests/test_seed_file.py` exist and the 25 tests pass; second import printed `inserted 0,`.
