# Pitfalls Research

**Domain:** Personal commodity-price research app (MCX aluminium; free data; cross-asset correlation, event studies, 5-day direction model; Windows PC, Python 3.14)
**Researched:** 2026-12-12
**Confidence:** MEDIUM overall. Statistical/leakage pitfalls are HIGH (well-established methodology). Package-availability facts were checked against PyPI on 2026-12-12 (HIGH). MCX/Yahoo behaviour is MEDIUM: mcx-data docs are thin, and nothing here has been run against live endpoints yet. Items marked **[VERIFY]** are claims the first data spike must confirm or kill.

Suggested phase labels used below (the roadmapper may rename them):
- **P1 Source spike and data foundation** (storage, loaders, calendar, units, update pipeline)
- **P2 Analysis pages** (prices, correlations, news, events)
- **P3 Model**
- **P4 Real-data check and daily use** (scheduler, backups, review)
- **P0/Frontend** (open decision, interacts with P1 storage)

---

## Critical Pitfalls

### Pitfall 1: Building analysis and UI on top of unverified sources (the "phases 1-3 written" trap)

**What goes wrong:**
PLAN.md calls phases 1-3 "written" and puts the real-data check at phase 4 (last). But the code is not in this repo (PROJECT.md says so). If the build follows that order, the whole stack (DB schema, pages, model) is designed around assumptions about `mcx-data`, MCX bhavcopy, `ALI=F` and the Yahoo tickers that have never been run on this PC. The first real fetch then reveals different columns, duplicate rows per day, a different history depth, or a blocked IP, and the schema and analysis code get reworked.

**Why it happens:**
The plan was written from documentation, not from responses. Free scraped sources look uniform on paper and are not.

