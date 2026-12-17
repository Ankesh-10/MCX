# Phase 3: Ten-Year History on One Calendar - Research

**Researched:** 2026-12-17
**Domain:** Daily price history ingestion (MCX spot archive, Yahoo via yfinance 1.8.0), SQLite storage under add-only rules, trading-calendar alignment and returns in pandas 3
**Confidence:** HIGH for the yfinance and codebase findings (source read this session) and for the spot-data findings (spike raw files analysed this session); MEDIUM for the calendar and threshold values (they are recommendations backed by data, not facts)

Research tool for personal use, not investment advice.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

Carried forward (not reopened):
- SQLite at `data/mcx_research.db` in WAL mode. All SQL lives in `db.py`/`store/`. Migrations are numbered and add-only, and the next one is **008**. New history tables get no-delete guard triggers (Phase 2 D-10 pattern).
- Prices take the newest real value, and every replaced value goes to `value_revisions` through `store/upsert.upsert_rows`. A blank never overwrites a stored value. No write path deletes history.
- MCX requests go through `RateGuard`: at least 10 s apart and at most 12 a day (IST), shared with the bhavcopy step and its catch-up. The pipeline is one `STEPS` list in `pipeline/update.py`. Each source item writes a `fetch_log` row, and one failing source never stops the others.
- The watchlist uses the TOML seed with the database as runtime truth (Phase 2 D-06). The six Yahoo tickers are added as seed entries.
- The spot series and the futures near-month series (`v_mcx_near_month`) are never spliced together.

### MCX spot: one value a day
- **D-01:** **One value per date = the last session of that IST date** (latest `FormattedTime`, or the latest epoch converted to IST). Every raw session row is stored as well, so another rule can be derived later without re-fetching. Dates come from IST (`FormattedDate` or `mcx_quirks.ist_date_from_epoch_ms`), never from the UTC text. Duplicate publications (same price, within seconds) collapse to one raw row. Ankesh's choice: "Last session (Recommended)". — **Reversibility:** reversible — the raw session rows are kept, so the daily rule is a derivation that can be changed.
- **D-02:** **The location switches are handled by blanking two returns, not by adjusting prices.** Prices stay exactly as MCX published them, and the location (MUMBAI/THANE/RAIPUR) is kept for every day. The daily returns on **2019-03-01** (Mumbai→Thane, +13.0%) and **2021-03-01** (Thane→Raipur, -5.0%) are set to "no value", with the documented reason and the MCX circular references from `docs/sources/mcx_spot.md`. No back-adjusted continuous series is built. Ankesh's choice: "Blank those 2 returns (Recommended)".
- **D-03:** **Store MCX spot from the earliest date MCX returns (2005-11-08) to today**, not only from 2016. That is one extra archive request inside the MCX daily cap. Pages and the model can still choose to start in 2016 (`settings.toml` `backfill_years = 10` stays the default analysis window). Before 2016 the data is all Mumbai, with 2–4 sessions a day and Saturday rows, and D-01 applies there too. Ankesh's choice: "Everything from 2005 (Recommended)".
- **D-04:** **The series name is "MCX aluminium spot (indicative)", unit Rs/kg**, stored with the series metadata so every later page shows it as indicative spot, not a futures close. The location is kept per day. Ankesh's choice: "\"MCX aluminium spot (indicative)\" (Recommended)".

### Stock and FX prices (Yahoo)
- **D-05:** **Stock returns are dividend-adjusted, but Adj Close is not stored as the source of truth.** Store the real `Close` (plus Open/High/Low/Volume) and Yahoo's **dividend and split list** for each stock, and compute adjusted returns as `(Close_t + dividend_t) / Close_{t-1} - 1` (with split handling). Price-level charts use the real Close. Reason: Yahoo rescales the whole past Adj Close history after every new dividend. Storing Adj Close with a short re-fetch window would leave old values on a stale scale and create a fake jump, and re-storing it would flood `value_revisions`. USD/INR, Nifty Metal and Nifty 50 have identical Close and Adj Close, so they use Close. Ankesh's choices: "Adj Close for returns (Recommended)", then "Store Close + dividends (Recommended)" once the rescaling problem was explained. — **Reversibility:** costly — the price and dividend tables' columns are fixed by migration 008+, and switching later to stored Adj Close means a new table and re-backfill.
  - Research must verify: whether yfinance's `Close` with `auto_adjust=False` is already split-adjusted (and so rescales on a future split), and how `actions=True`/`Ticker.dividends` returns dividends and splits without calling `Ticker.info` (banned, spam-block risk).
- **D-06:** **One shared "known break days" list** (series, date, reason, source). It blanks that day's return and keeps the price. It holds Vedanta **2026-04-30** (-64.9%, in both Close and Adj Close, likely a corporate restructuring) and the two MCX location days from D-02. All return calculations read this one list. Ankesh's choice: "Blank that return, flagged (Recommended)".
- **D-07:** **Large moves are flagged for review, never blanked automatically.** A daily move beyond a per-series threshold (the planner picks it, for example above 20% for a stock) is logged as "needs review". It goes on the break list only after Ankesh confirms it. Ankesh's choice: "Flag for review only (Recommended)".
- **D-08:** **Each nightly run re-fetches the last 10 trading days per Yahoo ticker**, so a missing latest Close (NaN) or a correction gets filled or revised, with the change logged in `value_revisions`. A NaN never overwrites a stored real value. Ankesh's choice: "Last 10 trading days (Recommended)".

### Claude's Discretion
Offered and not chosen for discussion. The researcher and planner decide within the roadmap success criteria:
- **Calendar and gap rules.** What defines the MCX trading-day calendar. MCX spot dates are the natural base, but weekend sessions exist (6 since 2016 and many Saturdays before), so it is never Monday–Friday. The bhavcopy dates can confirm recent days. Other open points: the fixed carry-forward limit (a short number of days, documented, never filled beyond it, with each filled value marked as filled), simple versus log returns (one choice, used everywhere), what a return across a filled or missing day is, and how USD/INR's weekday-only days and the occasional weekend INR row line up. All of it goes in one shared module (for example `analysis/calendar.py` and `analysis/returns.py`) with its rule documented.
- **Running the backfill.** Whether the first full load is a separate command run once (for example `update.bat --backfill`) or part of the nightly step when history is missing; staying inside the MCX daily cap (the spot archive is 1–2 requests in total); resuming after a halfway stop with no duplicates (the upsert keys already guarantee this); and the known-date checks (for example a few MCX spot dates, the location-switch days, a weekend session, an NSE holiday, and Vedanta 2026-04-30) run offline against fixtures.
- **Tables and naming**: one generic daily-price table keyed (series, date) versus one per source, plus a raw spot-session table, the series metadata and the break-days table. Migration 008 onward.
- **Large-move threshold** per series type (D-07).

### Deferred Ideas (OUT OF SCOPE)
None. The discussion stayed within the phase scope.

(Also out of scope per the phase boundary: pages and charts (Phase 4 onward), global/COMEX series (v2), futures multi-year backfill (Phase 2 deferred), model features (Phase 10).)
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DATA-02 | User has ~10 years of daily MCX aluminium spot history, one value per trading day | Spot backfill in two proven archive ranges (Pattern 2), raw session table + `v_mcx_spot_daily` view implementing D-01 (Pattern 1, schema), duplicate-publication collapse, IST dating (Pitfall 1), location kept per day and D-02 breaks seeded, nightly short-window archive refresh (Pattern 3) |
| DATA-04 | User has daily history for USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal and Nifty 50 | Exact yfinance call verified from source (Pattern 4), `series_daily` + `corporate_actions` tables (D-05), 10-trading-day overlap refetch (D-08), split re-base rule (Pitfall 4), watchlist seed entries, calendar alignment and shared returns module (Patterns 5-6) |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

- Python data side on Windows; free sources only, no accounts; no paid service.
- `data/` and `logs/` stay on the PC and out of git (except `events_seed.csv` and placeholders). Raw archives go under `data/raw/` (git-ignored).
- Model validity: train ≤ 2025-12-31, test on 2026 only, no leakage. Phase 3 does not build features, but the calendar must not leak later information into an earlier date (see Pitfall 7, INR=X close time).
- Resilience: one broken source must not stop the update; stored history stays usable when a source breaks.
- Framing: every doc and source file carries "Research tool for personal use, not investment advice."
- yfinance: never use `Ticker.info` / `Tickers.calendar` (spam-block risk). Do not use `ruptures`, `pandas-ta`, `ta`: rolling maths is plain pandas.
- Tests: test loaders against recorded fixtures, never live network (`tests/test_no_network.py`, autouse network blocker in `tests/conftest.py`).
- GSD workflow enforcement: edits only through GSD commands (the executor runs under `/gsd-execute-phase`).
- Memory note (user): confirm architecture choices with Ankesh before locking; v1 is India-only.

