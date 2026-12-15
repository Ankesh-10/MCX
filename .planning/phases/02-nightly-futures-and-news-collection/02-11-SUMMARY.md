---
phase: 02-nightly-futures-and-news-collection
plan: 11
subsystem: pipeline
tags: [google-news, headlines, news-archive, pipeline, guard, data-05, upd-03, upd-05, d-06, d-10]

requires:
  - phase: 02-nightly-futures-and-news-collection
    provides: StepResult/RunContext/STEPS (02-06), feeds step and classify_feed (02-06/07), fetch with allowed hosts (02-04), gnews guard (02-02), MCX step first in STEPS (02-10)
provides:
  - "migration 006: news_headlines and news_headline_hits with D-10 delete guards"
  - "loaders/google_news.py: build_url, is_google_news_url, parse_feed, HeadlineRow, RESULT_CAP"
  - "store/news.py: insert_headlines, NewsInsertReport"
  - "pipeline/news.py: run_news; STEPS = mcx_bhavcopy, feeds, google_news"
  - "five seed searches in config/watchlist.toml"
affects: [02-12 catch-up, 02-13 concurrency tests, 02-14 first real run, Phase 8 news page]

tech-stack:
  added: []
  patterns:
    - "story identity is Google's entry id; title_key is stored and indexed but never unique"
    - "insert headline, then insert one hit row per (story, search); first value wins"
    - "a 429 is the only failure that stops later searches; every other failure is per search"

key-files:
  created:
    - src/mcx_research/store/migrations/006_news.sql
    - src/mcx_research/loaders/google_news.py
    - src/mcx_research/store/news.py
    - src/mcx_research/pipeline/news.py
    - tests/test_google_news.py
  modified:
    - src/mcx_research/pipeline/update.py
    - config/watchlist.toml
    - docs/sources/google_news.md
    - tests/test_bhavcopy_step.py

key-decisions:
  - "Copied the five-line title normaliser into loaders/google_news.py instead of importing store.events (that module imports sqlite3 and paths, which the loaders avoid)"
  - "A valid feed with zero results is status ok with rows 0 (a narrow 7-day search can be empty); feeds still log zero_entries as empty, as before"
  - "run_news returns no results at all when no search is enabled, like run_feeds"

requirements-completed: [DATA-05, UPD-03, UPD-05]

actuals:
  tokens: 11000
  tasks: 2
  commits: 0

plan_head_before: 36a370278357954a0338a720fd967491972c2181
plan_head_after: 36a370278357954a0338a720fd967491972c2181

duration: about 35 min
completed: 2026-12-15
status: complete
---

# Phase 2 Plan 11: Google News headline archive Summary

**Every update run now fetches the five Indian Google News searches (last 7 days, English India edition), stores each story once by Google's entry id with every search that found it, keeps published and first-fetched times, and stops asking Google for the rest of the run after an HTTP 429.**

Commit mode: no-commit (the executor guard refuses commits on main), so `commits: 0` and `plan_head_before` equals `plan_head_after`. The files are uncommitted on purpose; the orchestrator commits them. STATE.md and ROADMAP.md were not touched.

## What was built

- **Migration 006** (`006_news.sql`): `news_headlines` (story_key UNIQUE, title without the " - outlet" suffix, title_raw, title_key, outlet, outlet_url, link, published_at UTC, published_date_ist with a GLOB check, first_fetched_at, age_days_at_fetch, first_run_id), `idx_news_headlines_published`, `idx_news_headlines_title_key` (not unique), `news_headline_hits` (PRIMARY KEY (headline_id, item_id), WITHOUT ROWID) and the triggers `news_headlines_no_delete` and `news_headline_hits_no_delete`. Header states "never edited", "Additive statements only" and D-10. CREATE statements only.
- **`loaders/google_news.py`**: `build_url("MCX aluminium", 7)` gives `https://news.google.com/rss/search?q=MCX+aluminium+when%3A7d&hl=en-IN&gl=IN&ceid=IN:en`. `parse_feed(body, fetched_at=)` uses feedparser; `story_key` is `entry.id`, else the link without its query string; an entry with neither, or with no title, is skipped. The suffix " - <source.title>" is stripped only on an exact match; line breaks are removed; `published_parsed` (GMT) becomes UTC text plus the Asia/Kolkata date; `age_days_at_fetch` is whole days.
- **`store/news.py`**: `insert_headlines(conn, rows, *, item_id, run_id, now=None)` in one BEGIN IMMEDIATE: headline insert with `ON CONFLICT(story_key) DO NOTHING`, lookup of its id, then a hit insert with `ON CONFLICT ... DO NOTHING`. Returns `NewsInsertReport(new, hits_added, fetched)`. Rollback on any error.
- **`pipeline/news.py`**: `run_news(ctx)`, source `google_news`, label = the query, one StepResult per enabled search in item_id order. Fetch uses `allowed=is_google_news_url`, `max_hops=3`, `before_request=guards["gnews"].acquire`. Raw responses are not stored.
- **`update.py`**: `STEPS` now ends with `("google_news", run_news)`.
- **`config/watchlist.toml`**: five `[searches.*]` entries (mcx_aluminium, aluminium_price_india, aluminium_import_duty, india_metal_policy, rbi_policy), each `window_days = 7`, enabled.
- **`docs/sources/google_news.md`**: the "Links are opaque" bullet no longer claims links differ between queries; a new "Phase 2 correction (2026-12-12)" bullet states that the same story has the same entry id across searches (shared ids 6, 0 and 18), that de-duplication is on the id and never on the title, and that `when:7d` limits results to about 7 days.

