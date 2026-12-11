# Feature Research

**Domain:** Personal commodity-price research app (MCX aluminium: why it moves, is direction predictable)
**Researched:** 2026-12-12
**Confidence:** MEDIUM (analysis conventions are well established in finance/econometrics and cross-checked with web sources; "what competing tools offer" is general product knowledge of TradingView, Investing.com, Barchart, FRED, Bloomberg-class terminals, not feature-by-feature verified)

Scope note: this checks the already-accepted seven-page set in `docs/PLAN.md` against domain norms. It does not propose a different product. Everything below is either a detail that belongs inside a planned page, a small add-on, or a thing to refuse.

## Headline findings (read these first)

1. **The planned page set is right.** No page is missing and none should be dropped. The gaps are inside pages, not between them.
2. **Biggest correctness risk is in Correlations and Model, not in charts.** Use log returns (never price levels), align asynchronous calendars carefully, and treat lead/lag at 1 day with suspicion because of session timing.
3. **The "noise band ~±6 points on ~230 test days" in PLAN.md is too narrow for the 5-day horizon.** 1.96 x sqrt(0.25/230) = 6.5 points holds only for independent observations. 5-day-ahead labels overlap, so ~230 test days is closer to ~46 independent windows, which gives roughly ±14 points. At 10 days it is ~±20, at 20 days ~±29. A 55-58% result at 5 days is statistically indistinguishable from a coin flip. The Model page must show the overlap-adjusted band (or evaluate on non-overlapping windows) or it will mislead its own users. (MEDIUM: arithmetic is standard; web sources confirm label overlap leaks/inflates in time-series validation.)
4. **Event study with ~25 events cannot support significance claims.** Show n, dispersion and a placebo comparison instead of t-stats-as-verdicts.
5. **Cheapest high-value differentiator tied to Core Value:** a "why did it move today" decomposition of MCX return into COMEX move, rupee move and premium/basis change. All three series are already in the database.

## Feature Landscape

### Table Stakes (users expect these)

Per page, what a commodity research tool is assumed to do. Missing = the page feels untrustworthy or unfinished.

#### Cross-cutting (all pages)

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| "Data last updated" stamp per series and global | Stale data silently presented as current is the #1 trust killer in a scraped-source app | LOW | Show on every page header; amber if a series is >N trading days stale |
| Date-range presets (1M/3M/6M/1Y/5Y/Max) plus custom range, shared across pages | Every charting tool has it (TradingView, Investing.com) | LOW | Persist selection across pages |
| Calendar alignment done once, in one place | MCX, COMEX, NSE, FX and FRED have different holidays and close times; ad-hoc joins give wrong returns | MEDIUM | Single aligned daily panel; documented rule (as-of join, limited forward-fill, never fill returns with fake zeros) |
| Returns computed as log (or simple) returns in one shared module | Correlation, beta, event study and model all depend on identical returns | LOW | One function, unit-tested |
| Stale/thin-quote handling for COMEX aluminium | PLAN.md flags thin trading; repeated closes create zero returns that bias correlation toward 0 | MEDIUM | Flag days where close == prior close; optionally drop for correlation, report count |
| Units and currency labelled everywhere | Rs/kg vs USD/tonne vs index points confuse comparisons | LOW | Axis titles and tooltips |
| "Research tool, not investment advice" footer | Already a project constraint | LOW | Single shared footer component |
| Chart interactivity: hover values, zoom, legend toggle | Baseline expectation for any web chart | LOW | Comes free with Plotly-class libraries |

#### Overview

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Price chart with event markers (hover shows event title, category) | Core promise of the app | LOW | Depends on events table |
| Change table: 1W/1M/3M/6M/1Y, plus YTD and distance from 52-week high/low | Every commodity dashboard shows these | LOW | PLAN.md lists 1W-1Y; YTD and 52w range are cheap additions |
| Realised volatility (annualised, 20-day and 1-year) with its percentile vs own history | "Is it quiet or wild right now" needs context, not one number | LOW | Percentile rank is the useful part |
| Top correlations (return-based, recent window) with n and window shown | Already planned | LOW | Reuses Correlations module; label window ("last 120 trading days, daily returns") |
| Latest headlines, with source and published time | Already planned | LOW | Link out to the publisher; do not store full text |
| Latest MCX vs COMEX-in-Rs/kg premium/discount | The benchmark is a core-value item; users will look for it first | LOW | One number plus a sparkline |