## Summary

Everything this phase needs already exists as a pattern in the repo: the bhavcopy step (`pipeline/bhavcopy.py`) shows exactly how an MCX step must spend the shared 12-a-day guard, save the raw response gzipped before parsing, and turn every outcome into a `StepResult`; `store/upsert.upsert_rows` gives fill-only, revision-logged, all-or-nothing batch writes, which is the whole resume-without-duplicates story. Phase 3 adds two steps (`mcx_spot`, `yahoo`), migration 008 (raw spot sessions, a generic daily price table, corporate actions, series metadata, the break list, review flags, a backfill ledger, and a daily-spot view), and the shared `analysis/calendar.py` + `analysis/returns.py`.

The yfinance source (1.8.0, read under `.venv`) settles the D-05 questions. Yahoo's chart request always asks for dividends and splits (`params["events"] = "div,splits,capitalGains"`, history.py:272), so `actions=True` costs no extra request: it only stops the `Dividends` and `Stock Splits` columns from being dropped (history.py:639). `Close` comes straight from Yahoo's `indicators.quote.close` (utils.py:564), and yfinance's own split-repair code is written on the premise that Yahoo applies each new split to old prices (history.py:3154). So stored `Close` is split-adjusted and will rescale after a future split: a new split must trigger a one-off full re-fetch of that ticker (Pitfall 4). Nothing on the history path calls `Ticker.info`, except one fallback: when the timezone lookup fails and the ticker is not in yfinance's on-disk tz cache, `_get_ticker_tz` reads `self.info` (base.py:180-188). On this PC all six tickers are already in that cache (read this session). Pre-seeding the cache from the series metadata closes that path for good.

The spike raw files on this PC (read-only analysis this session) give the calendar evidence. Across 20 years the longest run of MCX trading days missing in a Yahoo stock/index series is **2** days (^NSEI, VEDL.NS), and USD/INR has one 20-day Yahoo data hole in 2008. They also show 6 pre-2016 spot rows whose IST date differs from the UTC date (sessions at 00:15-00:50 IST) and a bad print of 287.00 on Saturday 2005-11-12 (+208%, then -67%), which the D-07 flagger must catch.

**Primary recommendation:** Build two new `STEPS` entries that "fill what is missing, then refresh a short overlap". Spot: two archive chunks, ledgered, then one 14-day archive window per day. Yahoo: `period="max"` once, then start at the 10th-last stored date. Both write through `upsert_rows`. Lining series up happens in one pandas module: as-of alignment on the MCX spot-date calendar, a carry-forward limit of 2 MCX trading days, simple returns between two fresh observations only, and dividends and break days applied in the same function.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Fetch MCX spot archive (guarded) | Pipeline step (`pipeline/spot.py`) | Loader parse (`loaders/mcx_spot.py`) | Same split as bhavcopy: the step owns guard, raw save, StepResult; the loader is pure parsing |
| Fetch Yahoo daily bars + actions | Pipeline step (`pipeline/yahoo.py`) | Loader (`loaders/yahoo.py`) | The loader wraps yfinance (injectable fake for tests); the step owns the guard and the logging |
| Persist raw sessions / daily prices / actions | Database/Storage (`store/spot.py`, `store/prices.py`) | `store/upsert.py` | All SQL stays in `store/` (D-03 Phase 1) |
| One-value-per-day spot rule (D-01) | Database view `v_mcx_spot_daily` | `store/spot.py` reader | A derivation over kept raw rows, so it stays reversible |
| Break list, review flags, series metadata | Database/Storage (`store/series.py`) | CLI (`store/breaks_cli.py`) | Ankesh confirms flags from a CLI until the Tracking page exists |
| Calendar alignment + carry-forward | Analysis (`analysis/calendar.py`) | — | Pure pandas over frames read from store; reused by every later page and the model |
| Returns (simple, dividend-adjusted, breaks) | Analysis (`analysis/returns.py`) | — | "Daily returns come from one shared module" |
| Large-move flagging (D-07) | Pipeline step epilogue | `analysis/returns.py` + `store/series.py` | Uses the same returns function, writes flags through store |

## Standard Stack

### Core (all already installed and locked; no new packages)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| yfinance | 1.8.0 | Yahoo daily OHLCV + dividends + splits | `[VERIFIED: .venv/Lib/site-packages/yfinance/version.py:1 'version = "1.8.0"']` Already used by the spike |
| mcx-data (`mcxdata`) | 1.2.0 | **Only** its `session.get_session()` / `reset_session()` warm-up | `[VERIFIED: .venv dist-info mcx_data-1.2.0]` Its fetch functions retry on their own (see Don't Hand-Roll / Pitfall 2), so never call them |
| pandas | 3.1.2 | Alignment, merge_asof, returns | `[VERIFIED: .venv dist-info pandas-3.1.2]` |
| numpy | 2.5.5 | — | `[VERIFIED: .venv dist-info]` |
| sqlite3 (stdlib) | bundled | Storage | Project decision (Phase 1 D-01..D-04) |
| pytest | 9.2.0 | Tests | `[VERIFIED: .venv dist-info pytest-9.2.0]`; suite: 674 passed, 3 skipped in 23 s (run this session) |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| curl_cffi | 0.17.1 | Browser-impersonating session for MCX (via mcxdata) | Indirect, already used by `_default_mcx_session` |
| peewee / platformdirs | 4.5.3 / 4.14.10 | yfinance's tz cache (`%LOCALAPPDATA%\py-yfinance\tkr-tz.db`) | Indirect; the loader pre-seeds this cache (Pattern 4) |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `yf.Ticker(sym).history(...)` with `yf.config.debug.hide_exceptions = False` | `yf.download(...)` (the spike's call) | `download` catches every exception and returns an empty frame (multi.py:401 `ctx.dfs[sym] = utils.empty_df()`), so a rate limit cannot be told apart from "no data". `Ticker.history` with exceptions on raises `YFRateLimitError` / `YFPricesMissingError`, which map to fetch_log reasons and a Yahoo guard cooldown. Both make the same HTTP requests (download calls `Ticker.history` internally, multi.py:384-391) |
| `GetSpotMarketArchive` with a 14-day window nightly | `GetSpotMarketPrice` (recent) | The recent endpoint returns only the latest session for all 30 commodity/location rows, misses earlier sessions of the day and cannot fill a missed day. Its `change` value also differs from the archive's for the same session (-0.6 vs -1.0 on 2026-12-11), which would create noise revisions |
| Stored daily spot table | View `v_mcx_spot_daily` | A view keeps D-01 reversible with no derived data to keep in sync |

**Installation:** none. No new dependency; `uv.lock` is unchanged.

## Package Legitimacy Audit

This phase installs **no** external packages. Every library used (yfinance 1.8.0, mcx-data 1.2.0, pandas 3.1.2) is already pinned in `uv.lock` and was approved in Phase 1 (STATE.md: "N2: uv required ... packages approved incl. mcx-data==1.2.0").

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none new) | — | — | — | — | — | — |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 Task Scheduler / update.bat / backfill CLI
            |
            v
   pipeline.update.run_update  (update.lock, network wait, watchlist seed sync)
            |
   STEPS:  mcx_bhavcopy --> mcx_spot --> yahoo --> feeds --> google_news
                              |            |
     guards["mcx"] (10 s, 12/IST day)   guards["yahoo"] (2 s)
     shared session (ctx.mcx_session)    yfinance Ticker.history (tz cache pre-seeded)
                              |            |
            raw JSON saved .json.gz      bars + Dividends + Stock Splits
            (data/raw/mcx_spot/YYYY-MM)  (frame, tz-naive exchange dates)
                              |            |
            parse + IST date + collapse   validate (finite, >0, date <= today IST)
            duplicate publications        drop NaN-Close price rows (keep dividends)
                              |            |
            upsert_rows(mcx_spot_sessions)  upsert_rows(series_daily), upsert_rows(corporate_actions)
            ledger history_backfill        overlap ratio check -> split re-base?
                              \            /
                               v          v
                  move-flag epilogue: analysis.returns on touched window
                  -> upsert move_flags (status 'open') ; never blanks
                               |
                               v
   READ SIDE (every later page / model):
   store readers --> v_mcx_spot_daily, series_daily, corporate_actions, return_breaks
            |
   analysis.calendar.mcx_calendar()  (spot dates  U  bhavcopy 'stored' dates)
            |
   analysis.calendar.align(series, carry_limit=2)  -> value, fresh, fill_age, dividend, is_break
            |
   analysis.returns.daily_returns(aligned)  -> simple return, NaN across fill/gap/break
