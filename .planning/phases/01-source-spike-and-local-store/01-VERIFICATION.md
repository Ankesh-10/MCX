---
phase: 01-source-spike-and-local-store
verified: 2026-12-12T18:30:00Z
status: human_needed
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
covered_digest: "v4:sha256:1a7a3098dba4efa9a6214e7e693b884f8ee1e8ecc007ed385946ee8ffe237079"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "Double-click run.bat in the main folder on Ankesh's PC, then run it a second time."
    expected: "First run lists the 45 events; second run reports 'inserted 0'. (Plan 01-10 left this as an outstanding human check; the same flow was verified here through events_cli against a scratch database, not through the .bat.)"
    why_human: "run.bat is an interactive double-click launcher (pause, Windows cmd); it was not executed in this verification."
  - test: "Decide whether to approve the one-request past-date bhavcopy retry on or after 2026-12-13 IST (docs/sources/mcx_bhavcopy.md, 'Next step')."
    expected: "Ankesh says go or no-go. If go: one warm-up plus one request to the page-relative URL; the note is then updated with the date format, envelope and how far back history goes."
    why_human: "Success criterion 2 asks the notes to record whether past-date bhavcopy can be fetched. The note records an honest 'unknown': the one probe got MCX's HTML 404 at what is probably the wrong URL, and MCX is rate-limited so no retry was made without Ankesh's go-ahead. Phase 2's backfill-of-missed-nights depends on the answer."
  - test: "Browser check of the MCX circulars for the 2019-03-01 and 2021-03-01 spot-location changes (and the Raipur delivery centre)."
    expected: "Circulars confirm the location-change dates seen in the spot capture (MUMBAI to THANE 2019-03-01, THANE to RAIPUR 2021-03-01); optionally add them to events_seed.csv as category 'mcx'."
    why_human: "The MCX website returned 403 to the research web tool; plan 01-10 left these out of the seed pending a browser check. Not required for the phase goal (the dates are confirmed from the raw capture), but they are open events candidates."
---

# Phase 01: Source Spike and Local Store Verification Report

**Phase Goal:** The user knows how each free Indian source behaves today, the Python environment installs cleanly, and a local database exists that holds the curated events and never loses stored data
**Verified:** 2026-12-12
**Status:** human_needed (all four success criteria verified in the codebase; three human items remain, none is a failure)
**Re-verification:** No, initial verification

## Goal Achievement

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Fresh install of pinned deps on Python 3.14.3 succeeds from the lockfile and smoke tests pass | VERIFIED | `git archive HEAD` into a scratch dir outside the repo, `uv sync --frozen --python 3.14` exit 0, `uv run --frozen pytest -q` gave `156 passed, 3 skipped` (exit 0). Interpreter was 3.14.3, bundled SQLite 3.50.4. The archived `uv.lock` is identical to the working copy (modulo CRLF from `.gitattributes`). `mcx-data==1.2.0` pinned in `pyproject.toml`; `tests/test_env_smoke.py` checks Python 3.14, core imports, the pin, WAL+FTS5, the lock and that `run.bat`/`update.bat` use `uv sync --frozen`. The 3 skips are Yahoo NaN-Close fixture cases whose captures had no NaN row (captured after the NSE close); not smoke tests. Scratch dir deleted. |
| 2 | Every v1 source has a saved raw sample and a short data note (columns, units, earliest date, rows/day, quirks incl. spot location changes, spot one price vs OHLC, past-date bhavcopy, aluminium vs ALUMINI) | VERIFIED (one open sub-question, see Human item 2) | `data/raw/spike/manifest.json` has 25 entries; all 21 with a raw file exist and match their recorded sha256 (0 mismatches). Raw samples exist for MCX spot (archive 4,496 rows, pre-2016 probe, recent), MCX bhavcopy (17,815 rows plus the past-date 404), 6 Yahoo tickers, 3 Google News queries, RBI press and notifications, SEBI, PIB. `docs/sources/` has one note per source (mcx_spot, mcx_bhavcopy, yahoo, google_news, rbi_rss, pib_rss, sebi_rss) plus a README, each with the seven sections; `tests/test_source_notes.py` enforces that. I re-derived from the raw spot JSON: 4,496 rows, symbol only `ALUMINIUM`, unit `1 KGS`, locations MUMBAI 2016-01-01..2019-02-28, THANE 2019-03-01..2021-02-26, RAIPUR 2021-03-01..2026-12-11, 2,795 distinct dates; all match the note. Spot is one price (`todaysSpotPrice`), no OHLC; stated in the note. ALUMINIUM vs ALUMINI resolved by lot evidence, and `mcx_quirks.is_aluminium` matches the stripped name exactly. Past-date bhavcopy: recorded as untested at the likely-correct URL (one probe, HTTP 404 HTML), with the exact retry command. |
| 3 | Curated events (2016 onward) are in the local DB, the user can list them, re-import adds zero | VERIFIED | `data/events_seed.csv` is committed (45 rows, 2016-02-29 to 2026-12-04, Ankesh approved "all except 21", every row has an http(s) source URL). Real DB `data/mcx_research.db` opened read-only: `user_version=3`, 45 events. On a scratch DB via `events_cli`: import gave `read 45, inserted 45, unchanged 0, filled 0, conflicts 0, rejected 0`; second import gave `read 45, inserted 0, unchanged 45, ...`; `list` prints the framing line, 45 date-ordered rows and `45 events`. `tests/test_seed_file.py` covers the same on the committed file. |
| 4 | Stored data only added to or filled with real values; blank/missing import leaves rows unchanged; no write path deletes stored history | VERIFIED | Behaviour exercised directly on scratch DBs. Events: `DELETE FROM events` aborts ("events are never deleted"), `UPDATE events SET notes=''` aborts ("never blanked"), `UPDATE events SET title=...` aborts ("identity never rewritten"), `INSERT OR REPLACE` into events aborts (via the delete trigger, `recursive_triggers=ON`). Series upsert (`store/upsert.py::upsert_rows`): inserting a row, then re-upserting NaN and `''` gives `unchanged 1, skipped blank 2` and the stored row is unchanged; a differing real value is applied and logged in `value_revisions`; `DELETE`/`UPDATE` on a populated `value_revisions` abort ("append-only"). `tests/test_no_destructive_sql.py` statically scans `src/` string literals and migrations for DELETE/DROP/TRUNCATE/REPLACE/RENAME, `executescript` and `to_sql(if_exists='replace')`, requires migrations to be additive, and confines SQL to `db.py`/`store/`. Migrations are numbered, each in a `BEGIN IMMEDIATE` transaction with an inside-lock re-check. |