## fetch_log outcomes the Google News step can write

- `ok`: rows_fetched = parsed entries, rows_new = new headlines, min/max date from `published_date_ist`; message "at result cap; items may be missed" when 100 or more entries came back; a valid feed with zero entries is `ok` with rows 0.
- `blocked`: `http_429` (600 s cooldown recorded on the gnews guard), `stopped_after_429` (the remaining searches of that run, no request), `guard_refused` (cooldown or lock from an earlier run, no request).
- `error`: `bad_search_params` (no query or window_days outside 1..365, no request), `disallowed_redirect`, `too_many_redirects`, `timeout`, `oversized`, `http_<status>`, `connection_error`, classify reasons `empty_body` / `html_instead_of_feed` / `not_a_feed`, `parse_error`, `no_usable_items`, `unexpected_error`.

## Deviations from Plan

**1. [Rule 3 - blocking] `tests/test_bhavcopy_step.py` drops the searches from its seed**
- **Found during:** full suite after Task 2.
- **Issue:** five MCX/feeds tests run the full `STEPS` against the real `config/watchlist.toml` with a fake HTTP session that only serves the four feed fixtures. The new step asked it for Google URLs, so five search rows failed and the runs became `partial`.
- **Fix:** a small `mcx_and_feeds_seed()` helper (real seed minus `searches`) passed as `load_watchlist` in that file's `make_deps`. Google News has its own tests. `test_steps_order` there still checks only the first two names.
- **Files modified:** `tests/test_bhavcopy_step.py` (not in the plan's file list).

**2. Small additions inside the plan's logic**
- `bad_search_params` (no request) and `no_usable_items` (entries but none usable) reasons; a cooldown left by an earlier run shows as `blocked` / `guard_refused` for each search.
- The redirect-to-another-host test uses a 302 to `https://example.com/consent`; a redirect inside `news.google.com` is followed and each hop goes through the guard (extra test).
- The "bhavcopy rows unaffected" check in `test_429_stops_remaining_searches` runs the full STEPS with a feed and no MCX instrument, so the MCX row is `skipped` / `no_enabled_mcx_item`; the real bhavcopy path is covered in `tests/test_bhavcopy_step.py`, which does not depend on this step.

## Verification

- `uv run --frozen pytest -q`: 384 passed, 3 skipped (the skips are pre-existing). `tests/test_google_news.py`: 30 tests.
- Acceptance greps: `news_headlines_no_delete` in the migration 1; `ON CONFLICT(story_key) DO NOTHING` in store/news.py 1; `when:` in the loader 2; `[searches.*]` entries 5; `"google_news", run_news` in update.py 1; `Phase 2 correction` in the source note 1; `save_gz` in pipeline/news.py 0.
- Spacing is observable: a five-search run with a fake clock sleeps exactly four times, 8 s each. After a 429 only two Google GETs were made, the guard state holds `blocked_until = now + 600`, and the next run inside the cooldown made zero GETs.
- No network, no live database, no `data/` writes (session guard passed). `ruff` is not installed in the environment, so no lint run.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. T-02-34 (`test_429_stops_remaining_searches`, `test_next_run_inside_the_cooldown_makes_no_request`), T-02-35 (`test_redirect_off_google_refused`), T-02-36 (`test_same_story_two_searches_stored_once`, `test_same_title_different_ids_kept`, `test_delete_guard_news`) and T-02-37 (parameterised SQL, `test_suffix_stripped_only_when_it_matches_and_line_breaks_removed`, `test_crash_inside_a_search_is_isolated`) each have a test. No package was added.

## Self-Check: PASSED

- FOUND: all five created files and four modified files listed under key-files; the full suite is green.
- Commits: none by design (no-commit mode).