```

### Recommended Project Structure
```
src/mcx_research/
├── loaders/
│   ├── mcx_spot.py        # pure: parse archive JSON -> session rows (IST date, collapse dups)
│   └── yahoo.py           # yfinance wrapper (injectable), frame -> price rows + action rows
├── pipeline/
│   ├── spot.py            # run_spot(ctx): backfill chunks via ledger, then nightly window
│   ├── yahoo.py           # run_yahoo(ctx): per enabled yahoo item; full or overlap fetch
│   └── flags.py           # flag_large_moves(conn, series_keys, since) (D-07)
├── store/
│   ├── migrations/008_history.sql   # tables, triggers, view, seed rows
│   ├── spot.py            # store_sessions, latest_spot_date, read_spot_daily
│   ├── prices.py          # store_bars, store_actions, read_series, tail_dates
│   ├── series.py          # series metadata, breaks, flags, backfill ledger
│   └── breaks_cli.py      # list-flags / confirm / dismiss / list-breaks
└── analysis/
    ├── calendar.py        # mcx_calendar(), align()
    └── returns.py         # daily_returns()
docs/calendar_and_returns.md        # the documented holiday/gap/returns rule
tests/fixtures/mcx_spot/pre2016_trimmed.json   # new trimmed real rows (Wave 0)
tests/fixtures/yahoo/actions_*.csv             # yfinance-shaped frames with actions (Wave 0)
```

### Pattern 1: Migration 008 schema (recommended)

All conventions verified this session: add-only migration, `CHECK (... GLOB ...)` ISO dates, `WITHOUT ROWID` keyed tables, `first_fetched_at` as a column default the upsert never writes, no-delete triggers. `[VERIFIED: src/mcx_research/store/migrations/005_mcx_futures.sql:11-48]`. Migration bodies may contain `CREATE TABLE/INDEX/TRIGGER/VIEW`, `ALTER TABLE .. ADD COLUMN` and `INSERT INTO`, but no `UPDATE`/`DELETE` outside a trigger's event clause. `[VERIFIED: tests/test_no_destructive_sql.py:31-36 ADDITIVE_PREFIX and :60-66 _TRIGGER_EVENT_CLAUSE]`

```sql
-- 008_history.sql (sketch; names are recommendations)
CREATE TABLE series (
    series_key      TEXT PRIMARY KEY,          -- 'mcx_spot:ALUMINIUM', 'yahoo:VEDL.NS'
    display_name    TEXT NOT NULL,             -- D-04: 'MCX aluminium spot (indicative)'
    unit            TEXT NOT NULL,             -- 'Rs/kg', 'Rs/share', 'index points', 'Rs per USD'
    kind            TEXT NOT NULL CHECK (kind IN ('spot', 'stock', 'index', 'fx', 'futures')),
    source          TEXT NOT NULL,             -- 'mcx' | 'yahoo'
    symbol          TEXT NOT NULL,
    exchange_tz     TEXT,                      -- 'Asia/Kolkata', 'Europe/London' (INR=X)
    return_basis    TEXT NOT NULL CHECK (return_basis IN ('close', 'close_plus_dividends')),
    review_move_pct REAL NOT NULL,             -- D-07 threshold, e.g. 20.0
    obs_time_note   TEXT,                      -- when the daily value is observed (Pitfall 7)
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
-- + no-delete trigger, identity-fixed trigger on series_key/source/symbol (004 pattern)

CREATE TABLE mcx_spot_sessions (           -- every raw session row (D-01)
    product        TEXT NOT NULL,            -- 'ALUMINIUM'
    session_ms     INTEGER NOT NULL,         -- epoch ms from "/Date(<ms>)/"; stable across endpoints
    ist_date       TEXT NOT NULL CHECK (ist_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    ist_time       TEXT NOT NULL,            -- HH:MM from the epoch in IST
    location       TEXT NOT NULL,
    unit           TEXT NOT NULL,
    price          REAL NOT NULL CHECK (price > 0),
    change         REAL,
    change_sign    TEXT,
    formatted_date TEXT,                     -- raw, for the cross-check
    formatted_time TEXT,
    raw_file       TEXT,
    first_fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (product, session_ms)
) WITHOUT ROWID;
CREATE INDEX idx_spot_sessions_date ON mcx_spot_sessions(product, ist_date);

CREATE VIEW v_mcx_spot_daily AS            -- D-01: last session of the IST date
SELECT product, ist_date AS trade_date, price, location, ist_time, session_ms
FROM (SELECT s.*, ROW_NUMBER() OVER (PARTITION BY s.product, s.ist_date
                                     ORDER BY s.session_ms DESC) AS rn
      FROM mcx_spot_sessions s)
WHERE rn = 1;

CREATE TABLE series_daily (                -- generic daily bars (Yahoo now, others later)
    series_key TEXT NOT NULL REFERENCES series(series_key),
    trade_date TEXT NOT NULL CHECK (trade_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    open REAL, high REAL, low REAL, close REAL, volume INTEGER,
    first_fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (series_key, trade_date)
) WITHOUT ROWID;                           -- NO adj_close column (D-05)

CREATE TABLE corporate_actions (
    series_key TEXT NOT NULL REFERENCES series(series_key),
    action_date TEXT NOT NULL CHECK (action_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    kind TEXT NOT NULL CHECK (kind IN ('dividend', 'split')),
    value REAL NOT NULL,                     -- dividend per share, or split ratio (new/old)
    first_fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (series_key, action_date, kind)
) WITHOUT ROWID;

CREATE TABLE return_breaks (               -- D-06: the ONE place a return is blanked
    series_key TEXT NOT NULL REFERENCES series(series_key),
    break_date TEXT NOT NULL CHECK (break_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    reason TEXT NOT NULL, source TEXT NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN ('seed', 'confirmed_flag')),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),   -- a mistaken break is switched off, never deleted
    added_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (series_key, break_date)
) WITHOUT ROWID;

CREATE TABLE move_flags (                  -- D-07: review list, never blanks anything
    series_key TEXT NOT NULL REFERENCES series(series_key),
    flag_date TEXT NOT NULL,
    move_pct REAL NOT NULL, threshold_pct REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'confirmed_break', 'dismissed')),
    note TEXT,
    first_seen_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (series_key, flag_date)
) WITHOUT ROWID;

CREATE TABLE history_backfill (            -- resume ledger for chunked backfills
    series_key TEXT NOT NULL, chunk_from TEXT NOT NULL, chunk_to TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('done')),
    rows_stored INTEGER NOT NULL, raw_file TEXT, run_id INTEGER,
    finished_at TEXT NOT NULL,
    PRIMARY KEY (series_key, chunk_from)
) WITHOUT ROWID;
-- every table above: CREATE TRIGGER <t>_no_delete BEFORE DELETE ON <t> BEGIN SELECT RAISE(ABORT, '...'); END;
-- seed: INSERT INTO series (...) VALUES (7 rows); INSERT INTO return_breaks (...) VALUES (3 rows)
```

Seed rows for `return_breaks` (reason and source text taken from the verified notes):
- `mcx_spot:ALUMINIUM`, `2019-03-01`, Mumbai→Thane location switch. Source `MCX/TRD/003/2019 of 2019-01-02` with URL `https://www.mcxindia.com/docs/default-source/circulars/english/2019/january/mcxtrd0032019---modifications-in-aluminium-zinc-futures-contractsgu8cbb88a3-0669-4061-a744-6ac1442b287b.pdf` `[VERIFIED: docs/sources/mcx_spot.md, Quirks "The location changes"]`
- `mcx_spot:ALUMINIUM`, `2021-03-01`, Thane→Raipur. Source `MCX/MCXCCL/968/2020 of 2020-12-23` with URL `https://www.mcxindia.com/docs/default-source/circulars/english/2020/december/circular-968---2020gu9f85c108-b846-4bf5-b550-19cec1cd3538.pdf` `[VERIFIED: same]`
- `yahoo:VEDL.NS`, `2026-04-30`, "Close 773.60 on 2026-04-29 and 271.55 on 2026-04-30, a fall of 64.9%" in both columns; cause not stated by the capture (restructuring is an assumption). Source `docs/sources/yahoo.md` `[VERIFIED: docs/sources/yahoo.md Quirks "VEDL.NS price step"]`

