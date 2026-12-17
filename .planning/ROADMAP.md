# Roadmap: MCX Aluminium Research

## Overview

The build starts with facts and ends with the model. First, every free Indian source is checked against live responses and the local store is set up with the curated events (Phase 1). Next, the single update pipeline starts collecting the data that cannot be backfilled, the MCX futures bhavcopy plus Indian news and official announcements, every night without anyone running it (Phase 2). Then ten years of MCX aluminium spot and Indian market history go onto one MCX trading-day calendar (Phase 3). The first app phase settles the frontend and delivers the Overview with one-click update (Phase 4), and each later phase adds one complete page: Tracking, Prices, Correlations, News, Events. The model comes last. Its design and validation protocol are agreed and checked on pre-2026 data only (Phase 10). Only then is the frozen model scored on 2026, once, and its daily track record begins (Phase 11).

v1 is India-only: no COMEX, foreign stocks, Shanghai, USD/CNY, DXY, crude, natural gas, FRED or Fed. Project mode is MVP (vertical slices). Architecture choices that are still open appear on the phase that needs them under **Open decisions**. Ankesh confirms each one at that phase's discuss step, before planning.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Source Spike and Local Store** - Check every free Indian source live, install cleanly, and set up the local store with the curated events (completed 2026-12-16)
- [ ] **Phase 2: Nightly Futures and News Collection** - The single update pipeline collects the bhavcopy, Google News and RBI/PIB/SEBI every night, unattended
- [x] **Phase 3: Ten-Year History on One Calendar** - Backfill MCX aluminium spot and the Indian market series, lined up on the MCX trading-day calendar (completed 2026-12-17)
- [ ] **Phase 4: App Shell and Overview** - Choose the frontend; deliver the Overview page and one-click "Update all data"
- [ ] **Phase 5: Tracking Page** - Turn sources on and off, add new ones after a test fetch, see coverage and the fetch log
- [ ] **Phase 6: Prices Page** - Rebased comparison, candlesticks with averages, drawdown, open interest, seasonality, CSV download
- [ ] **Phase 7: Correlations Page** - Return-based matrix, rolling correlation, lead/lag, beta, year-by-year correlation
- [ ] **Phase 8: News Page** - Searchable headline archive, daily article counts against price, rough tone
- [ ] **Phase 9: Events Page** - Event moves minus drift, category averages, placebo test, biggest moves, add/import events
- [ ] **Phase 10: Model Design and Validation Protocol** - Agree the model design, write the protocol, build and check it on pre-2026 data only
- [ ] **Phase 11: Model Results and Daily Predictions** - Score the frozen model on 2026 once, Model page, append-only prediction log, real-data report

## Phase Details

### Phase 1: Source Spike and Local Store
**Goal**: The user knows how each free Indian source behaves today, the Python environment installs cleanly, and a local database exists that holds the curated events and never loses stored data
**Mode:** mvp
**Depends on**: Nothing
**Open decisions**: Database engine (PLAN.md proposes SQLite). Confirm at discuss-phase before planning. The store is built before any page exists, so the engine must be settled without waiting for the frontend choice; if Ankesh wants them decided together, bring the frontend discussion forward to this discuss step.
**Requirements**: DATA-01, DATA-07
**Success Criteria** (what must be TRUE):
  1. On Ankesh's PC, a fresh install of the pinned dependencies on Python 3.14.3 succeeds from the lockfile and the smoke tests pass
  2. Every v1 source (MCX spot via mcx-data, MCX bhavcopy, the Yahoo tickers for USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal and Nifty 50, Google News RSS, and the RBI, PIB and SEBI RSS feeds) has a saved raw sample and a short data note. Each note records columns, units, earliest date, rows per day and quirks, including the spot location changes, whether spot has one price or OHLC, whether past-date bhavcopy can be fetched, and which MCX name is aluminium (not ALUMINI)
  3. The curated events from `data/events_seed.csv` (2016 onwards) are in the local database and the user can list them; importing the file again adds zero rows
  4. Stored data is only ever added to or filled in with real values: importing a file with blank or missing values leaves existing rows unchanged, and no write path deletes stored history
