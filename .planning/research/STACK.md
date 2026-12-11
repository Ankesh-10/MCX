# Stack Research

**Domain:** Single-user, local, free-data commodity price research app (MCX aluminium): ingestion, time-series analysis, event studies, direction model, web frontend
**Researched:** 2026-12-12
**Confidence:** HIGH for the Python data/model side (versions and Python 3.14 wheels verified directly; sources smoke-tested live). MEDIUM for the frontend and database recommendations. These are judgement calls between valid options, and the user must decide them.

> **How verification was done.** Every version below was read from the PyPI JSON API or `npm view` on 2026-12-12 (not from memory). A dry-run install (`pip install --dry-run --only-binary=:all:`) of the whole Python stack resolved cleanly on the user's Python 3.14.3 / Windows x64, using prebuilt wheels only. Then a real venv on 3.14.3 was built with `pandas yfinance mcx-data feedparser requests`, and every data source in PLAN.md was hit live (results in "Live source smoke test"). Node 24.14.1 and npm 11.11.0 are already installed on this PC.

---

## DECISIONS THE USER MUST CONFIRM (not decided by this research)

Each has a recommendation, but none is locked in.

| # | Decision | Recommendation | Runner-up | Confidence |
|---|----------|----------------|-----------|------------|
| D1 | Frontend | FastAPI + Vite + React + TypeScript SPA, served by FastAPI | NiceGUI (all-Python) or Dash (Plotly) | MEDIUM |
| D2 | Charting library (if D1 = React) | Apache ECharts 6 for everything, optionally TradingView lightweight-charts 5 for the main price chart | Plotly.js (figures built in Python) | MEDIUM |
| D3 | Database | SQLite (stdlib `sqlite3`, WAL, FTS5 for news) | DuckDB 2.0 as a read-only analytics add-on later | MEDIUM-HIGH |
| D4 | Model library | scikit-learn only: LogisticRegression + HistGradientBoostingClassifier | Add LightGBM 4.7 / XGBoost 3.4 only if there is a concrete need | HIGH |
| D5 | Watchlist storage | (Not a stack question, but it follows from D3.) With SQLite: TOML as seed, DB as source of truth | TOML only (cannot add from the UI without rewriting a file) | MEDIUM |

Details and trade-offs are in "Open Decisions in Depth" below.

---

## Recommended Stack

### Python runtime and core data stack (HIGH confidence, verified on Python 3.14.3 Windows)

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| Python | 3.14.3 (installed) | Runtime | Every package below ships a `cp314-win_amd64` wheel, an `abi3` wheel (works on 3.14) or a pure wheel, so no compiler is needed. Set `requires-python = ">=3.12"` (see Version Compatibility). |
| pandas | 3.1.2 | Time-series frames, alignment, resampling, event-window maths | The de facto tool for date-indexed multi-series work. `merge_asof`, `reindex(...).ffill()`, `rolling`, `pct_change`, `shift` cover the whole analysis layer. pandas 3 is current: string dtype is now `str` and copy-on-write is the default, so write new code for that and avoid chained assignment. |
| numpy | 2.5.5 | Array maths | Required by everything. |
| scipy | 1.18.1 | Stats helpers | Correlation tests, distributions. Also a dependency of scikit-learn. |
| statsmodels | 0.15.0 | Rolling OLS (beta), cross-correlation, Granger tests, Wilson confidence intervals for the "noise band" | Gives defensible stats beyond pandas `.corr()`. Pure analysis dependency with a cp314 wheel. |
| scikit-learn | 1.10.0 (released 2026-12-09) | Direction model, baselines, metrics, time-aware CV | See D4. Requires Python >=3.12. |
| mcx-data | 1.2.0 | MCX spot archive and daily bhavcopy | The package the user already confirmed. Pure wheel. See "Source integration notes" because behaviour differs from its README. |
| yfinance | 1.8.0 | Yahoo OHLCV for COMEX aluminium, FX, stocks, indices | Standard free wrapper. Now built on `curl_cffi>=0.17` (browser impersonation), which has a cp314 Windows wheel. |
| feedparser | 6.0.14 | Google News and official RSS | Standard. Fetch the bytes with `requests` (with a timeout) and pass them to `feedparser.parse`, because feedparser has no timeout control of its own. |
| requests | 2.34.2 | FRED CSV, RSS bytes, anything else over HTTP | Already a dependency of the above. |

