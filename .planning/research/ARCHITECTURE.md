# Architecture Research

**Domain:** Personal commodity-price research app (free-data ingestion, local store, analysis, direction model, web UI)
**Project:** MCX Aluminium Research
**Researched:** 2026-12-12
**Confidence:** MEDIUM-HIGH. The structural patterns (adapter loaders, idempotent upserts, tall time-series tables, walk-forward/purged splits) are well-established engineering practice, written from domain knowledge rather than a fresh survey of docs. Source-specific behaviour (MCX/Yahoo/bhavcopy timing, Python 3.14 wheels) is MEDIUM or LOW and flagged inline.

> Items marked **[OPEN - user to confirm]** are decisions the user reserved. Options and trade-offs are given. This file does not decide them. The component boundaries and build order are written so that they hold whichever option is chosen.

---

## Standard Architecture

This kind of system is almost always a **batch ETL into a local analytical store, with a thin read layer on top**. It is not a streaming system. Data arrives once or twice a day, volume is tiny, and the hard parts are (1) fragile free sources, (2) aligning series that trade on different calendars and time zones, and (3) not fooling yourself in the model. The structure follows from those three.

### System Overview

```
 EXTERNAL (unreliable, unofficial)
 ┌────────┐ ┌─────────────┐ ┌───────┐ ┌──────┐ ┌─────────────┐ ┌──────────────┐
 │ MCX    │ │ MCX bhavcopy│ │ Yahoo │ │ FRED │ │ Google News │ │ RBI/PIB/SEBI │
 │ spot   │ │ (daily CSV) │ │       │ │ CSV  │ │ RSS         │ │ /Fed RSS     │   + events_seed.csv
 └───┬────┘ └──────┬──────┘ └───┬───┘ └──┬───┘ └──────┬──────┘ └──────┬───────┘
     │             │            │        │            │               │
═════╪═════════════╪════════════╪════════╪════════════╪═══════════════╪═══════════
 INGESTION  (writes; runs from CLI, Task Scheduler, or the UI button via subprocess)
 ┌───▼─────────────▼────────────▼────────▼────────────▼───────────────▼───────┐
 │ loaders/*   one module per source: fetch + normalise -> DataFrames          │
 │             NO database access, NO logging policy, NO retries policy        │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ pipeline/update.py   the only writer. For each enabled watchlist item:      │
 │   plan since-date -> call loader -> validate -> upsert (1 txn) -> fetch_log │
 │   exceptions caught PER ITEM; failure = skip + log, never abort the run     │
 │ pipeline/derive.py   after loaders: derived series (COMEX Rs/kg), joins     │
 └──────────────────────────────────────┬──────────────────────────────────────┘
                                        │ writes
═══════════════════════════════════════╪════════════════════════════════════════
 STORE                                  │
 ┌──────────────────────────────────────▼──────────────────────────────────────┐
 │ SQLite  data/mcx_research.db  (WAL mode)                                    │
 │  watchlist_items · series · bars · mcx_contracts · articles · article_hits  │
 │  events · fetch_runs · fetch_log · model_runs · model_predictions · ...     │
 │ data/raw/ (archived raw bhavcopy CSVs)   data/models/ (joblib artefacts)    │
 └───────┬───────────────────────────────────────────────────────▲─────────────┘
         │ read-only (store/ repositories)                        │ writes model_* only
═════════╪════════════════════════════════════════════════════════╪══════════════
 CORE (pure Python, no I/O except via store/, no web imports)      │
 ┌───────▼───────────────────────────────────────────────────────┴─────────────┐
 │ analysis/panel.py   aligned daily panel: calendar, as-of join, availability │
 │ analysis/*          returns, correlation, lead/lag, event study, news stats │
 │ models/*            dataset build, split, baselines, LR/GB, evaluate        │
 │ services/*          use-case functions: "overview()", "correlations(...)"   │
 │                     compose store + analysis -> JSON-ready dicts            │
 └───────┬─────────────────────────────────────────────────────────────────────┘
         │ plain Python calls
═════════╪═══════════════════════════════════════════════════════════════════════
 DELIVERY  [OPEN - frontend]
 ┌───────▼─────────────┐   JSON    ┌──────────────────────────────────────────┐
 │ API (FastAPI)       │◄─────────►│ Frontend (browser)                       │
 │ thin routes, job    │           │ 7 pages: Overview Prices Correlations    │
 │ endpoint for update │           │ News Events Model Tracking               │
 └─────────────────────┘           └──────────────────────────────────────────┘
   (omit this box if a pure-Python UI framework is chosen: it calls services/* directly)
```

**Dependency rule (the whole architecture in one line):** imports point *downwards only* - frontend → api → services → (analysis, models) → store → db. `loaders/` import nothing from the project except their own result types. `pipeline/` is the only module that writes source data. Nothing in `analysis/` or `models/` touches the network or the UI.

### Component Responsibilities

