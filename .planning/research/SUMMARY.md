# Project Research Summary

**Project:** MCX Aluminium Research
**Domain:** Single-user, local, free-data commodity research app (MCX aluminium): ingestion, time-series analysis, event study, 5-day direction model, web UI
**Researched:** 2026-12-12
**Confidence:** MEDIUM overall (HIGH for the Python data and statistics side, MEDIUM for frontend, database and source behaviour)

> **Read this first.** Several architecture decisions are reserved for Ankesh to confirm. They are listed in "Open Decisions" below and are labelled **open — needs user confirmation**. Nothing in this summary decides them. The only confirmed architecture item is the data flow: one loader per source, one update pipeline, broken sources skipped and logged.

## Executive Summary

This is a personal, local, batch-style research tool. Data arrives once a day from unofficial or scraped free sources (MCX spot and bhavcopy, Yahoo, FRED, Google News RSS, official RSS, a curated events file). It lands in one local store, is aligned onto a single MCX trading-day calendar, is analysed with pure Python functions, and is shown in a browser on 127.0.0.1. The structure is ETL into a local store with a thin read layer. The hard parts are the fragile sources, aligning series on different calendars and time zones, and avoiding self-deception in the model.

Recommended approach: build the data foundation first and verify each source against live responses before freezing the schema. The Python side (pandas 3.1, scikit-learn 1.10, yfinance 1.8, mcx-data 1.2, feedparser, requests) installs with prebuilt wheels on Python 3.14.3. Keep the layering store → analysis → models → services so the frontend can be chosen later. SQLite in WAL mode is the recommended default store (open decision D3), favoured over DuckDB because the app and the nightly update are two processes. Correlations use log returns only. Every series has an explicit calendar and availability rule. The model uses a label-window split with purging and an overlap-adjusted uncertainty band.

Main risks:
1. The plan's noise band is too narrow. "±6 points on ~230 days" holds only for 1-day labels. For 5-day labels the effective sample is about 46 independent windows, so the 95% band is about ±14 points; 55–58% is indistinguishable from a coin flip.
2. MCX spot is an indicative per-location price with several rows per date and location changes, so it is not a tradeable futures close.
3. Free sources often return empty results or HTML with HTTP 200, not exceptions, so "skipped and logged" must cover empty and stale results.
4. Hindsight and leakage in the model and the curated events list.

## Key Findings

### Recommended Stack

Runtime Python 3.14.3 (`requires-python >= 3.12`). Core: pandas 3.1.2, numpy 2.5.5, scipy 1.18.1, statsmodels 0.15.0, scikit-learn 1.10.0, mcx-data 1.2.0, yfinance 1.8.0, feedparser 6.0.14, requests 2.34.2. Pin everything; use uv with a lockfile. Dev: pytest 9.2, ruff 0.17.

Frontend, database and charting are open (see D1–D3). Researchers' recommendations: FastAPI + Vite + React + TypeScript SPA (FastAPI 0.167, Uvicorn 0.56 bound to 127.0.0.1, React 19, Vite 8, React Router 8, TanStack Query/Table), charts in Apache ECharts 6 (optional TradingView lightweight-charts 5 for the main price chart), SQLite (stdlib sqlite3, WAL, FTS5). Model library: scikit-learn only (LogisticRegression, HistGradientBoostingClassifier).

Avoid: Streamlit (rejected by user), Next.js, Reflex, DuckDB as primary store, Postgres for v1, Redis/Celery/Docker, SHAP, shuffled KFold, ruptures, pandas-ta, yfinance `Ticker.info`.

Live source facts (2026-12-12 smoke test) that change design:
- MCX ALUMINIUM spot location changes: MUMBAI (2016-01 to 2019-02), THANE (2019-03 to 2021-02), RAIPUR (2021-03 onward). Check level shifts at joins before splicing.
- 4,495 spot rows cover 2,794 unique dates; collapse duplicates. Rows are newest-first; Date is a string with time of day.
- Bhavcopy live columns are `Volume_Lots`, `Volume_Unit`, `Value_Lakhs`, `OI_Lots` (not the documented names). `get_bhavcopy` returns today's snapshot only.
- All 15 Yahoo tickers returned data to 2026-12-11; `ALI=F` from 2016-01-04 is 2,715 rows.
- FRED CSV works without a key; blanks and "." become NaN.
- Google News RSS returned 100 entries.