### Backend / API (needed only if D1 = React or another separate frontend)

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| FastAPI | 0.167.0 | JSON API over the analysis layer, serves the built frontend as static files | Pure Python, Pydantic v2 typing, and auto-generated OpenAPI that can be turned into TypeScript types. |
| Uvicorn | 0.56.0 | ASGI server, bound to `127.0.0.1` | Plain `uvicorn` is enough for one local user; the `[standard]` extras are not needed. |
| Pydantic | 2.14.4 | Request/response models, config validation | Comes with FastAPI. Replaces ad-hoc dicts at the API boundary. |
| pydantic-settings | 2.16.4 | Optional, typed loading of `settings.toml` | Only if config grows. Stdlib `tomllib` is enough for now. |

### Database (D3)

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| SQLite | 3.50.4 (bundled in Python 3.14.3 `sqlite3`) | Single-file store at `data/mcx_research.db` | Zero install. FTS5 (full-text search for the news archive) and `INSERT ... ON CONFLICT DO UPDATE` upserts both verified working in the bundled build. Safe for two processes (web server + Task Scheduler `update.bat`) in WAL mode. At this scale (about 15 series x ~2.7k days = ~40k rows, plus news) any engine is fast, so concurrency and simplicity decide it. |

### Model (D4)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| `LogisticRegression` in a `Pipeline` with `StandardScaler` | scikit-learn 1.10.0 | Interpretable linear model | Right first model for ~2k noisy rows. Coefficients are readable. |
| `HistGradientBoostingClassifier` | scikit-learn 1.10.0 | Gradient boosting | Built in. No extra dependency or Windows wheel risk. It handles NaNs natively, which matters because series have different holidays. Fine at ~2.5k rows x ~30 features. Use shallow trees, strong regularisation and early stopping. |
| `DummyClassifier`, plus hand-written "repeat last move" and "20-day trend" baselines | scikit-learn 1.10.0 | The three baselines in PLAN.md | |
| `TimeSeriesSplit(gap=horizon)` | scikit-learn 1.10.0 | Hyper-parameter tuning inside the training window (<= 2025-12-31) | The `gap` stops overlapping 5-day labels leaking between folds. Never use shuffled `KFold`. |
| `roc_auc_score`, `balanced_accuracy_score`, `permutation_importance` | scikit-learn 1.10.0 | Reported metrics and feature importance | Permutation importance needs no extra library. Skip SHAP. |

### Frontend (D1/D2 — recommended option; alternatives below)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Node.js | 24.14.1 (installed) | Build-time only | Needed to build the frontend. It is not needed at run time because FastAPI serves the built `dist/`. react-router 8 needs Node >=22.22, and Vite 8 needs >=20.19 or >=22.12, so 24 is fine. |
| Vite | 8.4.2 | Dev server and bundler | Standard SPA toolchain. Needs no Node server at run time. |
| React | 19.3.1 | UI | Largest ecosystem, and the best-supported target for AI-assisted coding. |
| TypeScript | 7.0.2 (npm `latest`) | Types | npm `latest` is 7.0.2 (the native-compiler line). If any lint/plugin in the chain complains about TS 7, pin the newest older release. This is the only toolchain version I flag as an integration risk. |
| @vitejs/plugin-react | 6.3.1 | React support in Vite 8 | |
| React Router | 8.5.4 | 7 pages, client-side routing | Needs Node >=22.22. |
| @tanstack/react-query | 5.108.7 | Server-state cache, loading/error states, "Update all data" polling | |
| @tanstack/react-table | 9.3.1 | News archive, events, fetch log, top-moves tables | |
| Tailwind CSS | 4.3.5 | Styling | Fast to get a clean look. shadcn/ui (CLI `shadcn` 4.24.1) is the usual component layer on top. Components are copied into the repo, so they have no runtime version to track. |
| openapi-typescript + openapi-fetch | 7.13.0 + 0.17.0 | Generate TS types from FastAPI's OpenAPI | Keeps the API and UI in sync without a hand-written client. |
| ECharts | 6.1.0 | Candlesticks, MA lines, rebased comparison, heatmap, bars, scatter, event markers | One library covers every chart in the spec. See D2. |
| echarts-for-react | 3.1.0 | React wrapper | Optional. Direct `echarts.init` in a small hook is also fine. |
| lightweight-charts | 5.4.0 (optional) | TradingView-style price chart | Best-feeling candlestick/line chart. v5 has multi-pane (price/volume/OI) and `createSeriesMarkers` for event markers. It has no heatmap, so it can only be an addition to ECharts, never a replacement. |

