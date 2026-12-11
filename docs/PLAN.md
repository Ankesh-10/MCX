# MCX aluminium research app: plan

Plan as of 2026-12-11. Living copy: https://claude.ai/artifact/5PByqGBpTiM8JvWRxQM3zd

## Goal and scope

A private web app on Ankesh's PC that explains why MCX aluminium moves and checks whether those moves can be predicted. It is for Ankesh and their father only. It is not a public product and not a trading terminal.

- **First metal:** MCX aluminium. Copper, zinc, lead and nickel are already set up but switched off.
- **Built as a general tracker:** any MCX commodity, Yahoo ticker, FRED series, formula, news search or RSS feed can be added from the app.
- **Free data only, no broker:** no Zerodha, Upstox, Fyers or Angel accounts.
- **Out of scope for v1:** live tick prices, LME data (no free source), placing orders, and access for other people.

## How it differs from existing tools

TradingView, Investing.com, Moneycontrol and broker apps already chart MCX prices well. Paid services (Bloomberg, Fastmarkets, SMM) have LME data and metals news. This app does what those free tools don't, and it costs nothing.

| What you need | Free tools today | This app |
| --- | --- | --- |
| MCX, global prices, currency, stocks and policy on one timeline | Separate charts, compared by eye | One database, every series lined up by date |
| Why did aluminium jump or fall on a given day? | Search news by hand | Every big move listed with the events and headlines from that day |
| How did past duty changes, RBI/Fed decisions or tariffs affect prices? | Not offered | Event study: % move 1, 5 and 20 days after, minus normal drift |
| News history | Free sources drop articles after a few weeks | Every headline fetched is kept forever |
| Does COMEX move first, and how strong is the link? | Not offered | Correlation, lead/lag and year-by-year tables |
| Can a model predict direction? | Paid "signals" with no proof | Trained up to 2025, tested on 2026, compared with simple rules |
| Live ticks, LME, order entry | Broker apps, TradingView | Not offered; keep using those |

## Data sources

All sources are free and need no account. Whatever the app fetches is saved in its own database, so history keeps growing.

| Data | Source | History | Limit to know |
| --- | --- | --- | --- |
| MCX aluminium spot price (daily) | MCX archive via the `mcx-data` package | Years (10 by default) | MCX blocks bots now and then; can break if MCX changes its site |
| MCX aluminium futures: near-month close and open interest | MCX daily bhavcopy | Starts the day we begin | Must run daily to build history |
| COMEX aluminium, USD/INR, USD/CNY, dollar index, crude, natural gas | Yahoo Finance (`yfinance`) | 10+ years | Unofficial; COMEX aluminium trades thinly |
| Hindalco, NALCO, Vedanta, Nifty Metal, Nifty 50, Alcoa, Norsk Hydro, Chalco, Shanghai index | Yahoo Finance | 10+ years | Stock prices also reflect company news |
| US rates (Fed funds, 10-year yield) | FRED public CSV | Decades | None |
| News on aluminium, Indian metal policy, China, tariffs, RBI/Fed | Google News RSS searches | Last few weeks per fetch | Saved on every run, so the archive grows |
| Official announcements | RBI, PIB, SEBI, Federal Reserve RSS | Recent items | A broken feed is skipped and logged |
| Past key events | Hand-curated list (`data/events_seed.csv`), editable in the app | 2016 onwards, ~25 events | Add events you care about |

No free LME price exists. COMEX aluminium in Rs/kg (COMEX × USD/INR ÷ 1000) is the global benchmark; the gap to MCX is roughly India's premium or discount.

## Features

| Page | Question it answers | What you see |
| --- | --- | --- |
| Overview | Where is aluminium now and what is it moving with? | Price with event markers, 1-week to 1-year change, volatility, top correlations, latest headlines |
| Prices | How does MCX compare with COMEX, the rupee and aluminium stocks? | Rebased comparison, candlesticks with 20/50/200-day averages, drawdown, open interest, CSV download |
| Correlations | What moves with aluminium, and does anything move first? | Correlation matrix, rolling correlation, lead/lag up to 5 days, beta, correlation by year |
| News | What is being said, and when did coverage spike? | Searchable archive, daily article count over price, rough headline tone |
| Events | How did past events affect the price? | Move 1/5/20 days after each event minus drift, averages by category, price path, biggest moves with that day's headlines, add/import events |
| Model | Can the next move be predicted better than simple rules? | 2026 test results vs baselines, feature importance, illustrative long/short, daily predictions |
| Tracking | What is being followed? | Turn instruments, searches and feeds on/off, add new ones, coverage and fetch log |

A sidebar button updates all data; `update.bat` does the same for Windows Task Scheduler.

## Model

Predicts whether MCX aluminium closes higher 1, 5, 10 or 20 trading days ahead. Trains only on data up to 31 Dec 2025; scored only on 2026.

- **Inputs:** aluminium's own returns, trend, volatility; latest moves in COMEX aluminium, USD/INR, USD/CNY, DXY, crude, natural gas, Hindalco, NALCO, Alcoa, Chalco, Nifty Metal; whether an event happened in the last week.
- **Timing:** every input is known before the next MCX session opens.
- **Models:** logistic regression and gradient boosting.
- **No 2026 leakage:** training rows whose prediction window reaches into 2026 are dropped.
- **Baselines to beat:** always the usual direction, repeat the last move, follow the 20-day trend.
- **Reported:** accuracy, balanced accuracy, AUC, feature importance, noise band (~±6 points with ~230 test days).
- **News not in the model yet:** no free news history before collection starts.

Expect a small edge at best (55–58% on 5- or 20-day direction); a large edge would most likely be a bug.

## Tech stack and how it runs

Python on Windows, no server, no cost: Streamlit (web UI), SQLite (`data/mcx_research.db`), pandas/numpy, Plotly, scikit-learn, mcx-data, yfinance, requests, feedparser.

1. Install Python 3.11+.
2. Get the code from the private GitHub repo `mcx-research`.
3. Double-click `run.bat` (sets up on first run, opens the app).
4. Click **Update all data** (first run backfills ~10 years).
5. Optional: schedule `update.bat` nightly.

## Build phases

1. Foundation (written): database, configurable watchlist, loaders, one-click update.
2. Analysis pages (written).
3. Model (written).
4. Real-data check (next): run on Ankesh's PC, backfill, fix live-source differences, report actual 2026 results.
5. Daily use: scheduled updates, add father's events, review after 2–4 weeks.
6. Later: other metals, news in the model after a year of collection, hosted version with login.

## Risks and limits

| Risk | Effect | Fallback |
| --- | --- | --- |
| MCX changes its site or blocks `mcx-data` | MCX prices stop updating | Stored history stays; manual bhavcopy CSV import; free broker API later if allowed |
| No free LME price | Benchmark is thinly traded COMEX | Cross-check with Hindalco, Alcoa, Chalco |
| No free past MCX futures data | Futures/OI history starts day one | Spot history used for long-run analysis |
| Free news covers recent weeks only | Thin news analysis at first | Update daily; curated events cover 2016–2025 |
| Model finds no edge | No better than simple rules | Still a useful answer; analysis works without it |
| Yahoo changes access | Global prices stop updating | yfinance usually fixed quickly; history stays |

Research tool for personal use, not investment advice.

## Open decisions

- [ ] Approve the plan or say what to change.
- [ ] Create empty private GitHub repo `mcx-research`.
- [ ] Choose a folder on the PC for real-data testing.
- [ ] Model horizon focus: 1, 5 or 20 days (recommended: 5).
- [ ] Events the father knows moved aluminium.
