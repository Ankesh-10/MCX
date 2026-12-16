---
phase: 01-source-spike-and-local-store
verified: 2026-12-16T12:00:00Z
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
covered_digest: "v4:sha256:d9870e1a7d88acdbb0e0f33abc8245d02df9797ea79fc6264e8e185a2be8b43c"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 4/4
  gaps_closed: []
  gaps_remaining: []
  regressions: []
  resolved_human_items:
    - "run.bat twice (passed 2026-12-16, orchestrator run: both exits 0, second run unchanged 45, inserted 0)"
    - "MCX circulars check (passed 2026-12-16, orchestrator browser check: MCX/TRD/003/2019 Thane from the March 2019 contract; MCX/MCXCCL/968/2020 Raipur spot polling from 2021-03-01; recorded in docs/sources/mcx_spot.md and 01-UAT.md)"
    - "past-date bhavcopy go/no-go (go given in Phase 2 discuss; one request 2026-12-15 worked; recorded in docs/sources/mcx_bhavcopy.md)"
human_verification: []
---

# Phase 01: Source Spike and Local Store Verification Report

**Phase Goal:** The user knows how each free Indian source behaves today, the Python environment installs cleanly, and a local database exists that holds the curated events and never loses stored data
**Verified:** 2026-12-16
**Status:** passed (all four success criteria verified in the current codebase; the only remaining human item is the optional MCX circular check, which is not required for the goal)
**Re-verification:** Yes. The report written on 2026-12-12 went stale because covered files changed afterwards. Everything below was re-checked against the current tree (HEAD 50d8e06).

## What changed since 2026-12-12