### Supporting libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| tenacity | 9.2.1 | Retry with backoff for flaky sources | Wrap each loader's network call. It does not replace "skip and log on final failure". |
| tzdata | 2026.6 | Time-zone database for Windows | Already pulled in by pandas. Use `Asia/Kolkata` for MCX dates. |
| openpyxl | 3.1.5 | Excel reading | Dependency of `mcx-data`. Nothing to do. |
| pyarrow | 26.0.1 | Parquet export | Optional. Not required by pandas 3. Add it only if CSV/Parquet exports are wanted. |
| vaderSentiment | 3.3.2 (last release 2020, still works, pure Python) | "Rough headline tone" | Good enough as a rough signal. Extend its lexicon with metals words ("surge", "slump", "tariff", "duty hike"). LOW-MEDIUM confidence for finance text. Show it as "rough", as PLAN.md already does. |
| LightGBM | 4.7.0 (`py3-none-win_amd64` wheel) | Alternative boosting library | Only if HistGradientBoosting proves limiting. |
| XGBoost | 3.4.1 (`py3-none-win_amd64` wheel, needs Python >=3.12) | Alternative boosting library | Same. |
| Plotly (Python) | 7.2.0 | Server-built charts | Only if D1 = Dash, or if Plotly JSON is chosen as the chart transport. |
| SQLAlchemy | 2.1.10 | Core-level schema/upsert abstraction | Only if portability to Postgres is wanted later. Plain `sqlite3` is leaner for v1. |

### Development tools

| Tool | Version | Purpose | Notes |
|------|---------|---------|-------|
| pytest | 9.2.0 | Tests | Already in the skeleton. Test loaders against recorded fixtures, never live network. |
| ruff | 0.17.7 | Lint + format | One tool. |
| uv | 0.13.14 | Fast install and a lockfile | Recommended so `run.bat` installs from a locked set (`uv.lock`). Because most deps are unpinned today, a new release could break the app silently. |
| Vitest / Playwright | 5.1.2 / 1.66.0 | Frontend unit / smoke tests | Optional. Add Playwright only for one "app loads, charts render" smoke test. |

---

## Open Decisions in Depth

### D1. Frontend

The context: single user on Windows, localhost, data is small, the analysis happens in Python, and the user has rejected Streamlit and wants "a proper frontend". Seven pages: Overview, Prices, Correlations, News, Events, Model, Tracking. They are chart-heavy, with several forms (add instrument, add event, toggle feeds) and tables.

