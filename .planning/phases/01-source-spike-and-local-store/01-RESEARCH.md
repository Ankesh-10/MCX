# Phase 1: Source Spike and Local Store - Research

**Researched:** 2026-12-12
**Domain:** Free Indian market data sources (MCX via mcx-data, Yahoo, Google News and official RSS), a stdlib-sqlite3 local store with numbered migrations, a locked Python 3.14.3 environment, and a sourced curated events list
**Confidence:** HIGH for source behaviour and tooling (all observed live on this PC today, 2026-12-12); MEDIUM for the events list approach (no final list produced); one open item (past-date MCX bhavcopy) is MEDIUM, see Section "Past-date bhavcopy"

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** The database engine is **SQLite**: a single file at `data/mcx_research.db`, opened in WAL mode with a busy timeout, so the open app and the nightly `update.bat` can use it at the same time. FTS5 is available for the news archive in later phases. DuckDB is not used.
- **D-02:** The frontend and chart-library decisions **stay at Phase 4**, as the roadmap plans. SQLite works with every frontend option, so nothing in Phases 1-3 waits on them. Do not pick or install a frontend in this phase.
- **D-03:** Access goes through **plain stdlib `sqlite3`** with hand-written SQL kept in one small db/store module, the only place that contains SQL. It builds on the existing `src/mcx_research/db.py`. No SQLAlchemy. pandas may read through `pd.read_sql` on the same connection.
- **D-04:** Schema changes use **numbered upgrade scripts**. The database records its schema version (for example `PRAGMA user_version`). On connect or startup, the missing numbered migrations run in order, each in its own transaction. Migrations may only add (tables, columns, indexes). No migration may drop or rebuild a table in a way that loses stored history. Phase 1 ships migration 001.

### Claude's Discretion
- **Curated events content.** `data/events_seed.csv` holds only its header row (`date,category,title,source_url,notes`). The ~25 events PLAN.md mentions have not been written yet, but success criterion 3 needs events in the database. Suggested approach: draft a 2016-onwards list of Indian-market aluminium events, each with a source URL (duty changes, Union Budget, RBI decisions, and similar), and have **Ankesh review it before it is committed**. Do not invent events without a source. The importer and dedup rule must also work on an empty or short file. Category names are open, but the list should stay small and consistent.
- **Value revisions.** Settled: blank or missing values never overwrite stored values (success criterion 4). Not settled: when a source later sends a *different real* value for the same key. The research's "last write wins" upsert is one option, keeping the first value or keeping a revision trail are others. The planner picks one, documents it in the data notes, and never deletes rows.
- **Raw files.** Whether each raw download is also kept on disk under `data/raw/` (git-ignored) beyond the spike samples.
- **Spike output location.** Where the data notes go (for example `docs/sources/<source>.md`), and which small, anonymised raw samples get committed as test fixtures for loader tests (tests never touch the live network). Large or bulk raw data stays in git-ignored `data/raw/`.
- **Install tooling.** The research recommends uv with `uv.lock` and `requires-python = ">=3.12"`. Remove `streamlit` and `plotly` from `pyproject.toml` (Streamlit is rejected, and the frontend is chosen in Phase 4) and update `run.bat` so it no longer launches Streamlit. Add `statsmodels`/`tenacity` only if this phase needs them.

### Deferred Ideas (OUT OF SCOPE)
- DuckDB as a read-only analytics add-on: only if a real need appears later.
- Frontend framework and chart library: Phase 4 discuss, as planned.

**Coordinating-session scope rules (also binding):** India-only v1 (ignore COMEX / ALI=F / FRED / any global series); no frontend; do not lock any architecture decision beyond CONTEXT.md; anything that looks like a real architecture choice is flagged "needs Ankesh's confirmation".
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DATA-01 | Every fetched price, headline and event is stored locally and kept forever, even if a source later stops working | Store rules in "Architecture Patterns": additive-only migrations, fill-only upsert, DELETE/blank-out triggers plus `recursive_triggers=ON`, a static "no destructive SQL" test, and the verified fact that `INSERT OR REPLACE` bypasses delete triggers unless `recursive_triggers` is on |
| DATA-07 | Curated events from `data/events_seed.csv` (2016 onwards) loaded; re-importing creates no duplicates | `events` table with deterministic `event_key` UNIQUE, idempotent fill-only upsert, importer that handles an empty or short file, plus the sourced-events drafting procedure and a Ankesh review checkpoint |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Source: `.claude/CLAUDE.md` (project instructions, read this session).
- Free sources only, no accounts. Personal zero-cost tool.
- `data/` and `logs/` stay on the PC and out of git, except `events_seed.csv` and placeholders.
- Resilience: one broken source must not stop the update; stored history stays usable when a source breaks.
- Framing: every page says "research tool for personal use, not investment advice" (relevant to data notes headers and to any export).
- Python data side on Windows (pandas/numpy, mcx-data, yfinance, requests, feedparser); no Streamlit; frontend/DB/chart/model library choices are "to be confirmed". D-01..D-04 now settle the DB part.
- GSD workflow enforcement: file-changing work goes through a GSD command (execution happens via `/gsd-execute-phase`, not ad hoc).
- Memory notes (MEMORY.md): ask Ankesh before locking any architecture choice; India-only v1; one session per phase.

## Summary

All sources in scope were fetched live today from this PC on Python 3.14.3 with the pinned stack, and all of them work, with quirks that change how Phase 2/3 must be written. The most important findings, each detailed below: (1) MCX actively rate-limits: after 3-4 requests within seconds, mcx-data starts returning `HTTP 403` and later a misleading `HTTP 404 ... endpoint not found`; a block cleared after roughly 4-5 minutes of silence. The spike runner and every later MCX loader must throttle, make few calls, and treat 403/404 as "blocked, retry later", not "URL changed". (2) The MCX spot archive for ALUMINIUM (the big contract, not ALUMINI) gives one price per row, `Unit = "1 KGS"` (Rs per kg), 4,496 rows over 2,795 distinct dates from 2016-01-01 to 2026-12-11; 2016-2022 have two session rows per date (about 10:40 IST and 18:55 IST, often doubled within seconds), 2023 onward one row per date; the location changes exactly on 2019-03-01 (MUMBAI to THANE, +13.0% jump on that day) and 2021-03-01 (THANE to RAIPUR, -5.0%); the library's `Date` column is the MCX timestamp rendered as **UTC wall-clock**, not IST. (3) The bhavcopy via mcx-data is a **today-only** snapshot (no date parameter), but the MCX page's own JavaScript calls `GET /GetDateWiseBhavCopy` (date picker minimum 2003-01-01) and `GET /GetCommoditywiseBhavCopy` (symbol plus from/to dates), so past-date bhavcopy very probably exists and could change the Phase 2/3 backfill story; it is untested because MCX was blocking at the time (see "Past-date bhavcopy"). (4) Yahoo works for all six tickers (INR=X, HINDALCO.NS, NATIONALUM.NS, VEDL.NS, ^CNXMETAL, ^NSEI) but the latest row for the three .NS stocks has a real Open/High/Low/Volume and a **NaN Close**, and VEDL shows a -64.9% day on 2026-04-30 in both Close and Adj Close. (5) Google News caps at 100 items, throttles with `HTTP 429` on the 5th rapid request; RBI/SEBI feeds work but `feedparser` cannot parse their dates (published_parsed is None for all 50 items), and the PIB RSS silently redirects to a Hindi feed unless `&reg=3` is appended.

The local store is straightforward and was prototyped in scratch: SQLite 3.50.4 with FTS5, WAL, and `ON CONFLICT DO UPDATE` all work on this machine. Three tested gotchas drive the design: `executescript` is **not** atomic (a failed script left half its tables behind), so migrations must run through `isolation_level=None` plus explicit `BEGIN IMMEDIATE ... COMMIT` (which does roll `PRAGMA user_version` back correctly); delete/blank-out triggers work but `INSERT OR REPLACE` sidesteps them unless `PRAGMA recursive_triggers=ON` is set on every connection; and `COALESCE(excluded.x, table.x)` gives fill-only upserts that satisfy success criterion 4. `uv 0.11.2` is already installed; `uv lock` resolved 40 packages in under a second and `uv sync --frozen --python 3.14` built a working environment in 18 s with all imports passing.

**Primary recommendation:** Build Phase 1 as four plans: (A) environment and lockfile (uv, trimmed `pyproject.toml`, rewritten `run.bat`/`update.bat`, smoke tests incl. an SQLite-capabilities test), (B) a throttled, resumable source-spike script that writes raw samples to git-ignored `data/raw/spike/` plus committed `docs/sources/*.md` notes and tiny committed fixtures, (C) the store (`db.py` connect + migration runner, migration 001 = `events` with guard triggers, fill-only upsert, events importer/lister CLI, destructive-SQL static test), and (D) a sourced events draft ending in a human-review checkpoint before anything is written to `data/events_seed.csv`.

## Architectural Responsibility Map

This is a local single-user Python app with no browser tier in this phase.

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Fetching from MCX/Yahoo/Google News/RSS | Loader modules (`loaders/`) | Spike script (`scripts/`) | Loaders return frames/raw bytes only; no DB access (project architecture, confirmed by user) |
| Persisting events, migrations, fill-only upsert | Store (`db.py` + `store/`) | - | D-03: the only place that contains SQL |
| Events CSV parsing and validation | Importer in `store/events.py` (called by a small CLI) | Pure parse function with no SQL | Parsing is testable without a DB; SQL stays in the store |
| Data notes and raw samples | Docs (`docs/sources/`) and git-ignored `data/raw/` | `tests/fixtures/` for tiny committed samples | Notes are the Phase 1 deliverable; fixtures keep later loader tests offline |
| Dependency locking and environment | `uv.lock` + `pyproject.toml` | `run.bat` / `update.bat` | Success criterion 1 |
| Nightly scheduling, bhavcopy/news collection | **Not this phase** (Phase 2) | - | Out of scope per CONTEXT.md |

