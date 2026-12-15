---
phase: 02-nightly-futures-and-news-collection
plan: 07
subsystem: pipeline
tags: [rss, sebi, pib, rbi, announcements, seed-sync, d-06, data-06, upd-03, upd-05]
requires:
  - phase: 02-06
    provides: watchlist/runs/announcements stores, parse_rbi, run_feeds, run_update, StepResult
provides:
  - "parse_sebi, parse_pib, FeedLanguageError; parse_feed dispatches RBI, SEBI, PIB"
  - "stored_link_keys, count_for_item and the no-overlap message in the feeds step"
  - "seed_unreadable logging of a broken config/watchlist.toml"
  - "config/watchlist.toml: D-06 seed header and four official feed entries"
affects: [02-10, 02-11, 02-14]
tech-stack:
  added: []
  patterns:
    - "publisher -> parser table (_PARSERS); a language mismatch is a typed error mapped to a reason code"
    - "overlap check against stored link keys before insert; warning in the message, status stays ok"
key-files:
  created:
    - tests/test_seed_sync.py
    - tests/test_rss_feeds.py
  modified:
    - src/mcx_research/loaders/rss_feeds.py
    - src/mcx_research/pipeline/feeds.py
    - src/mcx_research/pipeline/update.py
    - src/mcx_research/store/announcements.py
    - config/watchlist.toml
    - tests/test_pipeline_tracer.py
decisions:
  - "Seed failure reason is 'seed_unreadable' (plan 02-07), replacing 02-06's 'seed_failed'"
  - "PIB first-title language check: more than half of the title's letters above ASCII"
metrics:
  duration: "about 25 min"
  completed: 2026-12-15
status: complete
actuals:
  tokens: 16000
  tasks: 2
  commits: 0
plan_head_before: 7ea69388f8dda17af214adef09d98eff24368bcc
plan_head_after: 7ea69388f8dda17af214adef09d98eff24368bcc
---

# Phase 2 Plan 07: All four official feeds and the D-06 seed rules Summary

RBI press releases, RBI notifications, SEBI and the English all-ministry PIB feed are now archived once per normalised link with honest date precision, a broken seed file is logged instead of stopping the run, and a feed whose short window scrolled past stored items is flagged in the fetch log.

commits: 0, no-commit mode (the orchestrator commits the files below afterwards).

## What was built

- **loaders/rss_feeds.py**: `parse_sebi` (pubDate "11 Dec, 2026 +0530" parsed with `%d %b, %Y %z`; `published_date` from it, `published_at` None, precision `date`; unreadable date keeps the raw text with precision `none`), `parse_pib` (no dates, precision `none`, `summary_text` None, nothing filtered), `FeedLanguageError` (raised when more than half of the first title's letters are non-ASCII), `parse_feed` dispatching RBI/SEBI/PIB (ValueError for others). RBI notifications use `parse_rbi`.
- **store/announcements.py**: `stored_link_keys(conn, item_id) -> set[str]`, `count_for_item(conn, item_id) -> int`.
- **pipeline/feeds.py**: `FeedLanguageError` becomes status `error`, reason `not_english`; before insert, if the item already has stored rows and none of the fetched link keys is stored, the message is "no overlap with stored items; items may have been missed" (status stays `ok`).
- **pipeline/update.py**: broken seed logged as source `watchlist_seed`, status `error`, reason `seed_unreadable` (a bad result, so the run is partial); the steps still run from the database.
- **config/watchlist.toml**: seed header (file is the seed, the database is the truth, existing entries are never changed by it), plus `[feeds.rbi_notifications]`, `[feeds.sebi]`, `[feeds.pib_press]` next to `[feeds.rbi_press]`.
- `store/watchlist.sync_seed` was checked and already is `INSERT ... ON CONFLICT(item_key) DO NOTHING` only; no change needed.

## Four feed item keys

| item_key | publisher | URL |
|----------|-----------|-----|
| `feed:rbi_press` | RBI | https://rbi.org.in/pressreleases_rss.xml |
| `feed:rbi_notifications` | RBI | https://rbi.org.in/notifications_rss.xml |
| `feed:sebi` | SEBI | https://www.sebi.gov.in/sebirss.xml |
| `feed:pib_press` | PIB | https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3 |

fetch_log `source` is the part after `feed:` (rbi_press, rbi_notifications, sebi, pib_press).

## fetch_log reason codes the feeds step can write

- status `error`: `disallowed_url`, `disallowed_redirect`, `too_many_redirects`, `timeout`, `oversized`, `http_<status>`, `connection_error`, classify reasons `http_<status>` / `empty_body` / `html_instead_of_feed` / `not_a_feed`, `not_english` (PIB, new), `parse_error`, `unexpected_error`
- status `empty`: `zero_entries` (classify finding no entries, or a parse that yielded no usable items)
- status `blocked`: `guard_refused`
- status `ok` with message "no overlap with stored items; items may have been missed" (new)
- run level: `watchlist_seed` / `seed_unreadable`, and `<step name>` / `step_crashed`

## Verification

- `uv run --frozen pytest -q`: 284 passed, 3 skipped (offline, about 68 s). New: `tests/test_seed_sync.py` (5 tests), `tests/test_rss_feeds.py` (13 tests).
- Acceptance greps: `seed_unreadable` in update.py = 1; `[feeds.*]` entries = 4; `Regid=3&reg=3` = 1; `no overlap with stored items` in feeds.py = 1.
- A four-feed run on fake bytes stores 3 + 2 + 3 + 3 = 11 announcements and writes 4 `ok` log rows; a second run adds 0; a SEBI timeout leaves the other 8 stored and the run ends partial (exit 1).
- No network, no data/ or live database access (conftest guard passed).

## Deviations from Plan

**1. [Rule 3 - blocking] `tests/test_pipeline_tracer.py` `make_deps` now seeds only the RBI press feed**
- Adding three feeds to the real `config/watchlist.toml` made six tracer tests (which served only the RBI URL through the real seed file) hit the other three feeds and fail with KeyError-based `unexpected_error`. `make_deps` now defaults to `feed_watchlist()` instead of the real file; the unused `load_watchlist` import was removed. Four-feed behaviour is covered in `tests/test_rss_feeds.py`.

**2. [Rule 1 - consistency] Seed failure reason renamed `seed_failed` -> `seed_unreadable`**
- Plan 02-07 specifies `seed_unreadable`; 02-06 had written `seed_failed`. Changed in `update.py` and in the 02-06 test `test_malformed_seed_does_not_stop_the_run` (both are in the file list above).

Extra tests beyond the plan list: SEBI unreadable date, unknown publisher, an error page from one feed, all feeds failing, and the three overlap cases (same bytes, partial overlap, no overlap).

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. T-02-48 to T-02-51 are covered by `test_seed_sync_is_insert_only`, `test_bad_watchlist_toml_does_not_stop_run`, `test_pib_non_english_first_title_is_flagged` / `test_parse_sebi`, and `test_overlap_warning`.

## Self-Check: PASSED

- FOUND: all files listed under key-files.
- Commits: none by design (no-commit mode).