| Option | Versions | How charts are done | Pros | Cons | Fit |
|--------|----------|--------------------|------|------|-----|
| **A. FastAPI + Vite/React/TS SPA** (recommended) | FastAPI 0.167, React 19.3, Vite 8.4 | Candlesticks, heatmaps and event markers are done in JS with ECharts or lightweight-charts (D2). The API returns plain JSON series. | Full control of UX and the most "proper" result. Zero-install at run time (FastAPI serves `dist/`). Clean split: Python does all maths, UI only draws. API is reusable later (hosted version, phone). Best ecosystem for tables/forms. | Two languages. A build step (`npm ci && npm run build`, on first run and after UI changes, so `run.bat` needs Node installed, which it is). More code than Python-only options. | Best end-state. Highest initial effort. |
| B. FastAPI + Next.js 16.5 | | Same as A | SSR, file routing. | A Node server process at run time (or static export, which makes it A with more machinery). No SEO or SSR need on a private local tool. | Not recommended. Strictly more moving parts than A for this use. |
| C. Dash 4.5.2 (Plotly) | Dash 4.5.2, Plotly 7.2.0 | `go.Candlestick`, `go.Heatmap`/`px.imshow`, `add_vline`/annotations for events, `px.line` for rebased comparison, all in Python. Tables via `dash-ag-grid` or `dash_table`. | All Python, so one language. Best-in-class for analytical charts without JS. Mature; v4 (Feb 2026) refreshed the core components. | Callback-based UI gets tangled with 7 pages and many cross-filters. Plotly's candlestick (range slider, hover) feels less like a trading chart. Forms and CRUD (watchlist, events) are clunkier. Look is "dashboard", which may read as only a different Streamlit. | Fastest "not Streamlit" option for chart-first work. Moderate UI polish ceiling. |
| D. NiceGUI 4.2.0 | NiceGUI 4.2.0 (Dec 2026) | `ui.echart` takes an ECharts options dict (so candlestick, heatmap, markPoint/markLine are available from Python), and `ui.plotly` takes a Plotly figure. | All Python, built on Vue/Quasar, so it looks like a real app. Forms, tables, dialogs and tabs are first-class, which suits the watchlist and event editing. FastAPI underneath. | Server-held UI state per browser tab. A smaller ecosystem than React. API names change between major versions (it is on 4.x after 3.x only a few months ago, so expect churn). I could not load its docs page during research, so chart-element details are MEDIUM confidence. | Best "proper-looking but all-Python" option. |
| E. Reflex 0.12.0 | | `rx.plotly`, Recharts wrappers | Python compiled to React. | Pre-1.0 with breaking changes, a heavier toolchain (downloads Node/Bun and compiles a Next.js app), and state/event-handler model is harder to debug. | Not recommended. |

**Recommendation:** A, if the user is happy for the frontend to be TypeScript (Claude writes most of it). Choose D (NiceGUI) if they want one language and a real-app feel. Choose C (Dash) if they mainly want fast Plotly charts and low effort. Streamlit remains rejected.

**Run model for A (no extra services):** `run.bat` activates the venv, builds the frontend if `dist/` is stale, then runs `uvicorn mcx_research.api:app --host 127.0.0.1 --port 8000` and opens the browser. "Update all data" calls `POST /api/update`, which runs the pipeline in a background thread and reports progress in a job row. `update.bat` calls the same pipeline in a separate process, which is safe with SQLite WAL. Task Scheduler is the scheduler, so APScheduler/Celery/Redis are not needed.

### D2. Charting library (only if D1 is React)

| Library | Candlestick | Heatmap | Event markers | Multi-pane (price/volume/OI) | Notes |
|---------|-------------|---------|---------------|------------------------------|-------|
| **ECharts 6.1.0** (recommended base) | Native | Native | `markPoint` / `markLine` / `markArea` | Multi-`grid` layout | One library for all 7 pages. Tree-shakable. `dataZoom` for range selection. Apache-2.0. |
| lightweight-charts 5.4.0 (optional add-on) | Native | **None** | `createSeriesMarkers` (v5 moved markers into a separate primitive) | Native panes (v5) | Best trading feel and speed. Licence asks for TradingView attribution (NOTICE) on a *public* page, not an issue for a private tool. Draws no heatmaps or bars-by-category, so it must be used alongside another library. |
| Plotly.js (`plotly.js-dist-min` 4.3.1, `react-plotly.js` 4.1.0) | Native | Native | Shapes/annotations | Subplots | Large bundle (multi-MB unless partial bundles). Main advantage: Python can build the figure (Plotly Python 7.2.0) and ship JSON, so chart logic stays in Python. |
| Recharts 3.11.3 | None | None | | | Avoid. No candlestick or heatmap. |

