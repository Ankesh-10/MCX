Research tool for personal use, not investment advice.

# Data source notes (Phase 1 spike)

One note per source, written from the live capture of 2026-12-12 (manifest `data/raw/spike/manifest.json`, fetch times 11:45 to 11:49 UTC). Each note has the same seven sections: Columns, Units, Earliest date, Rows per day, Quirks, How to refetch, Raw sample. A fact that was taken from the research and not seen again in the capture is marked "(research, not re-observed)". `tests/test_source_notes.py` checks that every note is complete.

Every source here is free and needs no account. Nothing is paid and no key is used.

## Index

| Source | Note | What it gives |
|--------|------|---------------|
| MCX spot | [mcx_spot.md](mcx_spot.md) | Aluminium spot price per session, back to 2005-11-08 |
| MCX bhavcopy | [mcx_bhavcopy.md](mcx_bhavcopy.md) | Daily futures prices and open interest, today's snapshot only so far |
| Yahoo Finance | [yahoo.md](yahoo.md) | USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal, Nifty 50 daily prices |
| Google News RSS | [google_news.md](google_news.md) | Headline search results (up to 100 per query) |
| RBI feeds | [rbi_rss.md](rbi_rss.md) | RBI press releases and notifications |
| PIB feed | [pib_rss.md](pib_rss.md) | Government press releases (all ministries, English) |
| SEBI feed | [sebi_rss.md](sebi_rss.md) | SEBI orders and circulars |

## Package versions captured

From `uv.lock` on Python 3.14.3: mcx-data 1.2.0, yfinance 1.8.0, feedparser 6.0.14, requests 2.34.2, pandas 3.1.2. The sources are unofficial and can change without notice, so a loader test must always run against a recorded fixture (`tests/fixtures/`), never the live site.

## Value-revision policy (N1)

Ankesh's answer, 2026-12-12: "Events: first; prices: newest + history". In practice:

- Events: the first non-blank value wins. A later, different value is reported as a conflict and not applied. A stored blank is filled.
- Prices and other series: the newest real value wins, and every value it replaces is kept in the append-only `value_revisions` table (migration 003). A blank or NaN never overwrites a stored value.

Source: plan 01-07 (`store/upsert.py`) and the dated note under D-04 in `01-CONTEXT.md`.

## Raw retention (N4)

Spike captures stay in git-ignored `data/raw/spike` on this PC. Whether Phase 2 keeps the daily MCX bhavcopy raw file is Ankesh's call (recommended: keep it, because a missed day may not be re-fetchable: the bhavcopy page returns today's snapshot only, and the past-date route is untested, see [mcx_bhavcopy.md](mcx_bhavcopy.md)). The recommendation for Yahoo and Google News is not to keep raw responses beyond the spike. `data/` and `logs/` never go into git.

## MCX request etiquette

MCX blocks repeated calls, so every MCX request goes through `RateGuard` (`src/mcx_research/loaders/rate_guard.py`):

- At least 10 seconds between MCX requests.
- At most 12 MCX requests per IST day (the day rolls over at 18:30 UTC). One warm-up request is made by the library on each run and counts.
- Stop at the first 403 or 404, then a cooldown of 600 seconds, kept across runs in `data/raw/spike/rate_state.json`.
- Never loop retries against MCX. An unreadable state file refuses every request.
- Spike usage on 2026-12-12 was 11 of 12 MCX requests (4 warm-ups, 3 spot, 1 bhavcopy, 2 page scripts, 1 past-date probe).
- The MCX website pages themselves returned HTTP 403 to a web tool in the plan 01-03 events research, while the `mcx-data` endpoints answered within the guard.

The other sources have their own, lighter guards: Google News 8 seconds apart with a stop on 429, RBI, SEBI and PIB at one request each, Yahoo one `yfinance.download` call per ticker.

## Open items

- Past-date MCX bhavcopy: works (one request on 2026-12-15 IST for 2026-11-30 at `/market-data/bhavcopy/GetDateWiseBhavCopy`, HTTP 200, 168 FUTCOM rows, all dated 2026-11-30). How far back history goes is still unknown. See [mcx_bhavcopy.md](mcx_bhavcopy.md).
- PIB ministry-filtered feeds (Mines, Commerce and Industry, Finance) were not listed by PIB; see [pib_rss.md](pib_rss.md).
