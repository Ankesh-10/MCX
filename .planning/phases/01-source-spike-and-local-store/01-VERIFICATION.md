---
phase: 01-source-spike-and-local-store
verified: 2026-12-18T12:00:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - ".planning/phases/01-source-spike-and-local-store/01-01-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-01-SUMMARY.md"
  - ".planning/phases/01-source-spike-and-local-store/01-02-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-02-SUMMARY.md"
  - ".planning/phases/01-source-spike-and-local-store/01-03-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-03-SUMMARY.md"
  - ".planning/phases/01-source-spike-and-local-store/01-04-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-04-SUMMARY.md"
  - ".planning/phases/01-source-spike-and-local-store/01-05-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-05-SUMMARY.md"
  - ".planning/phases/01-source-spike-and-local-store/01-06-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-06-SUMMARY.md"
  - ".planning/phases/01-source-spike-and-local-store/01-07-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-07-SUMMARY.md"
  - ".planning/phases/01-source-spike-and-local-store/01-08-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-08-SUMMARY.md"
  - ".planning/phases/01-source-spike-and-local-store/01-09-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-09-SUMMARY.md"
  - ".planning/phases/01-source-spike-and-local-store/01-10-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-10-SUMMARY.md"
  - ".planning/phases/01-source-spike-and-local-store/01-11-PLAN.md"
  - ".planning/phases/01-source-spike-and-local-store/01-11-SUMMARY.md"
  - ".python-version"
  - "README.md"
  - "data/events_seed.csv"
  - "docs/sources/README.md"
  - "docs/sources/google_news.md"
  - "docs/sources/mcx_bhavcopy.md"
  - "docs/sources/mcx_spot.md"
  - "docs/sources/pib_rss.md"
  - "docs/sources/rbi_rss.md"
  - "docs/sources/sebi_rss.md"
  - "docs/sources/yahoo.md"
  - "pyproject.toml"
  - "run.bat"
  - "scripts/source_spike.py"
  - "src/mcx_research/db.py"
  - "src/mcx_research/loaders/mcx_quirks.py"
  - "src/mcx_research/loaders/rate_guard.py"
  - "src/mcx_research/store/events.py"
  - "src/mcx_research/store/events_cli.py"
  - "src/mcx_research/store/migrations/001_events.sql"
  - "src/mcx_research/store/migrations/002_events_guards.sql"
  - "src/mcx_research/store/migrations/003_value_revisions.sql"
  - "src/mcx_research/store/migrations/007_events_guards_trim.sql"
  - "src/mcx_research/store/upsert.py"
  - "tests/test_db_guards.py"
  - "tests/test_db_migrations.py"
  - "tests/test_env_smoke.py"
  - "tests/test_events_import.py"
  - "tests/test_no_destructive_sql.py"
  - "tests/test_seed_file.py"
  - "tests/test_source_fixtures.py"
  - "tests/test_source_notes.py"
  - "tests/test_upsert_fill_only.py"
  - "update.bat"
  - "uv.lock"
covered_digest: "v4:sha256:e21a5e5c85861960168767b71634f5ca7a3bf79ec7da59189c5ab9b58337f908"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 4/4
  gaps_closed: []
  gaps_remaining: []
  regressions: []
human_verification: []
---

# Phase 01: Source Spike and Local Store Verification Report

**Phase Goal:** The user knows how each free Indian source behaves today, the Python environment installs cleanly, and a local database exists that holds the curated events and never loses stored data
**Verified:** 2026-12-18
**Status:** passed
**Re-verification:** Yes. The 2026-12-16 report went stale because three covered files changed afterwards (`README.md`, `docs/sources/mcx_bhavcopy.md`, `src/mcx_research/loaders/mcx_quirks.py`, all touched by Phase 2/3 work). Everything below was re-checked against the current tree (HEAD f719306; the only uncommitted change is `02-UAT.md`, which is Phase 2 and outside this phase).

## What changed since 2026-12-16