**Plans**: 11/11 plans complete
**Wave 1**
- [x] 01-01: Walking skeleton: locked uv environment, SQLite connect + migration 001, events import/list CLI
- [x] 01-02: Draft sourced events: budget, duty, trade remedy, quality orders (for Ankesh's review)
- [x] 01-03: Draft sourced events: RBI, MCX, other India (for Ankesh's review)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 01-04: run.bat/update.bat on the lockfile, smoke tests, fresh-install drill
- [x] 01-05: Never-lose-data guards (N5 checkpoint), migration tests, destructive-SQL scan
- [x] 01-06: Throttled source spike runner and live captures of every v1 source

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 01-07: Value-revision policy (N1 checkpoint), fill-only upsert, hardened events importer
- [x] 01-08: MCX quirks helpers and MCX fixtures/tests

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 01-10: Events review by Ankesh, events_seed.csv committed, re-import adds zero
- [x] 01-11: Yahoo and feed fixtures/tests

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 01-09: Source data notes (docs/sources/) for every v1 source

### Phase 2: Nightly Futures and News Collection
**Goal**: MCX futures bhavcopy data and Indian news and official announcements, the history that cannot be backfilled, start building up every night through the single update pipeline, with no one running it
**Mode:** mvp
**Depends on**: Phase 1
**Decided at discuss (2026-12-12)**: Watchlist storage is TOML seed + database as runtime truth (02-CONTEXT D-06). From this phase on, the pipeline reads which instruments, searches and feeds are switched on.
**Requirements**: DATA-03, DATA-05, DATA-06, UPD-02, UPD-03, UPD-05
**Success Criteria** (what must be TRUE):
  1. Running `update.bat` adds to the local database that day's MCX aluminium bhavcopy (raw rows for every aluminium contract, plus near-month close and open interest), new Google News headlines for the Indian searches (aluminium, Indian metal policy, RBI), and new RBI, PIB and SEBI announcements
  2. With `update.bat` registered in Windows Task Scheduler, the update runs every night without the app open and catches up after a missed start; the new rows are in the database the next morning
  3. When one source errors, returns nothing, or returns an HTML error response instead of data, the other sources still update and the failure and its reason are recorded in the fetch log
  4. Running the update twice in a row, or two runs overlapping, creates no duplicate headlines or contract rows and corrupts nothing; a story found by two searches is stored once, with both its published time and its first-fetched time
**Plans**: 14/14 plans executed
**Wave 1**
- [x] 02-01: D-01/D-08 past-date bhavcopy retry (one request, Ankesh present), outcome recorded, UAT item 2 closed

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 02-02: Rate guard hardening: cross-process lock, clock clamp, required cooldown, one shared state file with legacy carry-over (WR-01/02/03, IN-01)
- [x] 02-03: Duplicate keys in one upsert batch refused (WR-09); shared offline test fixtures, live-database redirect and guard

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 02-04: Shared fetcher: redirect allowlist per hop, MCX soft blocks (WR-06, WR-10)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 02-05: Update entry point: run lock, exit codes, per-run log lines (IN-05); review ledger closeout (D-07)

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 02-06: Tracer: pipeline skeleton end to end on RBI press releases (D-06 seed copy, D-10 guards), slice guards
- [x] 02-08: Task Scheduler registration script for 08:00, 14:00, 20:30 IST and log-on (D-09), README

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 02-07: All four official feeds (RBI, SEBI, PIB unfiltered), D-06 insert-only seed sync, overlap warning
- [x] 02-09: Bhavcopy page parser and validation gate, futures tables, near-month view, ledger, gzipped raw archive (D-04, D-05)

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 02-10: Nightly bhavcopy step: skip once stored, raw first, blocks, possible-gap log (D-02)

**Wave 8** *(blocked on Wave 7 completion)*
- [x] 02-11: Google News headline archive: five Indian searches, one row per story with search hits
- [x] 02-12: 30-day bhavcopy catch-up, built only if the 02-01 retry worked (D-02, D-03)

**Wave 9** *(blocked on Wave 8 completion)*
- [x] 02-13: Network wait, isolation and no-duplicate proofs across every source (offline)

**Wave 10** *(blocked on Wave 9 completion)*
- [x] 02-14: Ankesh's go-ahead, then the first real collection (two update.bat runs); Ankesh registers the task (end-of-phase check)

### Phase 3: Ten-Year History on One Calendar
**Goal**: About 10 years of MCX aluminium spot and the Indian market series are in the local database and updated every night, and any of them can be lined up on one MCX trading-day calendar, with returns calculated the same way everywhere
**Mode:** mvp
**Depends on**: Phase 2
**Requirements**: DATA-02, DATA-04
**Success Criteria** (what must be TRUE):
  1. User has about 10 years of MCX aluminium spot with exactly one value per trading day. One documented rule handles the location changes (Mumbai, Thane, Raipur), and the series is labelled as indicative spot, not a futures close
  2. User has daily history for USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal and Nifty 50 over the same period, and the nightly run keeps every series current
  3. Any set of tracked series can be lined up on the MCX trading-day calendar using a documented rule for holidays and gaps: short gaps are carried forward only up to a fixed limit, and nothing is filled silently beyond it. Daily returns come from one shared module
  4. Checks on known dates confirm that each series lands on the correct MCX trading day, with no shift from time zones, and a backfill that stops halfway can be resumed without duplicating data
**Plans**: 8/8 plans complete
Plans:
**Wave 1**
- [x] 03-01-PLAN.md — Migration 008 (history tables, daily spot view, seeds) and the spot, price and series stores
- [x] 03-02-PLAN.md — Shared calendar alignment and returns module, with the documented rule
- [x] 03-03-PLAN.md — MCX spot parser, Yahoo loader and offline fixtures

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 03-04-PLAN.md — MCX spot step: two-chunk ledgered backfill and 14-day nightly window
- [x] 03-05-PLAN.md — Yahoo step, six watchlist seed entries, 10-day overlap refetch and split re-base
- [x] 03-06-PLAN.md — Large-move flagger and the confirm/dismiss command line (D-07)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 03-07-PLAN.md — Wire steps into the update, --steps option, aligned/returns loaders, known-date checks

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 03-08-PLAN.md — History report, README, and the first live backfill with Ankesh present

### Phase 4: App Shell and Overview
**Goal**: The user opens the app in a browser on the PC, sees on one Overview page where aluminium stands and what is going on, and can update all data with one click
**Mode:** mvp
**Depends on**: Phase 3
**Open decisions**: Frontend framework (Streamlit rejected; "a proper frontend") and chart library. Confirm at this phase's discuss step before planning; every later page phase builds on the choice.
**Requirements**: UPD-01, UPD-04, OVR-01, OVR-02, OVR-03, OVR-04, OVR-05, GEN-01, GEN-02
**Success Criteria** (what must be TRUE):
  1. User opens the app locally in a browser and sees the MCX aluminium price chart with event markers, the 1-week, 1-month, 3-month and 1-year change, the current volatility, and a strip showing where today's volatility sits against its own history
  2. The Overview shows which tracked series currently move most with aluminium (calculated on returns) and lists the latest headlines
  3. User clicks "Update all data", sees that the update is running, and then sees the result of the last update for each source (rows added, skipped, error). The same view also shows the outcome of the latest nightly scheduled run
  4. Every page shows "Research tool for personal use, not investment advice" through the shared shell, which every later page and export also uses, and every series on screen shows when it was last updated
**Plans**: TBD
**UI hint**: yes

### Phase 5: Tracking Page
**Goal**: The user controls what the app tracks and can see how complete and up to date each series is
**Mode:** mvp
**Depends on**: Phase 4
**Requirements**: TRK-01, TRK-02, TRK-03
**Success Criteria** (what must be TRUE):
  1. User can turn any tracked instrument, news search or feed on or off in the app, and the next update (from the button or the nightly run) follows the change
  2. Turning a series off stops new fetches for it but keeps its stored history visible
  3. User can add a new instrument (MCX commodity or Yahoo ticker), Google News search or RSS feed, and it is saved only after a test fetch in the app shows that it returns data
  4. User can see each series' first date, last date and gaps, plus the fetch log of past update runs
**Plans**: TBD
**UI hint**: yes

### Phase 6: Prices Page
**Goal**: The user can study aluminium's price history on its own and against the rupee and Indian metal stocks
**Mode:** mvp
**Depends on**: Phase 4
**Requirements**: PRC-01, PRC-02, PRC-03, PRC-04, PRC-05, PRC-06
**Success Criteria** (what must be TRUE):
  1. User picks a start date and compares MCX aluminium with USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal and Nifty 50 on one rebased chart
  2. User sees a candlestick chart (or a line, if spot has only one daily price) with 20, 50 and 200-day averages, and a chart of the drawdown from the previous high
  3. User sees futures open interest with a caption giving the date collection started
  4. User sees the average aluminium return by month and by weekday
  5. User can download the data on screen as CSV, and the file carries the "not investment advice" line
**Plans**: TBD
**UI hint**: yes

### Phase 7: Correlations Page
**Goal**: The user can see which Indian series move with aluminium, which move before it, and how stable those links are over time
**Mode:** mvp
**Depends on**: Phase 4
**Requirements**: COR-01, COR-02, COR-03, COR-04, COR-05
**Success Criteria** (what must be TRUE):
  1. User sees a correlation matrix of daily returns (never price levels) between aluminium and each tracked series, with the number of days behind each value
  2. User sees how the correlation between aluminium and a chosen series has changed over time (rolling correlation)
  3. User sees whether any series moves before aluminium at lags of up to 5 days; same-day (lag 0) is labelled as overlap, not a lead
  4. User sees aluminium's beta to each series and the correlations year by year, with the number of days behind each year
**Plans**: TBD
**UI hint**: yes

### Phase 8: News Page
**Goal**: The user can search the collected Indian headlines and see when news volume and tone changed alongside the price
**Mode:** mvp
**Depends on**: Phase 4
**Requirements**: NEWS-01, NEWS-02, NEWS-03
**Success Criteria** (what must be TRUE):
  1. User can search the headline archive by words and date range and open the original article
  2. User sees the daily number of articles plotted against the aluminium price, with the date collection started marked
  3. User sees a rough positive or negative tone for each headline, clearly labelled as rough
**Plans**: TBD
**UI hint**: yes

### Phase 9: Events Page
**Goal**: The user can see how aluminium actually moved after each kind of event, whether those moves stand out from ordinary days, and add new events
**Mode:** mvp
**Depends on**: Phase 4
**Requirements**: EVT-01, EVT-02, EVT-03, EVT-04, EVT-05, EVT-06
**Success Criteria** (what must be TRUE):
  1. For each event, user sees aluminium's move 1, 5 and 20 days after it, minus normal drift
  2. User sees the average move by event category, with the number of events behind each average, and how each event's move compares with moves on random dates (placebo test)
  3. User picks an event and sees the price path around it
  4. User sees the biggest daily aluminium moves together with that day's events and headlines
  5. User can add an event in the app or import events from CSV; bad rows are rejected with a reason, and importing again does not create duplicates
**Plans**: TBD
**UI hint**: yes

### Phase 10: Model Design and Validation Protocol
**Goal**: The direction model's design is agreed with Ankesh, written down as a validation protocol, and built and checked on pre-2026 data only, so 2026 stays an untouched test
**Mode:** mvp
**Depends on**: Phase 3
**Open decisions**: Model design, which Ankesh wants to explore: algorithms, label definition and entry point, treatment of the 1/10/20-day horizons beside the 5-day main horizon, the noise-band (uncertainty) method ("decide later"), and whether events are inputs. All are confirmed at discuss-phase before any model code is written.
**Requirements**: MOD-02, MOD-03
**Success Criteria** (what must be TRUE):
  1. Ankesh confirms a written validation protocol before any model code is written. It fixes the decision time, label definition, horizons (5-day main), training cut-off (31 Dec 2025), the gap rule between training and test rows, the noise-band method, the inputs and the settings
  2. Automated checks show that every training row's prediction window ends on or before 31 Dec 2025 and that every input is known before the next MCX session opens
  3. Inputs are Indian-market only: aluminium's own returns, trend and volatility; USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal and Nifty 50; events only if the protocol includes them
  4. A shuffled-label check scores about 50%, and pre-2026 walk-forward results exist for the model and the three simple rules, all on the same rows
  5. No 2026 score has been calculated, and the model configuration is frozen and fingerprinted at the end of the phase
**Plans**: TBD

### Phase 11: Model Results and Daily Predictions
**Goal**: The frozen model is scored on 2026 once, and the user sees honest results against simple rules, today's predictions, and a track record that keeps growing and is never edited
**Mode:** mvp
**Depends on**: Phase 4, Phase 10
**Requirements**: MOD-01, MOD-04, MOD-05, MOD-06, MOD-07, MOD-08, GEN-03
**Success Criteria** (what must be TRUE):
  1. The Model page shows predictions of whether aluminium closes higher 1, 5, 10 and 20 trading days ahead (5 days selected by default), with accuracy, balanced accuracy, AUC, feature importance and the agreed noise band for the 2026 test days
  2. Next to every model result, user sees the three simple rules (always the usual direction, repeat the last move, follow the 20-day trend) scored on the same days
  3. User sees today's prediction for each horizon. Each day's prediction from the frozen model is added to a log that is never edited, and the track record so far is shown
  4. User sees an illustrative long/short result, clearly labelled as illustrative and not tradeable advice
  5. After the real ~10-year backfill on Ankesh's PC, the user gets a report of the actual 2026 results against the simple rules that says whether any edge is larger than the noise band
**Plans**: TBD
**UI hint**: yes

## Planning Notes

**Open architecture decisions.** Each needs Ankesh's explicit confirmation at the named discuss step. None is locked by this roadmap.

| Decision | Decided at | Status |
|----------|------------|--------|
| Database engine | Phase 1 discuss | Confirmed: SQLite (WAL), stdlib sqlite3, numbered migrations |
| Watchlist storage | Phase 2 discuss | Decided 2026-12-12: TOML seed + database as runtime truth (02-CONTEXT D-06) |
| Frontend framework | Phase 4 discuss | Open |
| Chart library | Phase 4 discuss | Open |
| Model design (algorithms, label/entry, horizons, noise-band method, events as inputs) | Phase 10 discuss | Open |

Confirmed and not reopened: one loader per source, a single update pipeline, broken sources skipped and logged; 5-day main horizon; India-only v1.

**Ordering rules this roadmap follows (from research):**
- The source spike comes first; the store schema is fixed only after live sources are checked.
- Bhavcopy and news collection are scheduled nightly in Phase 2, before the history backfill, because their history cannot be recovered later. Every day before Phase 2 ships is a lost day of futures, open interest and news.
- The aligned calendar and returns module (Phase 3) comes before any analysis page or model work.
- The validation protocol is written before model code (Phase 10), and 2026 is not scored until the design is confirmed and frozen (Phase 11).
- Phases 1 to 3 do not depend on the frontend choice.
- Phase 10 needs only Phase 3, so it can run alongside the page phases if Ankesh wants to start exploring the model earlier.

**Research flags.**
- Phase 1: MCX spot archive behaviour (several rows per date; location changes 2019-03 and 2021-03; newest-first string dates), live bhavcopy column names, past-date bhavcopy, RBI/PIB/SEBI feed URLs.
- Phase 3: MCX session timing and Yahoo date stamps for NSE tickers, checked on known dates.
- Phase 9: mapping events to their reaction day (after-close events, Saturday Budget) and the placebo method.
- Phase 10: the noise band. PLAN.md's ±6 points holds only for 1-day labels; for 5-day labels the overlap-adjusted band is about ±14 points.
- Research SUMMARY.md assumes global series in places (COMEX in Rs/kg, the MCX-vs-COMEX spread, ALI=F, FRED). Ignore these for v1; they are v2 (GLB-01 to GLB-04).

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Source Spike and Local Store | 11/11 | Complete    | 2026-12-16 |
| 2. Nightly Futures and News Collection | 14/14 | In Progress | - |
| 3. Ten-Year History on One Calendar | 8/8 | Complete    | 2026-12-17 |
| 4. App Shell and Overview | 0/TBD | Not started | - |
| 5. Tracking Page | 0/TBD | Not started | - |
| 6. Prices Page | 0/TBD | Not started | - |
| 7. Correlations Page | 0/TBD | Not started | - |
| 8. News Page | 0/TBD | Not started | - |
| 9. Events Page | 0/TBD | Not started | - |
| 10. Model Design and Validation Protocol | 0/TBD | Not started | - |
| 11. Model Results and Daily Predictions | 0/TBD | Not started | - |
