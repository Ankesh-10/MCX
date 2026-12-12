Research tool for personal use, not investment advice.

# SEBI RSS feed

Captured: 2026-12-12T11:45:54Z (manifest source `rss`, SEBI).

What this is: the RSS feed of the Securities and Exchange Board of India, mostly enforcement orders and notices. Facts below are what the capture shows. A fact taken from the research and not re-observed carries the suffix "(research, not re-observed)".

## Columns

URL: `https://www.sebi.gov.in/sebirss.xml` (HTTP 200, `text/xml`, 17,344 bytes, 30 items, no redirect). Only `https` was used; `http://` timed out in the research (research, not re-observed).

RSS 2.0, UTF-8, no byte-order mark. Channel: title `SEBI RSS Feed`, `ttl` 60 (minutes), a channel date `12 Dec 2026 14:00:04 +0530` and a build date `12 Dec 2026 14:00:04` (no zone).

Each item has `title`, `link`, `pubDate` (feedparser `published`) and a short `description` (feedparser `summary`; on the first item it is the title text again, 67 characters). There is no `guid`, so there is no `id`: use the `link` as the identity (30 of 30 links are distinct). Links look like `https://www.sebi.gov.in/enforcement/orders/dec-2026/final-order-in-respect-of-oro-financial-consultants-private-limited_106253.html`.

## Units

Text only, no numbers. `published` is a date with no time of day, for example `11 Dec, 2026 +0530` (a comma after the month and the offset `+0530`; not an RFC 822 date).

## Earliest date

Only the latest 30 items: 2026-12-08 to 2026-12-11 in this capture. There is no archive in the feed. Because the feed refreshes (`ttl` 60) and holds only 30 items, a busy period can scroll items out between nightly runs. History starts the day collection starts.

## Rows per day

Not a daily series: 30 items over 4 dates: 8 December 5 items, 9 December 5, 10 December 13, 11 December 7. The count per day varies.

## Quirks

- **`published_parsed` is None for all 30 items.** feedparser does not understand `11 Dec, 2026 +0530`. Do not use `published_parsed` for this source.
- **Phase 2 date rule:** store the raw `published` string and parse it with its explicit `+0530` offset. The precision is the date only, so the time of day is unknown (treat it as the IST calendar date).
- **No guid.** Dedupe on the link.
- **Titles can be very long.** The longest title (the 30th item) is 345 characters, so do not assume a short title.
- **Differences from the research:** none. 30 items, the `+0530` date shape and `published_parsed` None all matched, and so did the date range (2026-12-08 to 2026-12-11).

## How to refetch

```
uv run python -X utf8 scripts/source_spike.py rss --url https://www.sebi.gov.in/sebirss.xml
```

One request. Run without `--url` to fetch the RBI, SEBI and PIB feeds together. No account or key.

## Raw sample

Committed fixture: `tests/fixtures/rss/sebi.xml`, sha256 `8d1880463a6da907d5ccaba70b7f9d2a656cfee366999ba540cf95645806188b` (the first 3 of 30 items, cut at the byte level after a whole item).

Git-ignored raw file on this PC: `data/raw/spike/rss/rss_20261212T114554_1e726b.xml`, sha256 `83c0bf0907e51e178d95558da4120393c6621423984a2656f87876e0c009b0a2`, fetched 2026-12-12T11:45:54Z.