#### Prices

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Rebased comparison (index = 100 at a user-chosen start date), multi-series | Standard way to compare unlike units (FRED "index" transform, TradingView compare) | LOW | Start date must be user-selectable; log-scale toggle |
| Candlestick (OHLC) with 20/50/200-day MA overlays | Already planned | MEDIUM | Needs OHLC, not just close. Check mcx-data spot gives OHLC; if close-only, show line and be explicit |
| Drawdown chart (from running peak) with max drawdown stat | Already planned | LOW | |
| Open interest panel | Already planned | MEDIUM | History only starts when collection starts; show an honest "since <date>" caption and an empty state before that |
| MCX vs COMEX Rs/kg spread (premium/discount) chart | The derived series exists to answer this; a rebased overlay hides the gap | LOW | Absolute and % spread |
| CSV download of exactly what is on screen (selected series and range) | Already planned | LOW | Include units and aligned dates in header |
| Clear distinction between spot series and futures near-month series | Mixing them gives roll jumps and false "moves" | MEDIUM | Label series type; never splice silently |

#### Correlations

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **All correlations on returns, never price levels** | Price levels trend, so independent random walks routinely show high "significant" correlation (spurious regression, Yule 1926 and standard econometrics). Levels-based tables are the classic beginner mistake | LOW | Enforce in the module, not the UI. State "daily log returns" on the matrix |
| Correlation matrix heatmap with n and date range per cell, pairwise-complete observations | Cells computed on different sample sizes must be visible | LOW | Diverging colour scale centred on 0; annotate values |
| Selectable return horizon: daily and weekly | MCX, COMEX and Asian equities close at different times, so daily correlations are biased toward zero by asynchronous timing; weekly returns reduce this | LOW | Default daily, offer weekly (non-overlapping) |
| Rolling correlation (selectable window: 60/120/250 trading days) vs a chosen series | Already planned; correlations are unstable and commodity co-movement is regime dependent (documented in the commodity financialisation literature) | LOW | Plot with +/-1.96/sqrt(window) reference band so wiggle is not over-read |
| Lead/lag cross-correlation for lags -5..+5, with a significance band | Already planned (up to 5 days) | MEDIUM | Band is +/-1.96/sqrt(n). Label sign convention in words ("COMEX leads MCX by 1 day"). See timing pitfall below |
| Beta of MCX returns on a chosen driver (COMEX-in-Rs, USD/INR, Nifty Metal) with R-squared and standard error | Already planned | LOW | Report as regression slope with CI; warn that R-squared is the honest summary |
| Correlation by calendar year (table or small-multiples heatmap) | Already planned | LOW | Show n per year; flag years with <100 observations |

#### News

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Searchable, filterable archive (text, source, query, date range) | Already planned | LOW | Needs full-text search over title and snippet (SQLite FTS or simple LIKE at this size) |
| De-duplication at ingest | Google News RSS returns syndicated copies and re-fetches overlap every run; without dedupe the archive and daily counts are inflated | MEDIUM | Normalise URL (strip tracking params) plus title hash. Do this before the first fetch: you cannot recover it cleanly later |
| Store both published time and fetched time | Archive-from-today is only valid if you can tell "published" from "first seen"; backfilled items are not "first seen today" | LOW | Use published for charts, fetched for coverage diagnostics |
| Daily article count overlaid on price (with spike flag, e.g. z-score vs trailing 60 days) | Already planned | LOW | Count per search query and total |
| Rough headline tone (finance-lexicon based) | Already planned | MEDIUM | Use a finance-aware lexicon (Loughran-McDonald style) rather than general-purpose sentiment, and label it "rough". Headline-only tone is noisy; show as daily average with article count behind it |
| Link-out to original article, no full-text storage | Respects publishers, keeps DB small | LOW | |

