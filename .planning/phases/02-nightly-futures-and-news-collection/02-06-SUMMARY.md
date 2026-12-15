---
phase: 02-nightly-futures-and-news-collection
plan: 06
subsystem: pipeline
tags: [tracer, watchlist, fetch-log, rss, announcements, d-06, d-10, upd-03, upd-05]
requires:
  - phase: 02-02
    provides: make_guards, RateGuard, GuardRefused, paths.RATE_STATE
  - phase: 02-03
    provides: offline conftest (network blocker, live-path redirect, tmp_db)
  - phase: 02-04
    provides: loaders/http_fetch.fetch
  - phase: 02-05
    provides: update.main, exit codes, runlog helpers
provides:
  - "migration 004: watchlist_items, fetch_runs, fetch_log, announcements with D-10 guard triggers"
  - "store/watchlist.py, store/runs.py, store/announcements.py (insert-only writers)"
  - "loaders/rss_feeds.py: classify before parse, link normalisation, RBI parser"
  - "pipeline/feeds.py run_feeds, pipeline/update.py run_update with isolation, fetch log, run status, exit codes"
  - "lazy production defaults (Deps) that the test redirect can reach"
affects: [02-07, 02-09, 02-10, 02-11, 02-14]
tech-stack:
  added: []
  patterns:
    - "TOML seeds the DB watchlist insert-only; the DB is the runtime truth"
    - "classify a response before parsing; every outcome is a StepResult with a reason code"
    - "Deps defaults call paths.DB_PATH / paths.RATE_STATE at call time"
key-files:
  created:
    - src/mcx_research/store/migrations/004_pipeline_core.sql
    - src/mcx_research/store/watchlist.py
    - src/mcx_research/store/runs.py
    - src/mcx_research/store/announcements.py
    - src/mcx_research/store/timeutil.py
    - src/mcx_research/loaders/rss_feeds.py
    - src/mcx_research/pipeline/common.py
    - src/mcx_research/pipeline/feeds.py
    - tests/test_pipeline_tracer.py
  modified:
    - src/mcx_research/pipeline/update.py
    - config/watchlist.toml
decisions:
  - "StepResult and RunContext live in pipeline/common.py (re-exported from update.py) to avoid an import cycle between update.py and the step modules"
  - "zero_entries is logged as status 'empty' (bad, run becomes partial/failed); every other classify reason is status 'error'"
  - "A broken watchlist seed is logged as source 'watchlist_seed' / reason 'seed_failed' and the run goes on (RESEARCH Pattern 9)"
metrics:
  duration: "about 35 min"
  completed: 2026-12-15
status: complete
actuals:
  tokens: 14000
  tasks: 2
  commits: 0
plan_head_before: 90fcc5ed8eaf765d545319b584d563bf7c9ac475
plan_head_after: 90fcc5ed8eaf765d545319b584d563bf7c9ac475
---

# Phase 2 Plan 06: Tracer slice, RBI press releases end to end Summary

One official feed (RBI press releases) now flows from `config/watchlist.toml` into the database watchlist, through the shared fetcher, the classify-then-parse step and the insert-only announcements store, with one fetch_log row per item and a closed run row, twice with no duplicates.

commits: 0, no-commit mode (the orchestrator commits the files below afterwards).

## What was built

- **Migration 004** (`004_pipeline_core.sql`): `watchlist_items` (triggers `watchlist_items_no_delete`, `watchlist_items_identity_fixed`), `fetch_runs`, `fetch_log` (+ 2 indexes), `announcements` (`link_key UNIQUE`, trigger `announcements_no_delete`, index). Header states "never edited", "Additive statements only" and D-10. All statements are CREATE; no column named `trigger`.
- **store/watchlist.py**: `WatchItem(item_id, item_key, kind, source, params, enabled)`, `sync_seed(conn, watchlist, *, now=None) -> int` (one BEGIN IMMEDIATE, `ON CONFLICT(item_key) DO NOTHING`; instruments/searches/feeds -> kinds instrument/search/feed), `enabled_items(conn, kind, source=None)`.
- **store/runs.py**: `start_run(conn, started_by, *, pid=None, now=None) -> run_id`, `log_fetch(conn, run_id, *, source, item_id, label, started_at, duration_ms, status, reason, message, http_status, rows_fetched, rows_new, rows_changed, min_date, max_date, raw_file)` (message/label/reason cut to one line, message to 300 chars), `finish_run(conn, run_id, status, *, now=None)`.
- **store/announcements.py**: `AnnouncementRow` (9 fields), `insert_announcements(conn, rows, *, item_id, run_id, now=None) -> rows_new` (first value wins).
- **store/timeutil.py**: `utc_text(now=None)` shared "YYYY-MM-DDTHH:MM:SSZ" helper.
- **loaders/rss_feeds.py**: `RSS_ALLOWED_HOSTS`, `check_feed_url`, `classify_feed(status, content_type, body)` (status, empty body, HTML markers after BOM/whitespace, `version`, entries), `normalise_link`, `html_to_text`, `parse_rbi` (naive date read as Asia/Kolkata, `published_at` UTC, `published_date` IST, precision `time`), `parse_feed(publisher, body)` (only "RBI" so far; ValueError otherwise).
- **pipeline/feeds.py**: `run_feeds(ctx) -> list[StepResult]`, one isolated result per enabled feed item (disallowed_url without a request, fetch failures mapped to reasons, `guard_refused` -> blocked, classify reason, `parse_error`, then insert).
- **pipeline/update.py**: `run_update`, `Deps`, `STEPS`, lazy defaults, `_default_run` now runs `run_update`.
- **config/watchlist.toml**: `[feeds.rbi_press]`.
- **tests/test_pipeline_tracer.py**: 21 tests.