**Score:** 4/4 truths verified (0 behavior-unverified: the invariant truths in criterion 4 were exercised by running statements and by named tests, not by presence alone).

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `uv.lock`, `.python-version`, `pyproject.toml` | Locked env, Python 3.14, `mcx-data==1.2.0`, `requires-python >=3.12`, no streamlit/plotly | VERIFIED | Fresh-install drill passed from the committed tree |
| `src/mcx_research/db.py` | WAL, busy_timeout, FK, recursive_triggers, atomic numbered migrations, refuses a newer DB | VERIFIED | Read in full; WAL-switch retry present |
| `store/migrations/001-003*.sql` | events table, guard triggers, value_revisions | VERIFIED | All present in the real DB (3 tables/trigger sets seen in `sqlite_master`) |
| `store/events.py`, `events_cli.py` | Idempotent, validating importer; list command | VERIFIED | Run end to end |
| `store/upsert.py` | Fill-only upsert with revision trail | VERIFIED | Run end to end; only one policy exported |
| `loaders/rate_guard.py`, `loaders/mcx_quirks.py`, `scripts/source_spike.py` | Throttled MCX capture and quirk helpers | VERIFIED | Covered by passing tests; spike used 11 of 12 MCX requests |
| `docs/sources/*.md` (7 notes + README) | One data note per v1 source | VERIFIED | Content cross-checked against raw captures |
| `data/events_seed.csv` | Approved events 2016+ | VERIFIED | 45 rows, committed in b7d8231 |
| `tests/fixtures/**` | Recorded fixtures for loaders | VERIFIED | Fixture hashes and tests pass |
| `run.bat`, `update.bat` | Launchers on the lockfile | VERIFIED (static) | Content checked; not executed (Human item 1) |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `run.bat` | `events_cli import` / `list` | `.venv\Scripts\python.exe -m mcx_research.store.events_cli` | WIRED | Same module run by me through `uv run` |
| `events_cli` | `db.connect` -> `migrate` | `connect()` applies migrations on open | WIRED | Scratch DB reached `user_version=3` |
| `events.import_events` | triggers 002 | guards fire on UPDATE/DELETE | WIRED | Triggers block the statements above |
| `upsert_rows` | `value_revisions` (003) | revision INSERT in same transaction | WIRED | Row appeared after a revise |
| `update.bat` | `pipeline.update` | `-m mcx_research.pipeline.update` | WIRED but placeholder | `pipeline/update.py` only loads the watchlist; loaders and the real pipeline are Phase 2 scope (DATA-03/05/06, UPD-02/03/05), not a Phase 1 gap |

### Data-Flow Trace (Level 4)