| Component | Responsibility | Typical Implementation | Talks to |
|-----------|----------------|------------------------|----------|
| `config.py` / `paths.py` | Read TOML settings, resolve data/log paths | `tomllib` (stdlib, read-only) | everyone (read) |
| `db.py` + `store/` | Connection factory (WAL, busy_timeout, row factory), numbered migrations, repository functions (typed read/write helpers). The ONLY place with SQL | stdlib `sqlite3` + pandas `read_sql`; `PRAGMA user_version` + `migrations/NNN_*.sql` | SQLite file |
| `loaders/<source>.py` | Fetch one source, normalise to the project's frame shapes, return `LoaderResult`. Pure fetch+shape | `requests`, `yfinance`, `feedparser`, `mcx-data`; one registry dict in `loaders/__init__.py` | internet only |
| `pipeline/update.py` | Orchestrate a run: lock, load watchlist, per-item incremental plan, call loader, validate, upsert, log; then derive step | Plain loop with try/except per item; `python -m mcx_research.pipeline.update` | loaders, store |
| `pipeline/derive.py` | Compute derived series from stored ones (COMEX Rs/kg = COMEX × USDINR ÷ 1000) | Pure function over panel, upsert result with `kind='derived'` | store |
| `analysis/panel.py` | Build the aligned daily table all analysis and the model use; single owner of calendar and availability rules | pandas `merge_asof` onto MCX trading-day index | store (read) |
| `analysis/*` | Stateless statistics: returns, rolling/lead-lag correlation, beta, event study, drawdown, news counts/tone | pure functions `DataFrame -> DataFrame` | nothing (inputs passed in) |
| `models/*` | Dataset construction, time split, baselines, LR/GB, metrics, persisted runs | scikit-learn `Pipeline`, joblib | store (read panel, write `model_*`) |
| `services/*` | One function per UI question; shapes results for transport (JSON-ready), caches | plain functions returning dicts / `pydantic` models | store, analysis, models |
| `api/` | HTTP surface: routes per page, update-job start/status | FastAPI + pydantic; no logic beyond parameter validation | services |
| Frontend | Render charts/tables, user interaction, tracking forms | **[OPEN]** see options below | api |

### Recommended Project Structure

Fits the existing skeleton (`src/mcx_research/{loaders,pipeline,analysis,models,config,db,paths}`); additions marked `+`.

```
mcx/
├── config/
│   ├── settings.toml            # data.backfill_years, model.train_end/test_year/horizons
│   └── watchlist.toml           # seed set of tracked items (see Watchlist storage)
├── data/                        # git-ignored except events_seed.csv
│   ├── mcx_research.db
│   ├── events_seed.csv
│   ├── raw/                     # + archived raw bhavcopy / feed payloads
│   └── models/                  # + joblib artefacts, one dir per model run
├── logs/
├── src/mcx_research/
│   ├── config.py  paths.py
│   ├── db.py                    # connect(), migrate()
│   ├── store/                   # + all SQL lives here
│   │   ├── migrations/001_init.sql ...
│   │   ├── series.py  bars.py  articles.py  events.py  runs.py  models.py
│   ├── loaders/
│   │   ├── base.py              # + LoaderResult, Loader protocol, error types
│   │   ├── mcx_spot.py  mcx_bhavcopy.py  yahoo.py  fred.py
│   │   ├── google_news.py  rss_feed.py  events_seed.py
│   ├── pipeline/
│   │   ├── update.py            # entry point for update.bat and the UI job
│   │   ├── plan.py              # + since-date / overlap / backfill logic
│   │   ├── validate.py          # + frame sanity checks before upsert
│   │   └── derive.py
│   ├── analysis/                # panel.py returns.py correlation.py events.py news.py stats.py
│   ├── models/                  # dataset.py split.py baselines.py fit.py evaluate.py registry.py
│   ├── services/                # + overview.py prices.py correlations.py news.py events.py model.py tracking.py
│   └── api/                     # + FastAPI app, routes, jobs.py  (only if a separate frontend)
├── frontend/                    # + only if a separate frontend; replaces app/ (Streamlit)
├── tests/
└── run.bat  update.bat
```

### Structure Rationale

- **`store/` as the sole SQL owner:** the DB engine decision stays reversible and a later hosted/Postgres version touches one package. Without it, SQL leaks into pages and the engine choice becomes sticky.
- **`loaders/` free of DB access:** a loader is testable with a saved fixture file; the pipeline can then apply identical validation, logging and error handling to all sources. This is the structure the user already confirmed ("one loader per source, one update pipeline").
- **`services/` between analysis and delivery:** keeps `analysis/` pure and lets the same use-case function serve a FastAPI route, a CLI report, or a Python-native UI. It is the seam that makes the frontend choice cheap to change.
- **`analysis/panel.py` as a single module:** calendar/availability logic is the #1 source of silent bugs (see Pitfalls below). It must exist exactly once, used by both the analysis pages and the model.

---

## Component Boundaries (what talks to what)

| From → To | Allowed? | Mechanism |
|-----------|----------|-----------|
| loader → internet | yes | HTTP/libs |
| loader → DB | **no** | returns frames; pipeline persists |
| pipeline → loaders, store | yes | direct calls |
| pipeline → analysis/models | only `derive.py` → `analysis/panel` | derived series are computed from stored data |
| services → store (read), analysis, models | yes | direct calls |
| services → store (write) | only: watchlist edits, events add/import, model runs | repository functions |
| api → services | yes | direct calls; **api never touches store or SQL** |
| frontend → api | yes | JSON over HTTP |
| frontend → SQLite file | **no** | never read the DB directly |
| UI "Update all data" → pipeline | via **subprocess** `python -m mcx_research.pipeline.update` | same code path as `update.bat`; job status polled |
| model → future data | **no** | enforced in `models/dataset.py` + tests (see Leakage section) |

---

## Open Decisions - Options (not decided here)

### [OPEN] Frontend framework

Everything below the API line (store, loaders, pipeline, analysis, models, services) is identical for all options. **Roadmap implication: phases covering ingestion, panel, analysis and model can start before this is decided; only the UI phase is gated on it.**