## Standard Stack

### Core (Phase 1 needs only these; versions observed installing today on Python 3.14.3)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | 3.14.3 (installed) | Runtime | `[VERIFIED: python --version]` 3.14.3 |
| `sqlite3` (stdlib) | SQLite 3.50.4 | Store | `[VERIFIED: runtime probe]` `sqlite3.sqlite_version` = `3.50.4`; FTS5 `create virtual table t using fts5(a)` succeeded; `pragma journal_mode=wal` returned `wal` |
| pandas | 3.1.2 | Frames for loaders and fixtures | `[VERIFIED: uv sync into a scratch venv, then `import pandas`]` |
| numpy | 2.5.5 | Required by pandas | `[VERIFIED: uv sync]` |
| mcx-data | 1.2.0 (import name `mcxdata`, not `mcx_data`) | MCX spot archive and bhavcopy | `[VERIFIED: uv sync + live calls]` |
| yfinance | 1.8.0 | Yahoo OHLC | `[VERIFIED: live calls for all six tickers]` |
| feedparser | 6.0.14 | RSS parsing | `[VERIFIED: live parses]` (but see date-parsing pitfall) |
| requests | 2.34.2 | Raw HTTP for RSS bytes (with timeout) | `[VERIFIED: live]` |
| scikit-learn | 1.10.0 | Already listed in `pyproject.toml`; installs with cp314 wheels, brings scipy 1.18.1 | `[VERIFIED: uv sync]` Not used until Phase 10; keep so the "pinned install succeeds" criterion covers the full intended stack |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest | 9.2.0 | Tests | `[VERIFIED: uv sync]` dev group |
| uv | 0.11.2 (installed) | Lockfile + sync | `[VERIFIED: uv --version]` 0.11.2 (the project STACK.md mentions 0.13.14; this machine has 0.11.2, so do not require a newer uv) |

Not needed this phase: statsmodels, tenacity, pyarrow, SQLAlchemy, FastAPI, any frontend. (`tenacity` becomes useful in Phase 2; do not add it now.)

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| uv + `uv.lock` | `pip` + `uv export`-style `requirements.lock` or `pip-tools` | uv is already on this PC and gave a 40-package lock in <1 s; pip fallback is available via `uv export --frozen --no-hashes --no-emit-project` (verified it produces a pinned `requirements.txt`-style list). Recommend uv primary and generate the exported file only if Ankesh wants `run.bat` to work without uv. |
| `executescript`-based migrations | Python code that issues each statement inside `BEGIN IMMEDIATE` | See Pitfall 3: `executescript` is not atomic. |

**Installation (recommended, run from repo root):**
```bash
uv lock                                   # writes uv.lock (commit it)
uv sync --frozen --python 3.14            # creates .venv from the lock
```
Version verification done in this session: `uv lock` resolved 40 packages (pandas 3.1.2, numpy 2.5.5, scikit-learn 1.10.0, mcx-data 1.2.0, yfinance 1.8.0, feedparser 6.0.14, requests 2.34.2, curl-cffi 0.17.1, scipy 1.18.1, pytest 9.2.0), and `uv sync --frozen --python 3.14` finished in about 18 s with all imports succeeding. `uv lock` printed "Using CPython 3.13.12" because a 3.13 interpreter is also installed on this PC; so commit a `.python-version` file containing `3.14` (or always pass `--python 3.14`) so the lock is resolved and synced for the same interpreter. `[VERIFIED: scratch run, 2026-12-12]`

## Package Legitimacy Audit

Seam run: `gsd-tools query package-legitimacy check --ecosystem pypi pandas numpy scikit-learn mcx-data yfinance requests feedparser pytest`. The seam returned **SUS for every package** (reasons: `unknown-downloads` for all; additionally `too-new` for pandas/scikit-learn because their latest release is days old; `unknown-age` for numpy; `no-repository` for pandas/numpy/scikit-learn). That is a limit of the seam for PyPI (download counts unavailable), so it does not discriminate. I supplemented it with PyPI's own JSON (first upload date, release count, source repo):

| Package | Registry | Age (first upload) | Releases | Source Repo | Seam verdict | Disposition |
|---------|----------|--------------------|----------|-------------|--------------|-------------|
| pandas | PyPI | 2009-12 | 122 | pandas.pydata.org docs | SUS (too-new latest release, no download data) | Approved: long-established; the "too-new" is only the latest release date |
| numpy | PyPI | 2006-12 | 154 | numpy.org docs | SUS (no download data) | Approved |
| scikit-learn | PyPI | 2011-09 | 78 | - | SUS (too-new latest, no download data) | Approved |
| requests | PyPI | 2011-02 | 163 | github.com/psf/requests | SUS (no download data) | Approved |
| feedparser | PyPI | 2007-06 | 27 | github.com/kurtmckee/feedparser | SUS (no download data) | Approved |
| yfinance | PyPI | 2019-05 | 151 | github.com/ranaroussi/yfinance | SUS (no download data) | Approved |
| pytest | PyPI | 2010-11 | 193 | github.com/pytest-dev/pytest | SUS (no download data) | Approved |
| mcx-data | PyPI | **2026-05-24** | **4** | github.com/NikhilSuthar/indian-market-data | SUS (no download data) | **Flagged**: new, single-maintainer, 4 releases. Ankesh already confirmed this dependency and it was installed and exercised live in this session, but per protocol the planner should add one `checkpoint:human-verify` (or a note acknowledging it) before the pinned install is committed, and pin it to exactly `1.2.0` with the loader isolated behind an interface so it can be swapped |

**Packages removed due to SLOP verdict:** none. **Flagged SUS:** all eight by the seam; only `mcx-data` is a genuine concern (see table). These are all names already in the project's own `pyproject.toml` or the prior project research, confirmed by Ankesh; none was discovered via web search in this session.

Postinstall scripts: not applicable (PyPI; `uv sync` installed only wheels in the scratch run).

## Architecture Patterns

### System Architecture Diagram (Phase 1 scope only)

```
                 +------------------------------------------------------------+
  operator ----->|  scripts/source_spike.py  (throttled, resumable, one-off)  |
                 +----+-----------+------------+------------+-----------------+
                      |           |            |            |
              mcxdata |   yfinance|   requests |   requests |
              (MCX WAF: |  (6      |  Google    |  RBI/SEBI/ |
               1 call   |  tickers,|  News RSS  |  PIB RSS   |
               per few  |  sleep)  |  (sleep)   |            |
               seconds) |          |            |            |
                      v           v            v            v
        data/raw/spike/<source>/  raw JSON / CSV / XML  (git-ignored, bulk)
                      |
                      +--> docs/sources/<source>.md   (committed: columns, units, earliest date,
                      |                                rows/day, quirks, how to refetch)
                      +--> tests/fixtures/<source>/   (committed: tiny trimmed samples)

  data/events_seed.csv  --(human-reviewed, committed)-->  events importer (parse + validate, no SQL)
                                                                |
                                                                v
                              store/events.py  --fill-only upsert-->  SQLite data/mcx_research.db
                                                                       (WAL, busy_timeout,
                                                                        recursive_triggers=ON,
                                                                        user_version = 1)
                                                                       ^
              db.connect() --> run pending migrations (BEGIN IMMEDIATE ... COMMIT each) -+
              migrations/001_events.sql (additive only; no DROP/DELETE/REPLACE)

  Tests (pytest, no live network): fixtures -> shape assertions; temp DB -> migration,
  idempotent import, fill-only, no-delete, no-destructive-SQL static scan.
```

### Recommended Project Structure (additions only)
```
src/mcx_research/
├── db.py                      # connect() + migrate(); extended, not replaced
├── store/
│   ├── __init__.py
│   ├── migrations/            # 001_events.sql  (package data)
│   │   └── __init__.py        # makes importlib.resources work
│   ├── events.py              # parse_events_csv(), import_events(), list_events()
│   └── upsert.py              # generic fill-only upsert helper reused in Phase 2
├── events_cli.py              # python -m mcx_research.events_cli import|list
scripts/
└── source_spike.py            # the one-off spike runner (committed)
docs/sources/                  # mcx_spot.md, mcx_bhavcopy.md, yahoo.md, google_news.md,
                               # rbi_rss.md, pib_rss.md, sebi_rss.md, README.md (index + version stamp)
tests/
├── fixtures/<source>/         # tiny trimmed samples (committed)
├── test_env_smoke.py          # imports + SQLite capabilities
├── test_db_migrations.py
├── test_events_import.py
└── test_no_destructive_sql.py
.python-version                # 3.14
uv.lock                        # committed
```
Add `[tool.setuptools.package-data] "mcx_research.store.migrations" = ["*.sql"]` to `pyproject.toml` so migrations ship in a non-editable install (editable installs find them anyway). `src/` layout and `pythonpath = ["src"]` already exist `[VERIFIED: pyproject.toml:25-30]`.