### Expected Features

The seven-page set in docs/PLAN.md is correct. Gaps are inside pages.

Table stakes:
- **Cross-cutting:** "data last updated" per series; shared date presets; single aligned calendar with documented fill rule; shared log-returns module; stale-quote flags for COMEX; units on every axis; "research tool, not investment advice" footer.
- **Prices:** rebased comparison with user anchor date; candlesticks with 20/50/200-day MAs (check spot OHLC; if close-only, show a line); drawdown; MCX vs COMEX-in-Rs/kg spread; open interest with "since <date>" caption; CSV download; spot vs futures labelled.
- **Correlations:** returns only; matrix with n per cell; weekly option; rolling with ±1.96/√window band; lead/lag −5..+5 with band and plain-words sign convention; beta with R² and SE; by-year with n.
- **News:** dedupe by normalised URL and title hash; published and first-seen timestamps; FTS5 search; daily count with spike flag; link-out only.
- **Events:** 1/5/20-day abnormal moves from a clean estimation window; after-close day-0 rule; pre-event window (−5 to −1); category averages shown only with n ≥ 5, with dispersion and hit rate; biggest moves joined to headlines; add/edit/import with validation.
- **Model:** train ≤ 2025-12-31, test 2026, purging; three baselines on the same rows; base rate; accuracy, balanced accuracy, AUC; permutation importance; daily predictions; horizon selector (5 default); leakage tests.
- **Tracking:** toggles; add with test fetch; coverage; fetch log.
- **Update:** per-source result table; idempotent upsert; incremental with overlap; run lock; backfill vs incremental.

Differentiators: move decomposition (MCX ≈ COMEX + USD/INR + premium change); placebo test for events; append-only forward prediction log; overlap-adjusted "months needed" estimate; day explorer; seasonality; volatility percentile strip; father's events workflow.

Defer: news as model input (after ~1 year of history); other metals; hosted/multi-user; partial correlation vs Nifty 50; Granger test; calibration plot.

Refuse: buy/sell/hold or confidence badges; tuning UI on 2026; auto-retrain on 2026; price-level correlation or forecasting; deep learning/AutoML; many technical indicators; live ticks; LLM commentary; alerts; portfolio/order entry; silent gap filling; significance stars; other metals in v1.

### Architecture Approach

Batch ETL into a local store with a thin read layer. Imports point downwards only: frontend → api → services → (analysis, models) → store → database. Loaders never touch the DB; the pipeline is the only writer; analysis and models never touch the network or UI.

Major components:
1. **loaders/<source>.py** — one module per source (mcx_spot, mcx_bhavcopy, yahoo, fred, google_news, rss_feed, events_seed); returns LoaderResult; explicit registry dict.
2. **pipeline/update.py** (+ plan.py, validate.py, derive.py) — single writer; lock; per-item plan, load, validate, upsert in one transaction, fetch_log; derive after; exceptions and empty/invalid results = skip + log; exit code ok/partial/failed.
3. **store/ + db.py** — only SQL location; WAL, busy_timeout, foreign keys; numbered migrations via PRAGMA user_version. Tall `bars(series_id, date, open, high, low, close, volume, open_interest, fetched_at, run_id)` PK (series_id, date); `mcx_contracts` raw bhavcopy rows; `articles` + `article_hits` + FTS5; `events`; `fetch_runs`, `fetch_log`; `watchlist_items`; `series`.
4. **analysis/panel.py** — single owner of calendar and availability; backward as-of join onto the MCX trading-day index; capped forward-fill; pivot to wide only in memory.
5. **analysis/\*** — pure functions (returns, correlation, lead/lag, beta, event study, drawdown, news counts).
6. **models/\*** — build_dataset is the only feature/label builder; split by label end date; pipelines fit on train only; runs persisted (model_runs, model_predictions).
7. **services/\*** — one function per UI question, JSON-ready; the seam that keeps the frontend choice cheap.
8. **Frontend/api** — open (D1).

