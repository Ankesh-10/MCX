# Phase 1: Source Spike and Local Store - Context

**Gathered:** 2026-12-12
**Status:** Ready for planning

<domain>
## Phase Boundary

Phase 1 delivers three things:
1. Every free v1 Indian source is checked against live responses. Each one gets a saved raw sample and a short data note. The sources are MCX spot via mcx-data, the MCX bhavcopy, the Yahoo tickers for USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal and Nifty 50, Google News RSS, and the RBI, PIB and SEBI RSS feeds.
2. The Python environment installs cleanly from a lockfile on Python 3.14.3, and the smoke tests pass.
3. A local database exists. It holds the curated events from `data/events_seed.csv`, re-importing the file adds zero rows, and no write path ever deletes or blanks stored data.

Requirements: DATA-01, DATA-07.

Not in this phase: nightly scheduling and the bhavcopy/news collection loaders (Phase 2), the 10-year backfill and the trading-day calendar (Phase 3), any page or frontend (Phase 4 onwards). Global sources (COMEX, FRED, etc.) are v2 and are not part of the spike.

</domain>

<decisions>
## Implementation Decisions

### Database engine (the roadmap's open decision, now settled)
- **D-01:** The database engine is **SQLite**: a single file at `data/mcx_research.db`, opened in WAL mode with a busy timeout, so the open app and the nightly `update.bat` can use it at the same time. FTS5 is available for the news archive in later phases. DuckDB is not used. — **Reversibility:** costly — every later phase's schema, upserts and queries are written for SQLite. A switch means re-porting the store module and migrating the stored history.
- **D-02:** The frontend and chart-library decisions **stay at Phase 4**, as the roadmap plans. SQLite works with every frontend option, so nothing in Phases 1–3 waits on them. Do not pick or install a frontend in this phase.
- **D-03:** Access goes through **plain stdlib `sqlite3`** with hand-written SQL kept in one small db/store module, the only place that contains SQL. It builds on the existing `src/mcx_research/db.py`. No SQLAlchemy. pandas may read through `pd.read_sql` on the same connection.
- **D-04:** Schema changes use **numbered upgrade scripts**. The database records its schema version (for example `PRAGMA user_version`). On connect or startup, the missing numbered migrations run in order, each in its own transaction. Migrations may only add (tables, columns, indexes). No migration may drop or rebuild a table in a way that loses stored history. Phase 1 ships migration 001. — **Reversibility:** costly — later phases add their tables as further numbered migrations, so changing the mechanism means rewriting all of them.
  - **D-04 note (2026-12-12, plan 01-05, N5):** Ankesh answered "guard-triggers, add 002" (his words: "Yes, block deletes"). Phase 1 adds migration 002_events_guards.sql, an additive numbered migration under D-04's mechanism, beyond the migration 001 named in D-04, and Ankesh confirmed this addition. [outcome: migration 002 added]
  - **D-04 note (2026-12-12, plan 01-07, N1):** Ankesh answered "rec, add migration" (his words: "Events: first; prices: newest + history"). Phase 1 adds migration 003_value_revisions.sql, an additive numbered migration under D-04's mechanism, beyond the migration 001 named in D-04, and Ankesh confirmed this addition. [outcome: value_revisions migration added]

### Claude's Discretion
These areas were offered and not chosen for discussion. The researcher and planner use their judgment within the roadmap's success criteria:
- **Curated events content.** `data/events_seed.csv` holds only its header row (`date,category,title,source_url,notes`). The ~25 events PLAN.md mentions have not been written yet, but success criterion 3 needs events in the database. Suggested approach: draft a 2016-onwards list of Indian-market aluminium events, each with a source URL (duty changes, Union Budget, RBI decisions, and similar), and have **Ankesh review it before it is committed**. Do not invent events without a source. The importer and dedup rule must also work on an empty or short file. Category names are open, but the list should stay small and consistent.
- **Value revisions.** Settled: blank or missing values never overwrite stored values (success criterion 4). Not settled: when a source later sends a *different real* value for the same key. The research's "last write wins" upsert is one option, keeping the first value or keeping a revision trail are others. The planner picks one, documents it in the data notes, and never deletes rows.
- **Raw files.** Whether each raw download is also kept on disk under `data/raw/` (git-ignored) beyond the spike samples.
- **Spike output location.** Where the data notes go (for example `docs/sources/<source>.md`), and which small, anonymised raw samples get committed as test fixtures for loader tests (tests never touch the live network). Large or bulk raw data stays in git-ignored `data/raw/`.
- **Install tooling.** The research recommends uv with `uv.lock` and `requires-python = ">=3.12"`. Remove `streamlit` and `plotly` from `pyproject.toml` (Streamlit is rejected, and the frontend is chosen in Phase 4) and update `run.bat` so it no longer launches Streamlit. Add `statsmodels`/`tenacity` only if this phase needs them.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Scope and requirements
- `.planning/ROADMAP.md` §"Phase 1: Source Spike and Local Store" — goal, success criteria, research flags (spot archive rows per date, location changes 2019-03 / 2021-03, newest-first string dates, bhavcopy columns and past-date availability, RBI/PIB/SEBI feed URLs)
- `.planning/REQUIREMENTS.md` — DATA-01, DATA-07
- `.planning/PROJECT.md` — constraints (free sources only, data locality, resilience, framing) and Key Decisions
- `docs/PLAN.md` — source list, events seed description (~25 events, 2016 onwards), risks and fallbacks