**Recommendation:** ECharts alone by default. Add lightweight-charts for the Prices/Overview main chart in a later polish step if the TradingView feel matters. Pick Plotly.js only if the user wants all chart logic in Python.

### D3. Database: SQLite vs DuckDB vs Postgres

Workload: ~15-25 daily series (tens of thousands of rows total), a growing news archive (text, a few hundred rows a day at most), a handful of events, a fetch log, a watchlist table. Writes: one nightly batch plus occasional UI actions. Reads: ad-hoc chart queries and full-series loads into pandas.

| Criterion | SQLite (recommended) | DuckDB 2.0.1 | Postgres |
|-----------|----------------------|--------------|----------|
| Install | Built into Python | `pip install duckdb` (abi3 wheel verified) | Separate Windows service to install and maintain |
| Writer + reader from two processes (web server + `update.bat`) | **Yes** (WAL mode, `busy_timeout`) | **No.** One process can read-write, or many can read-only, but not both at once. The nightly Task Scheduler job would collide with the open app, or you would need a cross-process lock or the new Quack client-server layer. | Yes |
| Row upserts, UI edits (toggle watchlist, add event) | Strong (OLTP) | Works, but not its design centre | Strong |
| News text search | **FTS5** (verified in bundled 3.50.4) | FTS extension is available, but it is clunkier | Strong (`tsvector`) |
| Analytical SQL over millions of rows | Adequate at 40k rows | Excellent, but irrelevant at this size | Good |
| Pandas interop | `pd.read_sql` | Excellent (zero-copy) | Via driver |
| Ops burden | None | None | Backups, service, upgrades |

**Recommendation: SQLite.** The deciding factors are not speed. They are (1) the single-writer-process rule of DuckDB, which clashes with the app plus nightly update design already confirmed, and (2) FTS5 and transactional upserts for the news archive and watchlist edits. Do the heavy analysis in pandas, which is plenty at this volume. DuckDB can be added later as a read-only analytics layer if data grows by orders of magnitude. Postgres only makes sense if a hosted multi-user version is built later (PLAN.md phase 6). Schema should use `INSERT ... ON CONFLICT` keyed on `(series_id, date)` so re-running a loader is idempotent. Set `PRAGMA journal_mode=WAL`, `busy_timeout`, and `foreign_keys=ON`. Track schema changes with `PRAGMA user_version` and numbered SQL files. Alembic is overkill.

### D4. Model library

PLAN.md's choice stands. Training data is ~2,000-2,500 daily rows (2016 to 2025) and the expected edge is 55-58% at best. With that sample size, gradient-boosting libraries differ in speed, which does not matter, not in accuracy. `HistGradientBoostingClassifier` removes a dependency and handles missing values. If the user later wants monotonic constraints, early stopping on a time-ordered split or categorical handling, HGB supports them too. LightGBM 4.7.0 and XGBoost 3.4.1 both have Windows wheels and would work, but add install surface for no accuracy gain. Skip deep learning (PyTorch, etc.) because there is far too little data.

The 2026 test window (~230 days) gives a noise band of about plus or minus 6 points. Compute it with a Wilson interval (`statsmodels.stats.proportion.proportion_confint`) rather than a hand-typed figure, and show it next to every accuracy number.

---

## Installation

```bash
# Python (use uv for a locked, reproducible install; plain pip also works)
uv venv --python 3.14
uv pip install pandas==3.1.2 numpy==2.5.5 scipy==1.18.1 statsmodels==0.15.0 \
    scikit-learn==1.10.0 mcx-data==1.2.0 yfinance==1.8.0 feedparser==6.0.14 \
    requests==2.34.2 tenacity==9.2.1 vaderSentiment==3.3.2

# API layer (only if D1 = React)
uv pip install fastapi==0.167.0 uvicorn==0.56.0

# Dev
uv pip install pytest==9.2.0 ruff==0.17.7

# Frontend (only if D1 = React); run inside frontend/
npm create vite@latest frontend -- --template react-ts
npm install react@19 react-dom@19 react-router@8 @tanstack/react-query@5 @tanstack/react-table@9 \
    echarts@6 openapi-fetch@0.17
npm install -D vite@8 @vitejs/plugin-react@6 tailwindcss@4 openapi-typescript@7 vitest
# Optional, TradingView-style price chart
npm install lightweight-charts@5
```

