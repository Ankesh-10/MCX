# Phase 2: Nightly Futures and News Collection - Context

**Gathered:** 2026-12-12
**Status:** Ready for planning

<domain>
## Phase Boundary

Phase 2 makes the single update pipeline (`update.bat` -> `mcx_research.pipeline.update`) collect, every night and with no one running it, the history that cannot be backfilled later:

1. The MCX bhavcopy: every futures (FUTCOM) contract row of the day, with the aluminium near-month close and open interest derivable from it.
2. Google News headlines for the Indian searches (aluminium, Indian metal policy, RBI).
3. RBI, PIB and SEBI announcements from their RSS feeds.

It also registers `update.bat` in Windows Task Scheduler so the run happens nightly and catches up after a missed start, records every source's outcome in a fetch log, and guarantees that repeated or overlapping runs create no duplicates and corrupt nothing.

Requirements: DATA-03, DATA-05, DATA-06, UPD-02, UPD-03, UPD-05.

Not in this phase: the 10-year MCX spot backfill, its one-value-per-date rule and the Yahoo series (Phase 3), the trading-day calendar (Phase 3), the in-app update button and per-source result display (Phase 4, UPD-01/UPD-04), the Tracking page that edits the watchlist (Phase 5), any page or frontend.

</domain>

<decisions>
## Implementation Decisions

Carried forward from Phase 1 (not reopened): SQLite at `data/mcx_research.db` in WAL mode; plain `sqlite3` with all SQL in `db.py`/`store/`; numbered, add-only migrations (the next is 004); events keep the first non-blank value; prices and other series take the newest real value and keep every replaced value in `value_revisions`; a blank never overwrites a stored value; no write path deletes history; uv-locked environment, and `update.bat` never syncs from PyPI.