Patterns: adapter per source; single-writer pipeline with per-item isolation and fetch log; natural-key upserts with overlap window; never delete rows; never overwrite a good value with NULL; archive raw before parse (bhavcopy); compute analytics on request, persist model runs only; subprocess for long updates with polled status.

Confirmed data flow (user): one loader per source, one update pipeline, broken sources skipped and logged.

### Critical Pitfalls

1. **Building on unverified sources.** Prevention: source spike is the first task; save raw payloads to data/raw/; record columns, dtypes, earliest date, rows/day, units, holiday behaviour, latency. Freeze the schema only after.
2. **MCX spot is not a futures close.** Prevention: one location rule (last session per date per location, checked joins); assert uniqueness (series, date); report zero-change share; label "MCX aluminium spot (indicative)"; keep bhavcopy near-month separate; never claim the long/short is tradeable.
3. **Silent failures.** Prevention: loaders return (rows, status, reason); zero rows = failure unless a known holiday; validate schema, duplicates, positive prices, flagged move cap, last-date freshness; Yahoo sequential with backoff, auto_adjust=False, no custom sessions.
4. **Time alignment and levels.** Prevention: exchange-local dates (never via UTC); as-of joins; returns-only correlation with a test that rejects levels; lag 0 labelled "same-day overlap, not a lead"; note that MCX Rs prices embed USD/INR mechanically.
5. **Model leakage and understated noise band.** Prevention: decision time = before next MCX open; available_at check; purged walk-forward CV with purge and embargo ≥ horizon; permuted-label canary (~50%); overlap-adjusted interval beside every metric; freeze features and grid before the first look at 2026.

Moderate: futures roll (per-contract raw rows, explicit roll rule); event day-0 mapping and small N; Google News duplicates and GMT pubDate; Windows Task Scheduler (Start-in folder, absolute venv Python, PYTHONUTF8=1, wake-to-run, run ASAP after missed start); never use to_sql(replace) or INSERT OR IGNORE; pandas 3 copy-on-write and removed aliases.

## Implications for Roadmap

Suggested phases (dependency order; decision-free where possible):

### Phase 1: Source spike and data foundation
**Rationale:** highest uncertainty; everything depends on real source behaviour.
**Delivers:** raw payload snapshots and per-source data dictionary; MCX spot location rule; aluminium naming; ALI=F history and bhavcopy past-date check; dependency pins and clean Python 3.14.3 install from lockfile; SQLite pragmas and FTS5 check; store/ schema and migrations; watchlist sync (depends on D4); idempotent events seed import.
**Avoids:** Pitfalls 1, 2, 7, 8, 15.
**Open dependency:** D3 and D4 before schema freeze.

### Phase 2: Ingestion vertical slice and scheduling
**Rationale:** one update pipeline; loaders in reliability order (Yahoo → FRED → MCX spot (spike early) → bhavcopy → news/RSS). Schedule update.bat as soon as bhavcopy and news work, since those histories start only on the collection day.
**Delivers:** pipeline with lock, isolation, validation, upsert, fetch_log, exit codes; loaders with recorded-fixture tests; update.bat and Task Scheduler; nightly backup via the SQLite online backup API; per-source result table.
**Uses:** yfinance, mcx-data, requests, feedparser, tenacity.
**Avoids:** 7, 8, 15, 16 (news dedupe and UTC pubDate before first fetch).

### Phase 3: Derived series and aligned panel
**Rationale:** every analysis page and the model depend on one calendar and returns module; errors here are silent.
**Delivers:** derive.py for COMEX in Rs/kg with unit metadata and unit test (÷1000 valid only for ALI=F in USD/tonne); analysis/panel.py with calendar and availability rules and capped ffill; shared returns module; stale and zero-change flags; per-pair n; bhavcopy near-month roll logic from raw contract rows; MCX-vs-COMEX spread series.
**Avoids:** 3, 5, 6, 9.
**Research flag:** session end times and Yahoo date stamps verified empirically on known dates.