`pyproject.toml` changes implied by this research:
- `requires-python = ">=3.12"`. scikit-learn 1.10, numpy 2.5 and xgboost 3.4 do not support 3.11, so the current `>=3.11` would let pip pick older packages on a 3.11 machine, and the repo is only run on 3.14.
- Replace `streamlit` (and `plotly`, unless D1 = Dash/NiceGUI) with the chosen frontend's dependencies.
- Add `statsmodels`, and `fastapi`/`uvicorn` if D1 = React.
- Pin or lock versions. The unpinned list can break silently, especially for the scraped sources (yfinance, mcx-data).

---

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| pandas 3.1 | Polars 2.2.0 | If datasets grow to many millions of rows. Not relevant at this scale, and the wider ecosystem (statsmodels, scikit-learn, yfinance) is pandas-native. |
| SQLite | DuckDB 2.0.1 | If analysis moves to heavy SQL over very large data and the writer is a single process (for example the app itself ingests, with no separate scheduled job). |
| SQLite | Postgres | Hosted multi-user version with login (PLAN.md phase 6). |
| scikit-learn HGB | LightGBM 4.7.0 / XGBoost 3.4.1 | Larger datasets (intraday, many instruments) or a need for GPU/distributed training. |
| React SPA + ECharts | Dash 4.5.2 | If the user prefers all-Python and mostly wants analytical Plotly charts quickly. |
| React SPA + ECharts | NiceGUI 4.2.0 | If the user wants all-Python with a real-app look and forms/tables first. |
| Windows Task Scheduler running `update.bat` | APScheduler 3.11.3 inside the web process | Only if updates must run while the app is open and no `update.bat` is wanted. The app would then need to stay running 24/7. |
| `requests` + `feedparser` | `httpx` 0.29.0 | Only if the API layer becomes async. Not needed for batch loaders. |
| VADER | FinBERT-style transformer | Only if headline tone becomes a model feature. That would add PyTorch and hundreds of MB, and PLAN.md already excludes news from the model. |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| Streamlit | The user rejected it. Full-script reruns, awkward multi-page state. | Option A/C/D above. |
| Next.js / SSR frameworks | No SSR, SEO or multi-user need. Adds a Node runtime process. | Vite SPA served by FastAPI. |
| Reflex 0.12 | Pre-1.0 and compiles a Next.js app on the user's machine. | NiceGUI or Dash if all-Python. |
| DuckDB as the *primary* store, with a separate nightly job | Single read-write process. The scheduled update and the open app would conflict. | SQLite (WAL). |
| Postgres for v1 | A Windows service to maintain for a one-user, ~40k-row dataset. | SQLite. |
| Redis / Celery / Docker | No need for a queue or container for one nightly batch on one PC. | A background thread + job table, and Task Scheduler. |
| SHAP | Adds a heavy dependency chain for a ~30-feature model. | `permutation_importance` and logistic coefficients. |
| Shuffled `KFold` / `train_test_split(shuffle=True)` | Leaks future information for overlapping 5-day labels. Results look good and are meaningless. | `TimeSeriesSplit(gap=horizon)` and the fixed 2025/2026 split. |
| Deep learning (PyTorch/TF) | About 2.5k rows. Will overfit. | Logistic regression and HGB. |
| `yfinance` `Ticker.info` / `Tickers.calendar` calls | The 1.8.0 release notes warn they risk spam-blocking, and none is needed for OHLC. | `yf.download(..., auto_adjust=False)` for prices only. |
| `ruptures`, `pandas-ta` (0.4.71b0, beta), `ta` (last release 2023) | `ruptures` declares `<3.14`. `pandas-ta` is beta. `ta` is stale. Moving averages and rolling vol are one line of pandas. | Plain pandas for 20/50/200-day averages, RSI, volatility. |
| Treating `mcx-data` README column names as truth | The installed 1.2.0 returns different columns (see below). | Pin the version and add a loader test with a recorded fixture. |

