# Phase 2: Nightly Futures and News Collection - Research

**Researched:** 2026-12-12
**Domain:** Unattended nightly ingestion on Windows (Python 3.14 + stdlib sqlite3 + Task Scheduler): MCX bhavcopy, Google News RSS, RBI/PIB/SEBI RSS, with idempotent writes, per-source isolation and cross-process locking
**Confidence:** HIGH for schema, locking, feed/date handling and scheduler settings (all exercised in this session against local captures and in-memory SQLite); MEDIUM for MCX publish-time behaviour and the past-date endpoint (not yet observed; D-01 settles the second)

Research tool for personal use, not investment advice.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

Carried forward from Phase 1 (not reopened): SQLite at `data/mcx_research.db` in WAL mode; plain `sqlite3` with all SQL in `db.py`/`store/`; numbered, add-only migrations (the next is 004); events keep the first non-blank value; prices and other series take the newest real value and keep every replaced value in `value_revisions`; a blank never overwrites a stored value; no write path deletes history; uv-locked environment, and `update.bat` never syncs from PyPI.

- **D-01:** One past-date retry is approved. It runs as the first task of Phase 2 execution, on or after 2026-12-13 IST: one warm-up plus one request to the page-relative URL `/market-data/bhavcopy/GetDateWiseBhavCopy`, through `RateGuard`, using the command recorded in `docs/sources/mcx_bhavcopy.md` ("Next step"). No loop, no second attempt the same day if it fails. The outcome (works / 404 / blocked, date format, response envelope, how far back) is written into `docs/sources/mcx_bhavcopy.md` and closes UAT item 2 of `01-UAT.md`. Ankesh's words: "Yes, one retry", "First task of execution".
- **D-02:** Plan both outcomes now; build catch-up only if the retry works. The nightly "today's snapshot" loader is built either way. The past-date catch-up is a conditional part of the plan: if the retry fails, it is not built, a missed night is logged as a gap, and the manual bhavcopy CSV import from `docs/PLAN.md` stays the fallback.
- **D-03:** Catch-up window: the last 30 days, recent gaps only (if D-02's condition holds). Each night, after today's snapshot, missed MCX trading days within the last 30 days are fetched, a few per night, inside the 12-request IST-day cap and the 10-second spacing, oldest-missing or newest-missing first at the planner's choice. Gaps older than 30 days are logged and left. Multi-year futures backfill is not part of Phase 2 (see Deferred). Ankesh's words: "Fill recent gaps only", "Last 30 days".
- **D-04:** Store every FUTCOM row (all 29 commodities, about 161 rows a day), not just aluminium, because the history cannot be recovered later and copper/zinc may be switched on later. Options (OPTFUT/OPTIDX) and FUTIDX rows are not stored. Symbols are stored stripped (`mcx_quirks.clean_symbol`), matched exactly (ALUMINI is not ALUMINIUM). Untraded far contracts are kept as raw rows but marked or derivable as not traded (`mcx_quirks.is_traded`). The aluminium near-month close and open interest are derived (view or query) with the rule in the source note: nearest expiry with `Volume > 0` and `OpenInterest > 0`. Ankesh's words: "All futures (FUTCOM)". Reversibility: costly - choosing fewer commodities later cannot recover the nights not stored; the contract table's key and columns are fixed by a migration.
- **D-05:** Keep each night's raw bhavcopy download, gzipped, on this PC under git-ignored `data/raw/` (about 1 MB a day). It lets a parsing bug be fixed and the day re-parsed, since the page shows today only. This settles N4 for the bhavcopy. Raw Google News and RSS responses are not kept (README recommendation stands). Ankesh's words: "Keep compressed".
- **D-06:** `config/watchlist.toml` is the seed; the database is the runtime truth. On each pipeline start, new TOML entries are copied into a watchlist table in the database (insert-only, via a new numbered migration); existing database rows are never overwritten by the file, so on/off choices made later in the app survive. The pipeline reads which instruments, news searches and feeds are switched on from the database. Phase 2 adds the Google News searches and the RBI/PIB/SEBI feeds as TOML entries. The app (Phase 5) edits only the database. Ankesh's words: "TOML seed + database". Reversibility: costly.
- **D-07:** Fix the review warnings that Phase 2 touches, as Phase 2's first plan (before the new loaders): WR-01 (rate-guard state tied to `--out-dir`; move it to one fixed location shared by the spike runner and the pipeline), WR-02 (lock-free read-modify-write in `RateGuard`), WR-03 (backwards clock step sleeps for hours), WR-06 (429, 5xx, connection reset and timeout must also start the persisted MCX cooldown), WR-09 (duplicate keys in one `upsert_rows` batch create spurious revisions), WR-10 (RSS redirect host allowlist only on the first URL), and IN-05 (`update.bat` overlap protection and log timestamps). WR-04, WR-05, WR-07, WR-08 (events import and the static scan) stay open for later. Update `01-REVIEW-DISPOSITION.md` for each one fixed. Ankesh's words: "Fix the ones Phase 2 touches". The D-01 retry may run before these fixes land, since it is two requests through the existing guard.

### Claude's Discretion
Offered and not chosen for discussion; the researcher and planner decide within the roadmap's success criteria and the source notes in `docs/sources/`:
- **Google News searches.** The exact query strings for "aluminium, Indian metal policy, RBI" (the spike used `MCX aluminium`, `aluminium price India`, `India aluminium import duty`), the `hl=en-IN&gl=IN&ceid=IN:en` edition, 8 seconds between queries, stop and skip on 429. Results are in relevance order and reach back years, so filter or label old entries; dedupe a story found by two searches into one stored headline that keeps its published time, its first-fetched time and which searches found it (success criterion 4). Title suffix ` - <Outlet>` stripped.
- **Feed date rules** (already set in the notes): RBI `published` has no zone, parse as `Asia/Kolkata` and keep the raw string; SEBI `11 Dec, 2026 +0530` parsed with its offset, date precision only; PIB has no dates, so use `first_seen_at`. All three have no guid: dedupe on the link. RBI feeds start with a BOM. Whether to fetch PIB release pages for true dates (a request per item) is the planner's call; default no.
- **PIB filtering.** Store the whole all-ministry English feed (`...ModId=6&Lang=1&Regid=3&reg=3`) or filter to metals by title; check the first title is English. No ministry feeds exist.
- **Task Scheduler.** Run time (the bhavcopy page holds the previous session's snapshot through the next day, so an early-morning or daytime IST run works), "run as soon as possible after a missed start", and whether registration is a script (`schtasks`) Ankesh runs once. The pipeline must never prompt.
- **Fetch log and run records** (tables, columns, plus the plain text `logs/update.log`), detecting an HTML error page instead of data (no `bhavcopy-data` element, non-XML RSS), and per-source isolation so one failure never stops the others.
- **News storage details**: tables, whether to add an FTS5 index now or in Phase 8, how much of the RBI HTML summary to keep (strip HTML).

### Deferred Ideas (OUT OF SCOPE)
- Multi-year MCX futures backfill through the past-date bhavcopy (only if D-01 shows history is available; separate task or phase).
- MCX spot one-value-per-date rule: Phase 3 (DATA-02). WR-09 is fixed in Phase 2 so that loader can rely on it.
- Review warnings WR-04, WR-05, WR-07, WR-08 (events import and the static scan): left open.
- ROADMAP Phase 1 SC4 wording versus the N1 newest-value-with-history policy: a wording fix.
- Not in this phase: the 10-year MCX spot backfill, the Yahoo series, the trading-day calendar (Phase 3), the in-app update button and per-source result display (Phase 4), the Tracking page (Phase 5), any page or frontend.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DATA-03 | Daily MCX aluminium futures from the bhavcopy (near-month close and OI) from the day collection starts, each contract's raw rows kept | Migration 006 `mcx_futures_contracts` + `v_mcx_near_month` view (executed against the fixture; ALUMINIUM near-month returned Close 297.9, OI 4199 matching the source note); D-05 gz raw layout; snapshot validation gate incl. `hdnUCDate` cross-check |
| DATA-05 | Archive of Google News headlines from Indian searches, duplicates removed, published and fetched times kept | Migration 007 `news_headlines` + `news_headline_hits`; dedupe key = feedparser `id` (verified identical across queries); `when:7d` query operator verified live; `age_days_at_fetch` label |
| DATA-06 | Archive of RBI, PIB and SEBI announcements | Migration 008 `announcements` (dedupe on normalised link); per-feed date rules executed against fixtures; PIB/RBI window-scroll finding with overlap warning |
| UPD-02 | `update.bat` schedulable nightly in Task Scheduler, runs without the app open | PowerShell `Register-ScheduledTask` script with StartWhenAvailable, battery flags, IgnoreNew, Interactive principal (settings object built and read back in this session); human-verify checkpoint |
| UPD-03 | One source failing/empty/bad data does not stop the others; failure logged | Per-source isolation loop, `fetch_log` with machine `reason` codes, HTML/empty classification (feedparser does NOT flag HTML pages - verified), exit codes |
| UPD-05 | Running twice or concurrently never duplicates or corrupts | Two layers: process lock (`msvcrt.locking`, verified incl. crash release) and DB constraints (`UNIQUE` + `ON CONFLICT DO NOTHING` / upsert in `BEGIN IMMEDIATE`); RateGuard cross-process lock (WR-02) |
</phase_requirements>

## Summary

Phase 2 is a plumbing phase on a stack that already exists: stdlib `sqlite3` in WAL, hand-written additive migrations, a fill-only upsert with a revision trail, a persisted rate guard, and feedparser/requests/mcx-data already in `uv.lock`. **No new packages are needed.** The work is (1) fixing the guard and upsert weaknesses Phase 1 review found, (2) five additive migrations (004-008), (3) three loaders that are pure parse functions plus thin fetchers, (4) a pipeline that isolates each source, writes a fetch log and holds a cross-process lock, and (5) a one-time PowerShell script that registers the Task Scheduler task.

The most important findings, each checked this session rather than assumed: **feedparser reports an HTML error page as a normal empty feed** (`bozo` False, 0 entries, `version` empty), so HTML detection must be explicit; **the Google News `id` (guid) is the story identity and is identical for the same story across different queries** (6 and 18 stories shared between captured queries), which contradicts the source note's "research, not re-observed" claim and makes dedupe trivial; **`when:7d` in the query works as an age filter** (live probe, max age 6.9 days) and removes the "old entries" problem at the source; **the RBI press-release feed held only 10 items spanning 17:00-19:10 on one day**, so a once-a-day run loses items on busy days by design, and the PIB feed (20 items, all ministries) is worse; **`msvcrt.locking` works across processes on this machine and releases on process death** (two-process test incl. a hard crash), making it the right cross-process lock for both the update run and the rate-guard state; **the PC is a laptop** (battery present), so Task Scheduler defaults would silently skip runs on battery; **the existing rate-guard state (11 of 12 MCX requests used today, cooldown recorded) lives at `data/raw/spike/rate_state.json`**, so relocating it under WR-01 must carry that file over or the cap silently resets.

**Primary recommendation:** Build in this order: (a) D-01 retry as the very first task (date-gated), (b) one "review warnings" plan, (c) vertical slices through a shared foundation (watchlist + fetch log + lock + pipeline skeleton), then bhavcopy, news, announcements, (d) the scheduler script with a human-verify checkpoint, (e) the D-02 catch-up plan only if the retry worked. Keep FTS5 for Phase 8.

## Project Constraints (from CLAUDE.md)

- Free sources only, no accounts, nothing paid. India-only v1 (no COMEX/FRED/global series).
- `data/` and `logs/` stay on the PC and out of git (except `events_seed.csv` and placeholders). `.gitignore` already ignores `data/*`, `data/raw/*`, `logs/*` [VERIFIED: .gitignore read this session].
- Resilience: one broken source must not stop the update; stored history stays usable when a source breaks.
- Every page/export/CLI output carries "Research tool for personal use, not investment advice." (`mcx_research.FRAMING_LINE`).
- Python 3.14 on Windows; pandas 3 / stdlib `sqlite3`; `requires-python >=3.12`; `uv run --frozen` for everything; `update.bat` never syncs from PyPI.
- GSD workflow enforcement: file changes go through a GSD command (plans executed via `/gsd-execute-phase`).
- Memory notes: ask Ankesh before locking any architecture choice (see Open Questions: 2 items are choices, not facts); one session per phase step.
- **Execution constraint (record for the planner):** in Phase 1 the executor's protected-branch guard refused commits on `main`, so executors ran in no-commit mode (`commits: 0 # no-commit mode: commits made by orchestrator` appears in 01-01-SUMMARY.md) and the orchestrator made grouped commits. Plan Phase 2 tasks without per-task commit steps; each plan's last task should leave a clean, testable working tree for the orchestrator's grouped commit. No plan may rely on a commit existing mid-plan.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Fetch + parse a source (bytes -> typed rows) | `loaders/` (no sqlite3 import) | - | `tests/test_no_destructive_sql.py::test_sql_only_in_store` forbids `import sqlite3` outside `db.py`/`store/`; loaders stay pure and fixture-testable |
| Persist rows, dedupe, revisions, fetch log | `store/` (all SQL) | `db.py` (connect, migrate) | D-03 of Phase 1: only place with SQL |
| Orchestration, isolation, exit codes | `pipeline/update.py` | `pipeline/lock.py`, `pipeline/rawstore.py` | One writer; per-source try/except; passes `Connection` objects into `store/` functions |
| Cross-process mutual exclusion (whole run) | OS file lock (`msvcrt`) in `pipeline/lock.py` | DB constraints as the second layer | Releases automatically on crash (verified); no stale-lock cleanup logic needed |
| Politeness limits (MCX cap/cooldown, GNews spacing) | `loaders/rate_guard.py` + JSON state file with its own OS lock | - | No sqlite in `loaders/`; JSON state keeps spike script and tests working |
| Raw bhavcopy archive (gz) | `pipeline/rawstore.py` writing `data/raw/mcx_bhavcopy/` | DB column `raw_file` as pointer | D-05; path stored relative to `data/raw` |
| Scheduling | Windows Task Scheduler (registered by a one-time PowerShell script) | `update.bat` as the action | UPD-02; app need not be open |
| Watchlist runtime truth | `store/watchlist.py` (DB) | `config/watchlist.toml` (seed only) | D-06 |

## Standard Stack

### Core (all already installed and locked; no new dependencies)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | 3.14.3 | Runtime | [VERIFIED: `.venv/Scripts/python.exe` printed `3.14.3 (tags/v3.14.3:323c59a, Feb  3 2026, 16:04:56)`] |
| sqlite3 (stdlib) | 3.50.4 | Store | [VERIFIED: printed `3.50.4`]; FTS5, window functions, `ON CONFLICT DO NOTHING` all worked in this session |
| feedparser | 6.0.14 | RSS/Atom parse | [VERIFIED: `feedparser.__version__` printed `6.0.14`]; parses BOM-prefixed RBI/PIB bytes without bozo |
| requests | 2.34.2 | HTTP for feeds/GNews | [CITED: docs/sources/README.md "Package versions captured"]; pass `timeout=`; feedparser has no timeout control |
| mcx-data | 1.2.0 (pinned) | MCX session warm-up (`mcxdata.session.get_session`) | Already used by `scripts/source_spike.py` (`_real_mcx_session`) |
| msvcrt, gzip, hashlib, email.utils, html.parser, zoneinfo, tomllib, logging | stdlib | Locking, raw archive, hashes, RFC-822 dates, HTML strip, IST, config, log | Zero-dependency; Windows-only project |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest | 9.2.0 (`pytest>=9` in dev group) | Tests | Baseline `156 passed, 3 skipped` in 3.65 s [VERIFIED: ran `.venv/Scripts/python.exe -m pytest -q -x`] |
| tzdata | 2026.6 | Windows tz database for `Asia/Kolkata` | Already in `uv.lock` as a pandas dependency [VERIFIED: uv.lock lines 639, 956-957]; IN-02 (declare it explicitly in `pyproject.toml`) is optional here and would require `uv lock` (network) - not needed for Phase 2 |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| JSON rate-state + `msvcrt` lock (WR-02) | SQLite-backed guard state | Atomic via `BEGIN IMMEDIATE`, but `loaders/` may not import sqlite3 (`test_sql_only_in_store`), the spike script would need a DB, and every Phase 1 guard test rewrites. Rejected. |
| `msvcrt.locking` run lock | `O_EXCL` lock file / `fetch_runs` row with `status='running'` | Both leave stale locks after a crash or power loss and need staleness timeouts. OS lock auto-releases (verified). Rejected. |
| PowerShell `Register-ScheduledTask` | `schtasks /create` | `schtasks` has no switch for "start when available" or battery behaviour (PowerShell cmdlet exposes `-StartWhenAvailable`, `-AllowStartIfOnBatteries`, `-DontStopIfGoingOnBatteries`, `-MultipleInstances` [CITED: learn.microsoft.com New-ScheduledTaskSettingsSet]). A `schtasks /create /xml` route also works but means hand-maintaining XML. |
| APScheduler in-process | Task Scheduler | Requires the app running 24/7; contradicts UPD-02 ("without the app open"). |
| FTS5 now | FTS5 in Phase 8 | See Pitfall 12: the migration test rejects `CREATE VIRTUAL TABLE`; deferring loses nothing because the index can be built from stored rows. |

**Installation:** none. `uv sync --frozen --python 3.14` already reproduces the environment.

**Version verification:** versions above were read from the live `.venv` (Python, sqlite3, feedparser) and `uv.lock` (tzdata) this session; no registry lookup is needed because nothing new is installed.

## Package Legitimacy Audit

No external packages are installed or added by this phase (feedparser, requests, mcx-data, pandas, numpy, tzdata are already in the committed `uv.lock`; PowerShell `ScheduledTasks` module ships with Windows, see Environment Availability).

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none added) | - | - | - | - | - | - |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none
Do not add BeautifulSoup/lxml/dateutil/APScheduler/tenacity for this phase; stdlib covers every need (see Don't Hand-Roll). If a plan nevertheless proposes a new package, it must run the legitimacy check and add a `checkpoint:human-verify` first.

## Architecture Patterns

### System Architecture Diagram

```
 Task Scheduler (Daily 08:00 IST [+ optional 14:00, 20:30] + AtLogOn; StartWhenAvailable; IgnoreNew)
        |
        v
   update.bat  --(venv python, -X utf8, >> logs\update.log 2>&1, exit /b %errorlevel%)-->
        |
        v
 pipeline/update.py  main()
   1. configure logging (timestamps, one line per event) -> stdout -> logs\update.log
   2. UpdateLock (msvcrt, data\update.lock)  --busy--> log "another update is running", exit 3
   3. wait_for_network (TCP connect, <= 5 min)      --none--> every source = error 'no_network', exit 2
   4. db.connect() -> migrate -> fetch_runs row (status running)
   5. watchlist.sync_seed(conn, load_watchlist())   (insert-only; failure = logged, run continues)
   6. read enabled items from DB (instruments / searches / feeds)
   7. for each source step, each in try/except -> fetch_log row (ok|empty|skipped|error|blocked + reason):
        ┌ MCX bhavcopy (first: unrecoverable) ───────────────────────────────────────────┐
        │ min-gap skip? -> RateGuard('mcx').acquire x2 (warm-up + page)                  │
        │   -> http_fetch (no redirects off-host) -> save raw .html.gz FIRST (rawstore)  │
        │   -> parse_page(bytes) [div + hdnUCDate + rows] -> validate -> upsert contracts │
        │   -> mcx_bhavcopy_days ledger -> (D-02 only) catch-up past dates, budget-capped │
        ├ RBI x2, SEBI, PIB feeds (3 s apart, https allowlist, 3 redirect hops) ─────────┤
        │   bytes -> classify (HTML? empty? not RSS?) -> feedparser -> parse items       │
        │   -> insert-only announcements (UNIQUE link_key) -> overlap check               │
        └ Google News searches (8 s apart, stop on 429 + cooldown) ──────────────────────┘
            bytes -> classify -> feedparser -> items -> insert-only headlines + hits
   8. finish run (status ok | partial | failed), release lock, exit code 0 | 1 | 2 | 3
        |
        v
 SQLite data\mcx_research.db (WAL)    data\raw\mcx_bhavcopy\YYYY-MM\*.html.gz    data\rate_state.json (+.lock)
```

Entry points: Task Scheduler, a manual `update.bat`, and (Phase 4) the UI button via subprocess. All three run the same module, so the lock and the DB constraints protect every combination (UPD-05).

### Recommended Project Structure
```
src/mcx_research/
├── paths.py                  # + RATE_STATE = DATA_DIR/"rate_state.json", UPDATE_LOCK = DATA_DIR/"update.lock",
│                             #   RAW_BHAVCOPY_DIR = RAW_DIR/"mcx_bhavcopy"  (note: distinct from raw/spike/mcx_bhavcopy)
├── loaders/                  # NO sqlite3 import anywhere here
│   ├── rate_guard.py         # WR-01/02/03/06 + IN-01 fixes
│   ├── guards.py             # make_guards(state_path=RATE_STATE) moved from the spike script (script re-exports it)
│   ├── http_fetch.py         # fetch_once + manual redirect loop + allowlist + classification (moved from spike; WR-06/WR-10)
│   ├── classify.py           # looks_like_html(), feed sanity (version/entries), BOM strip
│   ├── mcx_quirks.py         # + parse_expiry(), to_int/to_float tolerant helpers; fix is_traded (IN-03)
│   ├── mcx_bhavcopy.py       # fetch_page(), parse_page(bytes)->Snapshot, (D-02) fetch_past_date()/parse_past()
│   ├── google_news.py        # build_url(query, window_days), parse_feed(bytes)->list[NewsItem]
│   └── rss_feeds.py          # parse_rbi(), parse_sebi(), parse_pib(), normalise_link(), html_to_text()
├── store/
│   ├── migrations/004_watchlist.sql  005_fetch_log.sql  006_mcx_futures.sql  007_news.sql  008_announcements.sql
│   ├── upsert.py             # WR-09 duplicate-key check
│   ├── watchlist.py          # sync_seed(), enabled_items()
│   ├── runs.py               # start_run(), finish_run(), log_fetch()
│   ├── futures.py            # save_snapshot(), stored_trade_dates(), near_month()
│   ├── news.py               # save_headlines()
│   └── announcements.py      # save_announcements(), overlap_count()
└── pipeline/
    ├── update.py             # main(), run_update(); exit codes
    ├── lock.py               # UpdateLock (msvcrt)
    └── rawstore.py           # save_gz(): temp file + os.replace, relative path returned
scripts/register_nightly_task.ps1   register_task.bat (wrapper: powershell -ExecutionPolicy Bypass -File ...)
tests/                              see Validation Architecture
```
Migration numbers follow the order the plans create them; one concern per file; the loader loads by number so any order works as long as numbers are unique (`db.load_migrations` raises on duplicates [VERIFIED: db.py:60-61]).

### Pattern 1: Additive schema (migrations 004-008)

All statements below start with `CREATE TABLE/INDEX/TRIGGER/VIEW`, which is what `tests/test_no_destructive_sql.py::test_migrations_are_additive_only` accepts. The test's regex, verbatim:

```
ADDITIVE_PREFIX = re.compile(
    r"^\s*(CREATE\s+(UNIQUE\s+)?(TABLE|INDEX|TRIGGER|VIEW)\b"
    r"|ALTER\s+TABLE\s+\S+\s+ADD\s+COLUMN\b"
    r"|INSERT\s+INTO\b)",
    re.IGNORECASE,
)
```
[VERIFIED: tests/test_no_destructive_sql.py:27-32]. The drafts below were executed in an in-memory database through `db.split_statements` and checked against this regex: 11 statements (004-006 group) and 9 statements (007-008 group), zero non-additive, and the triggers fired. Avoid `trigger` as a column name (SQL keyword; use `started_by`), avoid `OR REPLACE`/`REPLACE INTO`/`RENAME TO`/`DROP` anywhere in `src/` string literals (`DESTRUCTIVE` list at test_no_destructive_sql.py:17-25).

**004_watchlist.sql (D-06)**
```sql
CREATE TABLE watchlist_items (
    item_id    INTEGER PRIMARY KEY,
    item_key   TEXT NOT NULL UNIQUE,                       -- 'instrument:mcx_aluminium', 'search:...', 'feed:rbi_press'
    kind       TEXT NOT NULL CHECK (kind IN ('instrument', 'search', 'feed')),
    source     TEXT NOT NULL,                              -- 'mcx' | 'google_news' | 'rss'
    params     TEXT NOT NULL DEFAULT '{}',                 -- JSON: symbol | query/window_days | url/publisher
    enabled    INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    origin     TEXT NOT NULL DEFAULT 'seed',               -- seed | user (Phase 5)
    created_at TEXT NOT NULL
);
CREATE TRIGGER watchlist_items_no_delete BEFORE DELETE ON watchlist_items
BEGIN SELECT RAISE(ABORT, 'watchlist items are never deleted'); END;
CREATE TRIGGER watchlist_items_identity_fixed
BEFORE UPDATE OF item_key, kind, source, origin, created_at ON watchlist_items
WHEN NEW.item_key IS NOT OLD.item_key OR NEW.kind IS NOT OLD.kind OR NEW.source IS NOT OLD.source
  OR NEW.origin IS NOT OLD.origin OR NEW.created_at IS NOT OLD.created_at
BEGIN SELECT RAISE(ABORT, 'watchlist item identity is never rewritten'); END;
```
Guard triggers follow the Phase 1 events pattern (002_events_guards.sql). Ankesh confirmed that pattern for events; extending it to new tables is a small scope extension the planner should mention in the plan (see Open Question 6). `enabled` and `params` stay editable (Phase 5 edits them).

**005_fetch_log.sql**
```sql
CREATE TABLE fetch_runs (
    run_id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
    started_by TEXT NOT NULL DEFAULT 'cli' CHECK (started_by IN ('cli', 'scheduler', 'ui')),
    status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'ok', 'partial', 'failed')),
    pid INTEGER, note TEXT
);
CREATE TABLE fetch_log (
    log_id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES fetch_runs(run_id),
    item_id INTEGER REFERENCES watchlist_items(item_id),   -- NULL for source-level rows (e.g. watchlist sync)
    source TEXT NOT NULL,                                  -- 'mcx_bhavcopy' | 'google_news' | 'rbi_press' | ...
    label TEXT,                                            -- query text, feed URL, or snapshot date
    started_at TEXT NOT NULL, duration_ms INTEGER,
    status TEXT NOT NULL CHECK (status IN ('ok', 'empty', 'skipped', 'error', 'blocked')),
    reason TEXT,                                           -- machine code, see Pattern 5
    message TEXT,                                          -- one human sentence, no raw body
    http_status INTEGER, rows_fetched INTEGER, rows_new INTEGER, rows_changed INTEGER,
    min_date TEXT, max_date TEXT, raw_file TEXT
);
CREATE INDEX idx_fetch_log_run ON fetch_log(run_id);
CREATE INDEX idx_fetch_log_source ON fetch_log(source, started_at);
```
Finishing a run is an `UPDATE fetch_runs SET finished_at=?, status=?` (UPDATE is allowed by the static scan; only DELETE/DROP/REPLACE etc. are not). Phase 4 (UPD-04) and Phase 5 (TRK-03) read these tables, so keep column names stable.

**006_mcx_futures.sql (D-04; key and columns are the costly part)**
```sql
CREATE TABLE mcx_futures_contracts (
    trade_date  TEXT NOT NULL CHECK (trade_date  GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    symbol      TEXT NOT NULL,                              -- clean_symbol(): 'ALUMINIUM', 'ALUMINI', ...
    expiry_date TEXT NOT NULL CHECK (expiry_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    open REAL, high REAL, low REAL, close REAL, previous_close REAL,
    volume INTEGER, quantity_thousands REAL, value REAL, open_interest INTEGER,
    traded INTEGER NOT NULL CHECK (traded IN (0, 1)),       -- mcx_quirks.is_traded(row)
    instrument_name TEXT NOT NULL DEFAULT 'FUTCOM',
    raw_symbol TEXT, raw_date TEXT, raw_expiry TEXT, raw_volume_text TEXT, date_display TEXT,
    sltt TEXT, strike_price REAL, option_type TEXT,         -- remaining raw columns, kept verbatim
    first_fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (trade_date, symbol, expiry_date)
) WITHOUT ROWID;
CREATE INDEX idx_mcx_contracts_symbol ON mcx_futures_contracts(symbol, trade_date);
CREATE TRIGGER mcx_futures_contracts_no_delete BEFORE DELETE ON mcx_futures_contracts
BEGIN SELECT RAISE(ABORT, 'futures contract rows are never deleted'); END;

CREATE TABLE mcx_bhavcopy_days (                            -- one row per trade date seen (ledger; also the gap list)
    trade_date TEXT PRIMARY KEY CHECK (trade_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    status TEXT NOT NULL CHECK (status IN ('stored', 'no_data')),   -- no_data = past-date answered empty (holiday)
    source TEXT NOT NULL CHECK (source IN ('page', 'past_date', 'manual_csv')),
    futcom_rows INTEGER NOT NULL DEFAULT 0, raw_file TEXT, raw_sha256 TEXT,
    first_fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE VIEW v_mcx_near_month AS
SELECT trade_date, symbol, expiry_date, open, high, low, close, previous_close, volume, open_interest, value
FROM (
    SELECT c.*, ROW_NUMBER() OVER (PARTITION BY trade_date, symbol ORDER BY expiry_date) AS rn
    FROM mcx_futures_contracts c
    WHERE c.volume > 0 AND c.open_interest > 0 AND c.expiry_date >= c.trade_date
)
WHERE rn = 1;
```
The 17 raw columns of the capture map as: `sLTT`->`sltt`, `Date`->`raw_date` (+ ISO `trade_date`), `Symbol`->`raw_symbol` (+ clean `symbol`), `ExpiryDate`->`raw_expiry` (+ ISO `expiry_date`), `Open/High/Low/Close/PreviousClose`->same, `Volume`->`volume`, `VolumeInThousands`->`raw_volume_text` (+ parsed `quantity_thousands`), `Value`->`value`, `OpenInterest`->`open_interest`, `DateDisplay`->`date_display`, `InstrumentName`->`instrument_name`, `StrikePrice`->`strike_price`, `OptionType`->`option_type` [column list: docs/sources/mcx_bhavcopy.md "Columns" table, lines 17-35]. Executed against `tests/fixtures/mcx_bhavcopy/today_aluminium.json` (15 rows) the view returned ALUMINIUM `{'expiry_date': '2026-12-31', 'close': 297.9, 'open_interest': 4199, 'volume': 1392}` and ALUMINI `{'close': 299.5, 'open_interest': 1984, 'volume': 3519}`, equal to the near-month values in the source note ("Open 297.15, High 300.25, Low 295.00, Close 297.90 ... OpenInterest 4199"). `DELETE` on the table raised `futures contract rows are never deleted`.

`first_fetched_at` is a column DEFAULT and is deliberately NOT a `value_cols` entry for `upsert_rows`, otherwise a re-fetch would register a spurious "revision" of the timestamp.

**007_news.sql (DATA-05)**
```sql
CREATE TABLE news_headlines (
    headline_id INTEGER PRIMARY KEY,
    story_key TEXT NOT NULL UNIQUE,            -- feedparser entry.id (Google guid token); fallback: link without query string
    title TEXT NOT NULL,                       -- ' - <Outlet>' suffix stripped
    title_raw TEXT NOT NULL,
    title_key TEXT NOT NULL,                   -- normalised title|outlet, NOT unique (see Pitfall 8)
    outlet TEXT, outlet_url TEXT,              -- entry.source.title / .href
    link TEXT NOT NULL,                        -- Google opaque link, kept as given
    published_at TEXT,                         -- UTC 'YYYY-MM-DDTHH:MM:SSZ' from published_parsed (GMT)
    published_date_ist TEXT CHECK (published_date_ist IS NULL OR published_date_ist GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    first_fetched_at TEXT NOT NULL,            -- UTC; the honest "knowable from" time
    age_days_at_fetch INTEGER,                 -- first_fetched_at - published_at, whole days; NULL if no date
    first_run_id INTEGER REFERENCES fetch_runs(run_id)
);
CREATE INDEX idx_news_headlines_published ON news_headlines(published_date_ist, headline_id);
CREATE INDEX idx_news_headlines_title_key ON news_headlines(title_key);
CREATE TABLE news_headline_hits (               -- which searches found it
    headline_id INTEGER NOT NULL REFERENCES news_headlines(headline_id),
    item_id INTEGER NOT NULL REFERENCES watchlist_items(item_id),
    first_seen_at TEXT NOT NULL,
    PRIMARY KEY (headline_id, item_id)
) WITHOUT ROWID;
CREATE TRIGGER news_headlines_no_delete BEFORE DELETE ON news_headlines
BEGIN SELECT RAISE(ABORT, 'headlines are never deleted'); END;
```

**008_announcements.sql (DATA-06)**
```sql
CREATE TABLE announcements (
    announcement_id INTEGER PRIMARY KEY,
    publisher TEXT NOT NULL CHECK (publisher IN ('RBI', 'PIB', 'SEBI')),
    item_id INTEGER REFERENCES watchlist_items(item_id),   -- the feed that first delivered it
    link_key TEXT NOT NULL UNIQUE,                         -- normalised link (Pattern 4)
    link TEXT NOT NULL, title TEXT NOT NULL,
    summary_text TEXT,                                     -- HTML stripped, capped (e.g. 2000 chars); NULL for PIB
    published_raw TEXT,                                    -- the feed's own string, verbatim
    published_at TEXT,                                     -- UTC ISO; NULL when only a date (SEBI) or nothing (PIB)
    published_date TEXT CHECK (published_date IS NULL OR published_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    date_precision TEXT NOT NULL CHECK (date_precision IN ('time', 'date', 'none')),
    first_seen_at TEXT NOT NULL,                           -- PIB's only date (D: "use first_seen_at")
    first_run_id INTEGER REFERENCES fetch_runs(run_id)
);
CREATE INDEX idx_announcements_pub ON announcements(publisher, published_date);
CREATE TRIGGER announcements_no_delete BEFORE DELETE ON announcements
BEGIN SELECT RAISE(ABORT, 'announcements are never deleted'); END;
```
Executed in memory: `INSERT ... ON CONFLICT(story_key) DO NOTHING` returned rowcount 1 then 0; the hit insert returned 1, 1, 0 (second search adds a hit, repeat adds nothing).

### Pattern 2: How `upsert_rows` is used (and where it is NOT)

- **Contracts:** `upsert_rows(conn, "mcx_futures_contracts", key_cols=("trade_date","symbol","expiry_date"), value_cols=(open, high, low, close, previous_close, volume, quantity_thousands, value, open_interest, traded, instrument_name, raw_symbol, raw_date, raw_expiry, raw_volume_text, date_display, sltt, strike_price, option_type), rows, run_id=run_id)`. This is the N1 policy (newest real value wins, replaced values land in `value_revisions`) [VERIFIED: upsert.py:1-9 docstring "the newest real value replaces the stored one, and the old and new values are appended to value_revisions"]. A second run of the same snapshot reports `unchanged` for every row. Pass ISO strings, never `date` objects (`clean_value` raises `TypeError("convert dates to ISO text first")`, upsert.py:46-47). Note `upsert_rows` opens its own `BEGIN IMMEDIATE` (upsert.py:115), so it cannot be called inside an outer transaction; each source step therefore commits its data first and writes its `fetch_log` row in a second transaction (a crash between the two loses only the log line, never data).
- **Headlines and announcements: insert-only, NOT `upsert_rows`.** They have no "newer value" semantics (a headline is what it was when first seen; a feed re-sending the same link is not a revision). Use one `BEGIN IMMEDIATE` transaction per source batch with `INSERT ... ON CONFLICT(<unique key>) DO NOTHING`, read `cursor.rowcount` to count new rows, then `INSERT ... ON CONFLICT DO NOTHING` into `news_headline_hits`. First value wins (same as events); a later change of a Google title or date for the same guid is ignored. This is also what makes two overlapping runs safe even if the process lock failed: the `UNIQUE` constraint, not the application, is the last line of defence.
- **WR-09 fix (upsert.py:117-160):** before `BEGIN IMMEDIATE`, materialise `rows` into a list, build each key tuple with the same `clean_value` logic, and if any key repeats raise `ValueError` listing the first few duplicates (reproduced in the review: close 1.0 then 2.0 in one call gave `inserted 1, revised 1` and a bogus `value_revisions` row). Raise rather than silently pick one: the caller decides (bhavcopy loader treats a duplicate `(symbol, expiry)` in one snapshot as a data anomaly = source error; Phase 3 spot loader must pick one location per date before calling). Add a test with the duplicate-key batch. IN-08 (all-blank rows inserted as key-only rows) is not needed for Phase 2 inputs; leave open.

### Pattern 3: WR-01/02/03/06 and IN-01 in `RateGuard`

Facts about the current code: state path is passed in (`RateGuard.__init__(state_path, name, ...)`), `acquire()` loads state, may sleep, then saves the whole dict via temp file + `os.replace`, `record_block()` loads/modifies/saves [VERIFIED: rate_guard.py:111-154]; `make_guards(out_dir)` puts `rate_state.json` under the out-dir [VERIFIED: scripts/source_spike.py:410-418 `state = Path(out_dir) / "rate_state.json"`]. The real state file is `data/raw/spike/rate_state.json` and today holds `"mcx": {"ist_date": "2026-12-12", "count": 11, ... "last_block_reason": "404 from https://www.mcxindia.com/GetDateWiseBhavCopy"}` [VERIFIED: file read this session].

Recommendations (one mechanism each):

- **WR-01:** add `RATE_STATE = DATA_DIR / "rate_state.json"` to `paths.py`; move `make_guards` to `loaders/guards.py` with `state_path: Path = RATE_STATE`; the spike script keeps `make_guards(out_dir, ...)` as a thin wrapper that ignores out_dir for state (tests keep passing a tmp path explicitly). **Carry over the legacy file:** if `RATE_STATE` does not exist and `data/raw/spike/rate_state.json` does, copy it once before first use (otherwise the day's cap count and any cooldown reset to zero, which matters because D-01 is the next MCX request). Add a test that two different `--out-dir` values share the cap.
- **WR-02:** keep the JSON file, add a sibling `<state>.lock` file and an exclusive OS lock around load -> decide -> (clamped sleep) -> save. `msvcrt.locking(fd, LK_NBLCK, 1)` in a retry loop (own deadline, e.g. 120 s, 50 ms poll, then `GuardRefused("rate-guard state is locked by another process")`). Verified here: process A held the lock; process B got `[Errno 13] Permission denied` (BUSY); after release B acquired it; after a process hard-exited (`os._exit(1)`) the next process acquired immediately, so no stale-lock handling is needed. Every read path (`remaining_today`, `next_allowed_at`) takes the same lock. Holding the lock during the sleep is acceptable because the sleep is clamped to at most `min_interval_s` (10 s for MCX) and other processes wait on the lock with a bounded timeout; it keeps the spacing logic obviously correct. Wrap `os.replace` in a small retry on `PermissionError` (Windows refuses the swap if another process has the target open; with every reader under the lock this is only a belt-and-braces measure). Lock the sidecar file, never the state file itself, because Windows byte-range locks are mandatory and would block `json.loads` in the lock holder's peers.
- **WR-03:** `wait = min(self.min_interval_s, self.min_interval_s - (now - last))` and treat `last > now` as "requested just now" (wait = min_interval_s at most). Test with `ft.now -= 3600` between two acquires: the recorded sleep must be <= `min_interval_s`.
- **WR-06 (which failures start a cooldown):** hard block (600 s, existing): HTTP 403, HTTP 404 on the MCX host, HTML where JSON/bhavcopy was expected, bhavcopy page without the `bhavcopy-data` div. **Soft block (new, 120 s):** HTTP 429, any 5xx, connection reset/refused, TLS error, timeout, on the MCX host. Rationale: the guard exists to stop burst patterns; a reset or 429 is the early sign of the same WAF. Implement as `record_block(reason, cooldown_s=None)` (None = the guard's configured hard cooldown; callers pass `soft_cooldown_s`). Move the classification into `loaders/http_fetch.fetch_once` so the spike script and the pipeline share it; today only 403/404/HTML-for-JSON on MCX return `outcome="blocked"` and everything else is `http_error`/`timeout` with no `record_block` [VERIFIED: source_spike.py:235-242 and 365-381]. The pipeline additionally stops all further MCX requests in the same run after any non-ok MCX outcome (same as `mcx_stopped`).
- **IN-01 (cheap, same function):** make `block_cooldown_s` a required keyword (no default 0.0) so `record_block` can never be a silent no-op; the `rss` and `yahoo` guards then get an explicit small value (e.g. 300 s). Tests that build guards without it need a one-line change.

### Pattern 4: Feed and Google News handling (verified on captures)

**Classification before parsing (UPD-03).** `feedparser.parse(b'<HTML><HEAD><TITLE>Access Denied</TITLE></HEAD></HTML>')` returned `version=''`, no exception and zero entries; `feedparser.parse(real_pib_bytes).version` is `'rss20'` [VERIFIED: executed this session; also `bozo` was False for the HTML page]. So an error page is invisible to feedparser. Required checks, in order: HTTP status 200; body non-empty; after stripping a UTF-8 BOM and whitespace, body does not start with `<!doctype html` or `<html` (case-insensitive) and Content-Type does not contain `html`; `parsed.version` is non-empty (`rss*`/`atom*`); entries > 0 (zero entries on a source that never legitimately has zero = `status='empty'`, which makes the run `partial`). Outcome reason codes: `http_<status>`, `html_instead_of_feed`, `html_instead_of_json`, `no_bhavcopy_div`, `empty_body`, `not_a_feed`, `zero_entries`, `timeout`, `connection_error`, `guard_refused`, `guard_cooldown`, `parse_error`, `validation_failed`, `no_network`.

**WR-10 redirects.** Use `allow_redirects=False`; on 301/302/303/307/308 take `Location`, resolve it against the current URL, re-run `check_rss_url` (https, host in `RSS_ALLOWED_HOSTS`, no userinfo [VERIFIED: source_spike.py:66 and 602-604]) and follow at most 3 hops. The PIB URL without `&reg=3` redirects twice before landing on a Hindi feed (docs/sources/pib_rss.md "Why `&reg=3` is in the URL"), so 3 hops must be allowed, and the first-title-is-English check stays. A disallowed hop = `reason='disallowed_redirect'`, body not parsed. Same loop serves Google News (single allowed host `news.google.com`) and the MCX fetches (host must stay `www.mcxindia.com`; a redirect elsewhere is a block).

**Feed date rules (executed on the fixtures):**
- RBI `published` = `Fri, 11 Dec 2026 19:10:00`, `published_parsed` is None. `email.utils.parsedate_to_datetime` returned a naive `2026-12-11 19:10:00`; attach `Asia/Kolkata` (assumption recorded in the note: "That the feed uses Indian time is an assumption"), convert to UTC for `published_at`, keep `published_raw`, `date_precision='time'`.
- SEBI `11 Dec, 2026 +0530`: `datetime.strptime(s, "%d %b, %Y %z")` returned `2026-12-11 00:00:00+05:30`. Store `published_date='2026-12-11'`, `published_at=NULL` (do not manufacture a midnight time), `date_precision='date'`.
- PIB: no date fields, no id, no description. `published_*` NULL, `date_precision='none'`, `first_seen_at` is the date.
- Google News: `published_parsed` is a GMT struct_time for all 282 captured entries; convert to UTC ISO and `published_date_ist` via `ZoneInfo("Asia/Kolkata")` (18:31 GMT on 11 Dec is already 12 Dec in India, docs/sources/google_news.md "Units").
- Strip RBI summary HTML with a ~15-line `html.parser.HTMLParser` subclass + `html.unescape` + whitespace collapse + cap (feedparser already sanitises the HTML; this converts the `<table>` markup of 1,596 to 2,201 chars into text). Do not add BeautifulSoup.

**Link normalisation for `announcements.link_key`:** lower-case scheme+host, force `https`, drop a leading `www.`, drop fragment, keep path and query (RBI ids live in the query: `...NotificationUser.aspx?Id=13785&Mode=0`; PIB in `PRID=`). RBI returns `http://www.rbi.org.in/...` links while the feed URL is `https://rbi.org.in/...`, and PIB items use `pib.gov.in` without `www`; normalising prevents a scheme or host flip from creating duplicates later. Keep the original in `link`.

**Google News story identity (verified, contradicts the note).** Across the three raw captures in `data/raw/spike/gnews/` (82 + 100 + 100 entries): `entry.id` equals the token in `entry.link` between `/articles/` and `?oc=5`; unique ids per feed 82/100/100; **pairwise overlap of ids between queries was 6, 0 and 18; union 258** [VERIFIED: ran feedparser over the three files this session]. So the same story from two searches carries the same `id`, which is exactly the success-criterion-4 case. `docs/sources/google_news.md` line 38 says the link "differs between queries (research, not re-observed)": this capture does not show that. Use `story_key = entry.id`; fallback if `id` is missing: link with the query string removed. Do NOT also merge on normalised title+outlet: one query contained "aluminium futures rise on fresh bets positive spot trend" from Rediff Moneywiz twice with different ids and different dates (Tue, 06 Oct 2026 and Fri, 11 Sep 2026), which are two real items; `title_key` is stored (indexed, not unique) so Phase 8 can group or hide lookalikes. All 282 captured titles end with ` - <source.title>`; strip exactly that suffix when it matches.

**Search strings (live probe, 4 requests, 9 s apart, HTTP 200 each, 2026-12-12).** `when:7d` inside `q=` restricts results by age:

| Query (`q=`) | Entries | Oldest entry |
|---|---|---|
| `MCX aluminium when:7d` | 15 | 5.9 days |
| `aluminium price India when:7d` | 61 | 6.0 days |
| `India metal import duty policy when:7d` | 41 | 6.8 days |
| `RBI monetary policy when:7d` | 100 (the cap) | 6.9 days |

Pairwise shared ids 6 / 0 / 0 / 1 / 0 / 0. Without `when:` the earlier captures reached back to 2015 and mixed years (docs/sources/google_news.md quirks). Recommended seed searches (D-06 TOML entries, `window_days = 7` as a parameter, `when:{n}d` appended by the loader): (1) `MCX aluminium`, (2) `aluminium price India`, (3) `India aluminium import duty`, (4) `India metal import duty policy` (Indian metal policy), (5) `RBI monetary policy` (RBI). Seven days (not 2) gives a week of tolerance if the PC was off; if a result count equals 100, log `message="at result cap; items may be missed"` (the RBI search hit it). Results are not date-ordered (monotonic check False in every feed), so never assume "newest first". `age_days_at_fetch` plus `when:7d` means the first night stores at most about 7 days of back-news and every later night only genuinely new items; still store anything the feed returns (cheap, unrecoverable), and let Phase 8 filter on `age_days_at_fetch` for point-in-time counts.

**Window-scroll finding (affects DATA-06 expectations).** The RBI press-release capture held 10 items all dated 2026-12-11 between 17:00:00 and 19:10:00 and was taken at ~17:15 IST on 12 Dec (11:45 UTC): everything published earlier on the 11th had already left the 10-item window [VERIFIED: docs/sources/rbi_rss.md "Earliest date" + manifest times]. SEBI keeps 30 items over 4 days; PIB 20 items from all ministries. A once-a-day run therefore cannot be complete for RBI press releases or PIB on busy days. Mitigations that fit the stack: (a) record an overlap check per feed: if the new fetch contains items but none of its links were already stored (and the feed has stored rows), write `message="no overlap with stored items; items may have been missed"` in `fetch_log` (status stays `ok`); (b) optional extra feed runs during the day (Open Question 2). The extra runs are cheap because the bhavcopy step skips itself (Pattern 6) and every other write is idempotent.

### Pattern 5: Pipeline skeleton (isolation, fetch log, exit codes)

```python
# pipeline/update.py (shape only; names are proposals)
EXIT_OK, EXIT_PARTIAL, EXIT_FAILED, EXIT_LOCKED = 0, 1, 2, 3

def main(argv=None) -> int:
    configure_logging()                       # "%(asctime)s %(levelname)s %(message)s" to stdout; update.bat appends it
    try:
        with UpdateLock(UPDATE_LOCK) as got:  # LK_NBLCK, no waiting
            if not got:
                log.warning("another update is already running; exiting"); return EXIT_LOCKED
            return run_update()
    except Exception:
        log.exception("update crashed"); return EXIT_FAILED

def run_update(...):
    conn = connect()                          # runs migrations
    run_id = start_run(conn, started_by=...)
    results = []
    for step in steps(conn):                  # watchlist sync, bhavcopy, feeds, news
        t0 = monotonic()
        try:
            results.append(step.run())        # returns StepResult(status, reason, message, counts...)
        except GuardRefused as e:   results.append(StepResult("blocked", "guard_refused", str(e)))
        except Exception as e:      results.append(StepResult("error", classify(e), f"{type(e).__name__}: {e}"[:300]))
        log_fetch(conn, run_id, step, results[-1], duration=monotonic()-t0)   # own transaction
    status = "failed" if all(r.bad for r in results) else "partial" if any(r.bad for r in results) else "ok"
    finish_run(conn, run_id, status)
    return {"ok": EXIT_OK, "partial": EXIT_PARTIAL, "failed": EXIT_FAILED}[status]
```
Rules: catch `Exception` per source, never `BaseException`; always `finish_run` in a `finally`; `bad` = status in (`error`, `blocked`, `empty`); `skipped` (e.g. "bhavcopy fetched 3 h ago", "source disabled") is not bad. Run MCX first because its data cannot be recovered and the PC may sleep mid-run; its failure cannot affect the others because every step is isolated. Never call `input()`; never call `uv`; all external calls have `timeout=` (connect 10 s, read 30-60 s; bhavcopy page 7 MB needs the longer read timeout). Keep the 20 MB `max_bytes` cap from `fetch_once`. Log lines must not contain raw response bodies; titles are untrusted text, so strip CR/LF before logging.

**Exit codes for Task Scheduler** (`update.bat` already ends with `exit /b %errorlevel%`, update.bat:12): 0 all ok, 1 partial (some source failed), 2 everything failed or crashed, 3 skipped because another run holds the lock. Task Scheduler's "Last Run Result" then shows something useful.

**Network wait.** `StartWhenAvailable` fires the task right after wake/boot, often before Wi-Fi is back, and every source would fail with a connection error for the day. Before step 4, `wait_for_network(deadline=300 s)`: try `socket.create_connection(("news.google.com", 443), timeout=5)` every 15 s (a TCP connect to a neutral host; no MCX contact, no HTTP request). Also set `-RunOnlyIfNetworkAvailable` in the task. If still offline after the deadline: log and exit 2 without writing partial garbage.

### Pattern 6: MCX bhavcopy loader, validation gate, raw archive, catch-up

**Fetch (today's snapshot).** Reuse the proven spike path: `mcxdata.session.get_session()` (one warm-up GET, counted via `guard.acquire()` first, as `Runner.mcx_session` does at source_spike.py:340-353), then `GET https://www.mcxindia.com/market-data/bhavcopy` with `MCX_BHAV_HEADERS`, `expect=html`, 7.1 MB. 2 MCX requests, the 10 s spacing makes it about 25 s. The page contains `<div id="bhavcopy-data" style="display:none;">...</div>` and `<input type="hidden" id="hdnUCDate" value="11/12/2026" />` [VERIFIED: read from the saved capture `data/raw/spike/mcx_bhavcopy/mcx-bhavcopy_20261212T114753_42f953.html`], and the spike regex `<div[^>]+id=["']bhavcopy-data["'][^>]*>(.*?)</div>` extracts the rows (source_spike.py:53).

**Save raw first, then parse (D-05).** Write `data/raw/mcx_bhavcopy/YYYY-MM/bhavcopy_page_<UTC yyyymmddTHHMMSS>_<6 hex>.html.gz` through a temp file and `os.replace`, before any parsing, so a parser bug never loses the day. Compression measured on the real capture: 7,112,893 bytes -> 298,118 bytes at level 6 in 0.02 s, i.e. about 0.3 MB per day (about 110 MB per year), better than the "about 1 MB a day" assumed in D-05 [VERIFIED: gzip.compress on the saved capture]. Store the path relative to `data/raw` (POSIX separators) in `mcx_bhavcopy_days.raw_file` with `raw_sha256` of the compressed bytes. Name files from generated values only, never from anything in the response (path-traversal safe by construction). `data/raw/mcx_bhavcopy/` is distinct from the spike's `data/raw/spike/mcx_bhavcopy/` and is already git-ignored by `data/raw/*`.

**Parse + validation gate (before any DB write).**
1. Extract the div text; `json.loads`; must be a non-empty list of dicts.
2. Keep rows where `InstrumentName.strip() == "FUTCOM"` (capture: 17,815 rows of which FUTCOM 161, OPTFUT 16,914, OPTIDX 734, FUTIDX 6 [VERIFIED: counted from the saved JSON]). Floor check: FUTCOM rows >= 50 (an ASSUMED sanity threshold; a truncated page is the failure being caught).
3. All FUTCOM `Date` values identical; parse with `mcx_quirks.parse_bhavcopy_date` (`%m/%d/%Y`); **cross-check against `hdnUCDate` parsed `%d/%m/%Y`**; they must be the same date (capture: `Date '12/11/2026'` vs `hdnUCDate '11/12/2026'` = 2026-12-11 both ways). A mismatch means a format change or an ambiguous-date bug: fail the source (`reason='validation_failed'`, message names both strings) and store nothing. Also require trade_date <= today IST and within the last 10 days.
4. `(symbol, expiry)` unique within the snapshot (capture: 161 of 161 unique); a duplicate = anomaly = fail (this is the same condition the WR-09 check would raise).
5. Required columns present (parse by name, never by position, per PITFALLS table row "Parse by column name not position; assert expected columns, fail loudly"); `Volume` and `OpenInterest` may arrive as text, so use tolerant converters (strip commas, spaces; blank -> None) and fix `mcx_quirks.is_traded` (`float(row["Volume"]) > 0` raises on `""`, `"-"`, `"1,234"` [VERIFIED: mcx_quirks.py:69-71]; IN-03).
6. Expiry `31DEC2026` -> ISO via `strptime(..., "%d%b%Y")` (returned `2026-12-31` here; Python's `strptime` does not read the Windows locale for `%b` unless the program calls `setlocale`, which this code base does not; an explicit month map is a harmless hardening).
7. Warn (do not fail) if no ALUMINIUM row exists (DATA-03 would silently have a hole).
Only then `upsert_rows` (Pattern 2), then insert the ledger row `mcx_bhavcopy_days(trade_date, 'stored', 'page', futcom_rows, raw_file, raw_sha256)` with `ON CONFLICT(trade_date) DO NOTHING`.

**When to hit MCX at all (protects the 12/day cap and the block risk).** Skip the page fetch (`status='skipped'`, `reason='recent_snapshot'`) if a ledger row with `source='page'` was first fetched less than 18 hours ago, so extra Task Scheduler triggers cost nothing. A fetch that returns an already stored trade date is a success but does NOT count as "got today's snapshot" (MCX may not have published yet; a later trigger should retry); cap such no-new-date page fetches at 2 per IST day. Rationale: the cap is 12 requests per IST day (docs/sources/README.md "MCX request etiquette"), a page fetch is 2, a run with catch-up is at most 1 + 1 + k.

**Possible-gap logging.** After a successful snapshot for date S with previous stored date P, write one `fetch_log` message listing weekdays strictly between P and S (`"possible missed trading days (weekday holidays included): 2026-12-14, ..."`). There is no trading-day calendar until Phase 3, so this over-reports holidays; label it as such. This satisfies D-02's "a missed night is logged as a gap" for the retry-failed branch.

**Near-month rule caveat (evidence in the capture).** Six FUTCOM rows had `Volume == 0` but `OpenInterest > 0` (e.g. LEAD 29JAN2027 volume 0, OI 14; NICKEL 17FEB2027; CARDAMOM 31MAR2027 [VERIFIED: computed from the saved JSON]). The agreed rule (`volume > 0 AND open_interest > 0`, from the source note) would, on a day when the true near contract does not trade but has OI, jump to the next expiry and look like a roll. That is harmless for ALUMINIUM today (the near month traded 1,392 lots) but is the documented "roll as first row" hazard in PITFALLS.md ("verify no return outlier on first/last days of expiry months"). The view keeps the agreed rule; add a test on a synthetic zero-volume near month and show `expiry_date` next to every near-month value so Phase 6 can see rolls.

**D-02 conditional catch-up (only if the D-01 retry works).**
- Candidates = weekdays in the last 30 IST days, excluding today, minus dates already in `mcx_bhavcopy_days` (any status). Order oldest-missing or newest-missing first (planner's choice; newest-first fills the dates nearest the data you have, oldest-first drains the window deterministically; recommend newest-first so the most useful recent gaps close first).
- Budget per run: `k = min(catchup_max_per_run (4), guard.remaining_today() - 2)` (reserve 2 for a later page fetch or a manual probe). The session warm-up is shared with the page fetch in the same run, so a run costs `1 (warm-up) + 1 (page) + k`.
- Each past request goes through the same `fetch_once` + guard; a valid envelope with zero rows = `no_data` ledger row (holiday) so it is never retried; a 403/404/HTML = hard block and the loop stops; 429/5xx/timeout = soft block and the loop stops.
- The parser for the past-date envelope cannot be written until the D-01 response is seen; add `tests/fixtures/mcx_bhavcopy/past_date.json` from that response (tests/fixtures/README.md "Not created" explains it is absent today).
- If the retry failed: build none of this; the page loader's gap message and the manual CSV import from `docs/PLAN.md` remain the fallback (the CSV import itself is not scheduled in any phase; flag it if Ankesh wants it built).

### Pattern 7: D-01 retry mechanics (first task)

1. Gate: assert IST date >= 2026-12-13 (`datetime.now(ZoneInfo("Asia/Kolkata")).date() >= date(2026,12,13)`) and abort with a clear message otherwise. At 00:00 IST the per-day count in `data/raw/spike/rate_state.json` rolls (rate_guard `_ist_date`, test_rate_guard `test_ist_day_rollover`), and the recorded 600 s cooldown (`blocked_until` 1797076748) has long expired. Today's state: `count: 11` of 12.
2. Command (unchanged from the note): `uv run python -X utf8 scripts/source_spike.py mcx-bhavcopy-past --date 2019-03-01 --date-format dd/mm/yyyy` (endpoint default is already `/market-data/bhavcopy/GetDateWiseBhavCopy`, source_spike.py:68 and 693). One warm-up + one request, nothing else, no loop, no second attempt the same day.
3. Do this before any D-07 code change so the request goes through the unmodified, known-good guard and the state file stays where the retry expects it.
4. Read the result from the new manifest entry and the saved raw file (`data/raw/spike/mcx_bhavcopy/mcx-bhavcopy-past_*.json`). Interpretation table:
   - HTTP 200, JSON with rows: WORKS. Record: envelope shape (`_json_data_rows` handles `{"Data":[...]}` and `{"Data":{"Data":[...]}}`), the distinct `Date` values in the rows (the `Date` column is MM/DD/YYYY, so `03/01/2019` means 1 March and `01/03/2019` means 3 January: this reveals which way the server read `fromDate`, because 2019-03-01 is ambiguous as dd/mm vs mm/dd), whether it returned one date or a range, row counts per instrument, and depth reached (2019-03-01 shows at least ~7.8 years).
   - HTTP 200, valid envelope, zero rows: AMBIGUOUS (wrong date format vs no data that day); the day is a trading Friday, so lean "format"; per D-01 no second attempt that day, per D-02 treat as FAILS unless Ankesh decides otherwise. See Open Question 1.
   - 404/403 or HTML: blocked (guard records the 600 s cooldown); FAILS.
5. Write the outcome into `docs/sources/mcx_bhavcopy.md` (replace the "Next step ... (not given yet)" bullet; keep the framing line), update `docs/sources/README.md` "Open items", and mark `01-UAT.md` item 2 `result:` with the date and outcome. Save a trimmed response as `tests/fixtures/mcx_bhavcopy/past_date.json` and a README entry if rows came back.
6. Note for the human-run label: this is a live request to MCX; it is the only live MCX request authorised in this phase before the nightly loader exists. Executors must not repeat it.

### Pattern 8: Task Scheduler registration (UPD-02)

Recommendation: a one-time script `scripts/register_nightly_task.ps1` (wrapper `register_task.bat` that runs `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register_nightly_task.ps1`) that Ankesh runs once; Claude never handles a password.

```powershell
param([string[]]$Times = @('08:00'), [string]$TaskName = 'MCX Research nightly update', [switch]$Remove)
$ErrorActionPreference = 'Stop'
if ($Remove) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false; return }
$root = Split-Path -Parent $PSScriptRoot
$bat  = Join-Path $root 'update.bat'
if (-not (Test-Path $bat)) { throw "update.bat not found at $bat" }
$user = "$env:USERDOMAIN\$env:USERNAME"
$action   = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c `"$bat`"" -WorkingDirectory $root
$triggers = @($Times | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ })
$triggers += New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Settings $settings `
    -Principal $principal -Description 'MCX research update. Research tool for personal use, not investment advice.' -Force | Out-Null
Get-ScheduledTask -TaskName $TaskName | Get-ScheduledTaskInfo | Format-List TaskName, LastRunTime, LastTaskResult, NextRunTime
```
What was verified: Windows PowerShell 5.1.26100.10248 with module `ScheduledTasks` is present [VERIFIED: ran `$PSVersionTable` and `Get-Command Register-ScheduledTask`]; the PC time zone is `India Standard Time` (UTC+05:30), so a trigger at `08:00` is 08:00 IST [VERIFIED: `Get-TimeZone`]; a settings object built with exactly these switches reads back `StartWhenAvailable: True`, `DisallowStartIfOnBatteries: False`, `StopIfGoingOnBatteries: False`, `RunOnlyIfNetworkAvailable: True`, `MultipleInstances: IgnoreNew`, `ExecutionTimeLimit: PT1H`, and the principal reads `LogonType: Interactive`, `RunLevel: Limited` (built with `New-ScheduledTask` in memory; nothing was registered). Microsoft's description of the key switch: "-StartWhenAvailable: Indicates that Task Scheduler can start the task at any time after its scheduled time has passed." [CITED: learn.microsoft.com/powershell/module/scheduledtasks/new-scheduledtasksettingsset]. The PC has a battery (`Win32_Battery` count 1), and by default tasks do not start on battery, hence the two battery switches.

Decisions embedded and their reasoning:
- **Principal = current user, Interactive, no stored password.** The task runs while Ankesh is logged on (locked screen counts), and `StartWhenAvailable` + the `AtLogOn` trigger catch up the first time he signs in after a missed start. This meets "runs every night without the app open and catches up after a missed start". "Run whether user is logged on or not" needs either a stored password or S4U; Microsoft's logon-type reference says an S4U logon stores no password and gives the task no network access or encrypted-file access [CITED: learn.microsoft.com/windows/win32/taskschd/principal-logontype, via search summary]. Whether that restriction blocks plain HTTPS to the internet was NOT tested here, so S4U is offered only as an optional follow-up after a manual test (`[ASSUMED]`, A3).
- **Run time 08:00 IST.** Before the MCX 09:00 open, after any overnight publication, and the note says the page holds the previous session's snapshot through the next day. Whether the page already shows the previous evening's session at 08:00 is not observed (A1): the per-run `fetch_log` row stores the snapshot date, so the first mornings settle it; if 08:00 returns the stale date, move the trigger later with the same script (`-Times`).
- **`AtLogOn` trigger** (optional but recommended): covers a laptop that was off at 08:00 and whose first start is a logon. Extra runs are harmless (18 h bhavcopy gate, idempotent writes, `IgnoreNew`, run lock).
- **No `WakeToRun`**: waking a laptop overnight is intrusive; `StartWhenAvailable` handles it.
- **Registration without admin** is expected to work for a task owned by the current user at limited run level (A4, ASSUMED; the planner's human-verify step confirms it by running the script and `Start-ScheduledTask`).
- `schtasks /create` was rejected for the missing flags (see Alternatives). CONTEXT.md's phrase "(`schtasks`)" is satisfied in spirit: a one-time script Ankesh runs.
- A static test cannot prove scheduling works, but can prove the script contains the required switches and no credential parameter (`-Password`, `-Credential`) and that it parses (`[System.Management.Automation.Language.Parser]::ParseFile`; parse of a snippet returned 0 errors here).

The human-verify checkpoint (end-of-phase, `human_verify_mode: end-of-phase` in config.json): run the registration script, run `Start-ScheduledTask -TaskName ...` once, confirm `Get-ScheduledTaskInfo` shows `LastTaskResult` 0 or 1 and a new `fetch_runs` row; next morning confirm a scheduler-started row exists with `started_by='scheduler'` (see Open Question 5 on how the process knows).

### Pattern 9: Watchlist seed sync (D-06)

- TOML shape (extends the existing `[instruments.*]` tables, which `load_watchlist` already returns as a dict):
```toml
[searches.mcx_aluminium]   query = "MCX aluminium"           window_days = 7  enabled = true
[searches.aluminium_price_india]  query = "aluminium price India"   window_days = 7  enabled = true
[searches.aluminium_import_duty]  query = "India aluminium import duty"  window_days = 7  enabled = true
[searches.india_metal_policy]     query = "India metal import duty policy"  window_days = 7  enabled = true
[searches.rbi_policy]             query = "RBI monetary policy"   window_days = 7  enabled = true
[feeds.rbi_press]         publisher = "RBI"  url = "https://rbi.org.in/pressreleases_rss.xml"  enabled = true
[feeds.rbi_notifications] publisher = "RBI"  url = "https://rbi.org.in/notifications_rss.xml" enabled = true
[feeds.sebi]              publisher = "SEBI" url = "https://www.sebi.gov.in/sebirss.xml"       enabled = true
[feeds.pib_press]         publisher = "PIB"  url = "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3" enabled = true
```
- `sync_seed(conn, watchlist_dict)`: one `BEGIN IMMEDIATE`; for each entry compute `item_key = f"{kind}:{name}"`, `params = json.dumps({...}, sort_keys=True, ensure_ascii=False)` and `INSERT INTO watchlist_items(...) VALUES(...) ON CONFLICT(item_key) DO NOTHING`. Existing rows are never touched (so `enabled` flips and edited params survive); a name removed from the TOML stays in the DB (no delete path; the trigger forbids it). Changing a search's `query` in the TOML after first sync does nothing (DB wins): document it in the TOML header and cover it with a test. The existing disabled MCX metals (copper, zinc, lead, nickel) are inserted as `enabled=0` items.
- MCX bhavcopy step runs iff at least one enabled `instrument` item has `source='mcx'` (mcx_aluminium today). It still stores ALL FUTCOM rows (D-04); the item only switches the source on.
- A malformed or missing `watchlist.toml` must not stop the run: log a `fetch_log` row (`source='watchlist_seed'`, `status='error'`) and continue with whatever is in the DB.
- Phase 5 will edit `enabled`/`params`; keep `store/watchlist.py` the only writer.

### Pattern 10: update.bat and logging (IN-05)

Keep `update.bat` as is (venv python, `-X utf8`, `>> logs\update.log 2>&1`, `exit /b %errorlevel%`, update.bat:11-12). Overlap protection lives in Python (`UpdateLock`), not in the batch file (the `2>nul (>lock ( ... ))` batch idiom leaves a stale lock after a kill and cannot tell the UI-started run apart). Timestamps: the Python logger prints `YYYY-MM-DD HH:MM:SS` on every line and a header/footer line per run (`run_id`, trigger, exit code), so one file holds readable history; uncaught exceptions are routed through `logging.exception`. The batch redirection and the Python logger write to the same stream, so there is exactly one writer of the file. A ~1 MB/month log does not need rotation; add a size note, not a rotating handler (multi-process rotation is unreliable on Windows).

### Anti-Patterns to Avoid
- **Parsing before saving** the bhavcopy page (a parse bug then loses the day). Save gz first.
- **Trusting feedparser to flag HTML.** It does not (verified).
- **`INSERT OR REPLACE` / `REPLACE INTO`** anywhere in `src/` (static scan fails, and it would defeat the delete guards).
- **Merging headlines on title+outlet.** Different dates, different items (verified counter-example).
- **Counting an HTTP 200 with zero rows as success** without recording `empty`.
- **Calling `upsert_rows` inside an outer transaction** (it begins its own).
- **Importing `sqlite3` in `loaders/` or `pipeline/`** (`test_sql_only_in_store` fails on `import sqlite3` anywhere under `src/` outside `db.py`/`store/`, including `TYPE_CHECKING` imports [VERIFIED: test_no_destructive_sql.py:126-149 walks every `ast.Import`/`ImportFrom`]). Annotate connections with a type exported from `db.py` (`Connection = sqlite3.Connection`).
- **A second request to MCX after a block** in the same run or day.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| RSS/Atom parsing, BOM, entity decoding | Regex/XML parsing | `feedparser` 6.0.14 | Already handles BOM and malformed XML (tested on all four real feed fixtures: bozo False, entries parsed) |
| RFC-822 dates without zone | Custom splitting | `email.utils.parsedate_to_datetime` | Returned naive `2026-12-11 19:10:00` for the RBI string; GNews `GMT` string gave UTC-aware |
| SEBI `11 Dec, 2026 +0530` | Regex | `datetime.strptime(s, "%d %b, %Y %z")` | Verified to `2026-12-11 00:00:00+05:30` |
| Cross-process locks | Lock files with PIDs and staleness timers | `msvcrt.locking(LK_NBLCK)` on a sidecar file | OS frees it on crash (verified) |
| De-dup of headlines/announcements | "SELECT then INSERT" checks | `UNIQUE` + `ON CONFLICT DO NOTHING` inside `BEGIN IMMEDIATE` | Correct under concurrency by construction |
| Price/contract upserts | New update helper | `store.upsert.upsert_rows` (+ WR-09 fix) | N1 policy and revision trail already tested |
| HTML to text | BeautifulSoup/lxml (new dependency) | `html.parser.HTMLParser` + `html.unescape` | RBI summaries are a simple table; no new package |
| Scheduling | A service, APScheduler, or a `while True: sleep` | Windows Task Scheduler via `Register-ScheduledTask` | UPD-02 requires it to run without the app |
| Gzip raw archive | Custom container | stdlib `gzip` + `hashlib.sha256` | 0.02 s and 298 KB per day measured |
| Retry/backoff libraries | tenacity | None: the project rule is "never loop retries against MCX"; other sources just skip until the next run | Matches D-01/D-02 and the guard design |

**Key insight:** every hard problem here (concurrency, dedupe, atomic replace, scheduling) has an OS or SQLite primitive that is correct by construction; hand-written "check then write" logic is where the duplicate and lost-update bugs come from.

## Runtime State Inventory (partial: only the guard relocation is a migration)

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | `data/mcx_research.db` at `user_version=3` with 45 events [VERIFIED: 01-VERIFICATION.md line 92]; migrations 004-008 apply on first pipeline `connect()` | Additive migrations only; no data change |
| Live service config | Nothing registered anywhere yet (no matching Task Scheduler task found by name filter `mcx\|update`) [VERIFIED: Get-ScheduledTask] | The registration script creates it |
| OS-registered state | None for this project today | Script adds one task; `-Remove` switch removes it |
| Secrets/env vars | None. No keys, no passwords (principal is Interactive) | None |
| Build artifacts | Rate-guard state currently at `data/raw/spike/rate_state.json` (mcx count 11 on 2026-12-12) | WR-01: relocate to `data/rate_state.json`, copy the legacy file once if the new one is absent, keep the spike script working |

## Common Pitfalls

### Pitfall 1: HTML error page parsed as an empty feed (UPD-03 silent failure)
**What goes wrong:** An Akamai/WAF "Access Denied" HTML page with HTTP 200 is handed to feedparser; it returns 0 entries, `bozo` False; the run reports "ok, 0 new".
**Why:** feedparser is lenient. Verified: `version=''`, no exception.
**Avoid:** classify before parsing (Pattern 4) and treat zero entries as `empty` = bad.
**Warning signs:** `rows_fetched=0` with `status='ok'`; Content-Type contains `html`.

### Pitfall 2: Guard state relocation resets the MCX cap
**What goes wrong:** WR-01 moves `rate_state.json`; the new file starts at count 0 while MCX still counts today's 11 requests; the first nightly run then makes 12+ requests in one IST day and risks a block.
**Avoid:** one-time copy of the legacy file; test it. Order the D-01 retry before the move.

### Pitfall 3: Windows byte-range locks are mandatory
**What goes wrong:** locking the state file itself blocks the holder's own peers from reading JSON; or a lock held across a long network call blocks everyone.
**Avoid:** lock a sidecar `.lock` file; hold it only across load/decide/(clamped sleep)/save; wrap `os.replace` in a short `PermissionError` retry; unlock with the same file position (`os.lseek(fd,0,0)` then `LK_UNLCK`). Tested: `LK_NBLCK` raises `OSError` errno 13 when held.

### Pitfall 4: Laptop battery and sleep silently skip the nightly run
**What goes wrong:** default task settings do not start on battery and do not catch up after sleep.
**Avoid:** `-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable` plus `AtLogOn` and the in-process network wait (verified settings readback).

### Pitfall 5: StartWhenAvailable fires before the network is up
**What goes wrong:** the catch-up run starts at wake, every source fails with a connection error, and nothing retries until tomorrow.
**Avoid:** `-RunOnlyIfNetworkAvailable` and `wait_for_network()` (up to 5 min).

### Pitfall 6: Snapshot date confusion (MM/DD vs DD/MM)
**What goes wrong:** rows say `12/11/2026` (month first) and the page says `11/12/2026` (day first); a parser using the wrong format silently stores the wrong date for any day <= 12.
**Avoid:** parse rows with `%m/%d/%Y`, parse `hdnUCDate` with `%d/%m/%Y`, require equality, fail loudly. The D-01 response `Date` column must be interpreted the same way.

### Pitfall 7: Re-fetching the same snapshot looks like success
**What goes wrong:** a 08:00 run finds MCX has not yet published the new day, stores nothing new, and the 18 h skip rule blocks the retry; the day is lost.
**Avoid:** only a *new* trade date starts the 18 h clock (Pattern 6); cap no-new-date fetches at 2 per IST day.

### Pitfall 8: Over-merging headlines
Same outlet + same title can be two items (verified: 6 Oct and 11 Sep 2026). Key on the Google `id`; keep `title_key` non-unique.

### Pitfall 9: Feeds scroll items out between runs (RBI 10, SEBI 30, PIB 20 items)
Documented and measured above. Mitigate with the overlap warning and optional extra daytime runs; do not claim completeness in any page ("archive of what the feeds showed").

### Pitfall 10: Near-month jumps on a zero-volume day
See Pattern 6 caveat; expose `expiry_date` and test it.

### Pitfall 11: `trigger` and other SQL keywords as column names
`trigger` is an SQL keyword; use `started_by`. Run every new migration through the existing test module (`tests/test_db_migrations.py`) and the additive-only test.

### Pitfall 12: FTS5 migration would fail the existing static test
`CREATE VIRTUAL TABLE ... USING fts5` does not match `ADDITIVE_PREFIX` (the pattern requires `CREATE (UNIQUE )?(TABLE|INDEX|TRIGGER|VIEW)` directly) so `test_migrations_are_additive_only` would flag it unless the test is changed, and WR-07 (that test's own weakness) is explicitly deferred. FTS5 itself works here (`create virtual table t using fts5(a)` succeeded on SQLite 3.50.4). **Recommendation: defer FTS5 to Phase 8** (NEWS-01 is the only consumer; the index is built from `news_headlines` by a rebuild, so no history is lost by waiting).

### Pitfall 13: Log injection and encoding
Titles/messages come from the network. Strip `\r\n` before logging; Windows console needs `-X utf8` (already in update.bat) for en dashes in RBI titles.

### Pitfall 14: The 7 MB MCX page needs a longer timeout; the 20 MB cap stays
`fetch_once` defaults to `timeout=30, max_bytes=20_000_000` (source_spike.py:160-174). Keep both; a truncated body must be `oversized`, never parsed.

## Code Examples

### Cross-process OS lock (verified behaviour; shape for `pipeline/lock.py` and the guard)
```python
# Source: msvcrt behaviour verified in this session (BUSY -> OSError errno 13; released on crash)
import msvcrt, os, time
class FileLock:
    def __init__(self, path, wait_s=0.0): self.path, self.wait_s, self.fd = path, wait_s, None
    def acquire(self) -> bool:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT)
        deadline = time.monotonic() + self.wait_s
        while True:
            try:
                os.lseek(fd, 0, os.SEEK_SET); msvcrt.locking(fd, msvcrt.LK_NBLCK, 1); self.fd = fd; return True
            except OSError:
                if time.monotonic() >= deadline: os.close(fd); return False
                time.sleep(0.05)
    def release(self):
        if self.fd is not None:
            os.lseek(self.fd, 0, os.SEEK_SET); msvcrt.locking(self.fd, msvcrt.LK_UNLCK, 1); os.close(self.fd); self.fd = None
```

### Feed classification (the HTML-page case)
```python
# Source: feedparser behaviour verified in this session
def classify_feed(body: bytes, content_type: str):
    head = body.lstrip(b"\xef\xbb\xbf \t\r\n")[:15].lower()
    if not body: return "empty_body"
    if "html" in content_type.lower() or head.startswith((b"<!doctype", b"<html")): return "html_instead_of_feed"
    parsed = feedparser.parse(body)
    if not parsed.get("version"): return "not_a_feed"
    if not parsed.entries: return "zero_entries"
    return None
```

### Headline insert (first value wins, hits accumulate)
```python
# Source: SQLite ON CONFLICT semantics, rowcounts verified in this session (1,0 / 1,1,0)
def save_headlines(conn, items, *, item_id, run_id, fetched_at):
    new = 0
    conn.execute("BEGIN IMMEDIATE")
    try:
        for it in items:
            cur = conn.execute(
                "INSERT INTO news_headlines(story_key,title,title_raw,title_key,outlet,outlet_url,link,"
                "published_at,published_date_ist,first_fetched_at,age_days_at_fetch,first_run_id) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(story_key) DO NOTHING",
                (it.story_key, it.title, it.title_raw, it.title_key, it.outlet, it.outlet_url, it.link,
                 it.published_at, it.published_date_ist, fetched_at, it.age_days(fetched_at), run_id))
            new += cur.rowcount
            hid = conn.execute("SELECT headline_id FROM news_headlines WHERE story_key=?", (it.story_key,)).fetchone()[0]
            conn.execute("INSERT INTO news_headline_hits(headline_id,item_id,first_seen_at) VALUES (?,?,?) "
                         "ON CONFLICT(headline_id,item_id) DO NOTHING", (hid, item_id, fetched_at))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK"); raise
    return new
```

### Near-month for one symbol (API shape for Phase 6)
```sql
SELECT trade_date, expiry_date, close, open_interest FROM v_mcx_near_month WHERE symbol = 'ALUMINIUM' ORDER BY trade_date;
```

### Raw bhavcopy save (gz, atomic, relative path)
```python
# Source: gzip/os.replace; size 7,112,893 -> 298,118 bytes verified
def save_gz(raw_dir, subdir, name_stem, data: bytes):
    folder = raw_dir / subdir; folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name_stem}.gz"; tmp = path.with_suffix(".gz.tmp")
    tmp.write_bytes(gzip.compress(data, compresslevel=6, mtime=0)); os.replace(tmp, path)
    return path.relative_to(raw_dir).as_posix(), hashlib.sha256(path.read_bytes()).hexdigest()
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `schtasks /create` one-liners | `Register-ScheduledTask` with a settings object (StartWhenAvailable, battery flags, IgnoreNew) | long-standing; used here | Needed for catch-up and laptop behaviour |
| Lock files with PID/stale timeout | OS byte-range lock released by the kernel | n/a | No stale-lock code |
| Re-fetching history via "since date" for feeds | Insert-only with a stable key and a `first_seen_at` timestamp | project decision (ARCHITECTURE.md Pattern 2: "For append-only sources ... dedupe by key, set `first_seen_at` only on insert") | Safe re-runs; point-in-time safe |

**Deprecated/outdated:** the Phase 1 source note's statement that Google News links differ between queries (not reproduced); `docs/sources/google_news.md` should get a dated correction line and the `when:7d` finding when the plan updates the notes.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The bhavcopy page already shows the previous evening's session by 08:00 IST (MCX evening session ends 23:30/23:55; publication time not observed) | Pattern 8 run time | Nightly run stores the stale date; mitigated by the retry rule (no new date does not start the 18 h clock) and by `snapshot_date` in `fetch_log`; move the trigger later |
| A2 | `RunLevel Limited` + `Interactive` principal registers without admin rights | Pattern 8 | Script fails with access denied; re-run from an elevated prompt; checkpoint covers it |
| A3 | S4U ("run whether logged on or not", no stored password) either does or does not allow plain HTTPS; Microsoft states it has "no network access" for resources, internet reach untested | Pattern 8 | Only matters if Ankesh later wants logged-off runs; test before switching |
| A4 | FUTCOM row floor of 50 as a truncation sanity check (observed 161) | Pattern 6 | Too low lets a half page through; too high fails on a quiet day; make it a named constant |
| A5 | RBI `published` times are IST (the feed does not say) | Pattern 4 | `published_at` off by 5.5 h for RBI; date rarely changes; raw string kept |
| A6 | PIB posts far more than 20 releases per day across all ministries, so the 20-item feed is mostly gaps | Pattern 4 window-scroll | If PIB posts fewer, coverage is better than feared; the overlap warning tells which |
| A7 | 120 s is a sensible soft-block cooldown for MCX 429/5xx/timeouts | Pattern 3 WR-06 | Too short repeats the burst pattern; too long skips a night; named constant |
| A8 | 18 h min gap and 2 no-new-date page fetches per IST day are the right gating numbers | Pattern 6 | Wasted MCX requests or a missed retry; named constants in settings.toml |
| A9 | feedparser's HTML sanitiser makes the RBI summary safe to strip with `html.parser`; no XXE exposure in feedparser's parser | Security | If wrong, a hostile feed could inject markup; ingest stores text only, so display risk stays low |
| A10 | `when:7d` keeps working (undocumented Google operator, observed on 4 queries today) | Pattern 4 | If it stops, the loader falls back to filtering by `age_days_at_fetch`; unfiltered feeds mix years |

## Open Questions (RESOLVED)

All six questions were settled before planning finished; each item ends with its resolution and source.

1. **Which date should the single D-01 retry use?**
   - Known: the recorded command asks for 2019-03-01 (`dd/mm/yyyy`), which answers "how far back". Phase 2 only needs the last 30 days.
   - Unclear: a failure at 2019 would not prove the last 30 days are unavailable (the server may keep only a few years), and D-02 says a failed retry means catch-up is not built; one request cannot test both.
   - Recommendation: ask Ankesh at execution time whether to use a recent weekday at least 13 days of the month (e.g. one in the last 30 days with day-of-month > 12, so dd/mm vs mm/dd is unambiguous) instead of 2019-03-01. Default to the recorded command if he says nothing (D-01 is his locked wording). Either way read the response `Date` column to decode the format.
   - **RESOLVED:** a recent weekday within the last 30 days with day-of-month above 12, not 2019-03-01. Source: 02-CONTEXT D-08 (Ankesh, 2026-12-12); applied in plan 02-01 Task 1.
2. **Extra feed runs during the day?** RBI and PIB windows are shorter than a day (measured). Recommend `-Times 08:00,14:00,20:30` (feeds and news refresh; bhavcopy self-skips). Cost: up to three brief console windows a day. This is a scheduling choice for Ankesh to confirm (project memory: confirm architecture choices). Default if unanswered: `08:00` plus `AtLogOn`, and the overlap warning.
   - **RESOLVED:** 08:00, 14:00 and 20:30 IST plus at log-on; the MCX step skips itself once the day's snapshot is stored. Source: 02-CONTEXT D-09; applied in plans 02-08 (registration script) and 02-10 (skip rule).
3. **PIB breadth:** store the whole all-ministry feed (recommended, 20 rows per run, no filter) versus a title keyword filter. Recommend store-all; Phase 8 filters at read time.
   - **RESOLVED:** store the whole all-ministry feed unfiltered. Source: 02-CONTEXT planning-time note "PIB: store the whole all-ministry feed unfiltered"; applied in plan 02-07.
4. **How is "past-date empty answer" distinguished from "format wrong" later?** Resolved only by the D-01 response; plan the catch-up parser after seeing it.
   - **RESOLVED:** plan 02-01 records the outcome line in docs/sources/mcx_bhavcopy.md (and a fixture if it works); plan 02-12 Task 1 gates on that line and builds the past-date parser from the recorded envelope, recording empty answers as `no_data` and unusable answers as `unusable` ledger rows.
5. **`started_by` detection:** `scheduler` vs `cli` vs `ui` needs an input. Recommend a `--started-by` argument (default `cli`); the registration script appends `--started-by scheduler` to the cmd line by calling a second batch `update.bat scheduler` (pass `%1` through to Python), and Phase 4 passes `ui`. Keep `update.bat` argument-optional.
   - **RESOLVED:** a `--started-by cli|scheduler|ui` argument (default `cli`) on the update entry point; `update.bat` forwards `%*`, and the registration script passes `--started-by scheduler`. Source: plan 02-05 Task 1 and plan 02-08.
6. **Guard triggers on the new tables:** Phase 1 added delete guards for events with Ankesh's explicit approval ("Yes, block deletes"). The no-delete triggers proposed for contracts, headlines, announcements and watchlist items extend that rule to new tables; the schema is additive and in the spirit of "no write path deletes history" (D-04 context carry-over), but the plan should state it in the migration header like 002 did.
   - **RESOLVED:** the new tables (futures contracts, headlines, announcements, watchlist) get no-delete guard triggers, stated in each migration header. Source: 02-CONTEXT D-10 (Ankesh, "Yes, block deletes"); applied in plans 02-06, 02-09 and 02-11.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python venv | everything | yes | 3.14.3 | - |
| uv | `uv run --frozen pytest`, D-01 command | yes | `C:\Users\Asus\.local\bin\uv.exe` [VERIFIED: `where uv`] | `.venv\Scripts\python.exe -m pytest` (used in this research) |
| SQLite FTS5 / window functions / ON CONFLICT | schema | yes | 3.50.4 | - |
| Windows PowerShell + ScheduledTasks module | UPD-02 registration | yes | 5.1.26100.10248 [VERIFIED] (no `pwsh`: `Could not find "pwsh"`) | Task Scheduler GUI import of XML |
| schtasks.exe | alternative only | yes | `C:\Windows\System32\schtasks.exe` | - |
| Network to news.google.com, MCX, RBI, SEBI, PIB | runtime only (never in tests) | yes (4 Google News requests succeeded today) | - | per-source skip + log |
| Time zone | trigger times | India Standard Time | UTC+05:30 [VERIFIED] | - |
| Battery | scheduler flags | present (laptop) | - | - |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** `pwsh` (PowerShell 7) not installed; the script must be written for Windows PowerShell 5.1 (no `??`, no ternary).

## Validation Architecture

> `workflow.nyquist_validation` is `true` in `.planning/config.json` [VERIFIED: config.json line 26], so this section is required.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.2.0 |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` (`testpaths = ["tests"]`, `pythonpath = ["src"]`) |
| Quick run command | `uv run --frozen pytest -x -q` |
| Full suite command | `uv run --frozen pytest -q` (baseline: 156 passed, 3 skipped, 3.65 s) |
| Network rule | No test touches the network. Add a root `tests/conftest.py` with an autouse fixture that monkeypatches `socket.socket.connect` and `socket.create_connection` to raise (the existing `test_import_opens_no_network` is a single-module version; there is no `conftest.py` today [VERIFIED: `ls tests/conftest.py` -> no such file]). All fetchers take an injected session/clock/sleep as `scripts/source_spike.py` already does. |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DATA-03 | Parse real fixture page -> 12 aluminium rows + others, symbols stripped, expiry ISO, `traded` flag, near-month view returns ALUMINIUM close 297.9 / OI 4199 and ALUMINI close 299.5 / OI 1984 | unit | `uv run --frozen pytest tests/test_bhavcopy_loader.py tests/test_futures_store.py -q` | no - Wave 0 |
| DATA-03 | Validation gate: `hdnUCDate` vs `Date` mismatch, duplicate (symbol, expiry), truncated page, missing div each fail with the right reason and store nothing | unit | `uv run --frozen pytest tests/test_bhavcopy_loader.py -q` | no - Wave 0 |
| DATA-03 | Same snapshot twice -> second `upsert_rows` reports all `unchanged`, 0 revisions; changed `Close` -> 1 revision row | unit | `uv run --frozen pytest tests/test_futures_store.py -q` | no - Wave 0 |
| DATA-03 | Raw gz saved before parse, round-trips to the original bytes, path relative and POSIX | unit | `uv run --frozen pytest tests/test_rawstore.py -q` | no - Wave 0 |
| DATA-05 | gnews fixture -> items; suffix stripped; GMT -> UTC and IST date; `id` is story_key | unit | `uv run --frozen pytest tests/test_google_news.py -q` | no - Wave 0 |
| DATA-05 | Same story from two searches -> 1 headline row, 2 hit rows, first_fetched_at unchanged on second insert, published_at kept | unit | `uv run --frozen pytest tests/test_news_store.py -q` | no - Wave 0 |
| DATA-05 | Same title+outlet with different ids stay two rows | unit | `uv run --frozen pytest tests/test_news_store.py -q` | no - Wave 0 |
| DATA-06 | RBI (BOM, naive date -> IST), SEBI (+0530, date only), PIB (no date, English first title) fixtures -> announcement rows; link normalisation; HTML summary stripped | unit | `uv run --frozen pytest tests/test_rss_feeds.py -q` | no - Wave 0 |
| DATA-06 | Re-insert same links -> 0 new; overlap warning when none of the fetched links were stored | unit | `uv run --frozen pytest tests/test_announcements_store.py -q` | no - Wave 0 |
| UPD-03 | Each failure shape (HTTP 403/429/500, timeout, HTML-for-JSON, HTML-for-RSS 200, empty body, zero entries, no bhavcopy div) -> `fetch_log` row with the right `status`/`reason`, other sources still stored | integration (fakes) | `uv run --frozen pytest tests/test_pipeline_isolation.py -q` | no - Wave 0 |
| UPD-03 | Soft/hard cooldown matrix (WR-06): 429/5xx/reset/timeout start the soft cooldown, 403/404/HTML the hard one | unit | `uv run --frozen pytest tests/test_rate_guard.py tests/test_source_spike.py -q` | partly (files exist, new cases) |
| UPD-05 | Pipeline run twice on the same fixtures -> row counts unchanged | integration | `uv run --frozen pytest tests/test_pipeline_idempotent.py -q` | no - Wave 0 |
| UPD-05 | Second process while the first holds the run lock exits with code 3 and writes nothing | subprocess | `uv run --frozen pytest tests/test_update_lock.py -q` | no - Wave 0 |
| UPD-05 | Two threads/processes inserting the same headlines/announcements concurrently -> unique counts, no exception | stress | `uv run --frozen pytest tests/test_concurrent_writes.py -q` | no - Wave 0 |
| UPD-05 / WR-02 | N processes x M acquires on one state file -> final count == min(N*M, cap), a recorded block is never erased | multiprocess | `uv run --frozen pytest tests/test_rate_guard_concurrency.py -q` | no - Wave 0 |
| WR-01 | Two different out-dirs share one state; legacy file copied once | unit | `uv run --frozen pytest tests/test_rate_guard.py -q` | partly |
| WR-03 | Clock stepped back 3600 s -> sleep <= min_interval | unit | `uv run --frozen pytest tests/test_rate_guard.py -q` | partly |
| WR-09 | Duplicate keys in one batch raise `ValueError`, nothing written | unit | `uv run --frozen pytest tests/test_upsert_fill_only.py -q` | partly |
| WR-10 | Redirect to a non-allowlisted host or `http://` is refused, allowlisted multi-hop (PIB) is followed | unit | `uv run --frozen pytest tests/test_source_spike.py tests/test_http_fetch.py -q` | partly |
| IN-05 | `update.bat` still runs the venv python, ends `exit /b %errorlevel%`, has no `pause`/`input` | static | `uv run --frozen pytest tests/test_update_bat.py -q` | no - Wave 0 |
| D-06 | `sync_seed` inserts new TOML entries only; an `enabled` flip survives a second sync; a changed TOML query does not overwrite; removed TOML entries stay; deleting a row raises | unit | `uv run --frozen pytest tests/test_watchlist_store.py -q` | no - Wave 0 |
| Schema | Migrations 004-008 apply from user_version 3, are additive, version == max; triggers fire; `trigger` not used as a column | unit | `uv run --frozen pytest tests/test_db_migrations.py tests/test_no_destructive_sql.py -q` | exist; add cases |
| UPD-02 | `register_nightly_task.ps1` parses, contains `-StartWhenAvailable`, `-AllowStartIfOnBatteries`, `-MultipleInstances IgnoreNew`, `Interactive`, and no `-Password`/`-Credential` | static (calls PowerShell parser; skip if not Windows) | `uv run --frozen pytest tests/test_register_task_script.py -q` | no - Wave 0 |
| UPD-02 | Task is registered, runs, catches up | manual (human-verify, end of phase) | `Get-ScheduledTask`, `Start-ScheduledTask`, next-morning DB check | manual-only: needs the real OS scheduler |
| D-01 | Retry outcome recorded in the source note, UAT item 2 closed | manual (live, date-gated, one request) | see Pattern 7 | manual-only: live MCX request, must not be automated |
| D-02 (conditional) | Catch-up chooses missed weekdays in the last 30 days, respects budget `min(4, remaining-2)`, stops on any block, records `no_data` days | unit (fake session) | `uv run --frozen pytest tests/test_bhavcopy_catchup.py -q` | only if D-01 works |
| Framing | Every CLI/log header carries the framing line | unit | existing pattern in `tests/test_skeleton.py` style | partly |

### Sampling Rate
- **Per task commit (here: per task completion, since executors run no-commit):** `uv run --frozen pytest -x -q`
- **Per wave merge:** `uv run --frozen pytest -q`
- **Phase gate:** full suite green, plus the human checklist: registration script run, one `Start-ScheduledTask`, one manual double `update.bat` run showing zero new rows on the second, and the next-morning check of `fetch_runs`/`fetch_log` and `data/raw/mcx_bhavcopy/`.
- Max feedback latency: 30 s (suite is ~4 s today; the multiprocess tests must stay under ~10 s by using small N and `min_interval_s=0`).

### Wave 0 Gaps
- [ ] `tests/conftest.py` - autouse network blocker, shared fake clock/sleep, tmp-DB fixture
- [ ] `tests/fixtures/` additions: a trimmed full-shape bhavcopy page HTML fixture (div + `hdnUCDate` + a few hundred bytes of other markup) built from the saved capture without editing values; HTML "Access Denied" bodies for feed and JSON cases; `past_date.json` only if D-01 works
- [ ] Test files listed above marked "no - Wave 0"
- [ ] Framework install: none (pytest already locked)

## Security Domain

> `security_enforcement: true`, `security_asvs_level: 1`, `security_block_on: high` in `.planning/config.json` [VERIFIED: config.json lines 51-53]. Single-user local tool, no inbound network surface in this phase.

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (no logins; Task Scheduler principal is the OS user, no password stored) | - |
| V3 Session Management | no | - |
| V4 Access Control | limited (DB and raw files on a personal PC; `data/` git-ignored) | OS file permissions; no network listener |
| V5 Input Validation | yes (all feed/page content is untrusted) | Bound SQL parameters everywhere; identifier allow-list in `upsert_rows` (`_check_identifiers`); size cap (20 MB), schema/column checks, ISO-date CHECK constraints, HTML stripped to text at ingest |
| V6 Cryptography | no (TLS via requests/curl_cffi defaults; hashes are integrity only) | `hashlib.sha256`, never hand-rolled crypto |
| V7 Error handling/logging | yes | One-line messages, no response bodies in logs, CR/LF stripped from untrusted text, no secrets exist |
| V9 Communications | yes | https-only allowlist with re-validation on every redirect hop (WR-10), `timeout=` on every request, TLS verification left on |
| V12 Files | yes | Raw file names generated locally (never from remote data); atomic temp + `os.replace`; relative paths stored; gzip only of our own downloads |
| V14 Configuration | yes | No credentials anywhere; task registered without a password; `update.bat` never installs from PyPI |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SQL injection through feed text | Tampering | Parameter binding only; f-string SQL only for validated identifiers (existing `_check_identifiers`) |
| Redirect/SSRF to an unintended host | Spoofing / Info disclosure | Manual redirect loop, allowlist per hop, https only, max 3 hops (WR-10) |
| Oversized or hostile response | DoS | 20 MB cap -> `oversized`, never parsed; per-request timeouts; per-source isolation |
| Stored markup (RBI HTML summaries) rendered later | Tampering (XSS in Phase 4+) | Strip to plain text at ingest; React escapes by default; never store HTML for display |
| Path traversal / illegal Windows filename from remote data | Tampering | Local generated names only (fixes the IN-06 class for this phase's new writers) |
| Lost update on shared state (rate guard) | Tampering / Repudiation | OS lock around read-modify-write (WR-02) |
| Log injection via titles | Repudiation | Strip newlines, cap length |
| Credential exposure in Task Scheduler | Info disclosure | Interactive principal, no `-Password`/`-Credential`; static test forbids them |

## Sources

### Primary (HIGH confidence)
- Local repository files read this session: `02-CONTEXT.md`, `REQUIREMENTS.md`, `STATE.md`, `ROADMAP.md` (Phase 2 block), `docs/sources/*.md`, `01-REVIEW.md`, `01-REVIEW-DISPOSITION.md`, `01-UAT.md`, `01-VERIFICATION.md`, `src/mcx_research/{db.py,paths.py,config.py,store/upsert.py,store/migrations/001-003,loaders/rate_guard.py,loaders/mcx_quirks.py,pipeline/update.py}`, `scripts/source_spike.py`, `update.bat`, `run.bat`, `config/*.toml`, `pyproject.toml`, `.gitignore`, `tests/test_no_destructive_sql.py`, `tests/test_rate_guard.py`, `tests/test_upsert_fill_only.py`, `tests/test_source_spike.py`, `tests/fixtures/README.md`, `.planning/research/ARCHITECTURE.md`, `.planning/config.json`.
- Executed this session: full test suite (156 passed, 3 skipped); sqlite3/feedparser/Python versions; in-memory migration drafts through `db.split_statements` + the additive regex + the fixture; `msvcrt.locking` two-process and crash tests; feedparser behaviour on HTML/BOM/empty inputs; date-parsing experiments; gzip size of the saved capture; analysis of the three saved Google News captures; four live Google News probe requests (9 s apart, HTTP 200); PowerShell version/module/time-zone/battery checks; in-memory ScheduledTask object construction (nothing registered). No MCX request was made.
- [Microsoft Learn: New-ScheduledTaskSettingsSet](https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtasksettingsset) - StartWhenAvailable, MultipleInstances values (IgnoreNew, Parallel, Queue), AllowStartIfOnBatteries, DontStopIfGoingOnBatteries, ExecutionTimeLimit, RunOnlyIfNetworkAvailable, WakeToRun.

### Secondary (MEDIUM confidence)
- [Microsoft Learn: principal LogonType](https://learn.microsoft.com/en-ie/Windows/Win32/taskschd/principal-logontype), [New-ScheduledTaskPrincipal](https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtaskprincipal), [Task Security Context](https://technet.microsoft.com/pt-BR/library/cc722152.aspx) - S4U stores no password and gives no network access to resources (web search summary; page text not opened).

### Tertiary (LOW confidence)
- MCX publication time of the daily snapshot and the behaviour of `GetDateWiseBhavCopy`: not observed (A1, D-01).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - nothing new; versions read from the live environment.
- Architecture / schema / locking: HIGH - drafts executed against fixtures and two-process tests.
- Scheduler settings: HIGH for the settings object and PowerShell availability; MEDIUM for registration without admin (A2) and run time (A1).
- MCX behaviour (publish time, past-date endpoint): MEDIUM/LOW until D-01 and the first nightly logs.
- Pitfalls: HIGH where marked VERIFIED; the rest are from the Phase 1 review and PITFALLS.md.

**Research date:** 2026-12-12
**Valid until:** 2026-12-26 for the source behaviour findings (MCX/Google/feeds are unofficial and change without notice); stack and schema findings stay valid until the plans are executed.

## RESEARCH COMPLETE