#### Events (event study)

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Per-event table: return over 1/5/20 days after event minus expected drift, plus the raw return | Already planned | MEDIUM | |
| Drift estimated outside the event: mean (or market-model) return from a clean pre-event estimation window (MacKinlay convention, e.g. ~120 trading days ending shortly before the event), excluding other events' windows | Standard event-study structure: estimation window / event window / post window. Using whole-sample mean drift contaminates the baseline with events | MEDIUM | Constant-mean model is fine for a one-asset study; optionally market-adjust by Nifty Metal or COMEX-in-Rs |
| Explicit event-date convention: date in IST, and an "announced after the MCX close" flag so day 0 is the first session that can react | Mis-dated day 0 turns every reaction into "no effect" or "reaction before the event" | MEDIUM | Event seed CSV needs a time/after-close column. Evening MCX session runs late, so US-hours events (Fed, US tariffs) hit the same Indian trading day |
| Pre-event window (e.g. -5 to -1) shown alongside post-event | Reveals anticipation, mis-dating, or information leakage | LOW | |
| Price-path chart: cumulative abnormal return from -10 to +20 days, one line per event plus category average | Already planned | MEDIUM | CAR/CAAR is the standard presentation |
| Averages by category with **n shown and a minimum-n rule** | Already planned; with ~25 events spread across categories, many categories have n<=3 | LOW | Suppress or grey out summary stats when n<5; show dispersion (min/max, std), not only the mean |
| Hit-rate (share of events with positive abnormal move) next to mean | Mean is dominated by one outlier at this sample size | LOW | |
| Biggest-moves list: top N absolute daily moves with that day's headlines, events and same-day COMEX/FX moves | Already planned; this is the "why did it jump" feature | MEDIUM | Joins prices, events, news by date |
| Add/edit/delete events and CSV import with validation (date, category, direction-of-expected-effect optional, source link) | Already planned | LOW | Reject unparseable dates; keep source URL for provenance |
| Overlapping/clustered-event warning | Events within 20 days of each other share windows, so their "effects" are not independent | LOW | Flag in the table |

#### Model

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Strict time split (train <= 2025-12-31, test 2026), with training rows whose label window reaches into 2026 dropped (purging) | Already planned. Purging/embargo is the standard fix for overlapping labels in financial ML | MEDIUM | Embargo at least the horizon length |
| All three baselines side by side (majority class, repeat last move, 20-day trend) on the same test rows | Already planned | LOW | Report majority class share explicitly: accuracy of a "always up" rule depends on the 2026 base rate |
| Metrics: accuracy, balanced accuracy, AUC, confusion matrix, base rate | Already planned | LOW | |
| **Uncertainty band that accounts for overlapping labels** (effective n ~ test days / horizon) and a binomial test vs 50% and vs best baseline | Without it, a 5-day 57% on 230 overlapping days looks like an edge when it is within noise. See headline finding 3 | MEDIUM | Alternative: also evaluate on non-overlapping windows. Show both bands |
| Feature importance computed by permutation on the test set (or coefficients for logistic regression) | Already planned. Tree impurity importance is biased toward high-cardinality/noisy features | LOW | Present with a caveat that importance is not causation |
| Daily predictions table (date, predicted probability, predicted direction, realised outcome once known) | Already planned | LOW | |
| Horizon selector (1/5/10/20) with 5 as default and others labelled secondary | Already planned | LOW | Show the band widening with horizon |
| Illustrative long/short curve vs buy-and-hold, **with a stated transaction-cost assumption** and "illustrative, not a strategy" label | Already planned. Gross-only curves overstate results | LOW | One cost-per-trade parameter; plot net; mark that overlapping 5-day positions need a rule (e.g. one position per window) |
| Leakage guard tests (inputs lagged so they are known before the next MCX session; shifted-label sanity test) | Plan itself says a big edge probably means a bug | MEDIUM | This is a test-suite feature, not a UI feature. See Dependencies |

#### Tracking

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| List of instruments / searches / feeds with on/off toggle | Already planned | LOW | |
| Add new item with a **test fetch before saving** (ticker resolves, returns rows, currency/units shown) | Wrong Yahoo tickers fail silently otherwise | MEDIUM | Covers MCX commodity, Yahoo ticker, FRED series, news query, RSS URL |
| Coverage per series: first date, last date, row count, gap count | Already planned | LOW | Gaps vs expected trading calendar |
| Fetch log: per source per run, status, rows added, error message, duration | Already planned; also the resilience requirement | LOW | Visible "last success" per source |
| Derived/formula series (e.g. COMEX x USD/INR / 1000) defined in config and shown in coverage | Already in Foundation | MEDIUM | Formula must handle differing calendars (use the aligned panel) |