Thresholds (D-07, Claude's discretion; values are recommendations `[ASSUMED]`, backed by the data below): stock **20%**, index **10%**, FX **3%**, MCX spot **10%**. Evidence from the spike archive, last session per day (computed this session): the largest real spot moves are 9.2% (2018-04-24), 7.8% (2009-06-05), 7.5% (2022-03-08) and 7.3% (2018-04-09, 2026-01-30). At 10% only the 2005-11-12/14 bad print (+208.6%, -67.4%) and 2019-03-01 (+13.0%, already a break) exceed it.

### Pattern 2: Spot backfill in two ledgered chunks (resume-safe)

What the spike proved: `GetSpotMarketArchive` with `Product=ALUMINIUM, Location=ALL, Session=0, culture=en` and the ranges 01/01/2005-31/12/2015 (9,121 rows, 2,983 dates, from 2005-11-08) and 01/01/2016-today (4,496 rows) each succeeded in **one request** `[VERIFIED: scripts/source_spike.py:411-431 plan; docs/sources/mcx_spot.md "Earliest date"]`. A single 2005→today request was never tried, so do not rely on it.

```python
# pipeline/spot.py (shape only; follow pipeline/bhavcopy.py for guard/fetch/raw/StepResult)
CHUNKS = (("2005-01-01", "2015-12-31"), ("2016-01-01", None))  # None = today IST
SPOT_URL = "https://www.mcxindia.com/GetSpotMarketArchive"      # docs/sources/mcx_spot.md "How to refetch"
NIGHTLY_WINDOW_DAYS = 14

def run_spot(ctx) -> list[StepResult]:
    if not enabled_items(ctx.conn, "instrument", "mcx"): return [skipped("no_enabled_mcx_item")]
    if ctx.mcx_stopped: return [skipped("mcx_stopped")]
    todo = [c for c in CHUNKS if not backfill_done(ctx.conn, SERIES, c[0])]
    results = []
    for chunk in todo:                      # backfill first; each chunk = 1 request
        r = fetch_store_chunk(ctx, *chunk)  # raw save -> parse -> upsert (one txn) -> ledger row
        results.append(r)
        if r.bad: return results            # stop; next run resumes at this chunk
    if not todo or all_ok(results):
        results.append(nightly_window(ctx)) # skip when not due (see Pattern 3)
    return results
```

Budget: with the bhavcopy step's session already built (`ctx.has_mcx_session`), a full backfill costs 2 MCX requests; otherwise 3 (warm-up counted first, exactly like `_catchup_one`). Before each request check `mcx.remaining_today()` ≥ requests needed and `mcx.next_allowed_at() <= ctx.clock()`, else return a `skipped`/`blocked` result with reason `daily_cap` or `guard_cooldown` (same reasons as bhavcopy). Verified guard values: `"mcx": RateGuard(state_path, "mcx", min_interval_s=10, daily_cap=12, block_cooldown_s=MCX_HARD_COOLDOWN_S, **kw)` `[VERIFIED: src/mcx_research/loaders/guards.py:80-84]`. Bhavcopy keeps `CATCHUP_RESERVE = 2` and `CATCHUP_MAX_PER_RUN = 4` `[VERIFIED: src/mcx_research/pipeline/bhavcopy.py:95,102-103]`.

Resume: a chunk is written in **one** `upsert_rows` call, which commits all rows or none (`conn.execute("BEGIN IMMEDIATE")` ... `COMMIT`/`ROLLBACK`) `[VERIFIED: src/mcx_research/store/upsert.py:138-184]`. The ledger row is written after the commit. So a crash leaves either "chunk stored + ledgered", "chunk stored, not ledgered" (re-asked next run: idempotent, 0 inserted, 1 wasted request), or nothing. The ledger is better than a coverage heuristic because a range that MCX answers with 0 rows would otherwise be asked again every night.

Order of STEPS: put `("mcx_spot", run_spot)` right after `("mcx_bhavcopy", run_bhavcopy)` and before `("feeds", run_feeds)`. The bhavcopy is unrecoverable and spot is recoverable, so spot always comes second and simply waits a day when the budget is short. Verified current list:
```python
STEPS: list[tuple[str, Callable[[RunContext], list[StepResult]]]] = [
    ("mcx_bhavcopy", run_bhavcopy),
    ("feeds", run_feeds),
    ("google_news", run_news),
]
```
`[VERIFIED: src/mcx_research/pipeline/update.py:181-185]`

### Pattern 3: Nightly spot refresh (one request per IST day at most)

- Request `GetSpotMarketArchive` with `fromDate = max(last stored spot date − 14 days, ...)` and `toDate = today IST` (dd/mm/yyyy). One request returns every session of every day in the window, so a missed night heals itself and a late correction is revised via `value_revisions`.
- Due rule (recommended): run when (a) no successful `mcx_spot` window fetch has happened at or after 18:30 IST today, and the clock is past 18:30 IST, or (b) the last stored spot date is older than `expected_session(today)` (reuse `bhavcopy.expected_session`). Spot is published around 17:00-18:00 IST in 2023-2026 `[VERIFIED: docs/sources/mcx_spot.md "Rows per day" table]`. So the 14:00 run usually skips, the 20:30 run fetches, and the log-on run skips. Use `store.runs.count_fetches_since` to count today's fetches, the same way bhavcopy does.
- Requests needed: 1 if `ctx.has_mcx_session`, else 2. No extra reserve: the request is recoverable and capped at one a day.
- An empty `Data` list for a 14-day window means something is wrong (not a holiday), so return `empty` (a bad status). An `IsSuccess` that is false, or HTML in place of JSON, is a hard block, exactly as in bhavcopy (`fetch(..., expect="json")` already classifies HTML on the MCX host as `blocked`/`hard`) `[VERIFIED: src/mcx_research/loaders/http_fetch.py:165-170]`.

### Pattern 4: The Yahoo call (answers research question 1)

Verified facts from the yfinance 1.8.0 source:

1. **Dividends and splits ride on the price request.** `params["events"] = "div,splits,capitalGains"` is set on every history call `[VERIFIED: yfinance/scrapers/history.py:272]`, and `actions` only decides whether the columns are dropped: `if not actions: df = df.drop(columns=["Dividends", "Stock Splits", "Capital Gains"], errors='ignore')` `[VERIFIED: history.py:639-640]`. `PriceHistory.history` defaults to `actions=True` `[VERIFIED: history.py:110-113]`, and `yf.download` defaults to `actions=False` `[VERIFIED: multi.py:73]`. `Ticker.dividends` / `.splits` / `.actions` call `_get_history_cache(...)`, which makes **another** full `history(period="max", prepost=True)` request `[VERIFIED: history.py:696-702, 770-777]`, so never use them: read the columns of the one history frame.
2. **Close is split-adjusted, not dividend-adjusted.** `Close` is Yahoo's `indicators.quote[0].close`, and `Adj Close` is `indicators.adjclose` `[VERIFIED: yfinance/utils.py:548-566, "adjclose = closes" at :557 and "Close": closes at :564]`. yfinance's split repair is built on Yahoo applying new splits to old price data: "This indicates Yahoo failed to apply a new stock split to old price data." `[VERIFIED: history.py:3149-3158]`. So yes: **a future split rescales all past `Close` values** (MEDIUM-HIGH, an inference from the library's documented premise; the capture had no split to observe). Dividends do not change `Close` (the spike shows Close ≠ Adj Close on 96-99% of stock rows `[VERIFIED: docs/sources/yahoo.md Units]`).
3. **The `Ticker.info` risk on this path.** `_get_ticker_tz` falls back to `self.info[...]` when `_fetch_ticker_tz` returns None (at most twice per process, global counter `_tz_info_fetch_ctr < 2`) `[VERIFIED: yfinance/base.py:165-197, lines 180-188]`. That only happens when the ticker is not already in the on-disk tz cache. Cache contents on this PC (read-only this session): `('HINDALCO.NS', 'Asia/Kolkata'), ('INR=X', 'Europe/London'), ('NATIONALUM.NS', 'Asia/Kolkata'), ('VEDL.NS', 'Asia/Kolkata'), ('^CNXMETAL', 'Asia/Kolkata'), ('^NSEI', 'Asia/Kolkata')` `[VERIFIED: %LOCALAPPDATA%\py-yfinance\tkr-tz.db, table _tz_kv]`. **Close the path deterministically:** before each call, `yfinance.cache.get_tz_cache().store(symbol, series.exchange_tz)` when `lookup(symbol)` is None `[VERIFIED: yfinance/cache.py:119-202 lookup/store]`. This also saves the tz-probe request.
4. **No hidden extra requests:** `repair=False` (the default) skips every repair routine. Those routines can fetch more data, for example `_reconstruct_intervals_batch` calls `self.history(..., interval=sub_interval ...)` `[VERIFIED: history.py:1041]`. `auto_adjust=False` keeps `Close` unscaled by `Adj Close` (`utils.auto_adjust` multiplies OHLC by `Adj Close / Close`) `[VERIFIED: utils.py:506-523]`.
5. **Row dropping:** with `keepna=False` a row is dropped only if every price/volume/action column is NaN or 0 `[VERIFIED: history.py:641-645]`. So a NaN-Close row that carries a dividend survives. `safe_merge_dfs` adds a NaN-price row for a 1d dividend dated outside the price range `[VERIFIED: utils.py:777-840 "Adding out-of-range {data_col} @ ... in new prices row of NaNs"]`.

Recommended call (D-05 / D-08):

```python
# loaders/yahoo.py
import yfinance as yf
from yfinance.cache import get_tz_cache

def fetch_daily(symbol: str, exchange_tz: str, *, start: str | None, timeout: int = 30):
    """start None -> full history (period='max'); else ISO date of the 10th-last stored row."""
    yf.config.debug.hide_exceptions = False          # raise YFRateLimitError / YFPricesMissingError
    cache = get_tz_cache()
    if cache.lookup(symbol) is None:                 # closes the Ticker.info fallback (base.py:180-188)
        cache.store(symbol, exchange_tz)
    t = yf.Ticker(symbol)                            # constructor makes no request (base.py:84-150)
    kwargs = dict(interval="1d", auto_adjust=False, actions=True, repair=False,
                  keepna=False, timeout=timeout)
    df = t.history(period="max", **kwargs) if start is None else t.history(start=start, **kwargs)
    # index: tz-aware midnight in the exchange tz; take the local calendar date, never convert to UTC
    df.index = df.index.tz_localize(None) if df.index.tz is not None else df.index
    return df  # columns: Open High Low Close Adj Close Volume Dividends Stock Splits
```

Rows → storage: price rows only where `Close` is finite and > 0 (round OHLC to 4 decimals to drop float32 noise like `739.2999877929688`, `[VERIFIED: tests/fixtures/yahoo/VEDL_NS.csv:3]`), `volume` int. Drop any date after today IST. Action rows where `Dividends != 0` (kind `dividend`) or `Stock Splits != 0` (kind `split`). Ignore `Adj Close` (D-05). The guard is `guards["yahoo"].acquire()` before each ticker (`min_interval_s=2`) `[VERIFIED: guards.py:85]`. `YFRateLimitError` → `guards["yahoo"].record_block("rate_limited")` and stop the remaining tickers for this run.

Overlap start (D-08): `start = the 10th most recent stored trade_date for the series` (fewer than 10 → full fetch). Yahoo interprets `start` in the exchange timezone (`utils._parse_user_dt(start, tz)`) `[VERIFIED: history.py:216-221]`.

### Pattern 5: The calendar (answers research question 3)

**Calendar base:** `mcx_calendar() = sorted(distinct trade_date in v_mcx_spot_daily ∪ trade_date in mcx_bhavcopy_days where status = 'stored')`. Spot dates already include every real weekend session: 394 weekend dates in total (Saturdays 2005-2013 and 2015, plus Diwali/Budget sessions). Since 2016 these are 2016-10-30, 2019-10-27, 2020-02-01, 2020-11-14, 2023-11-12 and 2026-11-08 (counts computed this session; the 2016+ list matches `docs/sources/mcx_spot.md`). A date with no spot row is a holiday, not a gap `[VERIFIED: docs/sources/mcx_spot.md Quirks "Weekend and holiday rows exist"]`. Adding bhavcopy 'stored' days covers a day when futures traded but spot was not published (statuses `('stored', 'no_data', 'unusable')` `[VERIFIED: 005_mcx_futures.sql:48]`). Never Monday-Friday arithmetic.

**Alignment rule (as-of, backward, limited):** for MCX day `d` with previous MCX day `p`:
- A series is **fresh** on `d` if its latest observation dated ≤ `d` falls in `(p, d]`. This takes in an observation on a non-MCX day since `p`: an INR row on an Indian holiday, the INR Saturday row 2026-12-12, an NSE Budget Saturday 2025-02-01. Each lines up with the next MCX day.
- Otherwise the last value is **carried forward** with `filled=True` and `fill_age` = number of MCX days since its last fresh day, **only while `fill_age ≤ 2`**. Beyond that the value is NaN (a gap), never filled.
- **Limit = 2 MCX trading days** (recommended). Evidence computed this session from the spike files on the full MCX spot calendar: missing-day runs for ^NSEI (since 2007-09-17) are 422 × 1-day and 41 × 2-day, never longer. VEDL.NS (since 2005-11-08) has 505 × 1 and 41 × 2. ^CNXMETAL since 2016 has 104 × 1 and 4 × 2. INR=X has 402 × 1, 1 × 2 and **one 20-day Yahoo hole from 2008-08-01**, which correctly stays a gap. So 2 covers every exchange-holiday case seen in 20 years and surfaces genuine data holes.

**Returns rule (one function, `analysis/returns.daily_returns`)**:
- **Simple returns**, `r_d = (v_d + D_d) / v_p − 1`. Reasons: it is the form D-05 already fixes, it is what a "+2.3%" label means to Ankesh, and the 5-day direction label is sign-identical either way. Log returns are `log1p(r)` when a later phase needs additivity.
- `r_d` is defined only when **both** `d` and `p` are fresh (consecutive MCX calendar rows). A filled or missing day gives NaN, and so does the day after it: no invented 0% days and no multi-day catch-up return paired with a one-day aluminium return. Multi-day moves (event windows, Phase 9) come from levels, not from chaining these returns.
- `D_d` = sum of dividends with ex-date in `(p, d]` (stocks with `return_basis='close_plus_dividends'` only).
- Break: `r_d` = NaN if an active `return_breaks` date for the series falls in `(p, d]`.
- The same function on a series' own dates (calendar = its own trade dates, everything fresh) gives the native daily returns used for D-07 flagging. So there is one definition and only the index changes.

### Pattern 6: Backfill run model (answers research question 5)

- **No separate code path.** Both steps run as "fill what is missing, then refresh the overlap": spot by ledger chunks, Yahoo by "no stored rows → `period='max'`". So the first nightly run after the migration does the backfill on its own, and a half-finished one resumes on the next run.
- **Optional immediate start:** add an optional `steps` parameter to `run_update` (default `STEPS`) and a `--steps mcx_spot,yahoo` CLI argument (validated against the STEPS names). Ankesh can then run `update.bat --steps mcx_spot,yahoo` once instead of waiting for the night. It goes through the same update lock, the same `fetch_runs` row (`started_by` stays one of `('cli', 'scheduler', 'ui')` `[VERIFIED: 004_pipeline_core.sql:41]`) and the same guards.
- **fetch_log:** one `StepResult` per chunk (`source="mcx_spot_backfill"`, `label="2005-01-01..2015-12-31"`), one for the nightly window (`source="mcx_spot"`) and one per ticker (`source="yahoo"`, `item_id`, `label=symbol`), each with `rows_fetched/rows_new/rows_changed/min_date/max_date/raw_file`. Allowed statuses: `CHECK (status IN ('ok', 'empty', 'skipped', 'error', 'blocked'))` `[VERIFIED: 004_pipeline_core.sql:55]`.
- **Watchlist seed** (TOML, insert-only sync): six `[instruments.<name>]` entries with `source = "yahoo"`, `symbol = "<ticker>"`, `enabled = true`. Instruments carry only `symbol` in params (`params = {"symbol": entry.get("symbol")}`) `[VERIFIED: src/mcx_research/store/watchlist.py:37-39]`, and kinds are `CHECK (kind IN ('instrument', 'search', 'feed'))` `[VERIFIED: 004_pipeline_core.sql:12]`. The Yahoo step reads `enabled_items(conn, "instrument", "yahoo")`. The display name, unit and tz come from `series` (seeded in 008). An enabled Yahoo item with no `series` row gets a default row (display_name = symbol, kind from the symbol prefix) so Phase 5 additions work.
- **Optional zero-request seed:** the spike's raw archives (`data/raw/spike/mcx_spot/mcx-spot-archive_20261212T114713_ada5f7.json`, `...pre2016_20261212T114723_64c4ac.json`, sha256 in `docs/sources/mcx_spot.md`) could be imported to save 2 MCX requests. Not recommended for v1: it adds a code path to save two requests that the cap easily allows.

### Anti-Patterns to Avoid
- **Calling `mcxdata.get_spot_archive` / `fetch_archive`:** its `_get` retries up to 3 times, rebuilding the session (a new warm-up) on 403 or HTML, so a single call can make up to 6 MCX requests that RateGuard never sees `[VERIFIED: .venv/.../mcxdata/fetcher.py:200-274]`. Use `http_fetch.fetch` with `before_request=mcx.acquire`, `max_hops=0`, `allowed=is_mcx_url`, exactly as bhavcopy does.
- **Storing `Adj Close`** (D-05), or using `yf.download(...)`'s silent empty frame as "no data".
- **Monday-Friday business-day calendars** (`pd.bdate_range`, `BDay`): the MCX calendar has 394 weekend dates.
- **`ffill()` without a limit, or `reindex(method='ffill')`:** fills silently past the limit. Use the explicit `fill_age` logic or `ffill(limit=2)` plus a `filled` mask.
- **Deriving the date from the UTC text or `utcd`:** 6 pre-2016 rows are 00:15-00:50 IST and fall on the previous UTC date.
- **Blanking returns anywhere but `return_breaks`** (CONTEXT specifics: "Nothing else blanks returns").

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Idempotent, revision-logged writes | Custom INSERT/UPDATE logic | `store.upsert.upsert_rows(conn, table, key_cols, value_cols, rows, run_id=)` | Fill-only, NaN-safe, logs revisions, refuses duplicate keys in a batch, one transaction `[VERIFIED: upsert.py:95-184]` |
| MCX request etiquette | Ad-hoc sleeps/retries | `guards["mcx"]` + `loaders.http_fetch.fetch` + bhavcopy's `_failure` mapping | Cap, spacing, hard/soft cooldowns, redirect allowlist already reviewed twice |
| Raw-first archiving | New file writer | `pipeline.rawstore.save_gz(data, root=, subdir="mcx_spot", stem="spot_archive_<from>_<to>", suffix=".json.gz", now=)` | Atomic write + sha256 `[VERIFIED: rawstore.py:23-51]` |
| Epoch→IST date | `datetime.utcfromtimestamp` | `mcx_quirks.ist_date_from_epoch_ms` | Already tested `[VERIFIED: mcx_quirks.py:33-45]` |
| Location-change detection | New loop | `mcx_quirks.location_changes` | Already tested |
| yfinance parsing of actions | Calling the chart API by hand | `Ticker.history(actions=True)` | Event parsing, tz handling and merging are done in the library |
| "Expected session" date | New weekday maths | `pipeline.bhavcopy.expected_session` | Same rule both MCX steps use |

**Key insight:** the risky parts of this phase (MCX politeness, add-only writes, resume) are already solved in the repo. The new code should be thin glue plus one carefully specified calendar/returns module.

## Common Pitfalls

### Pitfall 1: IST date vs UTC date (spot)
**What goes wrong:** sessions published between 00:00 and 05:30 IST land on the previous UTC date.
**Evidence:** 6 rows in the pre-2016 archive, for example `2006-02-01 00:20 IST` (UTC 2006-01-31) and `2009-12-22 00:15` (two rows 303 ms apart, the same price: also a duplicate publication) (computed this session from the raw spike file). `FormattedDate` matched the epoch-derived IST date on **all** 13,518 raw rows.
**How to avoid:** date from `ist_date_from_epoch_ms`. Cross-check against `FormattedDate` and add a warning to the StepResult message on mismatch.
**Warning signs:** a test fixture row at 00:xx IST stored under the wrong date.

### Pitfall 2: mcx-data's own retries break the 12-request cap
See Anti-Patterns. Only `mcxdata.session.get_session/reset_session` may be used (already wrapped in `update._default_mcx_session`).

### Pitfall 3: Duplicate publications that cross a minute boundary
**What goes wrong:** keying raw rows by (date, HH:MM) keeps both copies of `01 Jan 2016 10:30` and `10:31`, which are the same session 4.5 s apart `[VERIFIED: tests/fixtures/mcx_spot/archive_trimmed.json rows /Date(1451624459657)/ and /Date(1451624464187)/, both 99.95 MUMBAI]`. The full archive has 3,380 such near-duplicates (≤10 s, same price, same date), mostly pre-2016 (computed this session).
**How to avoid:** sort by epoch, and within one IST date and location drop a row whose price equals the last *kept* row's and whose epoch is ≤ 10 000 ms later. Key the kept rows by `(product, session_ms)`. The epoch is stable across endpoints (2026-12-11: `1796990082370` in both the archive and the recent fixture) `[VERIFIED: tests/fixtures/mcx_spot/recent.json, archive_trimmed.json]`.

### Pitfall 4: A future split silently rescales stored stock Close
**What goes wrong:** after a split on date S, Yahoo divides every pre-S `Close`. The nightly 10-day overlap revises only the last 10 rows, so the stored series jumps at the overlap boundary, not at S.
**How to avoid:** in `run_yahoo`, after fetching the overlap: (a) if the fetched actions contain a `split` row not yet stored, or (b) the ratio stored/fetched `close` on the overlapping dates is the same value `k` with `|k − 1| > 0.5%` on all of them, then re-fetch `period="max"` for that ticker in the same run (one more Yahoo request) and upsert everything. The rescale is logged in `value_revisions` as a one-off, and the StepResult message says "re-based after split". Dividends do not trigger this (Close is not dividend-adjusted). Splits are rare, so the one-off revision volume is acceptable. Bonus issues show up in Yahoo as splits `[ASSUMED]`.
**Warning signs:** a D-07 flag of roughly −50% or −66% on a stock with a matching `split` action.

### Pitfall 5: yfinance attaches a dividend dated on a non-trading day to the previous row
`safe_merge_dfs` maps each event to the price row at or before it (`searchsorted(..., side='right') - 1`) `[VERIFIED: utils.py:798-800]`. An ex-date on a holiday would therefore be booked a day early, and `(Close_t + D_t)/Close_{t-1}` would add it to the wrong day. NSE ex-dates are normally trading days `[ASSUMED]`, so the impact is LOW. Store the frame row's date and do not try to correct it.

### Pitfall 6: Phantom rows from NaN Close
A row with NaN Close (the latest day before Yahoo finalises it, or an out-of-range dividend row) inserted into `series_daily` would create a dated row with no price. **Do not insert price rows whose Close is not finite and > 0.** The D-08 overlap fetch brings the value next night. Dividends from such rows still go to `corporate_actions`.

### Pitfall 7: The time of the INR=X "daily" value (leakage risk for Phase 10)
INR=X's exchange tz is `Europe/London` (tz cache, verified). Its bar for date D closes around 23:00 London, about 04:30 IST on D+1, which is after MCX spot is published (around 17:00-18:00 IST on D). The date label is correct (no shift), but the information arrives later than MCX spot. Record it in `series.obs_time_note` ("about 04:30 IST next day"). NSE closes 15:30 IST `[ASSUMED]`. Phase 10 must lag same-day INR by one day. Phase 3 only records the fact.

### Pitfall 8: pandas 3 deprecations
`DatetimeIndex.weekday` raises `Pandas4Warning: ... deprecated ... Use DatetimeIndex.day_of_week instead.` (observed this session on pandas 3.1.2). Copy-on-write is the default: never use chained assignment. `merge_asof` requires both keys sorted and of the same datetime resolution.

### Pitfall 9: Early-history bad print
On Saturday 2005-11-12 the archive has a single row at 287.00 against about 93 on the days around it (computed this session). D-07 must flag both 2005-11-12 (+208.6%) and 2005-11-14 (−67.4%). Ankesh then decides whether to confirm two break rows. It is outside the default 2016+ window but inside the stored history (D-03). D-06 blanks returns and keeps prices, so the level chart would still show the spike. That is acceptable by decision; note it in the flag message.

### Pitfall 10: The `change` field is not a price change
It matches the day-to-day difference on only 225 of 2,794 dates, and its value differs between endpoints. Store it raw and never use it `[VERIFIED: docs/sources/mcx_spot.md Quirks "Up/Down is a sign flag"]`.

## Code Examples

### Spot rows: parse, IST date, collapse
```python
# loaders/mcx_spot.py (pure; fixture-tested)
from mcx_research.loaders.mcx_quirks import ist_date_from_epoch_ms, to_float, clean_symbol
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
IST = ZoneInfo("Asia/Kolkata")
_MS = re.compile(r"^/Date\((-?\d+)\)/$")
DUP_WINDOW_MS = 10_000

def parse_archive(obj: dict, product: str = "ALUMINIUM") -> tuple[list[dict], list[str]]:
    if not isinstance(obj, dict) or obj.get("IsSuccess") is not True or not isinstance(obj.get("Data"), list):
        raise SpotValidationError("bad_envelope")
    rows, warnings = [], []
    for r in obj["Data"]:
        if clean_symbol(str(r.get("symbol", ""))) != product:
            continue                                   # never ALUMINI
        m = _MS.match(str(r.get("date", "")).strip())
        price = to_float(r.get("todaysSpotPrice"))
        if m is None or price is None or price <= 0:
            warnings.append("unreadable row skipped"); continue
        ms = int(m.group(1))
        ist = datetime.fromtimestamp(ms / 1000, timezone.utc).astimezone(IST)
        iso = ist.date().isoformat()                   # == ist_date_from_epoch_ms(ms)
        rows.append({"product": product, "session_ms": ms, "ist_date": iso,
                     "ist_time": ist.strftime("%H:%M"), "location": str(r.get("location", "")).strip().upper(),
                     "unit": str(r.get("unit", "")).strip(), "price": price,
                     "change": to_float(r.get("change")), "change_sign": r.get("_changeSign"),
                     "formatted_date": r.get("FormattedDate"), "formatted_time": r.get("FormattedTime")})
    rows.sort(key=lambda x: x["session_ms"])
    kept: list[dict] = []
    for row in rows:                                   # D-01 duplicate-publication collapse
        last = kept[-1] if kept else None
        if (last and last["ist_date"] == row["ist_date"] and last["location"] == row["location"]
                and last["price"] == row["price"] and row["session_ms"] - last["session_ms"] <= DUP_WINDOW_MS):
            continue
        kept.append(row)
    return kept, warnings
```

### Calendar alignment and returns
```python
# analysis/calendar.py
import numpy as np, pandas as pd
CARRY_LIMIT = 2  # MCX trading days; documented in docs/calendar_and_returns.md

def align(cal: pd.DatetimeIndex, obs: pd.Series, carry_limit: int = CARRY_LIMIT) -> pd.DataFrame:
    """obs: one series' values on its own dates (sorted, unique). cal: MCX trading days (sorted)."""
    cal = pd.DatetimeIndex(cal).sort_values()
    o = obs.dropna().sort_index()
    pos = np.searchsorted(cal.values, o.index.values, side="left")   # first MCX day >= obs date
    ok = pos < len(cal)
    landed = pd.Series(o.values[ok], index=cal[pos[ok]])
    landed = landed[~landed.index.duplicated(keep="last")]           # latest obs in (p, d] wins
    out = pd.DataFrame(index=cal)
    out["fresh_value"] = landed.reindex(cal)
    out["fresh"] = out["fresh_value"].notna()
    grp = out["fresh"].cumsum()
    out["fill_age"] = out.groupby(grp).cumcount().where(grp > 0)
    out["value"] = out["fresh_value"].ffill().where(out["fill_age"] <= carry_limit)
    out["filled"] = ~out["fresh"] & out["value"].notna()
    return out
```
Note: `searchsorted(side="left")` maps an observation dated on MCX day `d` to `d`, and an off-calendar observation to the next MCX day. Within `(p, d]` the later observation wins (`keep="last"` after a sort by observation date). Dividends and breaks use the same mapping (sum dividends per landed day; a break on a landed day blanks it).

```python
# analysis/returns.py
def daily_returns(aligned: pd.DataFrame, dividends: pd.Series | None = None,
                  breaks: set[pd.Timestamp] = frozenset()) -> pd.Series:
    v = aligned["fresh_value"]                       # fresh only: filled values never make returns
    prev = v.shift(1)                                # previous MCX calendar row
    d = (dividends.reindex(aligned.index).fillna(0.0) if dividends is not None else 0.0)
    r = (v + d) / prev - 1.0                         # NaN when either side is not fresh
    if breaks:
        r[r.index.isin(list(breaks))] = np.nan       # D-06: the only blanking point
    return r.rename("ret")
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `raise_errors=True` on `history()` | `yf.config.debug.hide_exceptions = False` | yfinance 1.x (deprecation warning in history.py:160-161) | Use the config switch |
| `yf.download` default `auto_adjust=False` | default `auto_adjust=True` | yfinance 0.2.x (current signature shows `auto_adjust=True`, multi.py:74) | Always pass `auto_adjust=False` explicitly |
| `DatetimeIndex.weekday` | `.day_of_week` | pandas 3.x (Pandas4Warning observed) | Use `day_of_week` |

**Deprecated/outdated:** `Ticker.info` (banned by project), `Ticker.dividends/.splits/.actions` (an extra full-history request each).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | A future split rescales stored-period `Close` (inferred from yfinance's split-repair premise, not observed) | Pattern 4, Pitfall 4 | If Yahoo did not rescale, the re-base trigger (b) never fires and (a) causes one harmless full re-fetch |
| A2 | Thresholds stock 20%, index 10%, FX 3%, spot 10% | Pattern 1 | Too many or too few review flags; adjustable per series row |
| A3 | Carry-forward limit 2 MCX days | Pattern 5 | A 3-day NSE closure would show as a gap (by design) |
| A4 | Bonus issues appear in Yahoo as splits | Pitfall 4 | A bonus without a split row is still caught by the overlap-ratio check (b) |
| A5 | NSE ex-dividend dates are trading days; NSE closes 15:30 IST | Pitfalls 5, 7 | A dividend could be booked one day early (rare) |
| A6 | Spot "due after 18:30 IST" timing rule | Pattern 3 | A late publication waits for the next run; the window heals it |
| A7 | Pre-2016 00:15-00:50 IST sessions belong to the IST date (D-01 locks IST dating anyway) | Pitfall 1 | Possibly the prior day's close published after midnight; only 6 rows, all pre-2016 |

## Open Questions (RESOLVED)

1. **Re-basing after a split floods `value_revisions` once per split.**
   - What we know: D-05 rejected Adj Close storage because of the same flooding, but dividends happen yearly while splits are rare.
   - Recommendation: accept it as a one-off and mention it to Ankesh in the plan summary. If he objects, the alternative is a `price_basis` column so the old rows stay as they are, which costs more complexity.
   - RESOLVED: accepted as a one-off per split (orchestrator default at plan time, recorded as an assumption in 03-01; implemented in 03-05; stated to Ankesh in the 03-08 README text).
2. **Should the 2005-11-12 bad print be seeded as a break?** D-07 says flag only. Recommendation: let the flagger catch it (it doubles as a test) and leave the decision to Ankesh through the CLI.
   - RESOLVED: not seeded as a break; the flagger flags 2005-11-12 and 2005-11-14 for Ankesh's review (03-06).
3. **Combined 2005→today single request:** untested, so stay with the two proven ranges.
   - RESOLVED: two proven ranges, 2005-01-01..2015-12-31 and 2016-01-01..today (03-04).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python (.venv) | everything | ✓ | 3.14 (`.venv`, cpython-314 caches) | — |
| yfinance | Yahoo step | ✓ | 1.8.0 | — |
| mcx-data session | MCX warm-up | ✓ | 1.2.0 | — |
| pandas / numpy | analysis | ✓ | 3.1.2 / 2.5.5 | — |
| pytest | tests | ✓ | 9.2.0 (674 passed) | — |
| yfinance tz cache | avoiding `Ticker.info` fallback | ✓ | populated for all 6 tickers | pre-seed from `series.exchange_tz` |
| MCX / Yahoo network | live runs only | not probed (forbidden for MCX in research) | — | tests use fixtures |

**Missing dependencies with no fallback:** none.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 |
| Config file | `pyproject.toml` `[tool.pytest.ini_options] testpaths = ["tests"]` |
| Quick run command | `uv run pytest -q tests/test_spot_loader.py tests/test_yahoo_loader.py tests/test_calendar.py tests/test_returns.py -x` |
| Full suite command | `uv run pytest -q` (about 25 s today) |

Autouse fixtures already block the network and redirect `data/`, `logs/` and the live DB; `tmp_db` gives a migrated DB `[VERIFIED: tests/conftest.py:1-10, 372-378]`. `test_no_destructive_sql.py` and `test_db_migrations.py` automatically cover migration 008.

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DATA-02 | Spot parse: IST date from epoch, FormattedDate cross-check, ALUMINI excluded, duplicate collapse (2016-01-01 10:30/10:31, 2016-01-04 triple) | unit | `uv run pytest tests/test_spot_loader.py -x` | ❌ Wave 0 |
| DATA-02 | Known dates: 2019-03-01 = 152.30 THANE, 2019-02-28 = 134.75 MUMBAI, 2021-03-01 = 175.10 RAIPUR, 2026-11-08 (Sun) present, 2019-03-04 absent, pre-2016 00:20 IST row → 2006-02-01 | unit (fixture) | `uv run pytest tests/test_spot_known_dates.py -x` | ❌ Wave 0 (needs pre2016 fixture) |
| DATA-02 | `v_mcx_spot_daily` picks last session; one row per date | integration (tmp_db) | `uv run pytest tests/test_spot_store.py -x` | ❌ Wave 0 |
| DATA-02 | Backfill: two chunks, ledger, crash after chunk 1 → resume asks only chunk 2, totals equal a clean run, 0 duplicates; guard counts ≤ 12 | integration (fake MCX session) | `uv run pytest tests/test_spot_step.py -x` | ❌ Wave 0 |
| DATA-02 | Nightly window due/skip rules; budget short → skipped, not failed; HTML/403 → blocked + cooldown | integration | `uv run pytest tests/test_spot_step.py -k nightly -x` | ❌ Wave 0 |
| DATA-04 | Yahoo frame → rows: NaN Close dropped, dividend kept, Adj Close ignored, dates tz-naive local (VEDL 2026-04-30 = 271.55, no 2026-05-01 row; INR 2026-12-12 Saturday kept) | unit (fake `history`) | `uv run pytest tests/test_yahoo_loader.py -x` | ❌ Wave 0 |
| DATA-04 | Full vs overlap fetch (start = 10th-last stored date), revision logged, NaN never overwrites, split triggers re-base, rate-limit → block + stop | integration | `uv run pytest tests/test_yahoo_step.py -x` | ❌ Wave 0 |
| DATA-04 | tz cache pre-seed is called and `Ticker.info` is never touched (fake Ticker whose `.info` raises) | unit | `uv run pytest tests/test_yahoo_loader.py -k info -x` | ❌ Wave 0 |
| both | Calendar: weekend MCX session kept; NSE holiday filled with filled=True, age 1; 3rd missing day → NaN; off-calendar INR row lands on next MCX day | unit | `uv run pytest tests/test_calendar.py -x` | ❌ Wave 0 |
| both | Returns: simple; NaN across filled/missing day and the day after; dividend added; breaks 2019-03-01, 2021-03-01, VEDL 2026-04-30 blank only those returns, prices intact | unit | `uv run pytest tests/test_returns.py -x` | ❌ Wave 0 |
| both | D-07: flags written for >threshold moves (2005-11-12/14 case), never blanking; confirm via CLI moves it to return_breaks | integration | `uv run pytest tests/test_move_flags.py -x` | ❌ Wave 0 |
| both | Migration 008: tables, no-delete triggers fire, seed rows present (7 series, 3 breaks), view works | integration | `uv run pytest tests/test_history_migration.py -x` | ❌ Wave 0 |
| both | STEPS order and isolation: spot crash does not stop yahoo/feeds | integration | `uv run pytest tests/test_update_isolation.py -x` | ✅ (extend) |

### Sampling Rate
- **Per task commit:** quick run command above (plus the touched test file).
- **Per wave merge:** `uv run pytest -q`.
- **Phase gate:** full suite green before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `tests/fixtures/mcx_spot/pre2016_trimmed.json`: whole rows only, cut from `data/raw/spike/mcx_spot/mcx-spot-pre2016_20261212T114723_64c4ac.json`. Include 2005-11-08..2005-11-16 (with the 287.00 Saturday), the 2006-02-01 00:20 row and its day, the 2009-12-22 00:15 pair, and one ordinary Saturday 2006-2013. Add provenance to `tests/fixtures/README.md` per its rule.
- [ ] `tests/fixtures/yahoo/actions_*.csv`: yfinance-shaped frames with `Dividends`/`Stock Splits` columns (the committed CSVs lack them because the spike used `actions=False`). Build them from the committed rows plus labelled synthetic action rows, and mark them as synthetic in the README (the "values never edited" rule is about real captures).
- [ ] A fake `Ticker`/`history` injectable (`Deps` gets `yahoo_history` like `mcx_session_factory`) and a fake MCX session for the spot step (reuse the bhavcopy test fakes).
- [ ] Test files listed in the map above.

## Security Domain

### Applicable ASVS Categories (Level 1)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | local single-user tool, no login |
| V3 Session Management | no | — |
| V4 Access Control | no | — |
| V5 Input Validation | yes | Validate the MCX envelope (`IsSuccess`, `Data` list), finite positive prices (`to_float`), dates from the epoch only, symbol equality `ALUMINIUM`; Yahoo frames: finite > 0 Close, no future dates; CLI args: ISO date regex, series_key must exist; Yahoo symbols from the DB match `^[A-Z0-9^=.\-]{1,20}$` before reaching yfinance |
| V6 Cryptography | no | sha256 of raw files via `save_gz` (integrity, not security) |
| V12 Files | yes | Raw file names built from code constants and ISO dates only (`save_gz` contract: "subdir, stem and suffix are code constants of the caller, not response content") |
| V13/V14 Config | yes | SQL identifiers only through `upsert_rows`' `_IDENTIFIER` check; values always bound parameters |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Bot-block / ban from MCX through extra requests | Denial of service (self-inflicted) | RateGuard cap + spacing, no mcxdata fetch functions, at most 1 nightly spot request, stop on 403/404/HTML |
| Yahoo spam-block via `Ticker.info` | DoS | tz cache pre-seed, no `.info`/`.dividends` accessors, a test that a fake `.info` is never touched |
| Malformed/hostile JSON or HTML challenge page | Tampering | `fetch(expect="json")` HTML detection, envelope validation, raw saved before parse |
| History loss through a write path | Tampering/Repudiation | No-delete triggers on all new tables, revisions logged, `test_no_destructive_sql` |
| SQL injection via ticker/series keys | Tampering | Parameter binding; identifiers whitelisted |

## Sources

### Primary (HIGH confidence)
- yfinance 1.8.0 source under `.venv/Lib/site-packages/yfinance/`: `multi.py` (download, `_download_one`), `scrapers/history.py` (history params, actions, keepna, split repair), `base.py` (tz lookup and info fallback, accessors), `utils.py` (parse_quotes, parse_actions, auto_adjust, safe_merge_dfs), `cache.py` (tz cache API), `config.py` (hide_exceptions default)
- mcx-data 1.2.0 `mcxdata/fetcher.py` (retrying `_get`), `session.py` (warm-up)
- Repo: `pipeline/update.py`, `pipeline/common.py`, `pipeline/bhavcopy.py`, `pipeline/rawstore.py`, `store/upsert.py`, `store/watchlist.py`, `store/migrations/003-005`, `loaders/rate_guard.py`, `loaders/guards.py`, `loaders/http_fetch.py`, `loaders/mcx_quirks.py`, `scripts/source_spike.py`, `tests/conftest.py`, `tests/test_no_destructive_sql.py`
- `docs/sources/mcx_spot.md`, `docs/sources/yahoo.md`, fixtures `tests/fixtures/mcx_spot/*.json`, `tests/fixtures/yahoo/*.csv`
- Read-only analysis this session of the spike raw files `data/raw/spike/mcx_spot/*.json` and `data/raw/spike/yahoo/*.csv` (no network, no DB access) and of yfinance's tz cache `tkr-tz.db`

### Secondary / Tertiary
- None. No web sources were needed, and no live MCX or Yahoo request was made (as instructed).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH. Everything is already installed and was read this session.
- yfinance behaviour: HIGH for request/column/info-path facts; MEDIUM-HIGH for "Close rescales on a future split" (library premise, not observed).
- Architecture/schema: HIGH that it fits the conventions; the names are recommendations.
- Calendar/threshold values: MEDIUM. They are data-backed recommendations within Claude's discretion.
- Pitfalls: HIGH (each one observed in source or data this session, except A4/A5).

**Research date:** 2026-12-17
**Valid until:** 2027-01-16 (30 days; yfinance and MCX endpoints can change, re-check if `uv.lock` moves yfinance off 1.8.0)