### Pattern 1: Atomic migration runner (tested in scratch)
**What:** open with `isolation_level=None`, run each pending migration as `BEGIN IMMEDIATE`, re-read `user_version` inside the lock, execute statements, set `user_version`, `COMMIT`; any exception -> `ROLLBACK`.
**When to use:** every `connect()` that may be first after an upgrade (app and `update.bat` can start at the same moment; `BEGIN IMMEDIATE` plus the inside-lock version re-check makes the second process a no-op).
**Tested result (scratch):** migration 1 created tables a and b and set `user_version=1`; migration 2 with a deliberate failure on its second statement left `user_version=1` and no table `c`; re-running migration 1 was skipped. By contrast `executescript("create table d(x); create table a(x);")` raised on the second statement and **left table d behind**.
```python
# Source: verified in scratch run 2026-12-12 (stdlib sqlite3, Python 3.14.3)
import sqlite3
def apply(conn: sqlite3.Connection, n: int, statements: list[str]) -> str:
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("PRAGMA user_version").fetchone()[0] >= n:
            conn.execute("ROLLBACK"); return "skip"
        for s in statements:
            conn.execute(s)           # one statement per execute; split the .sql file safely
        conn.execute(f"PRAGMA user_version={n}")   # n is an int literal, not user input
        conn.execute("COMMIT"); return "ok"
    except Exception:
        conn.execute("ROLLBACK"); raise
```
Splitting a `.sql` file into statements: keep migration files simple (no triggers containing `;` inside `BEGIN ... END` unless handled). Use `sqlite3.complete_statement()` to accumulate lines until a statement is complete; this handles `CREATE TRIGGER ... BEGIN ...; END;` correctly.

### Pattern 2: Fill-only upsert (satisfies success criterion 4)
**What:** `INSERT ... ON CONFLICT(key) DO UPDATE SET col = COALESCE(NULLIF(excluded.col,''), table.col)` style, so a blank or NULL incoming value never replaces a stored value, and a *new real value* fills a stored blank. For columns where a different real value should win or lose, see "Value-revision policy" below.
**Tested (scratch, simplified `bars`-like table):** insert `(1.0, 5.0)`, then upsert `(NULL, NULL)` changed nothing, then upsert `(2.0, NULL)` gave `(2.0, 5.0)`.
```sql
-- Source: scratch-tested 2026-12-12
INSERT INTO b(k,d,close,vol) VALUES (?,?,?,?)
ON CONFLICT(k,d) DO UPDATE SET
  close = COALESCE(excluded.close, b.close),
  vol   = COALESCE(excluded.vol,   b.vol)
WHERE (excluded.close IS NOT NULL AND excluded.close IS NOT b.close)
   OR (excluded.vol   IS NOT NULL AND excluded.vol   IS NOT b.vol);
```
Python side: convert NaN to None before binding (`sqlite3` stores float NaN as NULL, but pandas `pd.NA`/`NaT` objects raise); do not pass `datetime`/`Timestamp` objects (the default datetime adapters are deprecated since Python 3.12); bind ISO text.

### Pattern 3: Defence in depth against deleting or blanking history
**Tested in scratch** on an `events`-like table:
- `BEFORE DELETE ... SELECT RAISE(ABORT, ...)` -> `delete from events` failed as intended.
- `BEFORE UPDATE ... WHEN old.x non-blank AND new.x blank ... RAISE(ABORT)` -> `update events set category=null` failed as intended.
- **Gotcha:** `insert or replace into events values('k',...,'x','t',null,null)` **succeeded and blanked `source_url`**, because REPLACE's implicit delete does not fire delete triggers by default. After `PRAGMA recursive_triggers=ON`, the same statement failed with the delete trigger. So set `PRAGMA recursive_triggers=ON` in `connect()` **and** add a static test that fails if any non-migration SQL contains `DELETE`, `DROP`, `TRUNCATE`, `REPLACE INTO` or `OR REPLACE`.
- Triggers are additive objects, so they are allowed by D-04. They would also block a future "delete this wrongly added event" feature; that is deliberate for v1 (Phase 9 only needs add/import). If Ankesh ever wants deletes, a later migration can add a soft-delete flag instead (needs his confirmation at that time).

### Value-revision policy (Claude's discretion; recommendation, needs Ankesh's confirmation because it shapes every later upsert)

| Option | Behaviour | Trade-off |
|--------|-----------|-----------|
| **A. First real value wins** (never change a stored real value) | Safe and simple; a bad first value is stuck | Mutes legitimate late corrections (Yahoo corrects the latest day; partial bars) |
| **B. Last real value wins** (the research default) | Corrects partial/late bars; an incorrect new value silently replaces a good one | Loses the old value unless logged |
| **C. Last real value wins + append-only revision trail** (recommended for price-like series) | As B, plus an additive table `value_revisions(table_name, row_key, column, old_value, new_value, changed_at, run_id)` written in the same transaction whenever a stored real value changes; nothing deleted | Slightly more code; restores the audit trail the "never lose data" rule implies |
| **D. Events: first non-blank wins, conflicts reported** (recommended for `events`) | Events are hand-curated; a re-import with an edited `category`/`notes` must not silently rewrite them; a differing non-blank value is counted and printed as a conflict, not applied | Editing an event is a Phase 9 explicit action (add via the app), not a re-import side effect |

Recommendation: **D for events now; C for price series (Phase 2/3), documented in `docs/sources/README.md` in Phase 1** and implemented as one tested helper in `store/upsert.py` so Phase 2 reuses it. This is a policy that every later phase inherits, so present it to Ankesh as a one-line confirmation, not a silent default.

### Spike runner design (throttled, because MCX blocks)
- One script, `scripts/source_spike.py`, with sub-commands per source (`mcx-spot`, `mcx-bhavcopy`, `yahoo`, `gnews`, `rss`), so a blocked MCX never prevents the other sources from being captured.
- MCX: never more than one HTTP call per ~10 s, never in a loop; on `HTTP 403` or on `HTTP 404 ... endpoint not found` **stop MCX for 5+ minutes** (do not retry immediately; the library already retries 3 times). Observed today: calls 1-2 in a run succeeded, calls 3-6 within seconds returned 403, a later burst returned 404, a call after about 3 minutes of silence returned the bhavcopy page (200, 7.1 MB), and a call after a few more seconds returned 403 again. `[VERIFIED: live, multiple attempts]` Budget MCX calls: (1) full ALUMINIUM archive 2016-01-01..today, (2) the same call for `ALUMINI` only if a comparison is wanted, (3) `get_spot_recent`, (4) one bhavcopy page fetch.
- Save raw bytes/JSON **before** parsing (so a parse error never costs a fetch).
- Write a machine-readable `data/raw/spike/manifest.json` (source, url, params, fetched_at_utc, http status, bytes, sha256, rows) so notes can cite it.
- Run it with `python -X utf8` (see Pitfall 6).

### Anti-Patterns to Avoid
- **`conn.executescript()` for migrations:** not atomic (tested).
- **`INSERT OR REPLACE` / `pandas.to_sql(if_exists="replace")`** for any table: deletes then inserts; defeats triggers unless `recursive_triggers=ON`.
- **Treating mcx-data's `Date` column as IST:** it is UTC wall-clock (see MCX spot note).
- **Re-trying MCX in a loop when it returns 403/404:** it extends the block.
- **Committing bulk raw data or the DB:** `.gitignore` already excludes `data/*` except `events_seed.csv` `[VERIFIED: .gitignore]`; fixtures live in `tests/fixtures/`, not under `data/`.

## Source Spike Findings (the Phase 1 deliverable content)