Not applicable: no rendered dynamic data in this phase. The events list is read from SQLite rows that came from the CSV (shown by the scratch run).

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Fresh install + full tests from committed tree | `git archive HEAD`, `uv sync --frozen --python 3.14`, `uv run --frozen pytest -q` | 156 passed, 3 skipped | PASS |
| Events import then re-import | `events_cli --db <scratch> import` twice | inserted 45, then inserted 0 | PASS |
| Events list | `events_cli --db <scratch> list` | framing line + 45 ordered rows | PASS |
| Delete/blank/rewrite blocked on events | scratch SQL | all three abort | PASS |
| Blank/NaN upsert leaves row unchanged | `upsert_rows` on scratch table | unchanged, skipped blank 2 | PASS |
| Revision trail append-only | scratch SQL on populated `value_revisions` | DELETE and UPDATE abort | PASS |
| Raw samples match manifest hashes | sha256 of 21 files | 21 OK, 0 BAD | PASS |
| Network | not run (MCX rate-limited, instruction) | n/a | SKIPPED |

### Probe Execution

No `scripts/*/tests/probe-*.sh` probes are declared for this phase: SKIPPED.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| DATA-01 | 01-01, 01-04, 01-05, 01-06, 01-07, 01-08, 01-09, 01-11 | Every fetched price, headline and event is stored locally and kept forever | SATISFIED for the Phase 1 slice (the store and its never-lose guarantee; price and headline loaders arrive in Phases 2 and 3) | Guard triggers, fill-only upsert, append-only revisions, destructive-SQL scan; local-only raw samples |
| DATA-07 | 01-01, 01-02, 01-03, 01-04, 01-07, 01-10 | Curated events from `data/events_seed.csv` (2016 onwards) loaded; re-import creates no duplicates | SATISFIED | 45 events in DB; re-import inserted 0 |

Orphan check: REQUIREMENTS.md maps only DATA-01 and DATA-07 to Phase 1 (lines 140 and 146); both appear in plan frontmatter (all 11 plans declare DATA-01 and/or DATA-07). No orphaned requirement IDs. REQUIREMENTS.md still shows both as `[ ]`/Pending; the orchestrator should tick them when closing the phase.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `src/mcx_research/pipeline/update.py` | 1-3 | Placeholder pipeline ("Loaders not built yet") | Info | Out of Phase 1 scope; Phase 2 builds it. Not a debt marker |
| `data/events_seed.csv` | notes of several Budget rows | Notes begin with a stray "general." (truncated draft text), left verbatim at Ankesh's reply | Info | Cosmetic. Events policy D means a stored note is never rewritten, so fixing it later needs a deliberate decision |
| TBD / FIXME / XXX, TODO / HACK | whole phase code and docs | none found | n/a | Debt-marker gate clean |

### Findings and Notes

- **WARNING (wording, not a blocker):** Success criterion 4 says stored data is "only ever added to or filled in". The implemented and Ankesh-confirmed N1 policy for series is "newest real value wins, with every replaced value kept in append-only `value_revisions`" (events: first non-blank wins, conflicts reported, not applied). A revised real value is therefore overwritten in place with a trail, not left untouched. The "blank or missing never changes a stored row" and "nothing is deleted" parts hold exactly. The ROADMAP wording is slightly stricter than the confirmed policy; consider updating the criterion text.
- **WARNING (open question inside SC2):** past-date bhavcopy is unresolved (see Human item 2). The note is honest and actionable; the verdict on SC2 treats "recorded what is known, with evidence" as satisfied.
- **Info:** Raw samples live in git-ignored `data/raw/spike/` by design (data stays on the PC); only fixtures are committed. A fresh clone will not have the raw files.
- **Info:** Commits were made by the orchestrator (HEAD b7d8231); the working tree is clean except `.planning/ROADMAP.md`, so the fresh-install drill from `git archive HEAD` reflects the real committed state.

### Human Verification Required

1. **Run `run.bat` twice on Ankesh's PC.** Expected: 45 events listed, then `inserted 0` on the second run. Why human: interactive Windows launcher, not executed here.
2. **Go or no-go on the single past-date bhavcopy retry** (on or after 2026-12-13 IST, one warm-up plus one request). Why human: MCX is rate-limited and the retry needs Ankesh's approval; the answer decides whether Phase 2 can backfill missed nights.
3. **Optional browser check of MCX circulars** for the 2019-03-01 and 2021-03-01 spot-location changes; add as `mcx` events if confirmed. Why human: MCX pages returned 403 to the research tool.

## Gaps Summary

No gaps. All four ROADMAP success criteria are met in the committed tree, both requirement IDs (DATA-01, DATA-07) are accounted for, and the true fresh-install drill from `git archive HEAD` passes. Status is `human_needed` only because three human items exist (a launcher check, a go/no-go decision on one rate-limited retry, and an optional circular check); none contradicts the phase goal.

---

_Verified: 2026-12-12_
_Verifier: Claude (gsd-verifier)_