### MCX bhavcopy and missed nights
- **D-01:** **One past-date retry is approved.** It runs **as the first task of Phase 2 execution, on or after 2026-12-13 IST**: one warm-up plus one request to the page-relative URL `/market-data/bhavcopy/GetDateWiseBhavCopy`, through `RateGuard`, using the command recorded in `docs/sources/mcx_bhavcopy.md` ("Next step"). No loop, no second attempt the same day if it fails. The outcome (works / 404 / blocked, date format, response envelope, how far back) is written into `docs/sources/mcx_bhavcopy.md` and closes UAT item 2 of `01-UAT.md`. Ankesh's words: "Yes, one retry", "First task of execution".
- **D-02:** **Plan both outcomes now; build catch-up only if the retry works.** The nightly "today's snapshot" loader is built either way. The past-date catch-up is a conditional part of the plan: if the retry fails, it is not built, a missed night is logged as a gap, and the manual bhavcopy CSV import from `docs/PLAN.md` stays the fallback.
- **D-03:** **Catch-up window: the last 30 days, recent gaps only** (if D-02's condition holds). Each night, after today's snapshot, missed MCX trading days within the last 30 days are fetched, a few per night, inside the 12-request IST-day cap and the 10-second spacing, oldest-missing or newest-missing first at the planner's choice. Gaps older than 30 days are logged and left. Multi-year futures backfill is **not** part of Phase 2 (see Deferred). Ankesh's words: "Fill recent gaps only", "Last 30 days". **Amended 2026-12-16 (Ankesh, 02-REVIEW WR-06):** once today's snapshot is stored, the later daily runs (14:00, 20:30, log-on) continue the catch-up too, at most 4 per run and 12 MCX requests per IST day, with the same reserve, spacing and cooldowns.
- **D-04:** **Store every FUTCOM row (all 29 commodities, about 161 rows a day)**, not just aluminium, because the history cannot be recovered later and copper/zinc may be switched on later. Options (OPTFUT/OPTIDX) and FUTIDX rows are not stored. Symbols are stored stripped (`mcx_quirks.clean_symbol`), matched exactly (ALUMINI is not ALUMINIUM). Untraded far contracts are kept as raw rows but marked or derivable as not traded (`mcx_quirks.is_traded`). The aluminium near-month close and open interest are derived (view or query) with the rule in the source note: nearest expiry with `Volume > 0` and `OpenInterest > 0`. Ankesh's words: "All futures (FUTCOM)". — **Reversibility:** costly — choosing fewer commodities later cannot recover the nights not stored; the contract table's key and columns are fixed by a migration.
- **D-05:** **Keep each night's raw bhavcopy download, gzipped, on this PC** under git-ignored `data/raw/` (about 1 MB a day). It lets a parsing bug be fixed and the day re-parsed, since the page shows today only. This settles N4 for the bhavcopy. Raw Google News and RSS responses are not kept (README recommendation stands). Ankesh's words: "Keep compressed".

### Watchlist storage (the roadmap's open decision, now settled)
- **D-06:** **`config/watchlist.toml` is the seed; the database is the runtime truth.** On each pipeline start, new TOML entries are copied into a watchlist table in the database (insert-only, via a new numbered migration); existing database rows are never overwritten by the file, so on/off choices made later in the app survive. The pipeline reads which instruments, news searches and feeds are switched on from the database. Phase 2 adds the Google News searches and the RBI/PIB/SEBI feeds as TOML entries. The app (Phase 5) edits only the database. Ankesh's words: "TOML seed + database". — **Reversibility:** costly — Phase 5's Tracking page and every loader read the list from this table; going back to TOML-only means rewriting the sync, the loaders' lookup and the Tracking page.

### Phase 1 review warnings
- **D-07:** **Fix the review warnings that Phase 2 touches, as Phase 2's first plan (before the new loaders):** WR-01 (rate-guard state tied to `--out-dir`; move it to one fixed location shared by the spike runner and the pipeline), WR-02 (lock-free read-modify-write in `RateGuard`), WR-03 (backwards clock step sleeps for hours), WR-06 (429, 5xx, connection reset and timeout must also start the persisted MCX cooldown), WR-09 (duplicate keys in one `upsert_rows` batch create spurious revisions), WR-10 (RSS redirect host allowlist only on the first URL), and IN-05 (`update.bat` overlap protection and log timestamps). WR-04, WR-05, WR-07, WR-08 (events import and the static scan) stay open for later. Update `01-REVIEW-DISPOSITION.md` for each one fixed. Ankesh's words: "Fix the ones Phase 2 touches". The D-01 retry may run before these fixes land, since it is two requests through the existing guard.

### Planning-time decisions (Ankesh, 2026-12-12, during /gsd-plan-phase 2)
- **D-08:** **The D-01 retry asks for a recent date, not 2019-03-01**: a weekday within the last 30 days whose day-of-month is above 12 (so dd/mm vs mm/dd is unambiguous). Still one warm-up plus one request through `RateGuard`; read the response `Date` column to decode the format. Ankesh's choice: "Recent date (Recommended)".
- **D-09:** **The scheduled task runs at 08:00, 14:00 and 20:30 IST, plus at logon** (news and feeds each run; the MCX step skips itself once that day's snapshot is stored). Ankesh's choice: "08:00, 14:00, 20:30 (Recommended)".
- **D-10:** **The new tables (futures contracts, headlines, announcements, watchlist) get no-delete guard triggers**, like Phase 1's events guards (migration 002), stated in the migration header. Ankesh's choice: "Yes, block deletes (Recommended)".
- PIB: store the whole all-ministry feed unfiltered (planner's call, per research recommendation).

### Claude's Discretion
Offered and not chosen for discussion; the researcher and planner decide within the roadmap's success criteria and the source notes in `docs/sources/`:
- **Google News searches.** The exact query strings for "aluminium, Indian metal policy, RBI" (the spike used `MCX aluminium`, `aluminium price India`, `India aluminium import duty`), the `hl=en-IN&gl=IN&ceid=IN:en` edition, 8 seconds between queries, stop and skip on 429. Results are in relevance order and reach back years, so filter or label old entries; dedupe a story found by two searches into one stored headline that keeps its published time, its first-fetched time and which searches found it (success criterion 4). Title suffix ` - <Outlet>` stripped.
- **Feed date rules** (already set in the notes): RBI `published` has no zone, parse as `Asia/Kolkata` and keep the raw string; SEBI `11 Dec, 2026 +0530` parsed with its offset, date precision only; PIB has no dates, so use `first_seen_at`. All three have no guid: dedupe on the link. RBI feeds start with a BOM. Whether to fetch PIB release pages for true dates (a request per item) is the planner's call; default no.
- **PIB filtering.** Store the whole all-ministry English feed (`...ModId=6&Lang=1&Regid=3&reg=3`) or filter to metals by title; check the first title is English. No ministry feeds exist.
- **Task Scheduler.** Run time (the bhavcopy page holds the previous session's snapshot through the next day, so an early-morning or daytime IST run works), "run as soon as possible after a missed start", and whether registration is a script (`schtasks`) Ankesh runs once. The pipeline must never prompt.
- **Fetch log and run records** (tables, columns, plus the plain text `logs/update.log`), detecting an HTML error page instead of data (no `bhavcopy-data` element, non-XML RSS), and per-source isolation so one failure never stops the others.
- **News storage details**: tables, whether to add an FTS5 index now or in Phase 8, how much of the RBI HTML summary to keep (strip HTML).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Scope and requirements
- `.planning/ROADMAP.md` §"Phase 2: Nightly Futures and News Collection" — goal, four success criteria, open watchlist decision (settled here as D-06)
- `.planning/REQUIREMENTS.md` — DATA-03, DATA-05, DATA-06, UPD-02, UPD-03, UPD-05
- `.planning/PROJECT.md` — constraints (free sources, no accounts, data locality, resilience, framing line)
- `docs/PLAN.md` — manual bhavcopy CSV import as the fallback; source list

### Source behaviour (how each source actually answers)
- `docs/sources/README.md` — value-revision policy N1, raw retention N4, MCX request etiquette (10 s spacing, 12 requests per IST day, stop on 403/404, 600 s cooldown), lighter guards for the other sources
- `docs/sources/mcx_bhavcopy.md` — 17 raw columns, MM/DD/YYYY `Date`, padded symbols, untraded settlement rows, near-month rule, the past-date URL and the exact retry command (D-01)
- `docs/sources/google_news.md` — URL pattern, 100-entry cap, relevance order, opaque links, title suffix, 429 behaviour, GMT times to IST
- `docs/sources/rbi_rss.md`, `docs/sources/sebi_rss.md`, `docs/sources/pib_rss.md` — feed URLs, date shapes and rules, no guid, BOM, PIB undated

### Phase 1 record
- `.planning/phases/01-source-spike-and-local-store/01-CONTEXT.md` — store decisions D-01..D-04 and N1/N2/N5 notes
- `.planning/phases/01-source-spike-and-local-store/01-REVIEW.md` — the warnings named in D-07, with file and line detail
- `.planning/phases/01-source-spike-and-local-store/01-REVIEW-DISPOSITION.md` — ledger to update as warnings are fixed
- `.planning/phases/01-source-spike-and-local-store/01-UAT.md` — item 2 (past-date retry) closes with D-01's result
- `.planning/phases/01-source-spike-and-local-store/01-VERIFICATION.md` — what Phase 1 verified; `update.bat` is wired but the pipeline is a placeholder

### Research
- `.planning/research/ARCHITECTURE.md` — pipeline flow (plan since-date -> loader -> validate -> upsert in one transaction -> fetch_log), `fetch_runs`/`fetch_log` sketch, TOML-seed + DB watchlist sync rule (line ~180)
- `.planning/research/PITFALLS.md` — bhavcopy rollover, ALUMINIUM vs ALUMINI, source fragility
- `.planning/research/SUMMARY.md` — ignore its global-series parts (COMEX, ALI=F, FRED): v2 only

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/mcx_research/db.py`: `connect()` opens WAL, busy timeout, FK, recursive triggers, and runs numbered migrations from `store/migrations/` (001-003 exist; Phase 2 adds 004+).
- `src/mcx_research/store/upsert.py`: `upsert_rows()` fill-only / newest-value upsert with `value_revisions` trail and `UpsertReport`; fix WR-09 before loaders batch rows with repeated keys.
- `src/mcx_research/loaders/rate_guard.py`: `RateGuard` (`acquire`, `record_block`, `remaining_today`), `GuardRefused`; state is per `--out-dir` today (WR-01).
- `src/mcx_research/loaders/mcx_quirks.py`: `parse_bhavcopy_date`, `clean_symbol`, `is_aluminium`, `is_traded`, IST date helpers.
- `scripts/source_spike.py`: working fetch code for MCX bhavcopy (page + `bhavcopy-data` extraction, challenge-page detection), Google News and RSS, including the past-date probe used by D-01.
- `src/mcx_research/config.py`: `load_watchlist()` reads `config/watchlist.toml` (seed for D-06).
- `tests/fixtures/mcx_bhavcopy/today_aluminium.json`, `tests/fixtures/rss/{gnews,rbi_press,rbi_notifications,sebi,pib}.xml`: recorded fixtures for loader tests (tests never touch the live network).

### Established Patterns
- All SQL only in `db.py` and `store/`; `tests/test_no_destructive_sql.py` scans for DELETE/DROP/REPLACE etc. and requires additive migrations.
- Every MCX request goes through `RateGuard`; never loop retries against MCX.
- Every source note and page carries "Research tool for personal use, not investment advice."

### Integration Points
- `update.bat` runs `.venv\Scripts\python.exe -X utf8 -m mcx_research.pipeline.update >> logs\update.log`; `pipeline/update.py` is a placeholder that only loads the watchlist.
- `config/watchlist.toml` has only MCX metal instruments (aluminium on); news searches and feeds are to be added (D-06).

</code_context>

<specifics>
## Specific Ideas

- Ankesh chose every recommended option: one retry as the first execution task, gzipped raw bhavcopy kept, all FUTCOM rows stored, 30-day catch-up of recent gaps, TOML seed + database watchlist, fix the Phase 2-relevant review warnings first.
- "The history cannot be recovered later" drove both D-04 (store all futures) and D-05 (keep the raw page).

</specifics>

<deferred>
## Deferred Ideas

- **Multi-year MCX futures backfill** through the past-date bhavcopy, a few days per night under the cap. Only if the D-01 retry shows history is available; would take months at 12 requests a day. A separate task or phase, not Phase 2.
- **MCX spot one-value-per-date rule** (about 2 session rows per date, newest first, a few weekend-dated rows): Phase 3 (DATA-02, success criterion 1). WR-09 is fixed in Phase 2 so that loader can rely on it.
- **Review warnings WR-04, WR-05, WR-07, WR-08** (events import and the static scan): left open, to be picked up with the events work or a later quick task.
- **ROADMAP Phase 1 SC4 wording** ("only added or filled") versus the N1 newest-value-with-history policy: a wording fix, noted by the Phase 1 verifier.

</deferred>

---

*Phase: 02-nightly-futures-and-news-collection*
*Context gathered: 2026-12-12*