### Research
- `.planning/research/ARCHITECTURE.md` — store module as the only SQL location, `PRAGMA user_version` + `migrations/NNN_*.sql`, natural-key upserts, validate-before-upsert, fetch log
- `.planning/research/PITFALLS.md` — Pitfall list for the spike (P1 needs a dedicated spike plan), spot is indicative per location, ALUMINIUM vs ALUMINI, bhavcopy rollover, verify FTS5 in phase 1
- `.planning/research/STACK.md` and `.claude/CLAUDE.md` (Technology Stack) — versions verified on Python 3.14.3, live smoke-test results for mcx-data 1.2.0 / yfinance 1.8.0 / Google News RSS, "mcx-data README column names are not the truth"
- `.planning/research/SUMMARY.md` — overall research summary. **Ignore its global-series parts (COMEX, ALI=F, FRED): those are v2.**

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/mcx_research/db.py`: `connect(path=DB_PATH)` creates the `data/` folder and opens sqlite3. Extend it with WAL, busy_timeout, row factory and the migration runner.
- `src/mcx_research/paths.py`: `DB_PATH`, `RAW_DIR`, `EVENTS_SEED`, `LOGS_DIR` are already defined.
- `src/mcx_research/config.py`: TOML loaders for `settings.toml` and `watchlist.toml`.
- `src/mcx_research/pipeline/update.py`: placeholder entry point for `update.bat`.
- `tests/test_skeleton.py`: smoke tests, already wired into pytest (`pythonpath = ["src"]`).

### Established Patterns
- `src/` layout package `mcx_research` with `loaders/`, `pipeline/`, `analysis/`, `models/` subpackages (empty so far).
- Paths resolve from the repo root, so scripts work from any folder.
- `.gitignore` keeps `data/*` and `*.db` out of git, except `data/events_seed.csv` and the `.gitkeep` placeholders.

### Integration Points
- `config/watchlist.toml` lists only MCX metals today (aluminium on). Yahoo/news entries are "added in build phase 1" according to its comment, but watchlist storage itself is a Phase 2 decision.
- `run.bat` / `update.bat` create `.venv` and install with `pip install -e .`. The install path changes with the lockfile decision.
- `pyproject.toml` still lists `streamlit` and `plotly` and has `requires-python = ">=3.11"`.

</code_context>

<specifics>
## Specific Ideas

- Ankesh chose every recommended option for the database: SQLite, plain sqlite3, numbered migrations, frontend kept at Phase 4.
- "Never lose data" is the main rule for the store: migrations only add, and no write path deletes or blanks history.

</specifics>

<deferred>
## Deferred Ideas

- DuckDB as a read-only analytics add-on: only if a real need appears later.
- Frontend framework and chart library: Phase 4 discuss, as planned.

</deferred>

---

*Phase: 01-source-spike-and-local-store*
*Context gathered: 2026-12-12*

## Decisions recorded during execution

- **N2 install tool (2026-12-12, source: Ankesh via coordinating chat, plan 01-01 Task 1):** "uv-required". Ankesh's words: "Require uv". uv only, with a committed `uv.lock` and `.python-version` = 3.14. No pip fallback, so no `requirements.lock.txt`.
- **Package legitimacy (2026-12-12, source: Ankesh via coordinating chat, plan 01-01 Task 2):** "approved". Ankesh's words: "Approve all": pandas, numpy, scikit-learn, mcx-data==1.2.0 (pinned), yfinance, requests, feedparser, and pytest (dev).
- **N5 event protection (2026-12-12, source: Ankesh via coordinating chat, plan 01-05 Task 1):** "guard-triggers, add 002". Ankesh's words: "Yes, block deletes". The database itself refuses deleting an event, blanking a stored event value, or rewriting an event's date or title, through SQLite guard triggers shipped as migration 002_events_guards.sql in Phase 1 (adding migration 002 confirmed).
- **N1 value revisions (2026-12-12, source: Ankesh via coordinating chat, plan 01-07 Task 1):** "rec, add migration". Ankesh's words: "Events: first; prices: newest + history". Events keep policy D (first non-blank value wins, a differing value is reported as a conflict). Prices and other series take the newest real value and every replaced value is kept in an append-only value_revisions trail, shipped as migration 003_value_revisions.sql in Phase 1 (adding the migration confirmed).
