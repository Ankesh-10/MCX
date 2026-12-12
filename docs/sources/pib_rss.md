Research tool for personal use, not investment advice.

# PIB press-release RSS feed

Captured: 2026-12-12T11:45:57Z (the feed, manifest source `rss`) and 2026-12-12T11:46:02Z (PIB's own RSS listing page, manifest source `rss-extra`).

What this is: the Press Information Bureau (Government of India) press-release feed. Facts below are what the capture shows. A fact taken from the research and not re-observed carries the suffix "(research, not re-observed)".

PIB feed decision: the v1 PIB source is the English all-ministry press-release feed `https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3` (20 items, English first title, HTTP 200, plan 01-06 capture); ministry-filtered feeds for Mines, Commerce and Industry, and Finance are a note-only follow-up for Phase 2 to decide, and the plan 01-06 probe of PIB's own listing page `https://www.pib.gov.in/ViewRss.aspx?reg=3&lang=1` (HTTP 200, 131,928 bytes) found Mines not listed (n/a, 0 items), Commerce and Industry not listed (n/a, 0 items) and Finance not listed (n/a, 0 items), because the listing has only three feeds (Press Releases ModId=6, Photos ModId=8, Features ModId=18) and no ministry feed, so no ministry feed URL was fetched.

## Columns

URL: `https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3` (HTTP 200, `text/xml`, 4,296 bytes, 20 items). The final URL equals the request URL: no redirect in this capture. RSS 2.0, UTF-8 with a byte-order mark. Channel title `Press Information Bureau`, channel copyright "Copyright 2009 - 2020 . All rights reserved."

Each item has **only `title` and `link`**. There is no date of any kind (no `published`, `updated` or `published_parsed`), no `guid` (no `id`) and no description. Links are unique (20 of 20) and look like `https://pib.gov.in/PressReleaseIframePage.aspx?PRID=2348782` (host without `www.`).

Why `&reg=3` is in the URL: the URL PIB itself lists, `https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3`, redirects twice and lands on `Lang=2&Regid=3&reg=48`, a Hindi feed with the same item count; adding `&reg=3` returned English titles directly (research, not re-observed: the redirect was not tried again in this phase). In this capture the first title is "India’s Alang Ship Recycling Yards Move Towards EU-Approved List, a First for non-OECD country", English. `Regid=0`, `1` and `2` return empty feeds, and ModId 8 and 18 are different modules; only ModId 6 is a press-release feed (research, not re-observed).

What PIB's listing page shows (manifest source `rss-extra`, outcome `empty` because it is HTML, not a feed): exactly three feeds, Press Releases (`ModId=6`), Photos (`ModId=8`) and Features (`ModId=18`), all `Lang=1&Regid=3`. The only mentions of Commerce and Finance are footer links to external ministry websites (`commerce.gov.in`, `dea.gov.in`), not feeds. The word "Mines" does not occur.

## Units

Text only: a headline and a link.

## Earliest date

Unknown from the feed, because items carry no date. The feed holds the latest 20 releases. There is no archive in the feed. The true date is on the release page: the research saw `Posted On: 12 DEC 2026 9:42AM by PIB Delhi` on a press-release page (research, not re-observed; no release page was fetched in this phase).

## Rows per day

Not a daily series and not countable per day, because the items are undated: 20 items in this capture. How many releases a day PIB publishes is not known from this feed.

## Quirks

- **No dates at all.** `published_parsed` is None, and so is every other date field. **Phase 2 date rule: PIB is undated, so use `first_seen_at` (the time the loader first sees the link).** A page fetch would give the true date but costs a request per item. Never trust `published_parsed` for this feed.
- **Language depends on the URL.** Without `&reg=3` the feed can land on Hindi (research, not re-observed). Check that the first title is English.
- **Only titles.** There is no description to read, and the stream covers every ministry, so a metals filter has only the title to work with.
- **No guid.** Dedupe on the link (`PRID` number).
- **The "Copyright 2009 - 2020" line** is in the channel as captured; it does not say anything about the licence for personal use. This is a personal, non-commercial tool.
- **Differences from the research:** the item count (20) matched. The research saw the listed URL redirect to a Hindi feed; this capture, using the `&reg=3` URL, did not redirect at all. The feed's items moved on (first `PRID` 2348782 here).

## How to refetch

```
uv run python -X utf8 scripts/source_spike.py rss --url "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3"
```

One request. Run without `--url` to fetch the RBI, SEBI and PIB feeds together. The listing page `https://www.pib.gov.in/ViewRss.aspx?reg=3&lang=1` can be fetched the same way (it is saved as `rss-extra`). No account or key.

## Raw sample

Committed fixture: `tests/fixtures/rss/pib.xml`, sha256 `fd9ef7124a61eda7a107ea259e7349c4a656d8265f3643badd478573f033ead1` (the first 3 of 20 items, cut at the byte level after a whole item).

Git-ignored raw files on this PC (sha256 and fetch time from the manifest):

- `data/raw/spike/rss/rss_20261212T114557_dfb1b3.xml`, sha256 `9d8ac67ca254b29d0ef6c4999984f4455965b7c1b6c81671b4556ca60b2015e7`, fetched 2026-12-12T11:45:57Z (the feed).
- `data/raw/spike/rss/rss-extra_20261212T114601_48599d.xml`, sha256 `5a5ee70a53dd8fef6e8b4693268aa0b9c2225667ed15ec72f13dc91c392fee26`, fetched 2026-12-12T11:46:02Z (the HTML listing page, 131,928 bytes).