**How to avoid:**
Make a thin, throw-away "source spike" the first thing in P1: for each source, fetch a small window, save the raw payload to disk, and write down (a) columns and dtypes, (b) earliest available date, (c) rows per day, (d) units, (e) what a holiday/missing day looks like, (f) latency (when is today's value available). Only then freeze the schema. Move "real-data check" from last phase to first.

**Warning signs:**
Schema or loader code written before any raw response file exists in `data/raw/`. Any sentence in a plan like "should return...".

**Phase to address:** P1 (first task, before the schema).

---

### Pitfall 2: MCX "spot" is not the futures price, and the archive has quirks

**What goes wrong:**
`mcx-data` `get_spot_archive` returns columns `Commodity, Unit, Location, Spot Price (Rs.), Up/Down, Date`, with roughly 30 rows per month per commodity "because of multiple sessions per day" (mcx-data docs). The MCX spot price is an exchange-published indicative price (per location), not a traded futures close. Naive loading gives: several rows per date (which one is the "close"?), several `Location`s, possibly flat/stale days, and a series that is not what anyone trades. The model then "predicts" a series nobody can trade, and the correlation with COMEX is lower/noisier than a futures close would give. The `ALUMINIUM` vs `ALUMINI` (mini contract) naming is also ambiguous in the docs. **[VERIFY]**

**Why it happens:**
Docs call it "spot price" and the plan treats it as the price. Dedup logic is skipped because the first few rows look fine.

**How to avoid:**
- In the spike, print raw rows for one month and decide an explicit rule: one `Location`, last session of the date, stored with the rule name in metadata. Assert uniqueness `(series, date)` at write time.
- Check the fraction of zero-change days and repeated values (indicative prices that change in steps give fake zero returns).
- Call `mcx.list_commodities()` once and record the exact aluminium name; also decide whether `ALUMINI` is excluded.
- Label the series "MCX aluminium spot (indicative)" in the UI; keep bhavcopy near-month futures as a separate series (never splice them silently).
- Do not claim the long/short illustration is tradeable; state that spot is not a futures contract.

**Warning signs:**
More than one row per date after load; many exactly-zero daily returns; day-count per year ~365 instead of ~250-300 (would mean weekends/non-trading days are included); jumps when `Location` changes.

**Phase to address:** P1 (spike and loader), P3 (labelling the target honestly).

---

### Pitfall 3: Time alignment: IST evening session vs US sessions, and contemporaneous "lead"

**What goes wrong:**
MCX trades roughly 09:00 to 23:30 (23:55 when US is on summer time), COMEX settles about 13:30 ET (about 23:00 IST in summer, about 00:00 IST in winter), Indian stocks close 15:30 IST, Yahoo daily bars are dated in the exchange's local date. Joining on calendar date therefore mixes information sets:
- Same-date COMEX close vs same-date MCX close are nearly simultaneous, so a same-date correlation is mostly co-movement, not "COMEX leads".
- Conversely, for a "decision before the next MCX open" model, COMEX date D is only usable at D+1 open; Hindalco/NALCO date D is usable much earlier. Using one blanket "lag 1" or "lag 0" is wrong for some series.
- Non-synchronous closes create fake lead/lag: a "COMEX leads MCX by 1 day" result can be pure close-time asynchrony and is not exploitable.
- Converting tz-aware Yahoo timestamps to UTC then `.date()` shifts bars by a day (an IST midnight bar becomes the previous UTC date).

**Why it happens:**
Everyone merges on a date index. The `ALI=F` and `INR=X` tz differ per ticker and yfinance returns different tz per symbol.

**How to avoid:**
- Store `trade_date` as the exchange-local date (drop tz with `tz_localize(None)` after localising, never via UTC).
- Keep a small metadata table: per series, `close_time_local`, `tz`. Compute `available_at_ist` per observation and build model features with `merge_asof` against the decision timestamp ("MCX D close" or "next MCX open"), not date equality.
- Define the model's decision point explicitly (recommend: next MCX open) and define the label start price consistently with it (see Pitfall 11).
- In lead/lag tables, show lag 0 as "same-day overlap, not a lead", and label the DST shift (the overlap changes twice a year, so a rolling lead/lag has a seasonal artifact).

**Warning signs:**
Lag 0 correlation much higher than lag +1 and lag -1 are suspiciously symmetric; correlation jumps in March/November (DST); MCX D return correlates with COMEX D+1 return (would indicate a one-day misalignment bug).

**Phase to address:** P1 (calendar and time model), P2 (lead/lag), P3 (features).

---

### Pitfall 4: Correlating price levels / rebased charts instead of returns

**What goes wrong:**
Aluminium, COMEX-in-Rs, USD/INR, Hindalco and Nifty all trend. Level correlations come out 0.8-0.95 and mean nothing (spurious regression). Rebased comparison charts invite the same visual inference. The "top correlations" on Overview then show whatever trended most.

**Why it happens:**
It is easiest to `df.corr()` the price table. Charts look convincing.

**How to avoid:**
All correlation/beta/lead-lag computations on log returns (or on differences for rates) only; level-based displays are visual only, labelled so. Add a unit test that asserts correlation code is fed return series (e.g. a stationarity guard: reject inputs with ADF p>0.1 or require a `kind=returns` field). Use weekly returns as a robustness check because of non-synchronous daily closes (Pitfall 3). Note that MCX Rs price embeds USD/INR mechanically (COMEX-in-Rs ÷ MCX has USD/INR on both sides), so MCX vs USD/INR and MCX vs COMEX-in-Rs correlations are partly arithmetic, not evidence; show COMEX in USD as well.

**Warning signs:**
Correlation table values above 0.7 for daily series; rolling correlation that drifts smoothly rather than noisily.

**Phase to address:** P2 (correlations page).

---

### Pitfall 5: Forward-filling holidays, silently inventing returns

**What goes wrong:**
MCX, NSE, COMEX, and FRED have different holiday calendars (Diwali muhurat, MCX evening-only sessions on days NSE is closed, US Thanksgiving, Chinese New Year). `ffill` onto a union calendar produces zero returns that deflate volatility, bias correlations to zero, and create fake "no reaction" event windows; an inner join instead discards most of the data. Mixed approaches change sample size per pair silently. `FEDFUNDS` (monthly) forward-filled to daily and stamped on the first of the month leaks the future within the month.

**How to avoid:**
- Compute returns per series on its own trading days, then align as multi-day returns over the intersection calendar ("return between consecutive common sessions"), or use `merge_asof` backward to build "latest known value" features.
- Use `DFF` (daily effective fed funds rate) and `DGS10` (daily) and date-stamp them by availability, not period start. Treat FRED blanks (`.` or empty) as NaN.
- Store a per-pair "n_obs" next to every correlation figure.
- Pick MCX's own trading calendar as the master calendar; never forward-fill MCX prices.

**Warning signs:**
Share of exactly-zero daily returns above ~5% in a series that is not thinly traded; different pairs reporting different n; FEDFUNDS-type step features that change on day 1 of months.

**Phase to address:** P1 (calendar module), P2.

---

### Pitfall 6: Futures rollover handled as "first row of the bhavcopy"

**What goes wrong:**
The MCX bhavcopy lists every contract month. Taking "near-month" as the first row or the lowest expiry yields: (a) a price jump on roll day equal to the contract spread, which shows up as a fake return and corrupts volatility, drawdown and any model label; (b) expiry-week illiquidity (delivery period) with erratic closes and collapsing open interest; (c) ALUMINIUM vs ALUMINI (mini) rows mixed; (d) options rows (OPTFUT) mixed in if the filter is loose. MCX base-metal contracts expire monthly, so the roll is monthly and recurs 12 times a year. **[VERIFY expiry rule and instrument-name columns on real files]**

**How to avoid:**
- Store the raw per-contract rows `(date, symbol, expiry, close, volume, OI)` and derive the continuous series in a view; never overwrite raw with continuous.
- Define the roll explicitly: roll N days before expiry or when next-month OI exceeds near-month OI; compute returns within a contract and bridge roll days with the next-month's own return (or ratio/difference adjust), never close-to-close across contracts.
- Keep futures/OI history in its own series; do not splice it into the long spot history.
- Because bhavcopy history only starts when collection starts, the model must not use OI/futures features (PLAN already says spot for the long run). Document that.

**Warning signs:**
Return outliers regularly in the last/first trading days of each month; OI that halves in expiry week; near-month series with different symbol each month in the same column without an expiry column.

**Phase to address:** P1 (loader and storage), P2 (OI chart).

---

### Pitfall 7: Treating "skipped and logged" as success: silent empties and stale data

**What goes wrong:**
The resilience design ("broken sources are skipped and logged") only handles exceptions. The common failures are not exceptions:
- `yfinance` frequently logs an error and returns an **empty DataFrame** (or all-NaN columns in a multi-ticker `download`) instead of raising; rate-limit errors (`YFRateLimitError` / 429) appear in bulk fetches and sometimes block the IP for hours.
- A delisted/renamed ticker (e.g. a Chalco or Norsk Hydro listing) returns stale or empty data forever.
- MCX or Akamai returns HTTP 200 with an HTML challenge page; parsing yields zero rows or the wrong columns.
- Units or scale change (e.g. quote moves from per-lb to per-tonne) with no error.
- A partial current-day bar is fetched mid-session and frozen.

**How to avoid:**
- Every loader returns a typed result `(rows, status, reason)`; "0 rows" is a failure unless expected (holiday). Validate: schema, dtype, date monotonic, no duplicate keys, price positive, daily |return| below a sane cap (flag, don't drop), last date not older than N trading days.
- Persist `last_observation_date` and `freshness_days` per series; the Tracking page shows red for stale (this is the real health signal, not the fetch log).
- Fetch Yahoo tickers sequentially with small sleeps and retries/backoff; do not hammer 15+ tickers in parallel threads; keep `yfinance` current (1.8.0 is current on PyPI as of 2026-12-12) and let it manage its own `curl_cffi` session (do not pass a custom `requests` session or a `requests_cache` session; it breaks with curl_cffi).
- Overwrite the latest day on each run (upsert), so a partial bar gets corrected.
- Save raw responses (or at least a hash and row count) for each fetch.

**Warning signs:**
Update "succeeded" in a few seconds; series whose `max(date)` stops moving; the same close repeated for days; fetch log with zero errors but flat charts.

**Phase to address:** P1 (pipeline contract and validation), P4 (freshness monitoring).

---

### Pitfall 8: Destroying history: `to_sql(if_exists="replace")`, INSERT OR IGNORE, and no backup

**What goes wrong:**
Pandas idioms replace tables wholesale; a failed or partial fetch then overwrites years of data. `INSERT OR IGNORE` freezes partial or later-restated values. And the irreplaceable data (accumulating news archive, futures/OI history since day one, any MCX data if the site later blocks bots) lives in `data/` which is deliberately outside git. One disk issue or a bad migration loses the part of the dataset that cannot be re-downloaded.

**How to avoid:**
- Append-only raw layer plus upsert on a natural key `(series_id, trade_date)` with `fetched_at` and `source`; never `replace`.
- Store Yahoo `Close` and `Adj Close` separately, or fetch with `auto_adjust=False`: `auto_adjust` defaults to True in current yfinance, so appending newly fetched adjusted closes onto stored older ones creates level discontinuities after any dividend/split. Re-fetch an overlapping window (e.g. last 10 days) every run and upsert.
- Scheduled DB backup (SQLite `.backup`/`VACUUM INTO` to a second folder or cloud-synced folder) after each successful update; keep the last N copies. Export news + futures/OI to compressed CSV/Parquet regularly (also useful if the DB engine decision changes).
- Add a "refuse to shrink" guard: if the number of rows for a series after an update is lower than before, abort the transaction.

**Warning signs:**
Row count of a series ever decreasing; a one-day level step in a stock exactly on a dividend date; no backup file with a recent timestamp.

**Phase to address:** P1 (storage design and update pipeline), P4 (backup schedule).

---

### Pitfall 9: Unit and instrument mistakes in the "COMEX in Rs/kg" benchmark

**What goes wrong:**
The formula `COMEX x USD/INR / 1000` is only valid if `ALI=F` is quoted in USD per metric tonne (CME aluminium contract is USD/MT; Yahoo's metals mix units: `HG=F` copper is USD/lb, so a generic "tracker" that later enables copper with the same ÷1000 will be wrong by about 2.2x). `INR=X` is INR per USD (about 85-90+), but `USDINR=X`/`INR=X` variants and glitch spikes exist. Also:
- COMEX aluminium is thinly traded, US-delivered, and includes the US Midwest premium, which jumped under 2025 tariffs; the COMEX price can decouple from the LME/India price for structural reasons. **[VERIFY]**
- MCX aluminium price includes Indian import duty and local premium; the spread to COMEX-in-Rs is not "just a premium", it has level breaks at duty/tariff changes and drifts with the Midwest premium.
- Front-month `ALI=F` rolls: Yahoo's continuous contract jumps at rolls, and thin trading produces zero-volume days with repeated settles.
- History depth for `ALI=F` may be shorter than "10+ years". **[VERIFY earliest date]**

**How to avoid:**
- Unit is metadata on every series (`unit`, `currency`, `to_rs_per_kg` factor), conversion done in one function with a unit test (e.g. assert converted value lands within 0.7-1.5x of MCX spot on a known date).
- Sanity chart in the spike: MCX spot vs COMEX-in-Rs, plus spread; investigate level breaks, annotate duty/tariff dates.
- Flag zero-volume and unchanged-close days for `ALI=F`; report share of such days and exclude from correlation where > threshold; cross-check with Hindalco/Alcoa/Chalco as PLAN suggests.
- Treat the spread as a descriptive series, not a stationary arbitrage signal.

**Warning signs:**
Converted COMEX far from MCX by a constant factor (units), spread with sudden permanent steps, long runs of identical closes.

**Phase to address:** P1 (units), P2 (benchmark chart).

---

### Pitfall 10: Event-study pitfalls: overlapping windows, hindsight events, mis-dated reactions, small N

**What goes wrong:**
- **Selection/hindsight bias:** the ~25 curated events (and "events the father knows moved aluminium") were chosen because aluminium moved. Averaging post-event moves then proves nothing; the effect is built in. The same applies to adding 2026 events after seeing price moves.
- **Overlapping windows:** 20-day windows around Fed/RBI meetings (every ~6-8 weeks) and clustered shocks (2020, 2022) overlap, so events are not independent; standard errors are far too small.
- **Wrong reaction date:** Fed decisions land at about 00:30 IST (reaction in the next MCX session), RBI at 10:00 IST (same day), Union Budget at 11:00 IST (sometimes on a Saturday), tariff announcements at random times, events on non-trading days. Using the event calendar date as day 0 misattributes the reaction.
- **"Minus normal drift"** with an unconditional mean is weak: volatility clusters, so a 3% move in a calm year and in 2022 mean different things. Pre-event run-up (anticipation) is ignored.
- **Tiny N per category** (2-5 events), so "averages by category" are anecdotes.
- Different events on the same day double count.

**How to avoid:**
- Event table fields: `announce_ts` (with tz), `reaction_session_date` (derived by calendar logic), `category`, `scheduled` (known in advance or not), `source`, `added_at` (to separate seed vs after-the-fact additions).
- Abnormal return = MCX return minus a market-model expectation (beta x COMEX-in-USD or Hindalco... estimated on a clean window excluding event windows), or at minimum scaled by trailing volatility.
- Always show a placebo distribution: same number of random non-event dates (same weekday mix), give percentile of the actual average within it. Report median alongside mean, hit rate, and bootstrap CI; label categories with N < 8 as "illustrative".
- Include a pre-event window (-5..-1) to show anticipation.
- Keep scheduled events (Fed/RBI/Budget calendar known in advance) separate from unscheduled shocks; only scheduled events are valid as model features (Pitfall 11).

**Warning signs:**
Every category shows a significant effect; effect sizes bigger for hand-picked events than for scheduled meetings; results flip when day 0 is shifted by one session.

**Phase to address:** P2 (events page), P3 (event feature).

---

### Pitfall 11: Model leakage: label start price, same-day features, overlapping labels

**What goes wrong:**
- **Label/feature timing mismatch:** `y = sign(close[t+h]/close[t] - 1)` starts at MCX close t, but features include COMEX/US closes dated t that (in winter) are only known after MCX close, and the realistically tradeable entry is next open. The model then partly learns the overnight gap that is already in the features, or conversely the backtest long/short ignores the gap, and results look better or worse than reality. Same-date join of a US close that happens after the MCX close for the same "date" is the classic leak.
- **Overlapping labels:** with h=5 or 20, adjacent labels share most of the window. Random or k-fold CV on shuffled rows leaks heavily. Even a time-ordered train/test split leaks at the boundary: the plan correctly drops training rows whose window reaches into 2026; the same purge/embargo is needed for every internal validation split inside 2016-2025.
- **Preprocessing leakage:** scaler, imputer, feature selection, PCA, or target-encoding fit on the full sample; rolling features with `center=True`; 200-day MA computed after the split with a warm-up from test data.
- **Event feature leakage:** hand-added events (Pitfall 10) known with hindsight.
- **Feature set grown after viewing 2026** (forking paths).

**How to avoid:**
- Define once, in code and in docs: decision time = before next MCX open; label start = next MCX open (or the next session's close if open is unavailable; pick one and document it); every feature carries an `available_at` timestamp (Pitfall 3) and a test asserts `available_at <= decision_time` for every row.
- Walk-forward / expanding-window validation inside the training period (e.g. annual folds 2019-2025) with purge = h and embargo >= h; no shuffling, no plain K-fold.
- Fit all transforms inside a sklearn `Pipeline` on training folds only.
- Write a leakage canary test: shuffle the label (permutation) and a "future return as feature" injection; the former must give ~50% and the latter must be caught by the availability test.
- Freeze feature list, hyperparameter grid and metric before the first look at 2026.

**Warning signs:**
Accuracy above 60% on 5-day direction; feature importance dominated by a same-day COMEX move or by a long-window rolling feature; train/CV accuracy far above out-of-sample; great results that disappear when features are lagged one more session.

**Phase to address:** P3 (all of it); P1 supplies `available_at` metadata.

---

### Pitfall 12: The test set is small, overlapping and single-use, and the noise band is understated

**What goes wrong:**
The plan's noise band of about +/-6 points assumes ~230 independent days. That is right for h=1 only. For h=5, consecutive labels overlap, so the effective sample is roughly n/5 (about 45-50 independent observations); a 95% interval for accuracy is then roughly +/-14 points. For h=20 it is about +/-25-30 points. Observing 55-58% on a 2026 test therefore cannot be distinguished from 50%. In addition:
- 2026 is one regime (one trend, one tariff story); the test is a single draw.
- The test is single-use: after "real-data check" shows 2026 results, any tweak informed by them makes 2026 a validation set, and the final reported number is optimistic.
- As the year ends and more days arrive, re-scoring "2026 so far" repeatedly is another form of peeking.

**How to avoid:**
- Compute intervals by moving-block bootstrap with block length >= h (or by effective-N correction), and print them next to every metric; show 1-day horizon as the only one with plain binomial intervals.
- Call the primary result "informative only if its interval excludes the baselines"; pre-state this rule in the roadmap's success criteria.
- Keep a log of how many times the test set has been scored (count in the DB); score on a frozen model artifact and frozen config hash; changes after viewing create a new "post-hoc" label in the UI.
- Add a second out-of-sample view that costs nothing: expanding-window walk-forward across 2019-2025 (no test peeking) so conclusions rest on ~7 years rather than ~1.
- After 2026 ends, accumulate 2027 data as a true forward test (the app is running daily anyway).

**Warning signs:**
Reports phrased "beats baseline by 3 points"; metrics without intervals; multiple model re-runs in the Phase 4 check.

**Phase to address:** P3 (design and reporting), P4 (discipline).

---

### Pitfall 13: Baselines done wrong and class imbalance ignored

**What goes wrong:**
- "Always the usual direction" uses the training majority class; if 2026 base rate of up days differs (a strong trend year), accuracy swings by 5-10 points with no skill involved. Reporting accuracy alone rewards the majority guess.
- "Repeat the last move" must match the horizon (last 5-day move for h=5), otherwise the baseline is a different problem.
- Tiny moves are labelled up/down although they are noise; many labels are coin flips.
- Gradient boosting with ~2,400 rows x 20+ correlated features and many knobs overfits; feature importance on correlated inputs is unstable and misleading.
- Threshold fixed at 0.5 while the base rate in test shifts.
- The illustrative long/short ignores costs, lot size, and overlap (a 5-day signal evaluated daily holds overlapping positions), flattering results.

**How to avoid:**
- Report, for every horizon: base rate in train and test, accuracy, balanced accuracy, AUC, log-loss/Brier (probability quality, more stable than accuracy), against all three baselines plus a "coin flip with train base rate" simulation.
- Offer a dead-zone label variant (drop |return| < 0.25 x trailing vol) as a robustness check, not a replacement.
- Start with regularised logistic regression; cap boosting depth/trees, use early stopping on a walk-forward fold, small fixed grid; use permutation importance computed on validation folds, and group correlated features.
- Illustrative long/short: non-overlapping entries (every h days) or fractional sizing, include a cost assumption (MCX brokerage+CTT+slippage, note CTT applies on non-agri futures), and state it is illustrative.
- Keep "no edge found" as an expected, accepted, well-presented outcome (PLAN already says so).

**Warning signs:**
Accuracy about equal to the majority share; AUC 0.5x; importance scores concentrated in the most volatile feature; Sharpe-like numbers above 1 from a coin-flip-level classifier.

**Phase to address:** P3.

---

### Pitfall 14: Multiple testing and winner's curse in the correlation and lead/lag pages

**What goes wrong:**
About 15 instruments x lags 0-5 x several windows x correlation-by-year gives hundreds of numbers. Overview's "top correlations" and the "best lag" are maxima over noise; with ~250 obs per year, standard error of a daily correlation is about 0.06 and several "|r| > 0.15" cells will appear by chance. Rolling correlations and by-year tables look like regime changes but are mostly sampling noise.

**How to avoid:**
- Show confidence bands (e.g. Fisher z, or block bootstrap for autocorrelated returns) on every correlation; grey-out cells inside the band.
- Choose the lag grid and instrument list in advance; if showing "best lag", also show the full lag profile and note it was selected from N options; apply Benjamini-Hochberg across the displayed matrix or at least annotate the number of comparisons.
- Replace "top correlations" with "top correlations whose interval excludes zero in both halves of the sample" (split-sample replication).
- Beta: show standard errors and use returns with the same sessions.

**Warning signs:**
The "top" list changes substantially between refreshes; by-year heatmap with sign flips for most instruments.

**Phase to address:** P2.

---

### Pitfall 15: Windows operations: Task Scheduler, console encoding, timing, locked DB

**What goes wrong:**
- Task created with "run only when user is logged on", no "Start in" directory, relative paths (`data/...`) resolve against `C:\Windows\System32`, and `update.bat` calls `python` from PATH instead of the project venv.
- PC asleep or off at the scheduled time: with default settings the run is silently skipped (set "Run task as soon as possible after a scheduled start is missed", "Wake the computer", and allow on battery).
- Running at the wrong time: running at 23:00 IST gets a partial MCX day and a partial US session (Pitfall 7); the right slot is after both have closed, e.g. 07:30-08:30 IST (US closed, MCX evening session finished, before 09:00 open).
- `mcx.get_spot_recent()` has no date parameter; if the PC missed a day, rely on `get_spot_archive` to backfill; the same needs to be confirmed for bhavcopy (futures/OI history "starts the day we begin" per the plan, which suggests no backfill; **[VERIFY whether bhavcopy supports past dates]**; if so, missed days are recoverable and the whole "must run daily" fragility goes away).
- Default console code page (cp1252) raises `UnicodeEncodeError` when printing or logging non-ASCII news titles (rupee sign, curly quotes) in a scheduled task with no console; the job dies after fetching.
- SQLite "database is locked" when the frontend reads while the update writes (use WAL mode, a single writer, short transactions, `busy_timeout`).
- Python 3.14 is new; wheels checked on PyPI 2026-12-12: pandas 3.1.2, numpy 2.5.5, scipy 1.18.1, scikit-learn 1.10.0, statsmodels 0.15.0, pyarrow 26.0.1 all publish `cp314` Windows wheels; `curl_cffi` (needed by yfinance and mcx-data) publishes `cp310-abi3` wheels; `lightgbm` and `xgboost` publish `py3-none-win_amd64` wheels (usable on any 3.x); `feedparser` is pure Python. So installation is likely fine, but **pin everything in a lock file** and test a clean install in the spike.
- pandas 3.x behaviour changes bite code written from older tutorials/LLM output: copy-on-write (chained assignment like `df["a"][mask] = x` no longer modifies), default string dtype instead of `object`, datetime resolution no longer always `ns` (matters when round-tripping to SQLite and joining on timestamps), and removed/renamed aliases (`resample("M")`, `fillna(method=...)`).

**How to avoid:**
- `update.bat`: `cd /d %~dp0`, absolute path to venv python, `set PYTHONUTF8=1`, redirect stdout/stderr to a dated log in `logs/`, return a non-zero exit code on failures; make the scheduled task "Start in" the repo root.
- Open the DB with `PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;`; write logs as UTF-8.
- Add a lock file to prevent a manual "Update all" from overlapping with the scheduled run.
- Pin `requirements.lock` (or `uv.lock`); document Python 3.14.3 as the supported version; one smoke test imports every dependency and fetches 1 row from each source.

**Warning signs:**
`logs/` has no file for last night; DB file modified time old; `UnicodeEncodeError` in logs; `sqlite3.OperationalError: database is locked`.

**Phase to address:** P4 (scheduler), P1 (dependency pins, DB pragmas).

---

### Pitfall 16: Google News RSS: duplicates, opaque links, caps, and reading causality into the archive

**What goes wrong:**
- Each query returns a limited number of recent items (about 100 at most; verify), so a daily fetch can miss bursts on busy days; the archive has holes that look like "no news".
- The same story appears under many queries and syndicated outlets; counts and "tone" are inflated; link URLs are Google redirect URLs (`news.google.com/rss/articles/...`) that differ per query for the same article, so link-dedup fails.
- `pubDate` is GMT; assigning to IST dates unconditionally shifts evening stories to the wrong day.
- "Daily article count spikes with price" is mostly reverse causality (big moves generate news), and "rough headline tone" from a generic lexicon gets the commodity-specific sign wrong ("supply cut" = bullish but negative words; "prices fall" = negative but may be "good news" for buyers).
- "Why did aluminium move on this day?" built from that day's headlines is post-hoc narrative; it invites over-interpretation.

**How to avoid:**
- Dedup on normalised title + outlet (strip " - Source" suffix, lowercase, collapse whitespace) with a similarity threshold; store `first_seen_at`, `published_at_utc`, `query_id`; keep a hash of the title as the key.
- Run frequently enough relative to the cap (daily is fine for narrow queries; split broad queries into narrower ones) and log items-returned per query, so a cap hit (count equals the maximum) is visible.
- Use `hl=en-IN&gl=IN&ceid=IN:en` for Indian relevance; document it.
- Present headlines as "candidate context", keep the tone as a clearly-labelled rough indicator, and keep news out of the model (as PROJECT.md already decides).
- Keep official RSS (RBI/PIB/SEBI/Fed) separate from the aggregated search results so the event study can use official timestamps.

**Warning signs:**
Same headline repeated within the "latest headlines" list; article count constant at the cap; spikes that always coincide with big price days.

**Phase to address:** P1 (loader and dedup), P2 (news page).

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Store only the continuous futures series | Simple chart | Cannot redo the roll rule; OI history is unrecoverable if the rule was wrong | Never; store per-contract raw rows |
| Merge series on a calendar-date index | One-line join | Look-ahead and fake lead/lag (Pitfall 3) | Only for visual charts, never for model/lead-lag |
| `ffill` to a common daily calendar | Complete table | Fake zero returns, diluted correlations | Display-only for charts of levels |
| Hard-coded `/1000` unit conversion | Quick benchmark | Wrong for copper (USD/lb) and any later metal | Never; units are metadata |
| `to_sql(replace)` per update | Easy code | Wipes history on partial failure | Never |
| Parallel yfinance threads for all tickers | Fast refresh | 429/rate-limit blocks, empty frames | Never; sequential with backoff |
| Streamlit-era page code reused in the new frontend | Faster start | Logic locked into UI; two codepaths | Never; keep analysis in `mcx_research.analysis` as pure functions with tests, UI only renders |
| Notebook-style model script without a frozen config | Quick iteration | 2026 test becomes validation (Pitfall 12) | Only before the first 2026 score |
| Skipping the raw-response snapshots | Less disk | No way to debug when a source changes format | Never for MCX and news; optional for Yahoo |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| `mcx-data` (v1.2.0, single-maintainer, released recently) | Assuming 10-year archive in one call; trusting the default fetch path; ignoring that MCX sits behind an Akamai WAF (library tries `curl_cffi`, then `cloudscraper`, then plain `requests` which can 403) | Pull the archive month by month with throttle, checkpoint and resume; pin the version; wrap in a loader interface so it can be swapped for a manual-CSV import; record the earliest date actually returned |
| MCX bhavcopy | Hard-coding a URL/column layout; ignoring instrument-type filter; assuming a file exists for holidays | Parse by column name not position; assert expected columns, fail loudly on mismatch; keep a manual "drop a CSV here" import (already in PLAN fallbacks); verify historical-date availability |
| `yfinance` (1.8.0) | Passing custom sessions; many tickers at once; trusting an empty result as "no new data"; `auto_adjust` side effects; treating `Volume=0` as valid | Default session (curl_cffi), sequential fetch with sleep/backoff, explicit emptiness check, store raw and adjusted, flag zero-volume |
| Yahoo tickers | Wrong or renamed symbols return empty silently (`HINDALCO.NS`, `NATIONALUM.NS`, `VEDL.NS`, `^CNXMETAL`, `^NSEI`, `INR=X`, `CNY=X`, `DX-Y.NYB`, `CL=F`, `NG=F`, `ALI=F`, `AA`, `NHY.OL`, `2600.HK`, `000001.SS`) | Spike validates each symbol: first date, last date, row count, last-close sanity vs known value; keep tickers in `watchlist.toml` with expected unit/currency |
| FRED public CSV (`fredgraph.csv?id=...`) | Using monthly `FEDFUNDS`; treating `.`/blank as numbers; assuming the URL form is stable | Use daily `DFF`, `DGS10`; parse blanks as NaN; stamp by availability; keep the URL in config; add a retry |
| Google News RSS | See Pitfall 16 | Dedup, store first-seen, log counts |
| Official RSS (RBI, PIB, SEBI, Fed) | Treating feed as history; feeds change URL or XML shape; timezone-naive timestamps | Archive on every run; parse with `feedparser`, keep the raw entry id; log per-feed item counts |
| Frontend choice (open) | Picking a heavy SPA + API before analysis is stable | Keep all analysis in a Python package returning DataFrames/JSON; choose the frontend once schema is stable; a thin local API reading SQLite is enough |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Per-contract bhavcopy history stored as many small files | Slow loads, hard queries | One table with an index on `(symbol, expiry, date)` | After a few months of daily files |
| Re-fetching 10 years for every update | 5-minute update, rate limits | Incremental fetch with overlap window of ~10 days; full backfill is a separate command | Immediately with Yahoo throttling |
| Rolling correlations/lead-lag recomputed on page load across ~15 series | Sluggish pages | Precompute into derived tables after each update | When selecting windows interactively with > 5 series |
| Bootstrap with 10,000 resamples inside a request | UI hang | Run in the update/model job, cache results | At the first bootstrap interval |
| News table without index/FTS | Slow search | SQLite FTS5 on title; unique index on title hash | After ~100k headlines (about a year with many queries) |
| Gradient boosting with many CV folds on a laptop | Long model runs | Small grids; fixed seeds; cache fold results | Not a real problem at ~2.5k rows; the risk is overfitting, not speed |

## Security Mistakes

Personal single-user local tool, so the risks are small; the domain-specific ones:

| Mistake | Risk | Prevention |
|---------|------|------------|
| Binding the web server to `0.0.0.0` | Database and news archive reachable by anyone on the LAN/Wi-Fi | Bind to `127.0.0.1`; only change on purpose when the father needs access (then add login) |
| Committing `data/` or logs | Large binaries in git history; no actual secrets here but history is hard to clean | `.gitignore` enforced (PROJECT.md has it); a pre-commit check for files > 5 MB |
| Running scraped HTML/JSON through `eval` or rendering raw news HTML in the UI | XSS/injection from third-party feed content | Treat feed text as plain text; escape in the frontend |
| Presenting model output as trade signals | Real money decisions on a coin-flip-level model | Disclaimer on every page (already a constraint); show the interval; no buy/sell wording |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Accuracy shown as a bare number (e.g. "57%") | Father reads it as a reliable signal | Always show interval, baselines and base rate beside it; plain-language verdict ("not distinguishable from coin flip") |
| Charts hide stale data (last point is 4 days old) | User believes data is current | Per-series "last updated" badge and red state on Overview and Tracking |
| Event markers presented as causes | Narrative bias | Label "event on this date" not "caused by"; show placebo comparison |
| Rebased charts with different start dates | Misleading relative performance | Rebase at a user-chosen common date; show the date |
| Mixed units on one axis (USD/t, Rs/kg, index) | Misreads | Unit in axis labels and tooltips; only combine after conversion |
| "Update all" returning a single green tick when 3 sources failed | False comfort | Per-source result table with rows added and freshness |
| Date shown in UTC or local mix | Confusion on which session | Show "MCX session date (IST)" consistently |

## "Looks Done But Isn't" Checklist

- [ ] **MCX history loader:** often missing duplicate/session handling and location filter; verify one row per date and the earliest date matches the claimed ~10 years.
- [ ] **Bhavcopy near-month series:** often missing roll logic; verify no return outlier on first/last days of expiry months.
- [ ] **COMEX in Rs/kg:** often missing the unit check; verify against a known date (MCX Rs/kg within a plausible ratio) and a unit test.
- [ ] **Update pipeline:** often missing empty-result handling; verify by unplugging the network and by a fake bad ticker (must report failure, keep history).
- [ ] **Freshness monitoring:** often only logs exceptions; verify Tracking shows days-since-last-observation per series.
- [ ] **Correlations:** often computed on levels; verify inputs are returns and each cell shows n and an interval.
- [ ] **Lead/lag:** often wrong shift sign and same-date joins; verify with a synthetic series that is known to lead by 1 day.
- [ ] **Event study:** often day 0 = calendar date; verify reaction-session mapping for a Fed (after IST midnight) and a Budget (Saturday) example.
- [ ] **Model split:** often leaks at the boundary; verify no training label window overlaps 2026 and the permutation-label canary gives about 50%.
- [ ] **Model report:** often missing intervals/baseline base rates; verify block-bootstrap interval and train/test base rates on the page.
- [ ] **Scheduler:** often works manually only; verify by rebooting, logging off, and checking next morning's log and DB timestamp.
- [ ] **Backups:** often assumed; verify a restore from backup into a fresh DB works.
- [ ] **Python 3.14 install:** often tested only on the dev venv; verify a clean venv install from the lock file.
- [ ] **Disclaimer:** present on every page, including exports.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| MCX blocks the loader (Pitfall 7/15) | LOW | Keep history; import monthly CSV manually from MCX site; retry later from another network; swap loader implementation behind same interface |
| Yahoo breakage / 429 block | LOW | Upgrade yfinance; wait; fetch next day; use stored history |
| Wrong unit or ticker found late | MEDIUM | Raw layer retained so re-derive; re-run derived-series job; invalidate cached analyses |
| Rollover logic wrong | MEDIUM | Raw per-contract rows retained: recompute continuous series; rerun model features |
| History overwritten | HIGH | Restore from backup; re-backfill from sources (news and futures/OI not recoverable beyond backup) |
| Timing leakage discovered after reporting results | MEDIUM | Fix availability table, rerun walk-forward, mark prior results as invalid in the UI; count it as an attempt on the 2026 test log |
| Test set burned by iteration | MEDIUM | Declare 2026 as validation; use 2027 forward data as new test; freeze config now |
| Scheduler silently not running | LOW | Run `update.bat` manually (backfill covers gaps); fix task settings |
| DB corruption/lock | MEDIUM | Restore latest backup; switch on WAL; separate reader connection read-only |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| 1 Unverified sources / order of phases | P1 first task | Raw payload files and a data dictionary exist before schema is merged |
| 2 MCX spot semantics | P1 | One row per `(series, date)`; zero-return share reported; aluminium name confirmed |
| 3 Time alignment | P1 (time model), P2, P3 | `available_at` test; synthetic lead test; DST check |
| 4 Levels vs returns | P2 | Tests reject non-return inputs; no level correlation shown |
| 5 Holidays / forward-fill | P1 (calendar), P2 | Per-pair n displayed; zero-return share by series |
| 6 Rollover | P1 | No roll-day return outliers; raw contract rows stored |
| 7 Silent failures | P1 pipeline, P4 monitoring | Fake-bad-source test; freshness column on Tracking |
| 8 History destruction / no backup | P1, P4 | Row-count-never-shrinks guard; restore drill |
| 9 Units and benchmark | P1, P2 | Unit test and spread chart annotated |
| 10 Event study validity | P2 | Placebo distribution and reaction-session mapping tested |
| 11 Model leakage | P3 | Availability assertion, permutation canary, purged walk-forward |
| 12 Small/overlapping/burned test set | P3, P4 | Block-bootstrap intervals; test-score counter; frozen config hash |
| 13 Baselines / imbalance / long-short realism | P3 | Base rates, balanced accuracy, AUC, log-loss vs three baselines on page |
| 14 Multiple testing | P2 | Intervals on every cell; comparisons count annotated |
| 15 Windows ops, Python 3.14 | P1 (pins, pragmas), P4 (scheduler) | Clean-venv install; reboot test; UTF-8 log check |
| 16 News dedup / causality | P1 loader, P2 page | Dedup rate reported; cap-hit flag visible |

Research flags for roadmap:
- **P1 needs a dedicated spike plan** (MCX archive/bhavcopy behaviour, `ALI=F` history/units, ticker validation, bhavcopy backfill ability). Highest uncertainty in the project.
- **P2 events and lead/lag** need phase-level design on reaction-session mapping and placebo methodology.
- **P3** needs a written validation protocol (decision time, label start, purge/embargo, frozen config, interval method) before any code.
- **P4** is standard but must include backup and freshness checks.

## Sources

- mcx-data package docs and PyPI metadata (columns, WAF fallback chain, dependencies, v1.2.0): https://nikhilsuthar.github.io/indian-market-data/ , https://nikhilsuthar.github.io/indian-market-data/mcx-spot.html , https://pypi.org/project/mcx-data/ (MEDIUM; docs omit history depth, bhavcopy details, aluminium naming)
- yfinance rate-limit/crumb/curl_cffi discussions: https://github.com/ranaroussi/yfinance/issues/2422 , https://github.com/ranaroussi/yfinance/discussions/2431 , https://github.com/ranaroussi/yfinance/pull/2434 (MEDIUM); yfinance 1.8.0 metadata: https://pypi.org/project/yfinance/
- PyPI wheel listings checked 2026-12-12 for pandas 3.1.2, numpy 2.5.5, scipy 1.18.1, scikit-learn 1.10.0, statsmodels 0.15.0, pyarrow 26.0.1, curl_cffi 0.17.1, lightgbm 4.7.0, xgboost 3.4.1, feedparser 6.0.14 (HIGH)
- CME aluminium futures and Yahoo `ALI=F` quote pages (delayed quote, rolling contract month, settlement caveats): https://www.cmegroup.com/news/2025/five-things-you-should-know-about-aluminum-futures.html , https://finance.yahoo.com/quote/ALI=F (LOW-MEDIUM; unit and Midwest premium points are from general knowledge, flagged VERIFY)
- Methodology (training knowledge, HIGH): purged/embargoed walk-forward validation for overlapping labels (Lopez de Prado, "Advances in Financial Machine Learning"); event-study methodology and clustering (MacKinlay 1997); spurious regression on levels (Granger-Newbold); non-synchronous trading effects on lead/lag (Lo and MacKinlay); block bootstrap for dependent data; Benjamini-Hochberg.
- Project context: `.planning/PROJECT.md`, `docs/PLAN.md`

---
*Pitfalls research for: personal commodity-price research app (MCX aluminium)*
*Researched: 2026-12-12*