#### One-click update

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Per-source progress and result summary after the run (ok / skipped / failed, rows added) | A single "done" with no detail hides broken sources | LOW | Same data as the fetch log |
| Idempotent upsert (re-running adds nothing duplicate) and incremental fetch from last stored date | Required for nightly scheduling and for safe retries | MEDIUM | |
| Run lock so scheduled and manual updates cannot overlap | A Task Scheduler run during a button click corrupts or locks the DB | LOW | Lock file or DB-level guard |
| Backfill vs incremental mode | First run is ~10 years; later runs are a few days | LOW | |

### Differentiators (competitive advantage)

Aligned with Core Value: one place, lined up by date, answering "why did aluminium move".

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Move decomposition**: MCX daily return ~ COMEX return + USD/INR return + premium (basis) change, shown for any day and for "biggest moves" | Directly answers "why", using data already stored; free tools cannot do it | LOW-MEDIUM | Log identity makes the split exact up to a scale constant; residual = premium change (duty, local demand, MCX/COMEX timing). Put on Overview and Events |
| **Placebo comparison in the event study**: compare each category's average abnormal move with the distribution from many random non-event dates | Turns "events moved it +2%" into "is that unusual vs a random day"; defensible even with 25 events | MEDIUM | Resample random dates with the same window; show percentile of observed result |
| **Append-only forward prediction log** (store each day's prediction before the outcome is known; never overwrite) | The only honest evidence beyond the single 2026 hold-out; builds a real track record from today | MEDIUM | Needs timestamped model version. Strongest antidote to overfitting and to the +/-14-point 2026 noise |
| Overlap-adjusted uncertainty and "needs N more months to be conclusive" estimate on the Model page | Makes the tool honest about what 2026 can prove | LOW-MEDIUM | Simple power-style estimate from effective n |
| "Day explorer": pick any date, see price move, same-day moves in all tracked series, events, headlines, article-count spike | Single-screen answer to the product's core question | MEDIUM | Reuses biggest-moves join |
| Seasonality view (average return by month / week-of-year, with n and spread) | Standard in commodity tools; aluminium has demand seasonality in India | LOW | Show dispersion; warn about small samples |
| Return-regime context on Overview (current volatility percentile, trend vs 200-day, drawdown from peak) in one strip | Makes "where is it now" quantitative | LOW | |
| Correlation stability score (how much rolling correlation has ranged) | Helps read whether a link is reliable or regime-driven | LOW | |
| Father's-events workflow: quick-add form, "why I think it mattered" note, tag, source link | Personal domain knowledge is the one input free data cannot supply | LOW | Fits the existing add/import events feature |
| Export of the event-study table and model predictions to CSV | Lets the user check results in Excel | LOW | Extends the Prices CSV download |
| Optional partial correlation / market-adjusted view (controlling for Nifty 50) for Indian stocks vs aluminium | Indian metal stocks mostly co-move with the market; raw correlation overstates the aluminium link | MEDIUM | v1.x |
| Granger-style lead/lag test as a supplement to cross-correlation | More formal "does COMEX move first" check | MEDIUM | v1.x; cross-correlation with a band is enough for v1 |

### Anti-Features (commonly requested, often problematic)

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Buy/sell/hold signals or "confidence %" badges | Natural to want a call from a prediction model | Expected edge is small and within noise; badges read as advice and contradict the framing constraint | Show predicted probability next to the baselines and the noise band; label illustrative |
| Hyperparameter/feature tuning UI that re-scores on 2026 | Tempting to "improve" the model | Repeated peeking at the test year turns the hold-out into training data and manufactures a fake edge | Fix design before 2026 scoring; further tuning only against walk-forward CV inside training data; keep a forward log |
| Auto-retraining on 2026 data inside the Model page | Keeps the model "fresh" | Destroys the clean train/test boundary the page exists to demonstrate | Separate, versioned retrain only when deliberately starting a new test period |
| Correlation or regression on price levels | Looks simpler and gives bigger numbers | Spurious correlation between trending series | Returns only, enforced in code |
| Price-level forecasting (target price, ARIMA/LSTM) | "What will aluminium be next month" | Far less defensible than direction, easy to overfit, invites advice-like use | Direction classification only, per plan |
| Deep learning / AutoML / large ensembles | Sounds more powerful | ~2,500 daily rows and a tiny signal; complexity buys overfitting and opacity | Logistic regression and gradient boosting vs baselines, as planned |
| Dozens of technical indicators (RSI, MACD, Bollinger, Fibonacci) | Parity with TradingView | Commodity-explanation goal does not need them; TradingView does it better | 20/50/200-day MAs and drawdown only |
| Live/tick prices, websockets, auto-refresh while open | Feels like a terminal | No free source; PLAN.md already excludes it; encourages short-term trading use | Daily data, "last updated" stamp, point to broker apps |
| News as a model input in v1 | Intuitive | No news history before collection started: look-ahead-free training data does not exist | Collect now; revisit after a year |
| Full article scraping and storage | Better text analysis | Copyright, bot-blocking, storage, little gain for headline-level tone | Store title, source, snippet, URL, timestamps |
| LLM-written market commentary or "AI explains the move" | Trendy, fills pages with text | Unverifiable narrative can sound causal with no evidence; cost and key management | Show the evidence (events, headlines, decomposition) and let the reader judge |
| Price alerts / push notifications / email digests | Common in market apps | Needs always-on service, accounts and channels; out of scope for a personal PC tool | Nightly update plus glance at Overview |
| Portfolio, P&L, position sizing, order entry | Adjacent to trading | Out of scope (no broker, research only); regulatory and liability weight | None |
| Multi-user accounts, sharing, hosted version | Father may want access | Auth, security, hosting cost; deferred in PROJECT.md | Run on one PC; share screenshots/CSV |
| Silent gap filling or smoothing of series | Cleaner charts | Hides data problems and fakes zero returns | Show gaps, flag stale values, report counts |
| Statistical-significance stars on the event study | Looks rigorous | ~25 non-independent events and fat tails make t-tests unreliable | Show n, dispersion, hit-rate, placebo percentile |
| Switching on copper/zinc/lead/nickel in v1 | Cheap to enable | Multiplies sources, events and QA before aluminium is validated | Keep configured but disabled; enable after aluminium is verified |

## Feature Dependencies

```
Local DB + aligned daily panel (calendar rules, returns module)
    ├──requires──> Loaders (MCX, bhavcopy, Yahoo, FRED) + update pipeline + fetch log
    │                  └──requires──> Tracking (watchlist, coverage) for configuration and diagnostics
    ├──enables───> Overview (needs prices, vol, correlations, headlines, events)
    ├──enables───> Prices (needs derived COMEX Rs/kg series for the spread chart)
    ├──enables───> Correlations (needs returns module + stale-quote handling)
    │                  └──feeds──> Overview "top correlations", Model feature choice
    ├──enables───> Events
    │                  ├──requires──> events table + seed CSV with after-close flag
    │                  ├──requires──> returns module + drift estimation
    │                  └──requires──> News archive (for "biggest moves with headlines")
    ├──enables───> News (needs dedupe at ingest, published vs fetched time)
    └──enables───> Model
                       ├──requires──> returns module + lagged feature builder (timing-safe)
                       ├──requires──> Correlations/lead-lag findings (to justify COMEX/FX inputs)
                       ├──requires──> Events (event-in-last-week feature)
                       └──enables──> Forward prediction log (differentiator)

Move decomposition ──enhances──> Overview, Events (biggest moves), Day explorer
Placebo test ──enhances──> Events
Overlap-adjusted noise band ──enhances──> Model
Leakage-guard tests ──gate──> Model results being reported at all
Stale-quote flagging ──enhances──> Correlations, Model inputs, Prices

Price-level correlation ──conflicts──> Correlations page (never offer)
Test-year tuning UI ──conflicts──> Model validity constraint
```

### Dependency Notes

- **Everything requires the aligned daily panel and the shared returns module.** Build and test these before any page; mistakes here silently corrupt Correlations, Events and Model together.
- **Events requires News only for the biggest-moves view.** The event table itself needs only prices and the events table, so Events can ship before news history exists; the headline join degrades gracefully to "no headlines yet" until collection accumulates.
- **Model requires Correlations/lead-lag first** to decide which COMEX/FX/equity features are worth including and what their lags are (one-day COMEX "lead" is largely timing, see Pitfalls).
- **Open interest and MCX futures history** have no backfill, so the Prices OI panel is empty at first; it should not block any other page.
- **News dedupe must exist before the first run**, because archive history cannot be rebuilt from a source that only keeps weeks.
- **Forward prediction log requires a frozen, versioned model** and must start as early as possible since it is the only way to accumulate real out-of-sample evidence.

## Convention Details Worth Putting in Requirements

These are the "commonly expected inside each page" items, condensed.

**Correlations**
- Pearson on log returns; optional Spearman as a robustness view. Daily and weekly horizons.
- Pairwise-complete samples with n shown; ignore stale (unchanged) COMEX days or report them.
- Rolling windows 60/120/250 with a +/-1.96/sqrt(window) reference band.
- Lead/lag: lags -5..+5, band +/-1.96/sqrt(n), sign convention in plain words. Because COMEX settles after the MCX close in IST, "COMEX day t leads MCX day t+1" is partly mechanical timing; the more informative comparison is COMEX day t vs MCX day t+1 (the actual information set before the next open) and whether any lag beyond 1 is nonzero. Document this on the page.
- Beta as regression slope with CI and R-squared; USD/INR beta reported separately from COMEX beta (the MCX price is, roughly, COMEX x rupee + premium).
- Caveat that correlation is unstable across regimes (commodity co-movement rose after ~2004 and varies by period), so year-by-year is not decoration.

**Events**
- Estimation window before the event (excluding other events), event window e.g. -5..+20, abnormal return = return minus expected return, cumulative over the window (MacKinlay-style structure; most published work is equity-based, commodity applications adapt the same layout).
- Day-0 rule for after-close announcements. Overlapping events flagged.
- Report n, mean, median, std, hit rate. No stars. Add placebo percentile.
- The 1/5/20-day horizons in the plan are fine; add -5..-1 for anticipation.

**Model**
- Effective sample = test days / horizon for overlapping labels; bands and tests use it.
- Report base rate, majority baseline, balanced accuracy, AUC, calibration (reliability) plot as an optional extra.
- Purge training rows whose labels touch the test period; embargo >= horizon.
- Permutation importance on held-out data; shuffled-label sanity run (should land near 50%).
- Illustrative long/short net of an assumed cost, one position per window.

**News**
- Dedupe by normalised URL + title hash; store published and fetched timestamps; per-query counts.
- Finance-lexicon tone, shown with counts; "rough" label retained.

**Prices**
- Rebased series with a user-chosen anchor date; log-scale option; spread chart for MCX vs COMEX Rs/kg; futures vs spot labelled; OI shown only where it exists.

## MVP Definition

Framed by build order rather than a public launch, since the page set is already accepted.

### Launch With (v1: first usable build)

- [ ] Aligned daily panel, shared returns module, stale-quote flagging: everything else depends on it
- [ ] Loaders, update pipeline with per-source results, fetch log, run lock, idempotent incremental fetch
- [ ] Tracking page: toggles, add with test-fetch, coverage, fetch log
- [ ] Prices: rebased comparison, MCX vs COMEX Rs/kg spread, candlesticks + MAs, drawdown, CSV
- [ ] Overview: price + event markers, change table, volatility with percentile, latest headlines, current premium
- [ ] Correlations on returns: matrix with n, rolling, lead/lag with band, beta, by-year
- [ ] News: deduped ingest with published/fetched times, search, daily counts over price
- [ ] Events: abnormal-move table with clean drift, after-close flag, CAR path, category averages with n, biggest moves with headlines, add/import
- [ ] Model: split + purging, three baselines, LR + GBM, metrics, overlap-adjusted band, permutation importance, daily predictions, leakage tests

### Add After Validation (v1.x)

- [ ] Move decomposition (COMEX / rupee / premium): strongest differentiator, low cost; consider pulling into v1 if the panel is ready
- [ ] Placebo-date test for events
- [ ] Append-only forward prediction log (start as soon as the model is frozen)
- [ ] Day explorer, seasonality, open-interest panel once enough history exists
- [ ] Rough headline tone (needs enough archive to be meaningful), partial correlation vs Nifty 50, Granger-style test

### Future Consideration (v2+)

- [ ] News as a model input (after ~1 year of collected, deduped history)
- [ ] Other metals switched on
- [ ] Hosted/multi-user version with login

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Aligned panel + returns module + stale-quote flags | HIGH | MEDIUM | P1 |
| Update pipeline with per-source results, lock, idempotency | HIGH | MEDIUM | P1 |
| Prices (rebased, spread, candles, drawdown, CSV) | HIGH | MEDIUM | P1 |
| Correlations on returns (matrix, rolling, lead/lag, beta, by year) | HIGH | MEDIUM | P1 |
| Events table with clean drift, day-0 rule, CAR path | HIGH | MEDIUM | P1 |
| Biggest moves + headlines join | HIGH | MEDIUM | P1 |
| News dedupe + search + counts | MEDIUM | MEDIUM | P1 |
| Model with purging, baselines, overlap-adjusted band | HIGH | MEDIUM | P1 |
| Leakage tests for the Model | HIGH | MEDIUM | P1 |
| Tracking with test-fetch and coverage | MEDIUM | LOW | P1 |
| Overview strip (changes, vol percentile, premium) | MEDIUM | LOW | P1 |
| Move decomposition (COMEX / INR / premium) | HIGH | LOW-MEDIUM | P2 |
| Placebo test for events | MEDIUM | MEDIUM | P2 |
| Forward prediction log | HIGH | MEDIUM | P2 |
| Day explorer | MEDIUM | MEDIUM | P2 |
| Headline tone | LOW-MEDIUM | MEDIUM | P2 |
| Seasonality view | LOW-MEDIUM | LOW | P3 |
| Partial correlation vs Nifty 50 | LOW | MEDIUM | P3 |
| Granger-style test | LOW | MEDIUM | P3 |
| Calibration plot on Model | LOW | LOW | P3 |

**Priority key:** P1 must have for the first usable build; P2 add soon after; P3 nice to have.

## Competitor Feature Analysis

General product knowledge (not individually verified, LOW-MEDIUM confidence); included to show what is genuinely missing from free tools, per PLAN.md.

| Feature | TradingView / Investing.com / broker apps | Paid terminals / Fastmarkets / SMM | Our Approach |
|---------|-------------------------------------------|-------------------------------------|--------------|
| MCX chart, MAs, compare overlay | Yes, strong | Yes | Match basics; no need to exceed |
| Correlation tools | Single-pair correlation indicators; no stored panel | Yes | Matrix + rolling + lead/lag + by-year on returns, all stored locally |
| Event study | Not offered | Some research products | Planned event table with drift-adjusted moves and placebo |
| News with price context | News feeds separate from charts | Curated metals news, paid | Archive that grows forever, counts over price, tied to biggest moves |
| LME and live ticks | Partial / delayed | Yes | Out of scope; COMEX Rs/kg as benchmark |
| Prediction | Paid "signals" with no proof | Analyst forecasts | Hold-out test vs baselines with honest uncertainty and forward log |
| Seasonality | Available in some apps (Seasonax-style tools, Barchart) | Yes | Optional small view |

## Sources

- Event study structure (estimation / event / post windows, abnormal and cumulative abnormal returns, MacKinlay 1997; commodity application via oil-price events): web search results, MEDIUM. Primary references to consult at planning: MacKinlay (1997), Binder (1998); Wikipedia "Event study" as a general reference only.
- Spurious regression / levels vs returns (Yule 1926; independent random walks show significant correlation in levels; Chen and Tu 2019, Oxford Bulletin of Economics and Statistics; EIA working paper on correlation assumptions for futures returns): web search results, MEDIUM. Commodity co-movement regime change after ~2004 (Princeton/NBER commodity financialisation papers): MEDIUM.
- Purging, embargo, overlapping-label leakage in financial time-series validation (Lopez de Prado methods; temporalcv documentation; practitioner posts): MEDIUM. Embargo-size rules of thumb are practitioner guidance, not peer-reviewed.
- Effective-sample arithmetic for overlapping horizons (n/h, binomial band 1.96*sqrt(0.25/n)): standard statistics, HIGH on the math, MEDIUM on the exact adjustment (a rough planning approximation; refine in Model phase).
- Competitor capabilities: general knowledge of TradingView, Investing.com, Moneycontrol, Barchart, FRED, Bloomberg/Fastmarkets/SMM and `docs/PLAN.md` comparison table; LOW-MEDIUM, not verified feature by feature.
- Project inputs: `.planning/PROJECT.md`, `docs/PLAN.md`.

---
*Feature research for: personal commodity-price research app (MCX aluminium)*
*Researched: 2026-12-12*
