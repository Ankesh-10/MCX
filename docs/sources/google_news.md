Research tool for personal use, not investment advice.

# Google News RSS (headline search)

Captured: 2026-12-12T11:46:18Z, 2026-12-12T11:46:25Z and 2026-12-12T11:46:33Z (manifest source `gnews`, three queries, 8 seconds apart).

What this is: the RSS feed Google News produces for a search query, set to the English (India) edition. Facts below are what the capture shows. A fact taken from the research and not re-observed carries the suffix "(research, not re-observed)".

Licence line: each feed says "This XML feed is made available solely for the purpose of rendering Google News results within a personal feed reader for personal, non-commercial use. Any other use of the feed is expressly prohibited." This project is a personal, non-commercial tool for Ankesh and his father, which fits; it would not fit a public or paid version.

## Columns

URL pattern: `https://news.google.com/rss/search?q=<query>&hl=en-IN&gl=IN&ceid=IN:en`. The feed is RSS 2.0, UTF-8, language `en-IN`, generator `NFE/5.0`, and the channel title is `"<query>" - Google News`. Parsed with feedparser 6.0.14, no parse errors.

Entry keys in feedparser: `title`, `title_detail`, `link`, `links`, `id`, `guidislink`, `published`, `published_parsed`, `summary`, `summary_detail`, `source`. `source` is a dict with `href` (the outlet's site) and `title` (the outlet name), for example `{'href': 'https://www.bigmint.co', 'title': 'BigMint'}`. `summary` is an HTML `<a>` snippet.

| Query | Entries | Fetched (UTC) | `published` range in the entries |
|-------|---------|---------------|----------------------------------|
| `MCX aluminium` | 82 | 11:46:18 | 2015-10-01 to 2026-11-22 |
| `aluminium price India` | 100 | 11:46:25 | 2026-02-18 to 2026-12-11 |
| `India aluminium import duty` | 100 | 11:46:33 | 2026-01-21 to 2026-12-12 |

## Units

No numbers or units; each row is a headline. Times are GMT: `published` looks like `Fri, 11 Dec 2026 18:31:57 GMT`, and the channel `updated` time (for example `Sat, 12 Dec 2026 11:46:19 GMT`) is GMT too. Convert to IST (plus 5 hours 30 minutes) before taking a date; 18:31 GMT on 11 December is already 12 December in India.

## Earliest date

There is no fixed start. A query returns whatever Google judges relevant, and the oldest entry depends on the query: 2015-10-01 for `MCX aluminium`, 2026-02-18 for `aluminium price India` and 2026-01-21 for `India aluminium import duty`. So this feed is not a source for old news, and "the last N days" cannot be assumed. History starts the day collection starts.

## Rows per day

Not a daily series. One query returns at most 100 entries (a cap: two of the three queries returned exactly 100, the third returned 82), and the entries are spread over months. The order is Google's relevance order, not newest first: none of the three feeds is sorted by date. Dedupe on the entry link or id, and keep `first_seen_at` for when we saw it.

## Quirks

- **Titles end with ` - <Outlet>`.** All 82, 100 and 100 titles end with the outlet name, and it equals `source.title` (for example `... - BigMint`). Strip it before using the title as a headline.
- **Links are opaque.** `link` is `https://news.google.com/rss/articles/CBM...?oc=5`, a long Google token, not the publisher's URL. The links within one query are all distinct. For the same story across queries, see the dated correction bullet below.
- **Phase 2 correction (2026-12-12):** across the three spike captures the same story carried the same entry id (`id`, which equals the token in the link) in different searches; the pairwise shared ids were 6, 0 and 18 (union 258 of 282 entries). This replaces the earlier claim that the link differs between queries. The archive therefore de-duplicates on the entry id, never on title: the same title from the same outlet can be two real stories with different ids and dates. Adding `when:7d` to the query limits the results to about the last 7 days (Phase 2 research, Pattern 4; for example `RBI monetary policy when:7d` returned 100 entries, the cap, with the oldest 6.9 days old).
- **`published_parsed` parses here.** Every entry in all three captures has a parsed GMT date. This differs from the RBI, SEBI and PIB feeds, where `published_parsed` is not available.
- **Rate limit.** At 8 seconds between requests the three queries all returned HTTP 200. The research saw HTTP 429 (a 1.1 KB body) on the fifth request in quick succession (research, not re-observed). The runner stops on a 429; a loader should back off and skip, not retry in a loop.
- **Broad queries mix years.** The 100 entries of `MCX aluminium` reach back to 2015; a date filter in the loader is needed.
- **Differences from the research:** none for counts (82, 100, 100 matched) and entry keys. The third query here is `India aluminium import duty`; the research also ran `RBI repo rate` and `aluminium when:7d`, not repeated here.

## How to refetch

```
uv run python -X utf8 scripts/source_spike.py gnews
uv run python -X utf8 scripts/source_spike.py gnews --query "MCX aluminium"
```

8 seconds between queries and a stop on the first 429. Spike usage on 2026-12-12 was 3 requests. No account or key.

## Raw sample

Committed fixture: `tests/fixtures/rss/gnews.xml`, sha256 `5788a33989ebf5007e143454f6889c18183e166afbf2ccabea2066ae3a362d0f` (the first 3 of the 82 `MCX aluminium` items, cut at the byte level after a whole item).

Git-ignored raw files on this PC (sha256 and fetch time from the manifest):

- `data/raw/spike/gnews/gnews_20261212T114617_3c7bc9.xml`, sha256 `d2348e10184827be212578e9448775ae50c37b5a9faa1423982daf94d7b7d7ed`, fetched 2026-12-12T11:46:18Z (`MCX aluminium`).
- `data/raw/spike/gnews/gnews_20261212T114625_b2327d.xml`, sha256 `d41b57e2182141760323db33fcb1b67556ca05b01bde3fea8759cc836486f6b1`, fetched 2026-12-12T11:46:25Z (`aluminium price India`).
- `data/raw/spike/gnews/gnews_20261212T114633_eff94a.xml`, sha256 `87a77cb0f0da05c5c346a4547d5ab2ae21e108e3f406b485e30a651011573949`, fetched 2026-12-12T11:46:33Z (`India aluminium import duty`).