| Option | Shape | Pros | Cons / cost | Fits when |
|--------|-------|------|-------------|-----------|
| A. React (Vite + TypeScript) + FastAPI | SPA calling JSON API; charts via Plotly.js, ECharts, or TradingView `lightweight-charts` (good candlesticks). FastAPI can serve the built bundle so prod is one process | Truly "proper frontend"; best chart/table interactivity; skills transfer; clean path to a hosted/login version later | Two toolchains (Node + Python) on Windows; more code (API schemas + TS types + state); slower to first page | User wants a real frontend and is willing to own two stacks |
| B. FastAPI + Jinja2 + HTMX + Plotly.js | Server-rendered pages, partial updates via HTMX, charts as Plotly JSON | One toolchain (Python), no Node build, still a real multi-page web app, small surface | Less app-like interactivity for rich charts/forms; fewer off-the-shelf components | User wants "proper" but minimal moving parts on a single PC |
| C. Python-native UI framework (Dash, NiceGUI, or Reflex) | UI framework calls `services/*` directly; no separate API layer | Fastest to ship; Plotly native (Dash); one language, one process | Framework-coupled callbacks/state; weaker as a "separate frontend"; user may feel it is Streamlit-like | User prioritises speed and low code volume over frontend craft |

Notes that apply to A and B: add a `/api/update` endpoint that starts the pipeline subprocess and returns a job id, plus `/api/update/status` for polling. Binding the server to `127.0.0.1` only is the right default for a private single-user tool.

### [OPEN] Database engine

| Option | Fit for this project | Key risk |
|--------|---------------------|----------|
| **SQLite (WAL)** | Fits: zero install, single file, stdlib driver, `INSERT ... ON CONFLICT DO UPDATE` upserts, FTS5 for news search, one writer + many readers works while the UI is open and `update.bat` runs | Not columnar; irrelevant at this size (see Scaling) |
| DuckDB | Great analytical SQL and pandas/parquet interop; faster scans | **Cross-process locking:** a DuckDB file can be opened read-write by one process *or* read-only by several - not both. The app being open while Task Scheduler runs `update.bat` would collide. Also thin 3.14 wheel confidence (see Gaps) |
| Postgres | Best for the future hosted/login version | Needs a server install on a personal PC; overkill for v1 |

Recommendation to bring to the user if asked: SQLite in WAL mode, because the concurrent "UI open + scheduled updater" situation is a real operating condition and SQLite handles it natively. Keep SQL inside `store/` so a later Postgres swap is mechanical.

### [OPEN] Watchlist storage

The Tracking page requires adding/toggling items from the app, which means a write path. Two shapes:

| Option | How it works | Pros | Cons |
|--------|--------------|------|------|
| **TOML seed + DB runtime** | `watchlist.toml` is the starter set. Pipeline start-up (or first run) *syncs* it into `watchlist_items`: inserts keys not yet in DB, never overwrites user edits to `enabled`/params. The app edits only the DB. Runtime truth = DB | Safe concurrent writes from the UI; no file rewriting; user edits survive seed changes; fetch_log/series foreign keys point at real rows | Two places to look; need a clear rule for seed-removed items and an "export to TOML" if the user wants git-tracked config |
| TOML only | App edits rewrite `watchlist.toml` | Single human-readable, git-diffable source of truth | `tomllib` is read-only (needs `tomli_w` or `tomlkit` to write; comments/format lost without `tomlkit`); UI write races with `update.bat` reading; no natural FK target for series/log rows |

Whichever is chosen, a watchlist item should have this shape: `key` (stable slug, e.g. `yahoo:ALI=F`), `kind` (`instrument | search | feed | formula`), `source`, `params` (JSON: symbol, query, url, expression), `enabled`, `origin` (`seed | user`), `created_at`. One item may yield several series (the bhavcopy item yields close + OI).

### [OPEN] Model design

Architecture is independent of which estimators are used; what it must provide is in the Leakage section: a single dataset builder, a purged split, a persisted run record, and frozen scoring. Items for the model discussion that are *architectural* rather than statistical are listed under "Model timing and label definition" below.

---

## Storage Schema Shape

**Recommendation: tall (long) tables keyed by series, not a wide table with one column per instrument.** "Any MCX commodity, Yahoo ticker, FRED series, formula, news search or RSS feed can be added" means columns would change at runtime; a wide table needs a migration for each addition and is mostly NULL (different calendars). Build wide only in memory, in `analysis/panel.py` (pivot).

### Core tables (sketch, SQLite)

```sql
-- what the user tracks (runtime truth for the watchlist)
CREATE TABLE watchlist_items (
  item_id    INTEGER PRIMARY KEY,
  key        TEXT UNIQUE NOT NULL,          -- 'yahoo:ALI=F', 'news:aluminium India', 'rss:rbi'
  kind       TEXT NOT NULL,                 -- instrument | search | feed | formula
  source     TEXT NOT NULL,                 -- mcx | yahoo | fred | google_news | rss | formula
  params     TEXT NOT NULL,                 -- JSON
  enabled    INTEGER NOT NULL DEFAULT 1,
  origin     TEXT NOT NULL,                 -- seed | user
  created_at TEXT NOT NULL
);

-- one row per time series (heterogeneous metadata lives here, not in bars)
CREATE TABLE series (
  series_id  INTEGER PRIMARY KEY,
  key        TEXT UNIQUE NOT NULL,          -- 'mcx.aluminium.spot', 'yahoo.ALI=F.close'
  item_id    INTEGER REFERENCES watchlist_items,   -- NULL for derived
  kind       TEXT NOT NULL,                 -- raw | derived
  label      TEXT, unit TEXT, currency TEXT, -- 'INR/kg', 'USD/lb', ...
  group_tag  TEXT,                          -- price | fx | equity | rate | energy | ...
  availability TEXT NOT NULL DEFAULT 'same_day',  -- see "availability rule" below
  tz         TEXT                           -- exchange timezone of the 'date'
);

-- daily observations, tall: one row per (series, date)
CREATE TABLE bars (
  series_id     INTEGER NOT NULL REFERENCES series,
  date          TEXT NOT NULL,              -- 'YYYY-MM-DD' in the series' own exchange date
  open REAL, high REAL, low REAL,
  close         REAL NOT NULL,              -- canonical value; FRED/spot single values go here
  volume REAL, open_interest REAL,
  fetched_at    TEXT NOT NULL,              -- UTC ISO
  run_id        INTEGER REFERENCES fetch_runs,
  PRIMARY KEY (series_id, date)
) WITHOUT ROWID;
```