> Everything in this section was observed live on this PC on 2026-12-12 (Python 3.14.3, mcx-data 1.2.0, yfinance 1.8.0, feedparser 6.0.14). The executor must **re-run** the spike (sources change) and write the final `docs/sources/*.md`; this section tells the planner what to expect and which assertions to encode as fixture tests. Scratch outputs (not in repo): raw JSON/CSV/XML samples live under the session scratchpad `...\scratchpad\spike\`.

### MCX spot archive (`mcxdata.mcx.get_spot_archive`)
| Fact | Observation |
|------|-------------|
| Which commodity is aluminium | `mcx.list_commodities()` returned 30 names including both `'ALUMINI'` and `'ALUMINIUM'` (the docstring says 28). **ALUMINIUM = the standard contract; ALUMINI = the mini.** Evidence from the bhavcopy (below): ALUMINIUM `Volume 1392` has `VolumeInThousands "6960.000 KGS  "` (5 x), ALUMINI `Volume 3519` has `"3519.000 KGS  "` (1 x), i.e. lots of 5 t vs 1 t `[derived from observed values]`. The seed config uses `symbol = "ALUMINIUM"` `[VERIFIED: config/watchlist.toml, read via cat this session]` |
| Columns returned by the library | `Commodity, Unit, Location, Spot Price (Rs.), Up/Down, Date` (dtypes: str, str, str, float64, float64, str). Real order observed: that order. |
| Raw JSON field names (what the library renames) | `_changeSign, symbol, unit, location, todaysSpotPrice, date, FormattedDate, FormattedTime, change, enSymbol, enlocation`; response envelope keys `IsSuccess, Message, Data, Metadata`. The library **drops `FormattedDate` and `FormattedTime`**, which are the IST date/time as displayed by MCX. |
| Units | `Unit = "1 KGS"`; price column is Rs per kg (e.g. 305.00 on 2026-12-11) |
| Single price vs OHLC | **One price per row** (`Spot Price (Rs.)`); no open/high/low. So the spot series is a single indicative value, drawn as a line (matches PRC-02's "line if only one daily price"). |
| Row order | Newest first (row 0 = 2026-12-11) |
| Earliest date / depth | Requested from 2016-01-01; first row 2016-01-01 (a Friday, MUMBAI). Whether data exist before 2016 was **not probed** (cost: MCX call budget); the spike should probe once (`2005-01-01..2015-12-31`) and record the true earliest date. |
| Volume of data | 4,496 rows total, 2,795 distinct dates from 2016-01-01 to 2026-12-11 in a single 2.8 s call. Distinct dates per year: 2016: 259, 2017: 255, 2018: 256, 2019: 245, 2020: 256, 2021: 253, 2022: 257, 2023: 256, 2024: 257, 2025: 257, 2026 (to 12-11): 244 |
| Rows per date | 1 row: 1,219 dates; 2: 1,507; 3: 18; 4: 47; 5: 3; 6: 1. By era (mean rows/date): 2016: 2.33, 2017: 1.96, 2018: 1.96, 2019: 2.00, 2020: 1.79, 2021: 1.99, 2022: 1.64, **2023-2026: ~1.00**. Two-row dates are two **sessions** (about 10:40 IST and about 18:55 IST in 2016-2018; about 12:00 and 16:00 IST in 2019-2022); in 2016-2018 each session row is **duplicated within 4-6 seconds** with the identical price. For two-row dates the morning-vs-evening price differs (identical in only 3.3% of dates; mean absolute difference Rs 1.53, max Rs 25.8). From 2023 the single row is published at about 17:30 IST. |
| Date column semantics | `Date` string looks like `2026-12-11 11:54:42` but the raw field `/Date(1796990082370)/` is epoch-ms and the library renders it as **UTC**; MCX's own `FormattedTime` for the same row is `17:24` (= 11:54 UTC + 5:30). So the library's time-of-day is UTC. Converting every row to `Asia/Kolkata` gave **zero rows** whose IST calendar date differs from the UTC date (so date-only use is safe today), but the executor must store the IST date explicitly (convert to `Asia/Kolkata`, or capture `FormattedDate` from raw JSON) and not rely on the coincidence. |
| Location changes | `MUMBAI` 2016-01-01..2019-02-28 (1,690 rows); `THANE` 2019-03-01..2021-02-26 (945 rows); `RAIPUR` 2021-03-01..2026-12-11 (1,861 rows). Switch days are exact month boundaries. |
| Effect of the location change on the daily series | Using the last row of each date: 2019-02-28 MUMBAI 134.75 -> 2019-03-01 THANE 152.30 = **+13.02%** (the largest daily "move" in 10 years, 0.0921 is the next largest); 2021-02-26 THANE 184.35 -> 2021-03-01 RAIPUR 175.10 = **-5.02%**. These are location-premium steps, not market moves. Phase 3 must apply one documented rule (e.g. exclude those two return days or chain-link at the switch). |
| Weekend rows | 6 weekend dates exist: 2016-10-30 Sun, 2019-10-27 Sun, 2020-02-01 Sat, 2020-11-14 Sat, 2023-11-12 Sun, 2026-11-08 Sun (Diwali muhurat sessions and one Budget Saturday). Not a bug: a trading calendar must not assume Mon-Fri. |
| `Up/Down` | A sign flag in {-1, 0, +1} (counts +1: 1,828; -1: 1,773; 0: 895), **not a rupee change**. It equals sign(today's price - previous day's price) on only 86.4% of dates, so do not use it as a price or as a check. |
| Zero-change days | 7.3% of daily returns are exactly zero using the last row per date (7.4% using the first): prices are indicative and step-like; keep for Phase 3's volatility caveats. |
| Locations on `get_spot_recent` | `get_spot_recent(commodity="ALUMINIUM")` returned 1 row (RAIPUR) |
| Throttling | See "Spike runner design". |

Spot vs near-month futures on 2026-12-11: spot RAIPUR 305.00 vs ALUMINIUM 31DEC2026 futures close 297.90, so spot is a location price about 2.4% above the near-month future that day (one observation only; do not generalise). It must not be spliced with futures.

### MCX bhavcopy (`mcxdata.mcx.get_bhavcopy`)
| Fact | Observation |
|------|-------------|
| Mechanism | `GET https://www.mcxindia.com/market-data/bhavcopy` returns an HTML page (7.1 MB) with the day's whole bhavcopy as JSON inside `<div id="bhavcopy-data">`. No date parameter in mcx-data: it is **today's (latest) snapshot only**. `hdnUCDate` on the page was `11/12/2026` (the latest session). `[VERIFIED: fetcher.py source + live fetch]` |
| Size | 17,815 rows: OPTFUT 16,914, OPTIDX 734, FUTCOM 161, FUTIDX 6. 29 distinct FUTCOM symbols. |
| Raw columns (17) | `sLTT, Date, Symbol, ExpiryDate, Open, High, Low, Close, PreviousClose, Volume, VolumeInThousands, Value, OpenInterest, DateDisplay, InstrumentName, StrikePrice, OptionType` (the library drops `sLTT`, `DateDisplay`) |
| Quirks | `Date` is **`MM/DD/YYYY`** (`"12/11/2026"` = 11 Dec 2026; the library parses with `%m/%d/%Y`); `Symbol` is **right-padded with spaces** in raw JSON (`"ALUMINIUM      "`; the library output was stripped `'ALUMINI'`); `ExpiryDate` like `31DEC2026`; `VolumeInThousands` is a string like `"6960.000 KGS  "`; `OptionType` is `"-"` and `StrikePrice` 0.0 for futures |
| Aluminium contracts | `ALUMINIUM` FUTCOM: 6 contracts `31DEC2026, 29JAN2027, 26FEB2027, 31MAR2027, 30JUN2027, 30SEP2027`; `ALUMINI` FUTCOM: the same 6 expiries. **Only the nearest three traded** (volume > 0); the far ones have `Open=High=Low=0.00`, `Volume=0`, `OpenInterest=0` and `Close = PreviousClose` (a settlement price, not a trade). No OPTFUT rows for aluminium. Expiry is the last business day of the month `[observed: 31DEC2026, 29JAN2027, 26FEB2027]`. |
| ALUMINIUM near-month on 2026-12-11 | `31DEC2026: Open 297.15, High 300.25, Low 295.00, Close 297.90, PreviousClose 299.55, Volume 1392, Value 20683.75, OpenInterest 4199` (`[VERIFIED: live raw JSON]`). Prices are Rs per kg like spot. |
| Rollover implication | The near-month is the nearest expiry with `Volume > 0`/OI > 0; the roll is **monthly**; far contracts carry zero-OHLC settlement rows that must not be treated as trades. Keep every contract row (DATA-03); derive near-month in a view later. |
| Past-date availability | **Not via mcx-data.** See next subsection. |

### Past-date bhavcopy
**Finding (from the MCX page's own JavaScript, fetched live; the endpoint itself was NOT called, so this is not yet tested):** the bhavcopy page loads `https://www.mcxindia.com/assets/customjs/BhavCopy.js` (25,292 bytes, HTTP 200). That file contains, verbatim:
- `$('#bhavCopyDateWise').attr({ 'min': '2003-01-01', 'max': maxDateStr })` (the date picker allows dates back to **2003-01-01**);
- `GetData("/GetDateWiseBhavCopy", "GET", params, ...)` with `const params = { InstrumentName: instrumentName, fromDate: date };` where `instrumentName = $('#Instrument-commodiy').val() || 'ALL'` and `date = convertDateFormat($('#bhavCopyDateWise').val())`, and the response is read as `response?.Data`;
- `GetData("/GetCommoditywiseBhavCopy", "GET", params, ...)` with `params = { InstrumentName, Symbol, Expiry, fromDate, toDate }` (a **commodity-wise date range**, apparently the way to pull one symbol over a period).

So **past-date bhavcopy very likely exists on MCX's site through `GET /GetDateWiseBhavCopy` and `GET /GetCommoditywiseBhavCopy`**, which mcx-data 1.2.0 does not call (it only scrapes the preloaded "today" JSON). This matters: ROADMAP/PITFALLS assume bhavcopy history "starts the day collection starts"; if these endpoints return past data, DATA-03 history could be backfilled and missed nights become recoverable. **Untested points the spike must settle with at most 2 throttled calls:** the exact `fromDate` format produced by `convertDateFormat` (defined in another script such as `Utils.js`/`global.js`, not read yet; mcx-data's spot archive uses `DD/MM/YYYY`, `DateUtils.formatDate` in this file produces `DDMMYYYY`), the response envelope (`Data` list; field names probably as in the preloaded JSON), how far back data actually go, and whether it returns rows for aluminium on a holiday (expected empty). Use the same headers as mcx-data's `_GET_HEADERS` and the warmed session (`mcxdata.session.get_session()`); stop on the first 403/404. If it works, record the exact URL, parameters, and a 2016-2021 sample in `docs/sources/mcx_bhavcopy.md`; if it does not, record that and keep the manual-CSV fallback from PLAN.md. Either way, `[ASSUMED]` stays on "history is available" until a past-date response is saved.

