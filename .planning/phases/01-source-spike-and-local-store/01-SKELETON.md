# Walking Skeleton — MCX Aluminium Research

**Phase:** 1
**Generated:** 2026-12-12

Research tool for personal use, not investment advice.

## Capability Proven End-to-End

Ankesh double-clicks `run.bat` (or runs `uv run --frozen python -X utf8 -m mcx_research.store.events_cli list`) and sees the curated, sourced 2016+ Indian aluminium events read back from the local SQLite database on his PC, under the line "Research tool for personal use, not investment advice." A second import of `data/events_seed.csv` adds zero rows.

Phase 1 has no frontend (D-02: the frontend is chosen in Phase 4), so the skeleton's one real user interaction is this command-line events lister. There is no web server and no routing in Phase 1.

Built by plan 01-01 (tracer: locked install -> `db.connect()` + migration 001 -> `import_events` -> `events_cli list`). Plan 01-04 puts it behind `run.bat`, and plan 01-10 fills it with the reviewed events.

## Architectural Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Runtime and install | Python 3.14 (`.python-version` = 3.14), dependencies locked in a committed `uv.lock`, installed with `uv sync --frozen --python 3.14`; `mcx-data==1.2.0` pinned | Reproducible installs on the one PC; a CPython 3.13 also exists, so the interpreter is pinned. **Pending Ankesh's confirmation (N2, plan 01-01 Task 1)**: uv required, or uv plus a pip fallback from `requirements.lock.txt` |
| Database | SQLite file `data/mcx_research.db`, WAL mode, busy_timeout 5000, foreign_keys and recursive_triggers ON (D-01) | Zero install; the app and the nightly `update.bat` can use it at the same time |
| Data access | Plain stdlib `sqlite3`; SQL only in `src/mcx_research/db.py` and `src/mcx_research/store/` (D-03) | Small, readable, no ORM; a static test keeps SQL out of other modules |
| Schema changes | Numbered, additive-only migrations `store/migrations/NNN_name.sql`, applied by `db.migrate()` each in its own `BEGIN IMMEDIATE` transaction, version in `PRAGMA user_version`; a database newer than the code is refused (D-04). Phase 1 ships 001; a further Phase 1 migration (002 guard triggers for N5 in plan 01-05, the value_revisions migration for N1 in plan 01-07) is added only if Ankesh confirms it at that checkpoint, and each answer is recorded as a dated note under D-04 in 01-CONTEXT.md | A failed migration never half-applies; stored history is never dropped |
| Write policy | Additive and fill-only: a blank incoming value never overwrites a stored value; no write path deletes rows. Events: first non-blank value wins, conflicts reported. **Pending Ankesh:** the policy for a changed real value (N1, plan 01-07) and whether database triggers refuse deletes and blanking (N5, plan 01-05) | "Never loses stored data" (success criterion 4, DATA-01) |
| User interface in Phase 1 | Command line only: `python -m mcx_research.store.events_cli [--db PATH] import [--csv PATH] \| list` | D-02 keeps the frontend decision for Phase 4 |
| Console encoding | `set PYTHONUTF8=1` in both launchers, `python -X utf8`, and the CLI reconfigures stdout to UTF-8 | The Windows cp1252 console crashed on non-ASCII text during research (Pitfall 6) |
| Deployment target | Local PC only: `run.bat` (sync, import, list) and `update.bat` (nightly pipeline, filled in Phase 2); `data/` and `logs/` stay out of git | Private personal tool; no hosting, no accounts |
| Source access | Free sources only, through a persistent `RateGuard` (MCX: 10 s apart, 12 requests per IST day, stop on the first 403/404, 600 s cooldown); raw bytes saved before parsing | MCX blocks bursts; one broken source must not stop the others |
| Directory layout | `src/mcx_research/` (`db.py`, `paths.py`, `store/`, `store/migrations/`, `loaders/` with `rate_guard.py` and `mcx_quirks.py`), `scripts/source_spike.py`, `docs/sources/*.md`, `tests/` with `tests/fixtures/` (small trimmed captures), git-ignored `data/raw/` | Keeps the existing skeleton's layout; adds the store package and source notes |
| Framing | `mcx_research.FRAMING_LINE` = "Research tool for personal use, not investment advice.", printed by every output | Project rule: every page carries the framing |

## Stack Touched in Phase 1

- [x] Project scaffold: `pyproject.toml` trimmed (old UI packages removed), `uv.lock`, `.python-version`, pytest via `[dependency-groups] dev` (plans 01-01, 01-04)
- [ ] Routing: not applicable in Phase 1 (no web server; D-02). The CLI sub-commands `import` and `list` stand in for it
- [x] Database: one real write (`events_cli import` -> `import_events`) and one real read (`events_cli list` -> `list_events`) on `data/mcx_research.db` (plan 01-01)
- [x] UI: the command-line events lister, wired to the store (plan 01-01) and launched by `run.bat` (plan 01-04)
- [x] Deployment: documented local run, `run.bat` on Ankesh's PC, proven by a fresh-install drill from `git archive HEAD` (plan 01-04)

## Out of Scope (Deferred to Later Slices)

- Any frontend, web server, API or charting (Phase 4 decides the frontend, D-02)
- Price, futures and news tables, and the nightly update pipeline (Phases 2-3)
- Global series: COMEX, LME, FRED and other non-Indian data (v2; India-only v1)
- Editing or deleting events from an app (Phase 9; would add a soft-delete column after Ankesh decides)
- Returns, the trading calendar, location-switch handling in returns (Phase 3)
- Removing the old `app/` UI pages (kept unused; Phase 4 decides)
- Any model work (Phases 10-11)

## Subsequent Slice Plan

Each later phase adds one vertical slice on top of this skeleton without changing its decisions (same store, same migration runner, same write policy, same launchers):

- Phase 2: MCX futures bhavcopy and Indian news and official announcements are collected every night by `update.bat` into new tables (new migrations, `upsert_rows`, `RateGuard`, `mcx_quirks`)
- Phase 3: About 10 years of MCX spot and the Indian market series are stored and lined up on one MCX trading-day calendar
- Phase 4: The app shell and Overview page in a browser, with one-click update (frontend chosen then)
- Phase 5: The Tracking page (what is tracked, how complete each series is)
- Phase 6: The Prices page
- Phase 7: The Correlations page
- Phase 8: The News page
- Phase 9: The Events page (event study; adding events)
- Phase 10: The model design and validation protocol (train up to 2025-12-31 only)
- Phase 11: Model results on 2026 and daily predictions, with a track record that is never edited
