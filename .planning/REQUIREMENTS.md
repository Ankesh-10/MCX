# Requirements: MCX Aluminium Research

**Defined:** 2026-12-12
**Core Value:** Every Indian-market series that matters for MCX aluminium lands in one local database lined up by date, so "why did aluminium move on this day?" can be answered from one place, with nothing paid.

**Scope note:** v1 is India-only (MCX, USD/INR, Indian stocks and indices, Indian news and official sources). Architecture choices (frontend, database engine, watchlist storage, model design) are still open and need Ankesh's confirmation; these requirements describe what the app does, not how.

## v1 Requirements

### Data

- [x] **DATA-01**: Every fetched price, headline and event is stored locally and kept forever, even if a source later stops working
- [x] **DATA-02**: User has ~10 years of daily MCX aluminium spot history, one value per trading day
- [ ] **DATA-03**: User has daily MCX aluminium futures data from the bhavcopy (near-month close and open interest) from the day collection starts, with each contract's raw rows kept
- [x] **DATA-04**: User has daily history for USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal and Nifty 50
- [ ] **DATA-05**: User has an archive of Google News headlines from Indian searches (aluminium, Indian metal policy, RBI), with duplicates removed and both published and fetched times kept
- [ ] **DATA-06**: User has an archive of RBI, PIB and SEBI announcements from their RSS feeds
- [x] **DATA-07**: User has the curated events from `data/events_seed.csv` (2016 onwards) loaded, and re-importing does not create duplicates

### Update

- [ ] **UPD-01**: User can update all data with one click in the app
- [ ] **UPD-02**: User can schedule `update.bat` nightly in Windows Task Scheduler and it runs without the app open
- [ ] **UPD-03**: When one source fails or returns empty or bad data, the other sources still update, and the failure is logged
- [ ] **UPD-04**: User can see the result of the last update per source (rows added, skipped, error)
- [ ] **UPD-05**: Running the update twice, or the button and the scheduler together, never creates duplicate or corrupt data

### Overview

- [ ] **OVR-01**: User can see the MCX aluminium price chart with event markers
- [ ] **OVR-02**: User can see the 1-week, 1-month, 3-month and 1-year change and current volatility
- [ ] **OVR-03**: User can see which tracked series currently move most with aluminium
- [ ] **OVR-04**: User can see the latest headlines
- [ ] **OVR-05**: User can see where today's volatility sits against its own history (percentile strip)

### Prices

- [ ] **PRC-01**: User can compare MCX aluminium with USD/INR and the Indian stocks on one rebased chart from a chosen start date
- [ ] **PRC-02**: User can see a candlestick chart (or a line if only one daily price exists) with 20, 50 and 200-day averages
- [ ] **PRC-03**: User can see the drawdown from the previous high
- [ ] **PRC-04**: User can see futures open interest, labelled with the date collection started
- [ ] **PRC-05**: User can download the displayed data as CSV
- [ ] **PRC-06**: User can see seasonality: average aluminium return by month and by weekday

### Correlations

- [ ] **COR-01**: User can see a correlation matrix of daily returns (not prices) between aluminium and the tracked series, with the number of days behind each value
- [ ] **COR-02**: User can see rolling correlation over time
- [ ] **COR-03**: User can see whether any series moves before aluminium, at lags up to 5 days
- [ ] **COR-04**: User can see aluminium's beta to each series
- [ ] **COR-05**: User can see correlations year by year

### News

- [ ] **NEWS-01**: User can search the headline archive
- [ ] **NEWS-02**: User can see the daily number of articles plotted against the price
- [ ] **NEWS-03**: User can see a rough tone (positive/negative) for headlines

### Events

- [ ] **EVT-01**: User can see the aluminium move 1, 5 and 20 days after each event, minus normal drift
- [ ] **EVT-02**: User can see average moves by event category, with the number of events behind each average
- [ ] **EVT-03**: User can see the price path around a chosen event
- [ ] **EVT-04**: User can see the biggest daily moves with that day's events and headlines
- [ ] **EVT-05**: User can add events in the app and import them from CSV
- [ ] **EVT-06**: User can see how each event's move compares with moves on random dates (placebo test)

### Model

Model design (algorithms, validation details, uncertainty band, use of events as inputs) is open, to be explored with Ankesh before the model phase is planned.

- [ ] **MOD-01**: User can see predictions of whether MCX aluminium closes higher 1, 5, 10 and 20 trading days ahead, with 5 days as the main horizon
- [ ] **MOD-02**: The model is trained only on data up to 31 Dec 2025 and scored only on 2026, with no 2026 information leaking into training
- [ ] **MOD-03**: The model uses only Indian-market inputs that are known before the next MCX session opens
- [ ] **MOD-04**: User can see the model compared with simple rules (always the usual direction, repeat the last move, follow the 20-day trend)
- [ ] **MOD-05**: User can see accuracy, balanced accuracy, AUC, feature importance and a noise band for the test results
- [ ] **MOD-06**: User can see today's prediction for each horizon
- [ ] **MOD-07**: Each day's prediction from the frozen model is saved in a log that is never edited, so its real track record builds up
- [ ] **MOD-08**: User can see an illustrative long/short result, clearly labelled as not tradeable advice