- **Review fixes today (2026-12-16), all in Phase 1 scope:** WR-04 (fc4da12, ISO week dates rejected as a normal bad-date line), WR-05 (f058cd5, "possible duplicate" report plus README "Events seed" note; a retire/correct path is not built and awaits Ankesh's decision), WR-07 (31f8793, destructive-SQL scan now reads whole literals, joins concatenations, bars UPDATE/DELETE in migration bodies), WR-08 (83ecd06, new migration `007_events_guards_trim.sql`, whitespace-only blanking refused). WR-01..03, WR-06, WR-09, WR-10 were fixed earlier in Phase 2 (see `01-REVIEW-DISPOSITION.md`).
- **Schema:** the live DB moved from `user_version` 3 to 7. Migrations 004-006 belong to Phase 2 (pipeline core, MCX futures, news); 007 is the Phase 1 review fix. 001-003 are unchanged.
- **Test suite:** 156 passed + 3 skipped on 2026-12-12; now 526 passed + 3 skipped (growth is mostly Phase 2 work plus the review-fix tests).
- **Human items resolved:** `run.bat` twice (passed), past-date bhavcopy go/no-go (go; one request worked). The optional circular check was then done by the orchestrator the same day (passed), so no human item remains.
- **Source note updated:** `docs/sources/mcx_bhavcopy.md` now records the past-date answer (HTTP 200, 168 FUTCOM rows for 2026-11-30). Manifest grew from 25 to 27 entries.

## Goal Achievement

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Fresh install of pinned deps on Python 3.14.3 succeeds from the lockfile and smoke tests pass | VERIFIED | Re-ran today: `git archive HEAD` into a scratch dir outside the repo, `uv sync --frozen --python 3.14` succeeded, interpreter 3.14.3, bundled SQLite 3.50.4, `uv run --frozen pytest -q` gave `526 passed, 3 skipped in 46.36s`. The 3 skips are the data-dependent Yahoo NaN-Close fixture cases, not smoke tests. `tests/test_env_smoke.py` checks Python 3.14, imports, the `mcx-data==1.2.0` pin, WAL+FTS5, lockfile and that the `.bat` files use `uv sync --frozen`. Scratch dir deleted. |
| 2 | Every v1 source has a saved raw sample and a short data note (columns, units, earliest date, rows/day, quirks incl. spot location changes, spot one price vs OHLC, past-date bhavcopy, aluminium vs ALUMINI) | VERIFIED | `docs/sources/` holds one note per source (mcx_spot, mcx_bhavcopy, yahoo, google_news, rbi_rss, pib_rss, sebi_rss) plus README; `tests/test_source_notes.py` (green in the full run) enforces the required sections. `data/raw/spike/manifest.json` now has 27 entries; the 22 with a `raw_file` all exist and match their recorded sha256 (0 mismatches); the 5 without a raw file are recorded non-saved outcomes. The past-date bhavcopy question is now answered, not open: the note records HTTP 200, 168 FUTCOM rows all dated 2026-11-30, date format `MM/DD/YYYY`, the page-relative URL, and that how far back history goes is untested (one recent date only). Spot-location changes, spot being one price, and ALUMINIUM vs ALUMINI were verified in the 2026-12-12 pass against the raw spot JSON and are unchanged (the raw files and notes were not edited for those parts). |
| 3 | Curated events (2016 onward) are in the local DB, the user can list them, re-import adds zero | VERIFIED | `data/events_seed.csv`: 45 rows, every `source_url` starts with http(s). Live DB opened read-only (`?mode=ro`): `user_version=7`, `SELECT count(*) FROM events` = 45. On a scratch DB via `events_cli` from the fresh-install copy: first import `read 45, inserted 45, unchanged 0, filled 0, conflicts 0, rejected 0`; second import `read 45, inserted 0, unchanged 45, ...`; `list` prints the framing line "Research tool for personal use, not investment advice.", date-ordered rows (2016-02-29 first, 2026-12-04 last) and `45 events`. Orchestrator's `run.bat` double run on the real DB today: both exit 0, `read 45, inserted 0, unchanged 45`, list ends `45 events`. |
| 4 | Stored data only added to or filled with real values; blank/missing import leaves rows unchanged; no write path deletes stored history | VERIFIED | Re-exercised on a scratch DB (`recursive_triggers=ON`): `DELETE FROM events` aborts ("events are never deleted"); `UPDATE events SET notes=''` aborts ("stored event values are never blanked"); `UPDATE events SET notes='   '` (whitespace-only) now also aborts, which was the WR-08 hole, closed by the `events_no_blank_trim` trigger from migration 007; `UPDATE events SET title='x'` aborts ("event identity is never rewritten"); `INSERT OR REPLACE` aborts via the delete trigger. Count stayed 45. Live DB has triggers `events_no_delete`, `events_no_blank`, `events_identity_fixed`, `events_no_blank_trim`, `value_revisions_no_delete`, `value_revisions_no_update`. `store/upsert.py` exports `upsert_rows` with one `REVISION_POLICY`; fill-only behaviour, duplicate-key refusal (WR-09) and revision trail are covered by `tests/test_upsert_fill_only.py` (green). `tests/test_no_destructive_sql.py` (strengthened by WR-07: whole-literal scan, concatenations joined, UPDATE/DELETE barred in migration bodies except a trigger's own event clause) is green in the full run. |

**Score:** 4/4 truths verified (0 behavior-unverified: the invariant truths in criterion 4 were exercised by running statements and by named tests, not by presence alone).

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `uv.lock`, `.python-version`, `pyproject.toml` | Locked env, Python 3.14, `mcx-data==1.2.0`, `requires-python >=3.12`, no streamlit/plotly | VERIFIED | Fresh-install drill passed from the committed tree today |
| `src/mcx_research/db.py` | WAL, busy_timeout, FK, recursive_triggers, atomic numbered migrations, refuses a newer DB | VERIFIED | Scratch and live DBs reach `user_version=7`; guard tests green |
| `store/migrations/001-003*.sql`, `007_events_guards_trim.sql` | events table, guard triggers, value_revisions, whitespace-trim guard | VERIFIED | All present; 007 trigger present in live DB and fires on whitespace blanking |
| `store/events.py`, `events_cli.py` | Idempotent, validating importer; list command; ISO-week rejection; possible-duplicate report | VERIFIED | Run end to end; `test_events_import.py` green |
| `store/upsert.py` | Fill-only upsert with revision trail | VERIFIED | Tests green; one policy exported |
| `loaders/rate_guard.py`, `loaders/mcx_quirks.py`, `scripts/source_spike.py` | Throttled MCX capture and quirk helpers | VERIFIED | Covered by passing tests (rate-guard hardening was Phase 2 work and only strengthens this) |
| `docs/sources/*.md` (7 notes + README) | One data note per v1 source | VERIFIED | Section enforcement test green; bhavcopy note updated with the past-date answer |
| `data/events_seed.csv` | Approved events 2016+ | VERIFIED | 45 rows, all with http(s) source URL |
| `tests/fixtures/**` | Recorded fixtures for loaders | VERIFIED | Fixture tests pass |
| `run.bat`, `update.bat` | Launchers on the lockfile | VERIFIED | `run.bat` executed by the orchestrator today (two runs, exit 0); `update.bat` content covered by env-smoke test |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `run.bat` | `events_cli import` / `list` | `.venv\Scripts\python.exe -m mcx_research.store.events_cli` | WIRED | Executed today by the orchestrator; same module run by me through `uv run` |
| `events_cli` | `db.connect` -> `migrate` | `connect()` applies migrations on open | WIRED | Scratch DB reached `user_version=7` |
| `events.import_events` | triggers 002/007 | guards fire on UPDATE/DELETE and whitespace blanking | WIRED | Statements above aborted |
| `upsert_rows` | `value_revisions` (003) | revision INSERT in same transaction | WIRED | Tests green |
| `update.bat` | `pipeline.update` | `-m mcx_research.pipeline.update` | WIRED | Phase 2 has since replaced the placeholder (lock, IST start/end lines); out of Phase 1 scope |

### Data-Flow Trace (Level 4)

Not applicable: no rendered dynamic data in this phase. The events list is read from SQLite rows that came from the CSV (shown by the scratch run).

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Fresh install + full tests from committed tree | `git archive HEAD`, `uv sync --frozen --python 3.14`, `uv run --frozen pytest -q` | 526 passed, 3 skipped | PASS |
| Events import then re-import | `events_cli --db <scratch> import` twice | inserted 45, then inserted 0 | PASS |
| Events list | `events_cli --db <scratch> list` | framing line + 45 ordered rows + `45 events` | PASS |
| Delete / blank / whitespace-blank / rewrite / replace blocked on events | scratch SQL | all five abort, count stays 45 | PASS |
| Live DB state | read-only open | `user_version=7`, 45 events, 6 guard triggers | PASS |
| Raw samples match manifest hashes | sha256 of 22 files | 22 OK, 0 BAD | PASS |
| Network | not run (instruction) | n/a | SKIPPED |

### Probe Execution

No `scripts/*/tests/probe-*.sh` probes are declared for this phase: SKIPPED.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| DATA-01 | 01-01, 01-04, 01-05, 01-06, 01-07, 01-08, 01-09, 01-11 | Every fetched price, headline and event is stored locally and kept forever | SATISFIED for the Phase 1 slice (the store and its never-lose guarantee; price and headline loaders arrive in Phases 2 and 3) | Guard triggers (incl. 007), fill-only upsert, append-only revisions, destructive-SQL scan |
| DATA-07 | 01-01, 01-02, 01-03, 01-04, 01-07, 01-10 | Curated events from `data/events_seed.csv` (2016 onwards) loaded; re-import creates no duplicates | SATISFIED | 45 events in the live DB; re-import inserted 0 (scratch and live) |

Orphan check: REQUIREMENTS.md (lines 140 and 146) maps only DATA-01 and DATA-07 to Phase 1; both appear in the PLAN frontmatter of the 11 plans (01-01 both, 01-02/03/10 DATA-07, 01-04 and 01-07 both, 01-05/06/08/09/11 DATA-01). No orphaned IDs. REQUIREMENTS.md still shows both as `[ ]` / Pending; the orchestrator should tick them when closing the phase.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| TBD / FIXME / XXX | `db.py`, `store/`, `scripts/`, `docs/sources/`, `run.bat`, `update.bat` | none found | n/a | Debt-marker gate clean |
| `data/events_seed.csv` | notes of several Budget rows | Notes begin with a stray "general." (truncated draft text), left verbatim at Ankesh's reply | Info | Cosmetic; stored notes are never rewritten, so fixing it needs a deliberate decision |

### Findings and Notes

- **WARNING (wording, not a blocker, unchanged):** Success criterion 4 says stored data is "only ever added to or filled in". The confirmed N1 policy for series is "newest real value wins, every replaced value kept in append-only `value_revisions`" (events: first non-blank wins, conflicts reported). The "blank or missing never changes a stored row" and "nothing is deleted" parts hold exactly. Consider aligning the ROADMAP wording with the policy.
- **WARNING (open design decision, not a blocker):** WR-05 is only partly fixed. Editing a seed row's title or date creates a second event, now reported as "possible duplicate" and documented in the README, but there is no way to retire or correct a stored event. That needs Ankesh's decision (stable id column or `retired_at` plus a guard change). It does not contradict the phase goal ("never loses stored data") and DATA-07's "re-importing does not create duplicates" holds for an unedited seed.
- **Open review infos (not blockers):** IN-02, IN-04, IN-06..IN-10 and part of IN-03 remain open per `01-REVIEW-DISPOSITION.md`.
- **Stale tracker:** `01-UAT.md` still shows test 1 (`run.bat` twice) as `[pending]`, summary `passed: 1, pending: 2`. The orchestrator should mark test 1 pass (evidence above); test 3 stays pending.
- **Info:** Raw samples live in git-ignored `data/raw/spike/` by design; a fresh clone will not have them.
- **Info:** Working tree has uncommitted Phase 2 edits (`src/mcx_research/pipeline/bhavcopy.py`, a new test file) made in parallel; they are Phase 2 scope and were ignored. The fresh-install drill used `git archive HEAD`, so it reflects committed state.

### Human Verification Required

None required for the goal. One optional item remains:

1. **Optional: browser check of MCX circulars** for the 2019-03-01 and 2021-03-01 spot-location changes (MUMBAI to THANE, THANE to RAIPUR); add as `mcx` events if confirmed. Why human: MCX pages returned 403 to the research tool. The dates are already confirmed from the raw capture, so this does not gate the phase.

Resolved since the last report: `run.bat` twice (passed), past-date bhavcopy go/no-go (go, one request worked, recorded in `docs/sources/mcx_bhavcopy.md` and `01-UAT.md` test 2).

## Gaps Summary

No gaps. All four ROADMAP success criteria are met in the current committed tree, both requirement IDs (DATA-01, DATA-07) are accounted for, and the fresh-install drill passes (526 passed, 3 skipped). Status is `passed`: the only remaining human item is the optional MCX circular check.

---

_Verified: 2026-12-16_
_Verifier: Claude (gsd-verifier)_