Design points:

- **`bars` with nullable OHLCV+OI beats an `(series_id, date, field, value)` EAV table** for this project: ~95% of series are OHLC or a single value, queries are "give me close for series X", and the EAV table triples row count and complicates candlesticks. Single-value series (FRED, MCX spot, derived) simply use `close`.
- **Store raw prices, not silently adjusted ones** (Yahoo `auto_adjust=False`; keep an optional `adj_close` column or a separate adjusted series for the equity series). Yahoo's adjusted history rewrites past values on every dividend/split, which makes stored history and model features drift between runs.
- **Derived series are first-class but recomputable** (`kind='derived'`, rows in `bars`): COMEX Rs/kg is then charted/correlated like any other series. Recompute the full derived range every run (cheap) so a corrected USD/INR value propagates.
- **MCX futures need their own raw table.** Store every contract row from each bhavcopy in `mcx_contracts(symbol, expiry, date, open, high, low, close, volume, open_interest, PRIMARY KEY(symbol, expiry, date))`, and archive the raw CSV under `data/raw/`. Derive the "near-month" series (and its roll rule) from it. Reason: history starts the day collection starts and cannot be re-fetched, so never store only a pre-interpreted near-month value.
- **Series key conventions** are stable slugs - they appear in config, model feature names and the API, so don't use autoincrement ids across boundaries.

### News and events

```sql
CREATE TABLE articles (
  article_id   INTEGER PRIMARY KEY,
  url_hash     TEXT UNIQUE NOT NULL,        -- sha1 of canonicalised URL (strip utm_*, fragments)
  title TEXT NOT NULL, url TEXT NOT NULL, source_name TEXT, summary TEXT,
  published_at TEXT,                        -- UTC; may be unreliable/NULL for some feeds
  first_seen_at TEXT NOT NULL,              -- UTC, when WE first fetched it  <-- the leakage-safe timestamp
  tone REAL                                 -- rough headline score, nullable, recomputable
);
CREATE TABLE article_hits (                  -- same article can match many searches/feeds
  article_id INTEGER REFERENCES articles, item_id INTEGER REFERENCES watchlist_items,
  PRIMARY KEY (article_id, item_id)
);
CREATE VIRTUAL TABLE articles_fts USING fts5(title, summary, content='articles', content_rowid='article_id');

CREATE TABLE events (
  event_id    INTEGER PRIMARY KEY,
  event_key   TEXT UNIQUE NOT NULL,         -- slug of date+title: makes seed re-import idempotent
  date        TEXT NOT NULL, title TEXT NOT NULL,
  category    TEXT,                         -- duty change | RBI | Fed | tariff | China | ...
  note TEXT, origin TEXT NOT NULL,          -- seed | user | import
  recorded_at TEXT NOT NULL                 -- when it was ADDED; needed to avoid hindsight leakage
);
```

- Free news sources forget items after a few weeks, so `first_seen_at` is the honest "when did this become knowable" timestamp. Use it (not `published_at`) for any future point-in-time use of news.
- FTS5 gives the "searchable archive" for free; verify the bundled SQLite on the target Python build has FTS5 (almost always true; check in phase 1).

### Fetch log and coverage

```sql
CREATE TABLE fetch_runs (
  run_id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT,
  trigger TEXT,                              -- cli | scheduler | ui
  status TEXT, app_version TEXT              -- ok | partial | failed
);
CREATE TABLE fetch_log (                     -- one row per item per run
  run_id INTEGER REFERENCES fetch_runs, item_id INTEGER REFERENCES watchlist_items,
  started_at TEXT, duration_ms INTEGER,
  status TEXT NOT NULL,                      -- ok | empty | skipped | error
  requested_from TEXT,                       -- since-date used
  rows_fetched INTEGER, rows_changed INTEGER,
  min_date TEXT, max_date TEXT,
  error_class TEXT, error_message TEXT
);
```

"Coverage" on the Tracking page is a *query*, not a table: per series `MIN(date), MAX(date), COUNT(*)`, last `ok` fetch time and staleness from `fetch_log`. Keep logs in the DB (queryable by the UI) *and* write a plain text file in `logs/` (readable when the DB itself is the problem).

### Time and date conventions

- Daily bars: `date` = the exchange's own trading date, ISO text, no time. Do **not** convert to UTC or a common timezone at ingest; `series.tz` records the origin. Alignment is the panel's job.
- Timestamps (`fetched_at`, `published_at`, `first_seen_at`, run times): UTC ISO-8601 with `Z`.
- Migrations: numbered SQL files applied in order, version in `PRAGMA user_version`. An ORM/Alembic is not warranted here.

---

## Idempotent Upserts and Incremental Fetch

### Pattern 1: Natural-key upsert, "last write wins", never delete