### Yahoo (`yfinance.download(t, period="max", interval="1d", auto_adjust=False, multi_level_index=False)`)
| Ticker | Earliest date | Rows (all / since 2016) | Latest row | Quirks seen |
|--------|---------------|--------------------------|------------|-------------|
| `INR=X` | 2003-12-01 | 5,974 / 2,849 | 2026-12-12 (a Saturday) close 92.42 | Volume is 0 on **all** rows; the Saturday row has Open=High=Low=Close (flat, likely partial/indicative); FX trades every weekday (about 570 per weekday since 2016) so it has days India is closed; 1 Saturday row since 2016 |
| `HINDALCO.NS` | 1996-01-01 | 7,766 / 2,703 | 2026-12-11: **Close NaN, Adj Close NaN**, Open 899.00, High 910.95, Low 891.45, Volume 3,729,709 | 120 zero-volume rows; adj-close differs from close on 96% of rows since 2016 (dividend adjustment) |
| `NATIONALUM.NS` | 1999-04-28 | 6,896 / 2,703 | 2026-12-11: **Close NaN**, Open 295.50, High 297.50, Low 293.25, Volume 3,207,291 | adj != close on 99% of rows |
| `VEDL.NS` | 1996-01-01 | 7,766 / 2,703 | 2026-12-11: **Close NaN**, Open 233.00 | 2026-04-30: Close 773.60 -> 271.55 (**-64.9%**) and Adj Close 758.51 -> 266.25, i.e. the adjusted series does **not** repair it; the cause is probably a corporate restructuring `[ASSUMED]`, but the effect is a fake return that Phase 3 must handle (flag, do not drop) |
| `^CNXMETAL` | 2011-07-12 | 3,780 / 2,684 | 2026-12-11 close 11,642.25 | 981 zero-volume rows (older history); no NaN rows |
| `^NSEI` | 2007-09-17 | 4,719 / 2,696 | 2026-12-11 close 25,921.80 | 1,333 zero-volume rows; first 2016 row is 2016-01-04 |
Common: columns `['Adj Close','Close','High','Low','Open','Volume']` with `multi_level_index=False`; index is tz-naive `datetime64[s]` (pandas 3 no longer always `ns`); dates are exchange-local trading dates; one Saturday/Sunday row exists for the NSE tickers (muhurat/budget sessions); zero duplicate index values in any ticker. Zero-return share since 2016: INR=X 0.25%, HINDALCO 0.56%, NATIONALUM 1.41%, VEDL 0.63%, ^CNXMETAL 0.04%, ^NSEI 0.11%. 2,694 of the 2,795 MCX spot dates coincide with `^NSEI` dates since 2016 (so about 100 spot days have no NSE bar and about 2 NSE days have no spot).
**Validation rule to encode (Pitfall 7/8):** a row with `Close` NaN must be rejected or stored with Close NULL and **never overwrite** a stored real value; re-fetch an overlap window on every run so the NaN row is filled by the next run.