## Stack Patterns by Variant

**If the user picks the React SPA (A):**
- Backend returns tidy JSON (`[{date, close}, ...]`) from pandas, never HTML.
- Generate TypeScript types from `/openapi.json` with `openapi-typescript` to keep the two sides in sync.
- Bind to `127.0.0.1`. If the father later needs access from another device on the home network, that is a deliberate, separate decision (it needs at least a password).

**If the user picks Dash (C) or NiceGUI (D):**
- Drop FastAPI, openapi-*, Node and the whole `frontend/` folder.
- Put the update pipeline in `mcx_research.pipeline` either way, and have both the UI and `update.bat` call it, so the front-end choice never touches the data layer. The data/analysis/model layers are the same under every option.

**If the PC is offline or a source is blocked:**
- Every loader returns "no new rows" and logs, and the app keeps serving stored history. That behaviour is independent of the stack.

---

## Source integration notes (live smoke test, 2026-12-12, Python 3.14.3 venv)

| Source | Result |
|--------|--------|
| yfinance 1.8.0, 15 tickers (`ALI=F`, `INR=X`, `CNY=X`, `DX-Y.NYB`, `CL=F`, `NG=F`, `HINDALCO.NS`, `NATIONALUM.NS`, `VEDL.NS`, `^CNXMETAL`, `^NSEI`, `AA`, `NHY.OL`, `2600.HK`, `000001.SS`) | All 15 returned data up to 2026-12-11. `ALI=F` history from 2016-01-04 is 2,715 rows (about 10.9 years). Multi-ticker `download` with `group_by="ticker"` works. |
| FRED `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10` and `id=DFF` | HTTP 200, no key. Columns are `observation_date,<ID>`. Handle blank or "." values. |
| Google News RSS (`news.google.com/rss/search?q=...&hl=en-IN&gl=IN&ceid=IN:en`) | 100 entries returned. |
| mcx-data 1.2.0 `get_spot_archive` | Works. 10 years (2016-2026) took about 4 seconds for ALUMINIUM, 4,495 rows. |
| mcx-data 1.2.0 `get_bhavcopy(instrument="FUTCOM")` | Works, but returns **today's** snapshot only (no history). That matches PLAN.md's "history starts the day we begin". Symbols available are `ALUMINIUM` and `ALUMINI` (mini). |

Facts about `mcx-data` that affect design (found by running it, MEDIUM-HIGH confidence, since it is an unofficial scrape of MCX):
1. **Spot location changes over time.** The ALUMINIUM spot series is `MUMBAI` (2016-01 to 2019-02), `THANE` (2019-03 to 2021-02), `RAIPUR` (2021-03 onward), contiguous with no gaps between locations. Splicing these as one series without checking level shifts at the two joins (2019-03-01 and 2021-03-01) could produce false jumps in returns, volatility and event studies.
2. **Multiple rows per date.** Of the 4,495 rows only 2,794 are unique dates, so duplicate dates must be collapsed (for example keep the last timestamp per day and location) before use.
3. **Rows are not date-sorted** (newest first), and the `Date` column is a string with a time of day. Parse and sort it.
4. **Bhavcopy columns differ from the docstring**: the live frame has `Volume_Lots`, `Volume_Unit`, `Value_Lakhs`, `OI_Lots`, not `Volume`/`Value`/`OpenInterest`. Pin `mcx-data==1.2.0` and map columns in the loader.
5. The package is maintained by one person (about 100 commits, 8 stars). Treat MCX loading as the most fragile part and keep the planned manual bhavcopy CSV import fallback.

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|-----------------|-------|
| scikit-learn 1.10.0 | Python >=3.12 | PyPI `requires_python`. `pyproject.toml` currently says >=3.11, so raise it. |
| numpy 2.5.5 | Python >=3.12 | Same. |
| xgboost 3.4.1 | Python >=3.12 | Wheel is `py3-none-win_amd64`. |
| pandas 3.1.2 | numpy 2.5.5, Python >=3.11 | cp314 wheel. yfinance 1.8.0 and mcx-data 1.2.0 both import and run under pandas 3.1.2 (tested). |
| yfinance 1.8.0 | curl_cffi >=0.17 (0.17.1 resolved) | cp314 / abi3 wheel available. Do not pin `curl_cffi` below 0.17 (1.8.0 requires it). |
| mcx-data 1.2.0 | curl-cffi >=0.7, openpyxl >=3.1, pandas >=2 | Resolves to the same curl_cffi 0.17.1 as yfinance, with no conflict. |
| duckdb 2.0.1 | Python 3.14 via `cp312-abi3` wheel | Works, but see D3 about the process-lock rule. |
| lightgbm 4.7.0 | numpy, scipy, narwhals | `py3-none-win_amd64` wheel. |
| react-router 8.5.4 | Node >=22.22.0 | Installed Node 24.14.1 is fine. |
| Vite 8.4.2 | Node ^20.19 or >=22.12 | Fine. |
| echarts-for-react 3.1.0 | echarts ^3 to ^6, react any | Works with ECharts 6.1.0. |
| @vitejs/plugin-react 6.3.1 | Vite ^8 | Matches Vite 8.4.2. |
| TypeScript 7.0.2 | | npm `latest` is the 7.x native line. Check that any ESLint/typescript-eslint version added works with it. |