- `mcx_quirks.py` gained `parse_expiry`, `to_float`, `to_int` and a rewritten `is_traded` (never raises on blank/text volume; NaN, inf and overflow become `None`). Existing helpers (`parse_bhavcopy_date`, `clean_symbol`, `is_aluminium`, `ist_date_from_*`, `location_changes`) are unchanged, so the Phase 1 quirks (MM/DD/YYYY dates, padded symbols, ALUMINIUM vs ALUMINI exact match) still hold.
- `docs/sources/mcx_bhavcopy.md` now carries the 2026-12-15 past-date retry result (HTTP 200, 168 FUTCOM rows for 2026-11-30, `dd/mm/yyyy` request format, page-relative URL).
- `README.md` gained the nightly-update section (Phase 2 scope) next to the Phase 1 run instructions.
- Live DB `user_version` is now 8 (migration 008 is Phase 2 work: seeded breaks). Migrations 001-003 and 007 are unchanged.
- Test suite: 526 passed on 2026-12-16, now 848 passed, 3 skipped (growth is Phase 2 and 3 work).

## Goal Achievement

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Fresh install of pinned deps on Python 3.14.3 succeeds from the lockfile and smoke tests pass | VERIFIED | `uv sync --frozen --python 3.14 --check` reports 40 packages, no changes; interpreter 3.14.3, bundled SQLite 3.50.4. `uv run --frozen pytest -q` gave `848 passed, 3 skipped in 31.58s` (the 3 skips are the data-dependent Yahoo NaN-Close fixture cases). `git log` shows no change to `uv.lock`, `pyproject.toml`, `.python-version`, `run.bat` or `update.bat` since the 2026-12-16 fresh-install drill (`git archive HEAD` into a scratch dir, 526 passed), so that drill still stands. |
| 2 | Every v1 source has a saved raw sample and a short data note (columns, units, earliest date, rows/day, quirks incl. spot location changes, one price vs OHLC, past-date bhavcopy, aluminium vs ALUMINI) | VERIFIED | `docs/sources/` has mcx_spot, mcx_bhavcopy, yahoo, google_news, rbi_rss, pib_rss, sebi_rss plus README; `tests/test_source_notes.py` (green) enforces the required sections. `data/raw/spike/manifest.json`: 27 entries, the 22 with a `raw_file` all exist and match their sha256 (22 OK, 0 BAD, re-hashed today). The bhavcopy note answers the past-date question with evidence (HTTP 200, 168 rows, one date 2026-11-30) and still states ALUMINIUM vs ALUMINI as exact-match, 12 aluminium rows/day on the page snapshot. `mcx_quirks.is_aluminium` still matches the stripped name exactly. Two stale bullets remain in the note (see WR-02 below); they contradict the retry result but do not remove or change the recorded answer. |
| 3 | Curated events (2016 onward) are in the local DB, the user can list them, re-import adds zero | VERIFIED | Live DB opened read-only: 45 events. Scratch DB through `events_cli`: first import `read 45, inserted 45, unchanged 0, filled 0, conflicts 0, rejected 0`; second `read 45, inserted 0, unchanged 45`; `list` prints "Research tool for personal use, not investment advice.", date-ordered rows (first 2016-02-29) and `45 events`. |
| 4 | Stored data only added to or filled in with real values; blank/missing import leaves rows unchanged; no write path deletes stored history | VERIFIED | Exercised today on a scratch DB with `recursive_triggers=ON`: `DELETE FROM events` aborts ("events are never deleted"); `UPDATE ... SET notes=''` and `notes='   '` abort ("stored event values are never blanked"); `UPDATE ... SET title='x'` aborts ("event identity is never rewritten"); `INSERT OR REPLACE` of an existing row aborts via the delete trigger. Count stayed 45. Live DB holds triggers `events_no_delete`, `events_no_blank`, `events_identity_fixed`, `events_no_blank_trim`, `value_revisions_no_delete`, `value_revisions_no_update`. `tests/test_upsert_fill_only.py`, `tests/test_db_guards.py`, `tests/test_no_destructive_sql.py` all green in the full run. The new `mcx_quirks` converters strengthen this: unreadable values become `None`, which the fill-only upsert never writes over a stored value. |

