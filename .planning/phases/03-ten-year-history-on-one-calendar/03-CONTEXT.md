# Phase 3: Ten-Year History on One Calendar - Context

**Gathered:** 2026-12-17
**Status:** Ready for planning

<domain>
## Phase Boundary

About ten years of MCX aluminium spot prices and the six Indian market series (USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal, Nifty 50) are in the local SQLite database, and the existing nightly update keeps them current. Any set of tracked series can be lined up on the MCX trading-day calendar with one documented holiday/gap rule, and daily returns come from one shared module (DATA-02, DATA-04). Known-date checks confirm there is no date shift, and a backfill that stops halfway resumes without duplicating data.

Not in this phase: pages and charts (Phase 4 onward), global/COMEX series (v2), futures multi-year backfill (Phase 2 deferred), model features (Phase 10).

</domain>

<decisions>
## Implementation Decisions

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

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Sources (facts observed in the Phase 1 spike)
- `docs/sources/mcx_spot.md` — spot endpoints, columns, sessions per day by era, UTC/IST rule, location switch dates with the MCX circular URLs, weekend rows, the pre-2016 probe (from 2005-11-08), refetch command and guard limits
- `docs/sources/yahoo.md` — the yfinance call, columns, Close vs Adj Close, row counts since 2016, weekend rows, NaN Close handling, the Vedanta 2026-04-30 step, fixtures
- `docs/sources/mcx_bhavcopy.md` — bhavcopy dates (can confirm recent MCX trading days) and ALUMINIUM vs ALUMINI evidence
- `docs/sources/README.md` — source-note conventions

### Project rules
- `.planning/ROADMAP.md` § Phase 3 — goal and the 4 success criteria
- `.planning/REQUIREMENTS.md` — DATA-02, DATA-04
- `.planning/PROJECT.md` — constraints (free sources, data locality, resilience, framing line)
- `.planning/phases/01-source-spike-and-local-store/01-CONTEXT.md` — D-01…D-04 (SQLite, plain sqlite3, add-only migrations) and the value-revision policy
- `.planning/phases/02-nightly-futures-and-news-collection/02-CONTEXT.md` — D-06 watchlist, D-10 guard triggers, the MCX request budget shared with the bhavcopy catch-up (D-03 amended)
- `config/settings.toml` — `backfill_years = 10`, model train/test dates
- `config/watchlist.toml` — seed format; the Yahoo tickers get added here

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/mcx_research/loaders/mcx_quirks.py`: `ist_date_from_epoch_ms`, `ist_date_from_mcx_utc`, `clean_symbol`, `is_aluminium`, `to_float`, `location_changes` — spot date and location handling already exists.
- `src/mcx_research/loaders/rate_guard.py`, `loaders/http_fetch.py`, `loaders/guards.py`: the MCX request guard and the shared fetcher (redirect allowlist, soft blocks, cooldowns).
- `src/mcx_research/store/upsert.py` `upsert_rows(conn, table, key_cols, value_cols, rows, run_id=)`: fill-only upsert with revisions, which refuses duplicate keys in one batch. It is the resume-without-duplicates mechanism.
- `src/mcx_research/store/watchlist.py`: the seed sync used to add the Yahoo tickers.
- `scripts/source_spike.py`: the working spike calls for `mcx-spot` and `yahoo`, as a reference for loader code.
- `tests/fixtures/mcx_spot/*.json`, `tests/fixtures/yahoo/*.csv`: offline fixtures (the Vedanta fixture includes 2026-04-27 to 05-05).

### Established Patterns
- One step function per source in `src/mcx_research/pipeline/<step>.py`, registered in `STEPS` in `pipeline/update.py`, returning `StepResult`s (one `fetch_log` row each).
- Tests never touch the network (`tests/test_no_network.py`, the live-database guard). Loader tests run against recorded fixtures.
- Every new table is created in a numbered SQL migration under `src/mcx_research/store/migrations/` with no-delete triggers.
- Every doc and source file carries "Research tool for personal use, not investment advice."

### Integration Points
- `pipeline/update.py` `STEPS`: new `mcx_spot` and `yahoo` steps. The MCX spot step shares the IST-day request cap with the bhavcopy step.
- `src/mcx_research/analysis/` (empty): the shared calendar/alignment and returns module goes here and is reused by every later page and the model.
- `v_mcx_near_month` (migration 005): the futures series that the calendar must also be able to line up, never merged with spot.

</code_context>

<specifics>
## Specific Ideas

- One "known break days" list is the single place where a return is deliberately blanked (D-02, D-06, D-07). Nothing else blanks returns.
- Vedanta 2026-04-30 and the two MCX location days are the first three entries, each with its reason and source.

</specifics>

<deferred>
## Deferred Ideas

None. The discussion stayed within the phase scope.

</deferred>

---

*Phase: 03-ten-year-history-on-one-calendar*
*Context gathered: 2026-12-17*