## Sources

- PyPI JSON API (`https://pypi.org/pypi/<package>/json`), read 2026-12-12 for all Python versions, `requires_python` and wheel filenames. HIGH.
- `pip install --dry-run --only-binary=:all:` on Python 3.14.3 / Windows x64, which resolved the full stack with binary wheels (pandas 3.1.2, numpy 2.5.5, scikit-learn 1.10.0, scipy 1.18.1, statsmodels 0.15.0, duckdb 2.0.1, fastapi 0.167.0, uvicorn 0.56.0, lightgbm 4.7.0, sqlalchemy 2.1.10, yfinance 1.8.0, mcx-data 1.2.0). HIGH.
- Live runs in a throwaway 3.14.3 venv of yfinance, mcx-data, FRED CSV and Google News RSS, as tabulated above. HIGH for "works today". The sources are unofficial, so there is no guarantee they stay up.
- `npm view` (npm registry), read 2026-12-12 for all JavaScript versions, `engines` and `peerDependencies`. HIGH.
- DuckDB 2.0 concurrency docs, `https://duckdb.org/docs/2.0/connect/concurrency`: one read-write process, or multiple read-only processes. Multi-process writing needs Quack or DuckLake. HIGH.
- yfinance release notes, `https://github.com/ranaroussi/yfinance/releases` (1.8.0 forces curl_cffi >=0.17, warns about `Ticker.info`/`Tickers.calendar` spam-blocking). MEDIUM-HIGH.
- TradingView lightweight-charts docs (`https://tradingview.github.io/lightweight-charts/docs`, `.../docs/panes`, `.../docs/migrations/from-v4-to-v5`): series types, panes, `createSeriesMarkers`, attribution requirement. MEDIUM-HIGH.
- mcx-data repo `https://github.com/NikhilSuthar/indian-market-data` and PyPI listing: MIT, 28 commodities, single maintainer. MEDIUM. Behaviour details come from running v1.2.0 myself.
- Dash 4 notes, `https://dash.plotly.com/whats-new-in-dash-4` and PyPI release feed (search summary only). MEDIUM.
- NiceGUI PyPI page `https://pypi.org/project/nicegui/` (4.2.0, Python 3.14 classifier, extras `plotly`/`highcharts`/`matplotlib`/`altair`). The NiceGUI docs site could not be loaded, so the claim that `ui.echart` accepts arbitrary ECharts options comes from prior knowledge. MEDIUM-LOW.
- Reflex/Dash/NiceGUI comparison blogs (vendor-authored; used only for popularity context). LOW.

---
*Stack research for: personal MCX aluminium commodity research app*
*Researched: 2026-12-12*