### Phase 4: Analysis modules (Correlations, News statistics, Events)
**Rationale:** pure functions over the panel; parallelisable.
**Delivers:** correlation matrix, rolling, lead/lag with bands, beta, by-year on returns with intervals; event study with estimation window, abnormal returns, reaction-session mapping, placebo percentile, category averages with n and minimum-n rule; news counts, dedupe, rough tone.
**Avoids:** 4, 10, 14.
**Research flag:** reaction-session mapping (Fed after IST midnight; Budget on a Saturday) and placebo method.

### Phase 5: Model core (parallel with Phases 4 and 6)
**Rationale:** needs panel and events only; the validation protocol must be written first.
**Delivers:** written protocol (decision time, label start, purge/embargo, frozen config hash, interval method); build_dataset; split by label end; leakage tests (prefix invariance, permuted-label canary, split assertions); baselines (majority, repeat last h-day move, 20-day trend); LR and HGB in pipelines; overlap-adjusted interval (Wilson on effective n or block bootstrap); permutation importance on validation data; persisted model_runs; frozen daily scoring; test-score counter.
**Avoids:** 11, 12, 13.
**Open dependency:** D5–D9. Do not score 2026 until the design is confirmed and frozen.

### Phase 6: Frontend shell, services and API (gated on D1)
**Rationale:** the only phase that depends on the frontend choice.
**Delivers:** chosen frontend and delivery; "Update all data" with job status; Tracking (toggles, add with test fetch, coverage, fetch log); Overview and Prices first; then Correlations, News, Events, Model pages reading services and persisted runs; disclaimer on every page and export.
**Open dependency:** D1, D2.

### Phase 7: Real-data check, hardening and daily use
**Delivers:** ~10-year resumable backfill; restore drill; reboot and logged-off scheduler test; clean-venv install check; actual 2026 results with intervals vs baselines; father's events added; review after 2–4 weeks.
**Avoids:** 8, 12, 15.

### Phase Ordering Rationale

store → pipeline → panel is a strict chain; the frontend gates only Phase 6; scheduling is pulled into Phase 2 because bhavcopy and news history can't be backfilled; the source spike comes first.

### Research Flags

- **Needs research:** Phase 1 (MCX archive and bhavcopy behaviour, ALI=F history and units, bhavcopy backfill, aluminium naming); Phase 3 (session timing, availability); Phase 4 events (reaction-session mapping, placebo); Phase 5 (written protocol; interval method); Phase 6 (depends on option; NiceGUI chart API unverified).
- **Standard patterns:** Phase 2 pipeline core; Phase 6 table and form pages; Phase 7 backup/restore and scheduler checks.

## Open Decisions

All **open — needs user confirmation**. Researchers' recommendation and runner-up shown; none decided.

| # | Decision | Recommendation | Runner-up / alternatives | Confidence |
|---|---|---|---|---|
| D1 | Frontend (Streamlit rejected) | A: FastAPI + Vite + React + TypeScript SPA served by FastAPI | B: FastAPI + Jinja2 + HTMX + Plotly.js; C: Dash (all Python, Plotly); D: NiceGUI (all Python, API churn, chart API unverified) | MEDIUM |
| D2 | Charting library (if React) | Apache ECharts 6; optional TradingView lightweight-charts 5 for the main price chart | Plotly.js (chart logic in Python). Recharts not suitable | MEDIUM |
| D3 | Database engine | SQLite (WAL, FTS5): app and scheduled update are two processes; DuckDB allows only one read-write process | DuckDB as a later read-only analytics add-on; Postgres only for a hosted multi-user version | MEDIUM-HIGH |
| D4 | Watchlist storage (follows D3) | TOML seed + DB as runtime truth; sync inserts missing keys, never overwrites user edits | TOML only (needs tomlkit; write-race risk with update.bat) | MEDIUM |
| D5 | Model library | scikit-learn only: LogisticRegression + HistGradientBoostingClassifier + three baselines | LightGBM / XGBoost only if a concrete need appears | HIGH |
| D6 | Entry price and label start | Decision time before next MCX open; label start at next session, documented; long/short labelled illustrative | Keep close-to-close label and state the simplification | MEDIUM |
| D7 | Uncertainty band | Replace ±6 with an overlap-adjusted band: 5-day ≈ ±14 (effective n ≈ 46); 10-day ≈ ±20; 20-day ≈ ±29. Wilson on effective n or block bootstrap | Keep ±6 only for 1-day labels | MEDIUM-HIGH (arithmetic) |
| D8 | Events as a model feature | Leave out in v1, or only events with recorded_at ≤ t; curated events are hindsight-biased | Only scheduled, known-in-advance events (Fed/RBI/Budget calendar) | MEDIUM |
| D9 | Horizons | 5-day primary; others secondary, each shown with its band | Keep 1/5/10/20 with a band visible for each | HIGH |
| D10 | COMEX × USD/INR benchmark | Keep, with unit metadata and a unit test; also show COMEX in USD because Rs prices embed USD/INR | COMEX in USD only for correlations | MEDIUM |