**What:** every table has a natural primary key (`(series_id,date)`, `url_hash`, `event_key`, `(symbol,expiry,date)`), and writes are `INSERT ... ON CONFLICT(pk) DO UPDATE SET ... WHERE <any value differs>`. Running the pipeline twice yields identical DB state; a crashed run is repaired by running again.
**When:** always, for all source data.
**Trade-offs:** needs real keys (cheap here). The `WHERE` clause lets `rows_changed` in `fetch_log` count genuine revisions, which doubles as a data-quality signal.

```python
conn.executemany("""
  INSERT INTO bars(series_id,date,open,high,low,close,volume,open_interest,fetched_at,run_id)
  VALUES (?,?,?,?,?,?,?,?,?,?)
  ON CONFLICT(series_id,date) DO UPDATE SET
    open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close,
    volume=excluded.volume, open_interest=excluded.open_interest,
    fetched_at=excluded.fetched_at, run_id=excluded.run_id
  WHERE bars.close IS NOT excluded.close OR bars.open_interest IS NOT excluded.open_interest
""", rows)
```

Rules that go with it: **never delete** rows because a source stopped returning them (stored history must survive a broken or changed source); **never overwrite a good value with NULL/NaN**; wrap each item's write in one transaction so a bad frame leaves no half-written state.

### Pattern 2: Incremental window with overlap, plus explicit backfill

**What:** `plan.py` computes `since = max(date for series) - overlap` (e.g. 5-10 calendar days), or `today - backfill_years` if the series is empty. The overlap re-fetches recent days so provisional values and late corrections get picked up (safe because upserts are idempotent). A separate `--backfill` / "re-fetch from" option exists for repairs.
**When:** price-like sources (Yahoo, FRED, MCX spot).
**Trade-offs:** slightly more data per run; avoids the "full history every night" pattern that gets rate-limited. Note the first run (10-year backfill from several sources) is the slow, failure-prone one: make it resumable per item and log progress.

For **append-only sources** (news, RSS, events) the "since" concept is irrelevant: fetch what the feed returns, dedupe by `url_hash`/`event_key`, set `first_seen_at` only on insert (`ON CONFLICT DO NOTHING` plus an `article_hits` insert).

For **bhavcopy**, the daily file is a snapshot: archive the raw file first (`data/raw/bhavcopy/YYYY-MM-DD.csv`), parse second. A missed day (PC off) is recoverable only if the exchange still serves that date; the loader should accept a date range and try to fill gaps up to N days back.

### Pattern 3: Pre-commit validation gate