### Google News RSS (`https://news.google.com/rss/search?q=<q>&hl=en-IN&gl=IN&ceid=IN:en`)
| Fact | Observation |
|------|-------------|
| Result counts | `aluminium price India`, `India aluminium import duty`, `RBI repo rate`: **100 entries each (a cap)**; `MCX aluminium`: 82. |
| Rate limit | The 5th request in quick succession (`aluminium when:7d`) returned **HTTP 429** (1.1 KB body). Throttle >= several seconds between queries and back off on 429. |
| Entry keys | `title, title_detail, links, link, id, guidislink, published, published_parsed, summary, summary_detail, source` |
| Quirks | `title` ends with ` - <Outlet>` (e.g. `... - BigMint`) and `source` is `{'href': 'https://www.bigmint.co', 'title': 'BigMint'}`; `link` is an opaque `https://news.google.com/rss/articles/CBM...` URL (different per query for the same story); `published` is GMT (`Fri, 11 Dec 2026 18:31:57 GMT`) and `published_parsed` **does** parse here; `summary` is an HTML `<a>` snippet. The 100 items for one broad query spanned 2026-02-18..2026-12-11 (ordered by relevance, not strictly newest) so "last N days" cannot be assumed. |
| Encoding | UTF-8; `<copyright>` states the feed is for personal, non-commercial feed-reader use (consistent with the project's personal use) |

### Official feeds
| Feed | Working URL (live, 2026-12-12) | Items | Date field | Quirks |
|------|--------------------------------|-------|------------|--------|
| RBI press releases | `https://rbi.org.in/pressreleases_rss.xml` (the `www.` form also works; both 200, `text/xml`, 60,093 B) | **10** (spanned Thu 2026-12-10 15:40 to Fri 2026-12-11 14:20) | `published` = `Fri, 11 Dec 2026 14:20:00` with **no timezone** and `published_parsed` is **None** for all 10 | Only the latest 10 items: busy days can scroll items out between nightly runs; `link` uses `http://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64179`; no `guid` (`id` None); `https://www.rbi.org.in/Scripts/Rss.aspx` is an HTML page, not a feed |
| RBI notifications | `https://rbi.org.in/notifications_rss.xml` (136,388 B) | 10 (2026-12-04..2026-12-10) | same no-tz format, not parsed | `<description>` contains a full HTML table (RBI circular text), titles use UTF-8 en dashes (CDATA) |
| SEBI | `https://www.sebi.gov.in/sebirss.xml` (`https` only; `http://` timed out) | **30** (2026-12-08..2026-12-11) | `11 Dec, 2026 +0530` (non-RFC), `published_parsed` **None** for all 30 | Date-only precision; links like `https://www.sebi.gov.in/enforcement/orders/dec-2026/...` |
| PIB | `https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3` (English) | 20 | **None**: items have only `<title>` and `<link>` (`...PressReleaseIframePage.aspx?PRID=2348667`) | The URL PIB itself lists on `https://www.pib.gov.in/ViewRss.aspx?reg=3&lang=1` (`https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3`) 301-redirects twice and lands on `Lang=2&Regid=3&reg=48`, a **Hindi** feed with the same item count. Appending `&reg=3` returned English titles directly. The press-release page shows `Posted On: 12 DEC 2026 9:42AM by PIB Delhi`, so the true date needs a page fetch, otherwise use `first_seen_at`. Regid=0/1/2 return empty feeds. ModId 6, 8, 18 are different modules; only ModId 6 was checked as press releases. |
**Date handling rule for Phase 2 (record in notes):** store the raw date string; parse RBI as `Asia/Kolkata` (no tz in feed `[ASSUMED]`), SEBI with its explicit `+0530`, PIB undated -> `first_seen_at`; never trust `published_parsed` for these three.

## Events: Drafting Approach and Verification Procedure

**Do not write the final list from memory.** The executor drafts candidates with a source URL each; Ankesh reviews; only then is `data/events_seed.csv` written and imported. The CSV header is fixed: `date,category,title,source_url,notes` `[VERIFIED: data/events_seed.csv:1]`.

### Suggested small category set (7)
`budget`, `duty` (customs duty / GST on aluminium or its inputs), `trade_remedy` (anti-dumping / safeguard / countervailing), `quality_order` (BIS QCO and similar non-tariff rules), `rbi` (policy decisions), `mcx` (contract/exchange changes), `other_india` (export/import bans, big domestic supply/demand shocks). Keep it to these so Phase 9's by-category averages have more than 2-3 events each (PITFALLS: tiny N). Whether to add a `global` category (US tariffs, Fed, China) is an **open question for Ankesh**: PLAN.md lists Fed/tariffs, but v1 is India-only; events are descriptive rows (no global series are fetched), so including a few is possible but is his call. Default: exclude.

### Candidate event TYPES and the primary source to check for each
| Category | Event types (2016 onwards) | Primary source (authoritative) | How to verify the date |
|----------|----------------------------|--------------------------------|------------------------|
| budget | Union Budget presentation days (incl. Feb-2020 Saturday, interim Budgets 2019 and 2024, July-2019 and July-2024 full Budgets, Sunday Budget in Feb-2026). The dates above come from general knowledge `[ASSUMED]` until checked | `https://www.indiabudget.gov.in` (Budget speech PDFs) and PIB "Union Budget" releases | Open the speech PDF / PIB release and copy the date printed on it. A Budget is only an "aluminium event" if it contains an aluminium or metals duty change; otherwise record it as `budget` with the note "general". |
| duty | Customs duty changes touching aluminium (primary, scrap, products), anti-inversion tweaks, GST rate changes on aluminium goods | CBIC customs tariff notifications (`https://www.cbic.gov.in` -> Customs -> Notifications -> Tariff), Finance Act schedules; PIB Ministry of Finance releases | Use the notification's own "dated" line and effective date; record the date the change was announced/effective in `notes`. |
| trade_remedy | DGTR initiations/final findings and Ministry of Finance ADD/CVD/safeguard notifications on aluminium products (e.g. flat-rolled products, foil) | DGTR (`https://www.dgtr.gov.in`) final findings; CBIC customs `(ADD)` notifications | The Finance Ministry **notification date** is the market-relevant date; DGTR recommendation dates are separate events. |
| quality_order | BIS Quality Control Orders on aluminium products and their deferrals | BIS (`https://www.bis.gov.in`), Gazette of India (`https://egazette.gov.in`), DPIIT/Commerce press releases | Gazette S.O. number and date. Search results this session described multiple orders (2023, 2024 amendment, 2025, 2026, a Second Order of 2026) and **disagree** on details, so each must be confirmed in the gazette itself. |
| rbi | Repo-rate changes and off-cycle actions, major MPC statements | RBI press releases (`https://www.rbi.org.in` -> Press Releases), MPC resolutions | RBI page header date. |
| mcx | Aluminium/mini contract launches, lot-size or tick changes, trading-hour changes, delivery-centre changes | MCX circulars (`https://www.mcxindia.com` -> Circulars) | Circular date and number. (Not probed this session; MCX WAF makes automated probing risky, so do this by hand in a browser.) |
| other_india | Export/import restrictions, big plant outages, COVID lockdown start, demonetisation | PIB / Ministry releases | Release date on PIB. |

### Examples checked this session
| Event | Date | Category | Source URL | Status |
|-------|------|----------|------------|--------|
| RBI MPC repo rate cut by 75 bp to 4.40% (from 5.15%), off-cycle | 2020-03-27 | rbi | `https://www.rbi.org.in/commonperson/English/Scripts/PressReleases.aspx?Id=3191` | **Verified**: page fetched; title "Seventh Bi-monthly Monetary Policy Statement, 2019-20 Resolution of the Monetary Policy Committee (MPC)", date March 27, 2020, text "reduce the policy repo rate under the liquidity adjustment facility (LAF) by 75 basis points to 4.40 per cent" |
| Provisional anti-dumping duty on aluminium foil (up to 80 micron) from China | Notification No. 02/2025-Customs (ADD) dated 2025-03-17 | trade_remedy | No primary (CBIC) URL found this session; secondary: `https://www.alcircle.com/news/after-us-india-now-slaps-china-with-an-anti-dumping-duty-on-aluminium-foil-exports-113561` | **Candidate**: the date and notification number agree across several secondary sources; the CBIC PDF must be located and cited before it is committed |
| Definitive anti-dumping duty on the same foil | Notification No. 15/2025-Customs (ADD) dated 2025-06-19 | trade_remedy | secondary only (taxguru / taxscan results) | **Candidate**, same requirement |
| BIS Aluminium and Aluminium Alloy Products (Quality Control) Order, 2023 (S.O. 3846(E)) | 2023-08-31 | quality_order | secondary only | **Candidate**: sources agree on S.O. number/date but not on later orders; gazette needed |
Budget 2021-22 and aluminium scrap duty: a web search found the industry asking for a duty **increase** and a PIB release about **copper** scrap; it did **not** confirm any aluminium duty change. Do not include that as an aluminium event without the Finance Act schedule.

### Executor procedure (for the plan)
1. Generate candidates by category using the primary sources above; for each write `date` (ISO, the announcement or notification date), `title` (neutral wording, no causal claims), `category`, `source_url` (a page the executor actually opened) and `notes` (what exactly changed, plus any date ambiguity such as announced vs effective).
2. Reject any row without a fetched, readable source. Mark uncertain rows `needs-check` in a **separate working file** (not in the seed), and keep only verified rows in the seed.
3. Cross-check dates against the spot data: an event on a weekend or a market holiday is legitimate but must say so in `notes` (6 weekend trading rows exist in the 10-year spot data, so Saturday/Sunday dates are possible for MCX; Phase 9 maps events to the next session).
4. Stop at a `checkpoint:human-verify`: show Ankesh the table with source links; only after approval write `data/events_seed.csv` (committed) and run the import. Target about 25 rows, but **fewer verified rows beat 25 padded ones**; the importer must work with an empty or short file, so success criterion 3 can be demonstrated even if the review shrinks the list.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Schema versioning | A custom "migrations" table | `PRAGMA user_version` (D-04) | Atomic with the DDL when run inside `BEGIN IMMEDIATE` (tested) |
| Splitting `.sql` files | A regex on `;` | `sqlite3.complete_statement()` accumulation | Triggers contain `;` inside `BEGIN ... END` |
| CSV parsing | `str.split(",")` | stdlib `csv.DictReader` (UTF-8 with `utf-8-sig` to tolerate a BOM) | Quoted commas in titles and notes |
| ISO date validation | Regex | `datetime.date.fromisoformat` | Exact rejection of impossible dates |
| Time-zone conversion | `timedelta(hours=5.5)` | `zoneinfo.ZoneInfo("Asia/Kolkata")` plus `tzdata` (already a pandas dependency, 2026.6 in the lock) | Windows needs `tzdata` for `zoneinfo` |
| Lock file / locked install | Hand-pinned `requirements.txt` | `uv.lock` (+ `uv export` if a pip fallback is wanted) | 40 transitive packages resolved in <1 s |
| Retry on flaky MCX | A tight retry loop | Single attempt, longer pause, stop the MCX source for the run | The WAF block lasts minutes and retries extend it |

## Common Pitfalls

### Pitfall 1: Reading MCX 403/404 as "the library is broken"
**What goes wrong:** After a few rapid calls MCX returns 403, then mcx-data's `_get` raises `HTTP 404 ... MCX endpoint not found. The MCX API URL may have changed again`. The same endpoint worked a minute earlier.
**Why:** Akamai WAF rate limiting; the 404 message is mcx-data's own (it maps any 404 to "URL changed").
**How to avoid:** throttle (one call per >=10 s), cap calls per run, treat 403/404 as `blocked`, record `status=blocked` in the manifest and **wait**; never loop. Phase 2's pipeline should also run MCX last or first-and-once (decision for Phase 2).
**Warning signs:** a run that succeeds on call 1-2 and fails on 3+.

### Pitfall 2: Date semantics (UTC vs IST, MM/DD vs DD/MM)
**What goes wrong:** spot `Date` is UTC wall-clock; bhavcopy `Date` is `MM/DD/YYYY` (11 Dec 2026 prints as `12/11/2026`); RBI dates have no time zone; PIB items have no date.
**How to avoid:** a tiny `dates.py` helper that returns an IST `date` and is unit-tested on fixture rows (`2026-12-11 11:54:42` UTC -> 2026-12-11 IST; `12/11/2026` -> `2026-12-11`; an IST-after-18:30 row would roll the UTC date back by a day, so also test `2026-12-11 19:00:00` UTC -> 2026-12-12 IST).
**Warning signs:** off-by-one-day joins, or a day appearing both as Dec 11 and Dec 12.

### Pitfall 3: `executescript` and half-applied migrations
Tested: a failing multi-statement script left a table behind. Use the `BEGIN IMMEDIATE` runner above and a test that injects a failing migration and asserts nothing persisted and `user_version` unchanged.

### Pitfall 4: `INSERT OR REPLACE` bypasses delete/blank-out guards
Tested: it succeeded and blanked `source_url`. Set `recursive_triggers=ON`, use only fill-only upserts, and add the static destructive-SQL scan (also scan any `.sql` migration for `DROP`, `DELETE`, `ALTER TABLE ... DROP`, `RENAME` as the D-04 "only add" rule; allow `CREATE TRIGGER`/`CREATE INDEX`/`ALTER TABLE ... ADD COLUMN`).

### Pitfall 5: NaN Close rows and silent NaN/NaT binding
Yahoo returns the latest day with NaN Close (real OHL/Volume). Reject/NULL them; never write NaN over a value; convert `nan -> None`; do not bind pandas `Timestamp`/`NaT`.

### Pitfall 6: Windows console encoding kills the job
Reproduced twice: printing a Hindi PIB title (`UnicodeEncodeError: 'charmap' codec can't encode characters`) raised from a plain `python` run where stdout is a pipe using cp1252. Fix: `set PYTHONUTF8=1` in `update.bat`/`run.bat` and open files with `encoding="utf-8"`. Note for tests: `python -I` ignores `PYTHONUTF8`, so use `-X utf8` with `-I`.

### Pitfall 7: Fixture and spike run contamination
Downloaded content is untrusted data. Keep raw payloads under `data/raw/spike/` (git-ignored), never execute or `eval` anything from them, read JSON with `json`, and run analysis scripts from a different directory than the downloads (a planted `json.py` would shadow stdlib).

### Pitfall 8: Package data for migrations
`.sql` files inside the package are found by editable installs but not by a plain wheel install unless declared in `package-data`. Read them with `importlib.resources.files("mcx_research.store.migrations")`.

### Pitfall 9: pandas 3 deprecation warnings
`DatetimeIndex.dayofweek`/`Timestamp.dayofweek` raise `Pandas4Warning` ("deprecated and will be removed in a future version. Use ... day_of_week"). Use `day_of_week`; do not set `filterwarnings = error` without handling this.

### Pitfall 10: Lock resolved for the wrong interpreter
`uv lock` picked CPython 3.13.12 because it is also installed. Add `.python-version` = `3.14` and `requires-python = ">=3.12"`; run `uv sync --frozen --python 3.14` (done in `run.bat`).

## Code Examples

### `connect()` (extend `db.py`; existing function quoted)
Existing: `def connect(path=DB_PATH) -> sqlite3.Connection: path.parent.mkdir(parents=True, exist_ok=True); return sqlite3.connect(path)` `[VERIFIED: src/mcx_research/db.py:8-10]`.
```python
# Source: pattern verified in scratch run 2026-12-12 (WAL returned 'wal'; recursive_triggers behaviour tested)
def connect(path=DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None, timeout=5.0)  # explicit transactions
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")      # persistent in the DB file
    conn.execute("PRAGMA busy_timeout=5000")     # per connection
    conn.execute("PRAGMA foreign_keys=ON")       # per connection
    conn.execute("PRAGMA recursive_triggers=ON") # per connection: makes REPLACE fire delete triggers
    migrate(conn)
    return conn
```

### Migration 001 (additive only)
```sql
-- 001_events.sql  (the executor finalises; sketch)
CREATE TABLE events (
  event_id    INTEGER PRIMARY KEY,
  event_key   TEXT NOT NULL UNIQUE,   -- sha1/slug of date + '|' + normalised title; makes re-import idempotent
  date        TEXT NOT NULL CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
  category    TEXT,
  title       TEXT NOT NULL,
  source_url  TEXT,
  notes       TEXT,
  origin      TEXT NOT NULL DEFAULT 'seed',   -- seed | user | import
  recorded_at TEXT NOT NULL                   -- UTC ISO; hindsight guard from ARCHITECTURE.md
);
CREATE INDEX idx_events_date ON events(date);
CREATE TRIGGER events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'events are never deleted'); END;
CREATE TRIGGER events_no_blank BEFORE UPDATE ON events
WHEN (old.category   IS NOT NULL AND old.category   <> '' AND (new.category   IS NULL OR new.category   = ''))
  OR (old.source_url IS NOT NULL AND old.source_url <> '' AND (new.source_url IS NULL OR new.source_url = ''))
  OR (old.notes      IS NOT NULL AND old.notes      <> '' AND (new.notes      IS NULL OR new.notes      = ''))
BEGIN SELECT RAISE(ABORT, 'stored values are never blanked'); END;
```
Event key: normalise title with `casefold()`, collapse whitespace and strip punctuation so trivial edits do not create a duplicate; **key on date + normalised title only** (not category/source_url, which may be refined).

### Events import (idempotent, fill-only, conflicts reported)
```python
# Sketch; conflict handling per policy D. Source: tested pattern from scratch run
SQL = """
INSERT INTO events(event_key,date,category,title,source_url,notes,origin,recorded_at)
VALUES (?,?,?,?,?,?,?,?)
ON CONFLICT(event_key) DO UPDATE SET
  category   = COALESCE(NULLIF(events.category,''),   NULLIF(excluded.category,'')),
  source_url = COALESCE(NULLIF(events.source_url,''), NULLIF(excluded.source_url,'')),
  notes      = COALESCE(NULLIF(events.notes,''),      NULLIF(excluded.notes,''))
"""
# Report: inserted = total_changes delta by INSERT; filled = rows whose blank column got a value;
# conflicts = existing non-blank != incoming non-blank (counted and printed, not applied);
# rejected = rows failing validation, each with a reason (bad date, empty title, no source_url).
```
Validation to enforce at import: ISO `date`, year >= 2016, non-empty title, `source_url` starting `http`; a row without `source_url` is **rejected with a reason** (the "no event without a source" rule).

### Idempotency/zero-row test shape
```python
def test_reimport_adds_zero_rows(tmp_path):
    conn = connect(tmp_path / "t.db")
    r1 = import_events(conn, FIXTURE_CSV); r2 = import_events(conn, FIXTURE_CSV)
    assert r1.inserted == 3 and r2.inserted == 0
    assert count(conn, "events") == 3
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `DatetimeIndex.dayofweek` | `.day_of_week` | pandas 3.x deprecation (`Pandas4Warning`, observed) | avoid warnings in new code |
| nanosecond-only datetime index | `datetime64[s]` observed for yfinance output under pandas 3.1.2 | pandas 3 | do not assume `ns` when converting to text/ints |
| `yfinance` `auto_adjust` default True (per prior research) | pass `auto_adjust=False` explicitly | yfinance 1.x | store unadjusted `Close` plus `Adj Close` |

**Deprecated/outdated:** `sqlite3` default datetime adapters (deprecated since 3.12) - bind ISO text; mcx-data README column names (not the truth, see source notes).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Budget dates (2016-02-29, 2017-02-01, 2018-02-01, 2019-02-01, 2019-07-05, 2020-02-01, 2021-02-01, 2022-02-01, 2023-02-01, 2024-02-01, 2024-07-23, 2025-02-01, 2026-02-01) | Events | Only the 2020-02-01 Saturday session is corroborated by the spot data (a 2020-02-01 Saturday row exists); others are from memory and must be checked at indiabudget.gov.in before inclusion |
| A2 | RBI feed `pubDate` has no tz and is IST | Source notes | Dates shift by 5.5 h; low impact for date-only use |
| A3 | The VEDL -64.9% day on 2026-04-30 is a corporate restructuring | Yahoo | Cause only; the effect (fake return) is observed |
| A4 | MCX aluminium spot may exist before 2016 | Spot | Backfill depth could exceed 10 years; harmless |
| A5 | ALUMINIUM = 5 t lot and ALUMINI = 1 t lot | Spot/bhavcopy | Derived from the volume/`VolumeInThousands` ratio; confirm from MCX contract specs by hand |
| A6 | MCX WAF block lasts about 4-5 minutes | Spike design | Longer/shorter waits; only affects spike pacing |
| A7 | PIB ModId=6 is the press-release feed | Official feeds | Wrong module would give the wrong archive in Phase 2 |
| A8 | `GET /GetDateWiseBhavCopy` / `/GetCommoditywiseBhavCopy` actually return past-date data (seen only in the page's JavaScript, never called) | Past-date bhavcopy | Phase 2 collection strategy and whether DATA-03 can be backfilled; spike must confirm with one saved past-date response |

## Open Questions (RESOLVED)

Each question below names the plan task that answers it (a live probe, a checkpoint where Ankesh decides, or a recorded decision). Where a probe can be blocked (MCX), the answering task also names its fallback, so every question ends with a recorded answer.

1. **Past-date bhavcopy endpoint**
   - Known: mcx-data has no date parameter; `BhavCopy.js` (read) calls `GET /GetDateWiseBhavCopy` (`InstrumentName`, `fromDate`) and `GET /GetCommoditywiseBhavCopy` (`InstrumentName`, `Symbol`, `Expiry`, `fromDate`, `toDate`); the date picker minimum is 2003-01-01.
   - Unclear: the `fromDate` string format (`convertDateFormat` not read), whether past dates really return data and how far back.
   - Recommendation: the spike tests **one** past-date call (e.g. a 2021 date) with the warmed mcx-data session; record the outcome in `docs/sources/mcx_bhavcopy.md`. If past dates work, Phase 2 can backfill missed nights; if not, nightly collection is the only source and every missed night is lost.
   - → resolved by: 01-06 Task 3, steps 6-7 (probe: at most 2 `mcx-bhavcopy-past` requests, outcome, URL and parameters saved in the manifest and 01-06-SUMMARY; if MCX blocks, the 01-06 blocker names the missing sub-command and the IST re-run date, and the plan completes in a second session) and 01-09 Task 2 (decision recorded: the `Past-date bhavcopy:` line in `docs/sources/mcx_bhavcopy.md`, one of works / does not work / blocked, untested / untested).
2. **True earliest MCX spot date** (before 2016): one probe call.
   - → resolved by: 01-06 Task 3, step 4 (probe: `mcx-spot` request (b), 01/01/2005 to 31/12/2015, result in the manifest and 01-06-SUMMARY) and 01-09 Task 2 (recorded in the "Earliest date" section of `docs/sources/mcx_spot.md`).
3. **Value-revision policy** (C for prices, D for events) - needs Ankesh's confirmation (see "Decisions needing Ankesh").
   - → resolved by: 01-07 Task 1 (checkpoint: Ankesh chooses N1, including any extra Phase 1 migration); recorded by 01-07 Task 2 as a dated note under D-04 in 01-CONTEXT.md, and by 01-09 Task 2 in `docs/sources/README.md`.
4. **Whether to include global-event categories** (US tariffs, Fed, China) in the events list.
   - → resolved by: 01-10 Task 2 (checkpoint: Ankesh's N3 answer; default India-only, no "global" category); applied by 01-10 Task 3 (adds "global" to `EVENT_CATEGORIES` only if he includes global rows).
5. **Should `run.bat` require uv?** Recommended yes (uv is installed); alternative is a pip path from `uv export`.
   - → resolved by: 01-01 Task 1 (checkpoint: Ankesh confirms the install tool, N2, before anything is installed).
6. **PIB feed content**: only one module/region combination was verified; ministry-filtered feeds (Mines, Finance, Commerce) might exist and be more relevant than the all-ministry stream.
   - Decision (recommended default, recorded in Phase 1): the v1 PIB source is the English all-ministry press-release feed already verified (`https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3`). Ministry-filtered feeds (Mines, Commerce and Industry, Finance) are a note-only follow-up for Phase 2, which decides whether to add any. No loader or schema choice is made here.
   - → resolved by: 01-06 Task 3, step 1b (probe: one fetch of PIB's own RSS listing page, then one fetch of each Mines, Commerce and Industry or Finance feed URL the page lists, at most 3; the SUMMARY records which URLs respond, their item counts and language, or "not listed") and 01-09 Task 3 (decision recorded: the `PIB feed decision:` line in `docs/sources/pib_rss.md`, citing the probe result).

## Decisions Needing Ankesh's Confirmation

| # | Decision | Recommendation | Why it needs him |
|---|----------|----------------|------------------|
| N1 | Value-revision policy for later data | Events: first non-blank wins, conflicts reported. Prices: last real value wins plus append-only revision trail | Every later upsert inherits it; it governs what "never lose data" means for corrections |
| N2 | uv as the install tool (`uv.lock`, `.python-version`, `run.bat` calls `uv sync --frozen`) | Yes | Adds a tool he must keep installed (already present, uv 0.11.2) |
| N3 | Events list content and whether any global events are included | Review step is mandatory; default India-only categories | He reviews every row |
| N4 | Raw retention beyond spike samples | Keep spike raws and the MCX bhavcopy daily raw (Phase 2) in git-ignored `data/raw/`; do not keep Yahoo/Google News raw responses beyond the spike | Disk and the "bhavcopy cannot be re-fetched" risk |
| N5 | Triggers that forbid deleting events | Keep for v1; revisit if he wants a delete feature | It deliberately blocks removal of mistakes |
These are Claude's-discretion items inside CONTEXT.md, not new architecture; they are listed so the plan presents them for a quick confirmation rather than silently locking them.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | Everything | yes | 3.14.3 (also a 3.13.12 interpreter exists) | - |
| uv | Lock/sync | yes | 0.11.2 | `pip install -e .` + exported pinned file |
| Node / npm | Not needed (no frontend, D-02) | not probed | - | - |
| SQLite FTS5, WAL, upsert | Store | yes | 3.50.4 | - |
| Network to MCX | Spike | yes, rate-limited (403/404 bursts) | - | Wait 5 min; spike per source; manual CSV from the MCX site if blocked |
| Network to Yahoo / Google News / RBI / SEBI / PIB | Spike | yes | - | - |
| Windows Task Scheduler | Phase 2 | not needed now | - | - |
| Git | commits | yes (repo clean at start) | - | - |

**Missing dependencies with no fallback:** none. **Missing with fallback:** none required for Phase 1.

## Validation Architecture

> `.planning/config.json` has `workflow.nyquist_validation: true` `[VERIFIED: config.json]`.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` with `testpaths = ["tests"]`, `pythonpath = ["src"]` `[VERIFIED: pyproject.toml:28-30]` |
| Quick run command | `uv run --frozen pytest -x -q` (or `.venv\Scripts\python.exe -X utf8 -m pytest -x -q`) |
| Full suite command | `uv run --frozen pytest -q` |
| Network rule | **No test touches the live network.** Live checks live only in `scripts/source_spike.py` and its manual run. |

### Phase Requirements -> Test Map

| Req / Criterion | Behavior | Test Type | Automated Command | File Exists? |
|-----------------|----------|-----------|-------------------|-------------|
| SC1 (install from lock + smoke) | `import pandas, numpy, sklearn, mcxdata, yfinance, feedparser, requests`; Python is 3.14; SQLite has FTS5 and WAL; `uv.lock` exists | smoke | `pytest tests/test_env_smoke.py -q` | Wave 0 (new). Existing `tests/test_skeleton.py` (2 tests) must keep passing `[VERIFIED: tests/test_skeleton.py]` |
| SC1 (fresh install) | A clean `.venv` from the lockfile succeeds | manual-once + script | `uv sync --frozen --python 3.14` in a scratch clone, then `pytest -q` (record result in the plan summary) | manual (one-time per phase) |
| SC2 (each source has a raw sample + note) | A manifest lists every v1 source with a file that exists; each `docs/sources/<source>.md` exists and contains the required headings (Columns, Units, Earliest date, Rows per day, Quirks) | unit (file checks) | `pytest tests/test_source_notes.py -q` | Wave 0 (new) |
| SC2 (shape assertions from fixtures) | Trimmed fixtures parse to the documented columns: spot (`Commodity, Unit, Location, Spot Price (Rs.), Up/Down, Date`), bhavcopy raw columns, Yahoo columns, RSS entry keys; spot fixture proves: UTC->IST date helper, location switch rows, duplicate-session rows | unit | `pytest tests/test_source_fixtures.py -q` | Wave 0 (new) |
| SC2 (aluminium name) | A test asserts `ALUMINIUM` != `ALUMINI` selection logic on the bhavcopy fixture (6 contracts each; filter by exact stripped symbol) | unit | same file | Wave 0 |
| SC3 (events in DB, listable) | Import a fixture CSV -> `list_events()` returns rows ordered by date; importer works on header-only and 1-row files | unit | `pytest tests/test_events_import.py -q` | Wave 0 |
| SC3 (re-import adds zero) | Import twice -> second `inserted == 0`, row count unchanged | unit | same | Wave 0 |
| SC3 (real seed) | After the reviewed seed is committed: `import_events(conn, EVENTS_SEED)` twice on a temp DB, count unchanged, every row has `source_url` and year >= 2016 | unit | `pytest tests/test_seed_file.py -q` | Wave 0; passes trivially on header-only seed |
| SC4 (blank/missing never overwrite) | Upsert with NULL/''/NaN values leaves stored row identical (compare full row before/after) | unit | `pytest tests/test_upsert_fill_only.py -q` | Wave 0 |
| SC4 (no delete) | `DELETE FROM events` raises; `UPDATE ... SET category=NULL` raises; `INSERT OR REPLACE` raises with `recursive_triggers=ON` | unit | `pytest tests/test_db_guards.py -q` | Wave 0 |
| SC4 (no destructive SQL anywhere) | Static scan of `src/**/*.py` and `src/**/migrations/*.sql` for `DELETE FROM`, `DROP `, `TRUNCATE`, `REPLACE INTO`, `OR REPLACE`, `RENAME`; allow-list only the guard triggers' text | unit (static) | `pytest tests/test_no_destructive_sql.py -q` | Wave 0 |
| D-04 (migrations) | Fresh DB reaches `user_version == 1`; second `connect()` is a no-op; a failing migration rolls back fully; two connections racing both end at version 1 | unit | `pytest tests/test_db_migrations.py -q` | Wave 0 |
| D-01 (WAL + concurrent reader/writer) | `PRAGMA journal_mode` returns `wal`; a reader sees committed data while a writer holds a transaction | unit | same | Wave 0 |

### Sampling Rate
- **Per task commit:** `pytest -x -q` (all tests run in well under 30 s; no network).
- **Per wave merge:** `pytest -q` plus `ruff` only if ruff is added (not required this phase).
- **Phase gate:** full suite green, plus the one-time fresh-install drill (clean clone, `uv sync --frozen --python 3.14`, `pytest -q`), plus a manual re-run of `scripts/source_spike.py` evidence review (human checkpoint) before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `tests/test_env_smoke.py`, `tests/test_db_migrations.py`, `tests/test_db_guards.py`, `tests/test_upsert_fill_only.py`, `tests/test_events_import.py`, `tests/test_seed_file.py`, `tests/test_no_destructive_sql.py`, `tests/test_source_notes.py`, `tests/test_source_fixtures.py`
- [ ] `tests/fixtures/` trimmed samples: spot (a few rows from each location era incl. a duplicated session pair and the 2019-02-28/2019-03-01 and 2021-02-26/2021-03-01 boundaries, plus one raw-JSON row with `FormattedTime`), bhavcopy (the 12 ALUMINIUM/ALUMINI FUTCOM rows incl. zero-OHLC far contracts and padded symbols), Yahoo (a few rows incl. a NaN-Close row), RSS (2-3 items each from RBI, SEBI, PIB, Google News)
- [ ] Framework: pytest already declared; add `[dependency-groups] dev = ["pytest>=9"]` (the existing `[project.optional-dependencies] dev` also works with uv: `uv sync --extra dev`)

## Security Domain

> `security_enforcement` is enabled in config (`workflow.security_enforcement: true`, `security_asvs_level: 1`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No users or login in this phase; no server |
| V3 Session Management | no | None |
| V4 Access Control | no | Single local user; DB file is local, git-ignored |
| V5 Input Validation | **yes** | Validate events CSV rows (ISO date, year range, non-empty title, `http(s)` URL, max field lengths); validate every fetched frame before any write; **parameterised SQL only** (`?` placeholders); the only f-string SQL allowed is `PRAGMA user_version={int}` with a Python `int` |
| V6 Cryptography | no | Use `hashlib.sha1`/`sha256` only for non-security keys and manifest checksums |
| V12/V14 Data & config | yes (local) | `data/`, `logs/`, `*.db` stay out of git (`.gitignore` verified); tests use `tmp_path` DBs; never commit the real DB or raw bulk data |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SQL injection via CSV/feed text | Tampering | Parameter binding everywhere; no string-built SQL from data |
| Malicious/oversized remote content (7 MB bhavcopy page, HTML in RSS) | DoS/Tampering | Timeouts on every request, size sanity cap, parse JSON with `json` only, treat feed text as inert plain text, never `eval`/`exec` |
| Untrusted downloaded files executing code | Elevation | Keep raw downloads in `data/raw/`, never import from that directory, run scripts from a different directory, use `python -I -X utf8` for analysis of raw files |
| Data loss by destructive write | Tampering | additive migrations, triggers, `recursive_triggers=ON`, static SQL scan |
| Supply chain (new single-maintainer `mcx-data`) | Tampering | pin exactly (`==1.2.0`) in the lock, review the package source (I read `fetcher.py`/`session.py`; it talks only to `www.mcxindia.com`), keep it behind a loader interface |
| Secrets | Info disclosure | None used (no accounts); `.env` already ignored |

## Sources

### Primary (HIGH confidence)
- Live runs on this PC, 2026-12-12: mcx-data 1.2.0 (`get_spot_archive`, `get_spot_recent`, `list_commodities`, bhavcopy page fetch), yfinance 1.8.0, requests + feedparser against Google News, RBI, SEBI, PIB.
- mcx-data package source read from the installed wheel: `mcxdata/fetcher.py`, `mcxdata/mcx.py`, `mcxdata/session.py` (endpoints `https://www.mcxindia.com/GetSpotMarketPrice`, `/GetSpotMarketArchive`, `/market-data/bhavcopy`; date parsing; WAF retry behaviour).
- Scratch experiments: `uv lock`/`uv sync`; sqlite WAL/FTS5/upsert/trigger/migration tests.
- Repo files read this session: `.planning/phases/01-.../01-CONTEXT.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`, `.planning/research/PITFALLS.md`, `ARCHITECTURE.md`, `src/mcx_research/{db,paths,config}.py`, `pipeline/update.py`, `tests/test_skeleton.py`, `pyproject.toml`, `update.bat`, `data/events_seed.csv`, `.planning/config.json`.
- RBI press release (fetched): https://www.rbi.org.in/commonperson/English/Scripts/PressReleases.aspx?Id=3191
- PyPI JSON for first-upload dates and repo links of the eight packages.

### Secondary (MEDIUM confidence)
- Web search summaries on the aluminium foil anti-dumping duty (notification numbers 02/2025 and 15/2025-Customs (ADD)) and BIS aluminium QCOs: https://www.alcircle.com/news/after-us-india-now-slaps-china-with-an-anti-dumping-duty-on-aluminium-foil-exports-113561 and others; not checked at the primary (CBIC/gazette) source.
- https://www.indiabudget.gov.in/doc/budget_speech.pdf (existence and date of the 2025-26 speech from search snippet).

### Tertiary (LOW confidence)
- Budget dates in A1, MCX lot sizes (A5), VEDL cause (A3).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - installed and imported from the lockfile on this PC.
- Source behaviour: HIGH for what was observed; MEDIUM for MCX bhavcopy history (endpoint not yet found) and for how long the MCX block lasts.
- Store architecture: HIGH - every non-obvious claim was tested in a scratch SQLite.
- Events: MEDIUM - procedure is sound; only one event is verified at a primary source.

**Research date:** 2026-12-12
**Valid until:** about 7 days for source behaviour (free scraped sources change); 30 days for the store and tooling guidance.
