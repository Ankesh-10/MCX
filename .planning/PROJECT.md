# MCX Aluminium Research

## What This Is

A private web app on Ankesh's PC that explains why MCX aluminium moves and checks whether those moves can be predicted. It is for Ankesh and their father only: a research tool for personal use, not a public product, not a trading terminal, and not investment advice. It is built as a general tracker (any MCX commodity, Yahoo ticker, FRED series, formula, news search or RSS feed can be added), with MCX aluminium as the first metal.

## Core Value

Every Indian-market series that matters for MCX aluminium (MCX spot and futures, USD/INR, Indian aluminium and metal stocks, Indian news and policy, events) lands in one local database lined up by date, so "why did aluminium move on this day?" can be answered from one place, with nothing paid.

## Requirements

### Validated

- ✓ Project skeleton: package layout (`src/mcx_research` with loaders, pipeline, analysis, models, config, db, paths), Streamlit entry `app/Home.py` with 7 empty page files (Streamlit to be replaced by the chosen frontend), TOML config (`settings.toml`, `watchlist.toml`), `run.bat` / `update.bat`, pytest smoke tests — existing

### Active

**Foundation**
- [ ] Local database holding every fetched series, headline and event, kept forever (engine to be confirmed; PLAN.md proposes SQLite at `data/mcx_research.db`)
- [ ] Configurable watchlist: instruments, searches and feeds can be turned on/off and added from the app
- [ ] Loaders: MCX spot (via `mcx-data`, ~10-year backfill), MCX daily bhavcopy (near-month futures close and open interest), Yahoo Finance (USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal, Nifty 50), Google News RSS searches on Indian topics, official RSS (RBI, PIB, SEBI), curated events (`data/events_seed.csv`, 2016 onwards, ~25 events)
- [ ] One-click "Update all data" in the app and `update.bat` for Task Scheduler; one loader module per source feeding a single update pipeline; broken sources are skipped and logged

**Analysis pages**
- [ ] Overview: price with event markers, 1-week to 1-year change, volatility, top correlations, latest headlines
- [ ] Prices: rebased comparison with the rupee and Indian aluminium/metal stocks, candlesticks with 20/50/200-day averages, drawdown, open interest, CSV download
- [ ] Correlations: matrix, rolling correlation, lead/lag up to 5 days, beta, correlation by year
- [ ] News: searchable archive, daily article count over price, rough headline tone
- [ ] Events: move 1/5/20 days after each event minus drift, averages by category, price path, biggest moves with that day's headlines, add/import events
- [ ] Tracking: turn instruments/searches/feeds on and off, add new ones, coverage and fetch log

**Model** (design still to be explored with Ankesh; PLAN.md's proposal below)
- [ ] Predict whether MCX aluminium closes higher 1, 5, 10 or 20 trading days ahead; **5 days is the main horizon**, the others are reported as secondary
- [ ] Train only on data up to 31 Dec 2025, score only on 2026; drop training rows whose prediction window reaches into 2026
- [ ] Inputs known before the next MCX session opens: aluminium's own returns/trend/volatility; latest moves in USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal, Nifty 50; event in the last week (India-only inputs)
- [ ] Logistic regression and gradient boosting, compared against baselines: always the usual direction, repeat the last move, follow the 20-day trend
- [ ] Model page: accuracy, balanced accuracy, AUC, feature importance, noise band (~±6 points on ~230 test days), illustrative long/short, daily predictions

**Real-data check and daily use**
- [ ] Run on Ankesh's PC, backfill ~10 years, fix differences between live sources and expectations, report actual 2026 results
- [ ] Scheduled nightly updates; add father's events; review after 2–4 weeks of use

### Out of Scope

- Live tick prices — no free source; keep using broker apps / TradingView
- LME data — no free source
- Global series (COMEX aluminium, Alcoa, Norsk Hydro, Chalco, Shanghai index, USD/CNY, DXY, crude, natural gas, US rates/FRED, Fed news) — user is only concerned with the Indian market for v1; possible v2 drivers
- Placing orders or any broker account (Zerodha, Upstox, Fyers, Angel) — research tool only, free data only
- Access for other people / hosted version with login — personal use for v1; possible later
- News as a model input — no free news history before collection starts; revisit after a year of collection
- Other metals switched on (copper, zinc, lead, nickel) — configured but disabled; later

## Context

- Repo is a fresh skeleton (commit `e2ee85e`). PLAN.md describes build phases 1–3 as "written", but none of that code is in this repo: the build starts from the skeleton.
- The plan is in `docs/PLAN.md` (living copy: https://claude.ai/artifact/5PByqGBpTiM8JvWRxQM3zd). It also compares the app with existing free and paid tools.
- Windows PC with Python 3.14.3 and git; dependencies are not installed yet. No git remote yet; a private GitHub repo `mcx-research` is planned.
- Data sources are unofficial or scraped in places: MCX blocks bots now and then, Yahoo access can change, free news covers only the last few weeks per fetch, and MCX futures/OI history only starts on the day collection begins.
- Expected model result: a small edge at best (55–58% on 5- or 20-day direction); a large edge most likely means a bug.

## Constraints

- **Tech stack**: Python data side on Windows (pandas/numpy, mcx-data, yfinance, requests, feedparser) — no cost. Frontend: a proper frontend, not Streamlit, to be discussed. Database engine, charting library and model library not yet confirmed
- **Data**: free sources only, no accounts — personal, zero-cost tool
- **Data locality**: `data/` and `logs/` stay on the PC and out of git (except `events_seed.csv` and placeholders)
- **Model validity**: train ≤ 2025-12-31, test on 2026 only, no leakage — otherwise results are meaningless
- **Resilience**: one broken source must not stop the update; stored history stays usable when a source breaks
- **Framing**: every page says "research tool for personal use, not investment advice"

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Use docs/PLAN.md as-is for scope (features, sources, pages) | User confirmed it at initialization | — Pending |
| Architecture decisions need Ankesh's explicit confirmation | User asked to confirm every architecture decision | — Pending |
| Data flow: one loader per source, one update pipeline, broken sources skipped and logged | Confirmed by user | ✓ Confirmed |
| Frontend: a proper frontend instead of Streamlit | User rejected Streamlit; framework and hosting to be discussed | ⚠️ Open |
| Database engine: SQLite (WAL) via stdlib sqlite3, numbered add-only migrations | Confirmed at Phase 1 discuss; works with any frontend, which stays a Phase 4 decision | ✓ Confirmed |
| Watchlist storage (TOML seed + database changes vs TOML only) | TOML seed + database as runtime truth (Phase 2 discuss, 2026-12-12) | ✓ Decided |
| Model design (LR + gradient boosting, train ≤2025 / test 2026, 3 baselines) | User wants to explore this | ⚠️ Open |
| Build from the skeleton, not from earlier code | The phase 1–3 code PLAN.md calls "written" isn't in this repo | — Pending |
| 5-day horizon is the model's main focus | PLAN.md recommendation; user agreed | — Pending |
| India-only scope for v1: no COMEX or other global series | User decision during requirements | ✓ Confirmed |
| Skipped codebase map | Repo is a skeleton; little to map | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-12 after requirements scoping (India-only)*