**What:** `pipeline/validate.py` checks each frame before upsert: non-empty, dates parse and are unique, no future dates, prices > 0, no single-day move beyond a loose threshold (flag, don't drop - e.g. >25% on a metal) and, importantly, "got far fewer rows than expected" (a silently truncated response). Failure = status `error`/`empty`, log, skip, keep old data.
**When:** every item. This is how "a broken source is skipped and logged" is made real, since many free-source failures are *successful HTTP responses with bad content*, not exceptions.

### Pattern 4: Per-item error isolation, single-writer lock

**What:** try/except around each *item* (not each loader - one dead Yahoo ticker must not skip the other 14); timeouts on every request; small retry with backoff only for transient errors; an "update in progress" lock (lock file or a `fetch_runs` row with `status='running'` plus staleness timeout) so the UI button and Task Scheduler cannot overlap. Order items so cheap/reliable ones finish first and MCX (the likeliest to block) cannot starve the rest. `fetch_runs.status = partial` when anything failed.

### Pattern 5: Loader contract

```python
@dataclass
class LoaderResult:
    bars: pd.DataFrame | None = None        # series_key, date, open, high, low, close, volume, open_interest
    contracts: pd.DataFrame | None = None   # for bhavcopy
    articles: pd.DataFrame | None = None
    events: pd.DataFrame | None = None
    raw_artifacts: list[tuple[str, bytes]] = field(default_factory=list)  # archived by pipeline

class Loader(Protocol):
    source: str
    def fetch(self, item: WatchlistItem, since: date | None) -> LoaderResult: ...

LOADERS: dict[str, Loader] = {"yahoo": YahooLoader(), "mcx": McxSpotLoader(), ...}  # explicit registry
```

Loaders return frames in a fixed schema; the pipeline persists. An explicit dict registry is better than plugin auto-discovery for a 7-source personal tool.

---

## Analysis: How Results Reach the UI

**Recommendation: compute on request for everything except the model; precompute and persist only the model.**

| Result | Strategy | Why |
|--------|----------|-----|
| Returns, rebased comparisons, drawdown, moving averages, volatility | On request | Milliseconds on ~25 series × ~2,600 days |
| Correlation matrix, rolling correlation, lead/lag ≤5d, beta, by-year | On request, in-process cache | Sub-second at this size; cache key = `(params, data_version)` |
| Event study (1/5/20-day minus drift, by category, path) | On request, cache | ~25-100 events × 3 windows; trivially cheap |
| News counts, search, tone | On request (FTS5 query; tone computed at ingest or lazily and stored) | Tone is deterministic per headline; compute once at insert |
| **Model: training, test results, importances, daily predictions** | **Precomputed, persisted as a "model run"** | Training is slow-ish, must be reproducible, and results must not change on page refresh (a refreshed number that shifts is a leakage-smell and an accountability problem) |

- **`data_version`** = id of the last finished `fetch_run` with new rows (or a hash of per-series max dates). Services key caches by it, so a finished update invalidates automatically; nothing needs explicit invalidation hooks. In a stateless-per-request framework (FastAPI), use a small in-process LRU; in a Streamlit-like framework this would be `cache_data` - not relevant here.
- **Model run record** (`model_runs`): `run_id, created_at, git_sha, config_json (horizon, features, hyperparams, train_end, test_year), data_version, data_hash, metrics_json, artefact_path`. Plus `model_predictions(run_id, model, horizon, date, proba, pred, actual)` and `model_importances(run_id, model, feature, value)`. The Model page *reads* these; a separate explicit action ("Retrain") creates a new run (as a job like Update).
- **Daily predictions** after each update: a `score` step applies the **frozen** persisted model to new days; it does not refit. Re-fitting on 2026 data would be a different, clearly labelled experiment (walk-forward), not the headline "trained ≤2025, tested 2026" result.
- **Do not put heavy compute in the request path of a page that shows many panels.** Pages request independent endpoints (one per panel) so each can render as it returns.

### Data flow summary

```
Update (nightly / button)                       Read (page view)
-------------------------                       ----------------
sources → loaders → [validate] → upsert →       browser → api route → services.fn(params)
   bars/articles/events/contracts + fetch_log        → store (read) → analysis.panel → analysis.* → JSON
        → derive → (score frozen model)          model page → store.model_runs/predictions (no compute)
        → bumps data_version
```

---

## Keeping the Model Leakage-Free

Leakage in this kind of project is rarely a "bug in sklearn"; it is **calendar/timing mistakes and workflow leaks**. The architecture should make correct usage the only easy path.

### Single dataset builder and a documented availability rule

- `models/dataset.py::build_dataset(panel, horizon)` is the **only** place features and labels are created. Pages and experiments call it; nobody hand-builds features elsewhere.
- Each series has an `availability` rule in `series` (or a small table in config) saying *which of its dates are usable at decision time t*. Example rule set to verify per series in the panel phase: Indian equities/indices (`same_day`: close ≤ t known by evening), COMEX/US stocks/FX/DXY/crude (US date t closes after the MCX evening session finishes but before the next MCX open; usable for the decision "before MCX opens on t+1", not for the MCX close of t), FRED (published with a lag; use the observation date + known lag, often +1 business day). **Confidence on exact clock times: LOW-MEDIUM - verify MCX session end vs COMEX settle vs Yahoo's date stamping empirically** in the panel phase (check against known days).
- `analysis/panel.py` aligns everything onto the **MCX trading-day index** with an as-of (`merge_asof`, backward) join respecting those rules, with a **cap on forward-fill** (e.g. a few days) so a stale or dead feed produces NaN rather than a flat line posing as data. Correlations are computed on **returns** over aligned days, not levels.

### Split by label window, not by feature date

```python
# models/split.py  (constants read from settings.toml in ONE place)
def split(ds, horizon, train_end="2025-12-31", test_year=2026):
    # ds has: t (decision date), label_end (date of close at t+horizon trading days), X, y
    train = ds[ds.label_end <= train_end]          # drops rows whose window reaches into 2026
    test  = ds[ds.t.dt.year == test_year]          # features may use 2025 history; labels are 2026 outcomes
    assert train.label_end.max() <= pd.Timestamp(train_end)
    assert train.t.max() < test.t.min()
    return train, test
```

This implements "drop training rows whose prediction window reaches into 2026" literally (via `label_end`) and is correct for every horizon (1/5/10/20) without per-horizon hand-fixing.

### Workflow rules to build in

1. **Everything fitted lives inside a `sklearn.Pipeline` fit on train only** (imputer, scaler, model). Never normalise on the full panel.
2. **Hyper-parameter choice and baseline/feature selection use only train data**, with a time-ordered, purged CV (gap ≥ horizon) inside train - or a fixed 2024-2025 validation slice. The 2026 test set is evaluated once per frozen configuration. Because every `model_runs` row is persisted, the Model page can show *how many* configurations have been scored on 2026 (the "garden of forking paths" count) - cheap honesty.
3. **Rolling features are strictly causal** (no centered windows, no `shift(-n)` in features, no features computed over the full sample like global z-scores or full-sample correlations). Only the *label* may look forward.
4. **Frozen model for 2026 scoring** (see above); retraining is an explicit, separate, labelled action.
5. **Revisions:** because upserts overwrite recent values, store `data_hash` per run so a re-run on changed data is visibly a different dataset.
6. **Hindsight in events:** the events list is hand-curated after the fact (selected because they mattered). Training on 2016-2025 curated events and then testing on 2026 events a user adds *later* leaks future knowledge. Use `events.recorded_at` and only allow the "event in last week" feature when `recorded_at ≤ t` for test rows (or leave the event feature out of v1 and say so). Flag for the model discussion.
7. **News is out** of v1 features (per project scope); `first_seen_at` is stored so it can be used point-in-time later.

### Automated guards (tests that belong in the model phase)

| Test | Catches |
|------|---------|
| **Prefix-invariance:** features at t computed from the full panel == features at t computed from the panel truncated at t (per availability rules) | any future leakage in features/alignment (the most valuable single test) |
| **Shuffled-label sanity:** train on permuted labels → test accuracy ≈ 50% | pipeline leaks, label/feature mixups |
| `max(train.label_end) ≤ train_end` and `min(test.t) > max(train.t)` | split bugs |
| Warning when test accuracy/AUC is implausibly high (e.g. >65% 5-day accuracy) | project already expects 55-58%; more "most likely means a bug" |
| Baselines computed through the same dataset/split code | apples-to-apples comparison |

### Model timing and label definition (architectural flags for the model discussion)

- **What is the entry price?** The label "closes higher h days ahead" uses MCX close at t as base, but features include US data that is only complete *after* the MCX close of t. The label is then not directly tradeable at close t (the "illustrative long/short" would implicitly assume it is). Options: base the label on the next session's open/close at t+1, or state clearly the illustrative P&L is a simplification. MCX spot from `mcx-data` may be a single daily price, which constrains this. **[OPEN - model design]**
- **Trading-day horizons** should be counted on the MCX trading calendar (rows of the aligned panel), not calendar days.
- **Overlapping labels** (5/10/20-day windows overlap on consecutive days) mean ~230 test days are far fewer *independent* observations; the project's "±6 points noise band" should be computed with that in mind (block bootstrap or effective sample size). This is a reporting, not structural, matter but belongs in `models/evaluate.py`.

---

## Architectural Patterns (summary)

| Pattern | Why here |
|---------|----------|
| Adapter-per-source loaders returning normalised frames | Isolate fragile sources; user-confirmed |
| Single-writer pipeline with per-item isolation + fetch log | "Broken source skipped and logged" |
| Natural-key idempotent upsert + overlap window | Safe re-runs, revision pickup |
| Tall tables + in-memory pivot for panel | Add any series without schema change |
| Raw-archive-then-parse for non-refetchable data (bhavcopy) | History starts day one and can't be rebuilt |
| Services layer between analysis and delivery | Frontend choice stays cheap and reversible |
| Compute-on-request analytics, persisted model runs | Fast pages, reproducible model numbers |
| Subprocess for long jobs, polled status | UI button and `update.bat` share one code path; UI stays responsive |

## Anti-Patterns

### Anti-Pattern 1: Wide table, one column per instrument
**What people do:** `prices(date, mcx_al, comex_al, usdinr, ...)`.
**Why it's wrong:** every added ticker/formula needs a schema change; calendars differ so most cells are NULL; per-column source metadata is impossible.
**Do this instead:** tall `bars`, pivot in the panel.

### Anti-Pattern 2: Loaders that write to the DB (or UI code that calls loaders)
**Why it's wrong:** error handling, logging and validation get duplicated per source and drift; testing needs a DB.
**Do this instead:** loaders return frames; pipeline persists. UI triggers the pipeline only.

### Anti-Pattern 3: Replacing stored history with whatever the source returns now
**Why it's wrong:** a broken or truncated source then erases the very history that is the app's core value, and Yahoo's adjusted history changes silently.
**Do this instead:** upsert-only, never delete, validate first, store unadjusted values.

### Anti-Pattern 4: Joining series by calendar date and forward-filling indefinitely
**Why it's wrong:** India/US holidays and time zones misalign series; ffill across gaps manufactures false correlation and leaks timing.
**Do this instead:** one panel module with explicit availability rules, limited ffill, correlation on returns.

### Anti-Pattern 5: Computing the model on page load / re-training silently
**Why it's wrong:** numbers change between refreshes; no audit trail; slow pages; tempting to tune against 2026.
**Do this instead:** persisted `model_runs`, explicit retrain, frozen scoring.

### Anti-Pattern 6: Random K-fold, or fitting scalers/feature selection on all data
**Why it's wrong:** classic time-series leakage; inflates accuracy.
**Do this instead:** label-window split, Pipeline fit on train, purged time-ordered CV.

### Anti-Pattern 7: Frontend or API reading SQLite directly / SQL scattered in pages
**Why it's wrong:** locks in the engine and the UI choice; hard to test.
**Do this instead:** `store/` for SQL, `services/` for use cases.

### Anti-Pattern 8: Running a long update inside a web request or UI thread
**Why it's wrong:** first backfill takes minutes; timeouts; blocked UI; sharing a `sqlite3` connection across threads breaks.
**Do this instead:** subprocess job, status polling, one connection per request/thread.

---

## Scaling Considerations

Realistic volume: ~25-30 daily series × ~2,600 days ≈ 70-80k `bars` rows after a 10-year backfill, growing ~7k rows/year; news at maybe 50-300 articles/day ≈ tens of thousands/year; a single user plus one other. Nothing here approaches SQLite or pandas limits.

| Concern | Now (2 users) | If it grows (more metals/many feeds) | If hosted for others |
|---------|---------------|--------------------------------------|----------------------|
| Storage | SQLite file, backups = copy file | Same; add indexes on `articles(published_at)` | Postgres behind `store/`, auth in the API |
| Compute | On-request pandas + LRU cache | Same | Precompute heavy panels per `data_version` |
| Ingestion | Sequential loop | Small thread pool per source family w/ rate limit | Job queue/scheduler |

**First bottleneck is not scale; it is source fragility** (MCX blocking, Yahoo changes, thin COMEX data): addressed by per-item isolation, validation, raw archiving, fetch log with staleness alerts.
**Second is the one-time 10-year backfill duration** (many network calls): make it resumable and log progress.
Backups matter more than performance: MCX futures/OI and news history cannot be re-created. Recommend a nightly copy of the DB file (SQLite online backup API) in the update job.

---

## Suggested Build Order (dependencies)

```
[0 env/decisions] ─► [1 store+config+watchlist] ─► [2 loader contract + pipeline + first loaders]
                                                     │            │
                       start daily collection ◄──────┘            ▼
                       (bhavcopy+news+Task Scheduler)   [3 derive + panel/alignment]
                                                          │               │
                                      (needs frontend decision)    [5b analysis modules]  [6 model]
                                                          ▼               │                  │
                                              [4 services + api + UI shell + Update/Tracking]
                                                          ▼               ▼                  ▼
                                              [5a Overview/Prices]   [Corr/News/Events]   [Model page]
                                                          └──────────────┬─────────────────┘
                                                                         ▼
                                                          [7 real-data check + hardening + daily use]
```

1. **Phase 0 - Environment and open decisions.** Verify the Python 3.14.3 dependency set installs (pandas, numpy, scikit-learn, requests, feedparser, yfinance, mcx-data; plus pyarrow/lightgbm/duckdb only if chosen); if any lacks 3.14 wheels, pin 3.12/3.13 in `run.bat`. Confirm DB engine and watchlist storage (needed now). Frontend decision is **not** needed yet.
2. **Phase 1 - Store and watchlist.** `db.py` with WAL + migrations, tall schema above, `store/` repositories, TOML→DB watchlist sync, `fetch_runs/fetch_log`, events seed import (idempotent). Everything downstream depends on this.
3. **Phase 2 - Ingestion vertical slice.** Loader contract + `pipeline/update.py` (lock, isolation, validate, upsert, log, CLI). Implement **Yahoo first** (simplest, proves the whole path), then FRED, then **MCX spot** (riskiest source: spike early), **MCX bhavcopy** and news/RSS. **Get `update.bat` scheduled as soon as bhavcopy + news loaders work**: those histories only start on the day collection starts, so every week of delay is permanent data loss.
4. **Phase 3 - Derived series and the panel.** `derive.py` (COMEX Rs/kg), `analysis/panel.py` with calendar/availability rules and tests against known dates (this is the layer where silent errors are costliest; do it before any analysis or model).
5. **Phase 4 - Services, API (if any) and UI shell** **[gated on frontend decision]**. Update button + job status, Tracking page (needs watchlist writes + fetch log), then Overview and Prices as the first vertical UI slice.
6. **Phase 5 - Analysis modules and pages** (Correlations, News, Events). Pure functions over the panel; independent of each other and of the model, so parallelisable.
7. **Phase 6 - Model.** Needs panel + events only (not the UI) so it can be built in parallel with Phase 4/5. Order: dataset builder + split + leakage tests → baselines → LR → GB → persisted runs/scoring → Model page.
8. **Phase 7 - Real-data check, hardening, daily use.** Live-source differences, backfill timing, backup step, 2-4 week review.

**Ordering rationale:** store → pipeline → panel is a strict chain (each needs the previous). The frontend decision gates only Phase 4, so Phases 0-3 and 6 (model core) are decision-free. Collection scheduling is pulled forward because of the non-backfillable data. The panel precedes both analysis and model because both depend on the same alignment rules.

---

## Integration Points

### External Services

| Service | Integration | Notes |
|---------|-------------|-------|
| MCX spot (`mcx-data`) | Loader, ~10-yr backfill | Blocks bots intermittently; backoff, user-agent hygiene, cache raw responses; failure must not stop run. Library is third-party and may break if MCX changes site (LOW confidence in longevity) |
| MCX bhavcopy | Loader; daily file | Archive raw CSV; accept date range to fill gaps; manual-CSV import as the documented fallback (from PLAN.md) |
| Yahoo (`yfinance`) | Loader per ticker | Unofficial; rate limits; request with `auto_adjust=False`; per-ticker isolation; thin COMEX volume is a data-quality, not code, issue |
| FRED public CSV | Loader (plain HTTP CSV) | Stable; observation vs release lag matters for availability |
| Google News RSS, official RSS | Loader; `feedparser` | Append-only dedupe by canonical URL; timestamps vary in quality; keep `first_seen_at` |
| Windows Task Scheduler | runs `update.bat` | Ensure the venv's Python is used; `update.bat` exit code reflects `partial/failed` so Scheduler history is informative |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| UI ↔ pipeline | subprocess + status in `fetch_runs` | same entry as `update.bat` |
| pipeline ↔ store | repository functions, one txn per item | |
| services ↔ model | read `model_*` tables; "retrain" as a job | model never recomputed on read |
| config ↔ everything | one `config.py`; model constants (train_end, test_year) read once in `models/split.py` | never duplicated as literals |

---

## Gaps / Items to Verify

- **Python 3.14 wheel availability** for the scientific stack. Secondary sources say pandas and scikit-learn support 3.14, but nothing confirmed LightGBM or DuckDB x86-64 Windows wheels (LOW). Check PyPI "Download files" for `cp314` before committing to those, or run on 3.12/3.13.
- **Time-zone/session facts** (MCX evening session end, COMEX settlement, Yahoo's date stamping for futures and FX) must be verified empirically in Phase 3; this file only fixes the *mechanism* (availability rules + as-of join).
- **`mcx-data` behaviour** (what fields spot history provides - single price vs OHLC) determines the model's label/entry-price options. Spike in Phase 2.
- **FTS5 availability** in the Python build's SQLite: check in Phase 1.
- Whether bhavcopy gap-filling (past days) is possible from MCX's endpoint - spike in Phase 2.

## Sources

- Project context: `.planning/PROJECT.md`, `docs/PLAN.md`, existing skeleton (`db.py`, `pipeline/update.py`, `config/*.toml`) - HIGH for what exists and was decided.
- Structural patterns (adapter/ETL, idempotent upsert, tall time-series schema, purged/time-ordered validation, SQLite WAL concurrency, DuckDB single-process write lock): established engineering practice from domain knowledge; not re-verified against current documentation this session - MEDIUM-HIGH.
- Python 3.14 package support: [Stats on Python 3.14 support on PyPI](https://discuss.python.org/t/stats-on-python-3-14-support-on-pypi/104319), [Python 3.14 Package Support (third-party tracker)](https://generalistprogrammer.com/python-version-support) - LOW-MEDIUM, secondary sources; verify on PyPI.

---
*Architecture research for: personal MCX aluminium commodity research app*
*Researched: 2026-12-12*