**Score:** 4/4 truths verified (0 behavior-unverified: the invariant truths in criterion 4 were exercised by running statements and by named tests, not by presence alone).

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `uv.lock`, `.python-version`, `pyproject.toml` | Locked env, Python 3.14, `mcx-data==1.2.0`, no streamlit/plotly | VERIFIED | `uv sync --frozen --check` clean; `test_env_smoke.py` green |
| `src/mcx_research/db.py` | WAL, busy_timeout, FK, recursive_triggers, atomic numbered migrations | VERIFIED | Fresh scratch DB migrates to `user_version=8`; guard tests green |
| `store/migrations/001-003*.sql`, `007_events_guards_trim.sql` | events table, guard triggers, value_revisions, whitespace-trim guard | VERIFIED | Present; triggers present in live DB and firing |
| `store/events.py`, `events_cli.py`, `store/upsert.py` | Idempotent importer, list command, fill-only upsert with revision trail | VERIFIED | Run end to end; tests green |
| `loaders/mcx_quirks.py` | Pure MCX quirk helpers | VERIFIED | Read in full; helpers substantive and pure (no network or DB); used by Phase 2 loaders; tests green |
| `loaders/rate_guard.py`, `scripts/source_spike.py` | Throttled MCX capture | VERIFIED | Tests green |
| `docs/sources/*.md` (7 notes + README) | One data note per source | VERIFIED | Section test green |
| `data/events_seed.csv` | Approved events 2016+ | VERIFIED | 45 rows imported |
| `README.md` | Run instructions and framing line | VERIFIED (with WR-01) | Framing line present; run steps match `run.bat`; nightly-run description is inaccurate (WR-01) |
| `run.bat`, `update.bat` | Launchers on the lockfile | VERIFIED | Unchanged since the 2026-12-16 orchestrator run |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `run.bat` | `events_cli import` / `list` | `python -m mcx_research.store.events_cli` | WIRED | Same module run today through `uv run` |
| `events_cli` | `db.connect` -> `migrate` | migrations applied on open | WIRED | Scratch DB reached `user_version=8` |
| `events.import_events` | triggers 002/007 | guards fire on UPDATE/DELETE/blank | WIRED | Statements above aborted |
| `upsert_rows` | `value_revisions` (003) | revision INSERT in same transaction | WIRED | Tests green |

### Data-Flow Trace (Level 4)

Not applicable: no rendered dynamic data in this phase. The events list comes from SQLite rows loaded from the CSV (shown by the scratch run).

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full suite on the lockfile env | `uv run --frozen pytest -q` | 848 passed, 3 skipped | PASS |
| Lockfile in sync | `uv sync --frozen --python 3.14 --check` | no changes | PASS |
| Events import then re-import | `events_cli --db <scratch> import` twice | inserted 45, then 0 | PASS |
| Events list | `events_cli --db <scratch> list` | framing line + ordered rows + `45 events` | PASS |
| Delete / blank / whitespace-blank / rewrite / replace blocked | scratch SQL | all abort, count 45 | PASS |
| Raw samples match manifest | sha256 of 22 files | 22 OK, 0 BAD | PASS |
| Live DB | read-only open | 45 events, 6 guard triggers on events and value_revisions | PASS |
| Network | not run (instruction) | n/a | SKIPPED |

### Probe Execution

No `scripts/*/tests/probe-*.sh` probes are declared for this phase: SKIPPED.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| DATA-01 | 01-01, 01-04, 01-05, 01-06, 01-07, 01-08, 01-09, 01-11 | Every fetched price, headline and event is stored locally and kept forever | SATISFIED for the Phase 1 slice (the store and its never-lose guarantee) | Guard triggers, fill-only upsert, append-only revisions, destructive-SQL scan; later phases built their loaders on this store |
| DATA-07 | 01-01, 01-02, 01-03, 01-04, 01-07, 01-10 | Curated events loaded; re-import creates no duplicates | SATISFIED | 45 events in the live DB; re-import inserted 0 |