## Interfaces for plans 02-07, 02-10 and 02-11

```python
# pipeline/common.py (re-exported by pipeline/update.py)
@dataclass
class StepResult:
    source: str; status: str            # ok | empty | skipped | error | blocked
    reason: str | None = None; message: str | None = None
    item_id: int | None = None; label: str | None = None
    http_status: int | None = None; rows_fetched: int | None = None
    rows_new: int | None = None; rows_changed: int | None = None
    min_date: str | None = None; max_date: str | None = None
    raw_file: str | None = None; duration_ms: int | None = None
    @property
    def bad(self) -> bool: ...          # status in error, blocked, empty

@dataclass
class RunContext:
    conn; run_id: int; session; guards: dict; started_by: str; log: logging.Logger

# pipeline/update.py
@dataclass
class Deps:                              # defaults resolve paths at CALL time
    connect = _default_connect           # db.connect(paths.DB_PATH)
    session_factory = _default_session   # requests.Session, User-Agent "mcx-research/0.2 (personal research tool)"
    guards_factory = _default_guards     # (clock, sleep) -> make_guards(paths.RATE_STATE, ...)
    load_watchlist = config.load_watchlist
    clock = time.time; sleep = time.sleep

STEPS: list[tuple[str, Callable[[RunContext], list[StepResult]]]] = [("feeds", run_feeds)]
# 02-10 inserts ("mcx_bhavcopy", fn) at index 0; 02-11 appends ("google_news", fn). run_update reads
# the module-level STEPS at call time and catches any exception from a step as
# StepResult(source=<step name>, status="error", reason="step_crashed").
run_update(started_by="cli", *, deps=None) -> int   # 0 ok, 1 partial, 2 failed
```

Run status: ok when no result is bad, failed when every result is bad, else partial (an empty result list is ok). Per-item results keep their own `duration_ms`; `log_fetch.started_at` is the step's start time.

## Verification

- `uv run --frozen pytest -q`: 260 passed, 3 skipped (offline, about 62 s). `tests/test_pipeline_tracer.py`: 21 passed. The session guard `_live_db_untouched` passed, so the live database file did not change.
- Acceptance greps: `feeds.rbi_press` in watchlist.toml = 1; `announcements_no_delete` = 1; `D-10` in migration = 1; `def run_update` = 1; `paths.DB_PATH` in update.py = 1.
- The header-read of the live database (acceptance criterion in Task 2) was not run: the execution rules for this plan forbid opening that file. The conftest session guard covers the same risk.
- Not run: ruff (not available in the frozen environment).

## Deviations from Plan

**1. [Rule 3 - blocking] StepResult and RunContext defined in `pipeline/common.py`, re-exported from `update.py`**
- Plan said to define them in update.py. update.py imports `run_feeds`, and feeds.py needs StepResult, so defining it in update.py creates an import cycle (and under `python -m` a second copy of the class in `__main__`).
- Files: `pipeline/common.py`, `pipeline/update.py` (`from ... import RunContext, StepResult`, listed in `__all__`). `from mcx_research.pipeline.update import StepResult, RunContext, Deps, STEPS, run_update` works as specified.

**2. [Rule 2 - correctness] `zero_entries` is logged as status `empty`, not `error`**
- RESEARCH Pattern 4 defines "zero entries" as `status='empty'`; the plan's text said "a reason -> error/<reason>". Both are bad for the run status. All other classify reasons are `error`.

**3. [Rule 2 - correctness] Broken seed file does not stop the run**
- `sync_seed(load_watchlist())` is wrapped; a failure is logged as `watchlist_seed` / `seed_failed` (RESEARCH Pattern 9) and the steps still run. Test: `test_malformed_seed_does_not_stop_the_run`.

**4. Added `store/timeutil.py`** (one shared UTC text helper, not in the plan's file list).

**5. `test_default_deps_follow_redirected_paths` asserts the paths sit under pytest's temporary folder (`tmp_path.parent`)**, because conftest redirects to a sibling `live*` folder next to `tmp_path`, not inside it. The test also avoids naming the live database file (tests/test_no_live_db.py forbids it).

Extra tests beyond the plan list: uniqueness by database, sync_seed insert-only, classify_feed table, link/text helpers, off-host redirect refused, timeout and 503 reasons with one-line messages, guard refusal, run closed when setup fails, malformed seed, `log_fetch` one-line, and a shape test of the interfaces above.

## Known Stubs

None. (`parse_feed` raising ValueError for SEBI and PIB is intentional until plan 02-07.)

## Threat Flags

None beyond the plan's threat model. T-02-17 to T-02-22 and T-02-46 are covered by: `test_disallowed_seed_url_not_fetched`, `test_redirect_off_the_official_hosts_is_refused`, `test_html_error_page_is_logged_not_parsed`, `test_delete_guards`, `test_failures_become_reasons_and_messages_are_one_line`, `test_log_fetch_cuts_message_to_one_line`, `test_default_deps_follow_redirected_paths`.

## Self-Check: PASSED

- FOUND: all 11 files listed under key-files (created and modified).
- Commits: none by design (no-commit mode).