Confirmed (do not reopen): data flow — one loader per source, one update pipeline, broken sources skipped and logged.

## Confidence Assessment

| Area | Confidence | Notes |
|---|---|---|
| Stack | HIGH (Python data/model); MEDIUM (frontend, DB) | Versions and wheels verified on PyPI/npm 2026-12-12; dry-run install resolved; live smoke test done; frontend/DB are judgement calls |
| Features | MEDIUM | Page set matches domain norms; competitor comparison is general knowledge |
| Architecture | MEDIUM-HIGH | Established patterns; session timing MEDIUM/LOW, to check in Phases 1 and 3 |
| Pitfalls | MEDIUM | Statistical/leakage HIGH; MCX and Yahoo behaviour MEDIUM; VERIFY items for the spike |

**Overall confidence:** MEDIUM. The data and statistics side is solid enough to plan against; frontend and DB are open; source behaviour must be confirmed by the Phase 1 spike before schema freeze.

### Gaps to Address

- MCX spot OHLC or single price? Decides candlesticks and label. Handle in Phase 1; if close-only, show a line.
- Bhavcopy past-date availability. If available, missed days are recoverable. Verify in Phase 1; fallback is manual CSV import.
- Aluminium naming and ALUMINI exclusion. Phase 1 via list_commodities().
- ALI=F history depth and roll behaviour. Phase 3 flags.
- Session timing (MCX close, COMEX settle, Yahoo date stamps). Phase 3 empirical check.
- Events reaction-session mapping. Add an after-close/time column to the seed; test in Phase 4.
- LightGBM/DuckDB 3.14 wheels: only if those options are chosen.
- NiceGUI chart API: verify before choosing NiceGUI.
- pyproject requires-python is >=3.11; raise to >=3.12 in Phase 1.
- docs/PLAN.md ±6 claim is corrected in D7; reflect it in roadmap success criteria.

## Sources

### Primary (HIGH confidence)
- PyPI JSON API and pip dry-run on Python 3.14.3 (read 2026-12-12); live venv runs of yfinance, mcx-data, FRED CSV, Google News RSS; npm registry; DuckDB 2.0 concurrency docs; .planning/PROJECT.md.

### Secondary (MEDIUM confidence)
- TradingView lightweight-charts docs; yfinance release notes and issues; mcx-data repo and docs; Dash 4 notes; NiceGUI PyPI page; MacKinlay 1997; Binder 1998; Lopez de Prado purged/embargo methods; Benjamini-Hochberg; Lo and MacKinlay; CME and Yahoo ALI=F pages.

### Tertiary (LOW confidence)
- Competitor comparison from general knowledge; Python 3.14 support trackers and vendor blogs; exact MCX/COMEX/Yahoo session timings (verify in Phase 3).

---
*Research completed: 2026-12-12*
*Ready for roadmap: yes, with open decisions D1–D10 flagged for user confirmation before the roadmapper locks any architecture phase.*