Orphan check: REQUIREMENTS.md maps only DATA-01 and DATA-07 to Phase 1 (traceability lines 140 and 146, both `[x]` / Complete). Both IDs appear in the PLAN frontmatter of the 11 plans. No orphans.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| TBD / FIXME / XXX | `README.md`, `docs/sources/mcx_bhavcopy.md`, `mcx_quirks.py`, `db.py`, `store/`, `scripts/source_spike.py` | none found | n/a | Debt-marker gate clean |
| `data/events_seed.csv` | notes of several Budget rows | stray "general." at the start of truncated draft notes | Info | Cosmetic; stored notes are never rewritten |

### Findings and Notes (incremental review 01-REVIEW.md judged against the goal)

The incremental review found 0 critical, 2 warnings, 2 info. None undermines the phase goal:

- **WR-01 (WARNING, doc accuracy, README.md lines 15-17):** The README says the MCX part runs once per day and later runs only refresh news and feeds. In fact every run attempts all steps (bhavcopy, spot, Yahoo, move flags, feeds, news), spot is due after 18:30 IST, and later runs can catch up missed bhavcopy days. This is a description of Phase 2 behaviour, not of any Phase 1 deliverable; none of the four success criteria depend on it, and the Phase 1 parts of the README (install, `run.bat`, framing line) are correct. Not a blocker. Suggested reword is in `01-REVIEW.md`.
- **WR-02 (WARNING, doc accuracy, `docs/sources/mcx_bhavcopy.md` lines 70 and 72):** Two bullets still say the page-relative URL "has not been tried" and the `fromDate` format "is unknown", while the retry-result bullet directly below (and lines 9, 51) records both as confirmed. The note does give the correct answer to the success-criterion-2 question (past-date bhavcopy works for 2026-11-30, request in dd/mm/yyyy, response date MM/DD/YYYY), so the criterion is met, but the contradiction can mislead a later reader into re-probing a rate-limited site. Not a blocker; worth a two-line edit.
- **IN-01 (info):** In `mcx_quirks.location_changes` the loop variable `date` shadows the newly imported `date`. Function-local, works correctly (tests green).
- **IN-02 (info):** `mcx_spot.py` and `mcx_quirks.py` each keep a month map. Duplicated table, no behavioural conflict.
- **WARNING (wording, unchanged, not a blocker):** Success criterion 4 says "only ever added to or filled in". The confirmed N1 policy for series is "newest real value wins, every replaced value kept in append-only `value_revisions`". The "blank or missing never changes a stored row" and "nothing is deleted" parts hold exactly. Consider aligning the ROADMAP wording.
- **WARNING (open design decision, unchanged, not a blocker):** WR-05 from the earlier review is only partly fixed: editing a seed row's title or date creates a second event (reported as "possible duplicate"); there is no retire/correct path yet. Does not contradict "never loses stored data" or DATA-07 for an unedited seed.
- **Other gates:** Security audit `01-SECURITY.md` `threats_open: 0`, status verified. Nyquist `01-VALIDATION.md` `nyquist_compliant: true`, status validated. `01-UAT.md` status complete, 3 passed, 0 pending. Open review infos per `01-REVIEW-DISPOSITION.md` are unchanged.
- **Info:** Raw samples live in git-ignored `data/raw/spike/` by design; a fresh clone will not have them.

### Human Verification Required

None. The three human items from the earlier cycle (`run.bat` twice, MCX circulars, past-date bhavcopy go/no-go) were resolved and recorded in `01-UAT.md`.

## Gaps Summary

No gaps. All four ROADMAP success criteria are met in the current tree, DATA-01 and DATA-07 are accounted for and marked complete in REQUIREMENTS.md, and the full suite passes (848 passed, 3 skipped). The two documentation warnings (README nightly-run wording, stale lines 70/72 in the bhavcopy note) are accuracy defects in text that postdates or annotates Phase 1, not failures of the phase goal.

---

_Verified: 2026-12-18_
_Verifier: Claude (gsd-verifier)_