### Tracking

- [ ] **TRK-01**: User can turn any tracked instrument, search or feed on or off
- [ ] **TRK-02**: User can add a new instrument, news search or feed, after a test fetch shows it works
- [ ] **TRK-03**: User can see data coverage per series (first date, last date, gaps) and the fetch log

### General

- [ ] **GEN-01**: Every page and export says "Research tool for personal use, not investment advice"
- [ ] **GEN-02**: Every series shows when it was last updated
- [ ] **GEN-03**: After a real backfill on Ankesh's PC, user gets a report of the actual 2026 model results against the simple rules

## v2 Requirements

Deferred. Tracked but not in the current roadmap.

### Global drivers

- **GLB-01**: Track COMEX aluminium (and COMEX in Rs/kg as a benchmark) plus the MCX-vs-COMEX spread
- **GLB-02**: Track Alcoa, Norsk Hydro, Chalco, Shanghai index, USD/CNY, DXY, crude and natural gas
- **GLB-03**: Track US rates (FRED) and Federal Reserve announcements
- **GLB-04**: Move breakdown: split each MCX move into COMEX move, USD/INR move and premium change

### Exploration

- **EXP-01**: Day explorer: pick any date to see every series' move, events and headlines
- **EXP-02**: Simple form for Ankesh's father to add events he remembers

### Operations

- **OPS-01**: Nightly database backup with a tested restore

### Later

- **LTR-01**: Other MCX metals (copper, zinc, lead, nickel) switched on
- **LTR-02**: News as a model input, after about a year of collected headlines
- **LTR-03**: Hosted version with login

## Out of Scope

| Feature | Reason |
|---------|--------|
| Live tick prices | No free source; use broker apps / TradingView |
| LME data | No free source |
| Placing orders, broker accounts | Research tool only, free data only |
| Buy/sell signals or "confidence" badges | Research tool, not advice; the edge is expected to be small |
| Tuning the model or retraining it on 2026 | Would turn the 2026 test into training data and make results meaningless |
| Correlation on price levels, price-level forecasting | Gives misleading results; the app works on returns and direction |
| Deep learning / AutoML | Far too little data (~2,500 days) |
| LLM-written "why it moved" commentary | Not verifiable; the app shows evidence, not stories |
| Alerts and notifications | Not needed for personal research |
| Global (non-Indian) series in v1 | User is only concerned with the Indian market for now; see v2 Global drivers |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| DATA-01 | Phase 1 | Complete |
| DATA-02 | Phase 3 | Complete |
| DATA-03 | Phase 2 | Pending |
| DATA-04 | Phase 3 | Complete |
| DATA-05 | Phase 2 | Pending |
| DATA-06 | Phase 2 | Pending |
| DATA-07 | Phase 1 | Complete |
| UPD-01 | Phase 4 | Pending |
| UPD-02 | Phase 2 | Pending |
| UPD-03 | Phase 2 | Pending |
| UPD-04 | Phase 4 | Pending |
| UPD-05 | Phase 2 | Pending |
| OVR-01 | Phase 4 | Pending |
| OVR-02 | Phase 4 | Pending |
| OVR-03 | Phase 4 | Pending |
| OVR-04 | Phase 4 | Pending |
| OVR-05 | Phase 4 | Pending |
| PRC-01 | Phase 6 | Pending |
| PRC-02 | Phase 6 | Pending |
| PRC-03 | Phase 6 | Pending |
| PRC-04 | Phase 6 | Pending |
| PRC-05 | Phase 6 | Pending |
| PRC-06 | Phase 6 | Pending |
| COR-01 | Phase 7 | Pending |
| COR-02 | Phase 7 | Pending |
| COR-03 | Phase 7 | Pending |
| COR-04 | Phase 7 | Pending |
| COR-05 | Phase 7 | Pending |
| NEWS-01 | Phase 8 | Pending |
| NEWS-02 | Phase 8 | Pending |
| NEWS-03 | Phase 8 | Pending |
| EVT-01 | Phase 9 | Pending |
| EVT-02 | Phase 9 | Pending |
| EVT-03 | Phase 9 | Pending |
| EVT-04 | Phase 9 | Pending |
| EVT-05 | Phase 9 | Pending |
| EVT-06 | Phase 9 | Pending |
| MOD-01 | Phase 11 | Pending |
| MOD-02 | Phase 10 | Pending |
| MOD-03 | Phase 10 | Pending |
| MOD-04 | Phase 11 | Pending |
| MOD-05 | Phase 11 | Pending |
| MOD-06 | Phase 11 | Pending |
| MOD-07 | Phase 11 | Pending |
| MOD-08 | Phase 11 | Pending |
| TRK-01 | Phase 5 | Pending |
| TRK-02 | Phase 5 | Pending |
| TRK-03 | Phase 5 | Pending |
| GEN-01 | Phase 4 | Pending |
| GEN-02 | Phase 4 | Pending |
| GEN-03 | Phase 11 | Pending |

**Coverage:**
- v1 requirements: 51 total
- Mapped to phases: 51
- Unmapped: 0

---
*Requirements defined: 2026-12-12*
*Last updated: 2026-12-12 after roadmap creation (traceability filled)*
