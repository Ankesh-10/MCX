Research tool for personal use, not investment advice.

# RBI RSS feeds (press releases and notifications)

Captured: 2026-12-12T11:45:48Z (press releases) and 2026-12-12T11:45:51Z (notifications), manifest source `rss`.

What this is: two RSS feeds from the Reserve Bank of India. Facts below are what the capture shows. A fact taken from the research and not re-observed carries the suffix "(research, not re-observed)".

## Columns

| Feed | URL (HTTP 200, `text/xml`) | Bytes | Items |
|------|----------------------------|-------|-------|
| Press releases | `https://rbi.org.in/pressreleases_rss.xml` | 86,542 | 10 |
| Notifications | `https://rbi.org.in/notifications_rss.xml` | 222,707 | 10 |

The `www.` form of the press-release URL also works (research, not re-observed). `https://www.rbi.org.in/Scripts/Rss.aspx` is an HTML page, not a feed (research, not re-observed). No redirect happened: the final URL equals the request URL in both captures.

Both are RSS 2.0, UTF-8, and **start with a byte-order mark** (EF BB BF), which a parser must tolerate. Channel titles are `PRESS RELEASES FROM RBI` and `NOTIFICATIONS FROM RBI`; the channel copyright is "Copyright Reserve Bank of India. All Rights Reserved."

Each item has only `title`, `link`, `published` (feedparser name for `pubDate`) and `summary` (the `description`). There is **no `guid`**, so feedparser gives no `id`: use the `link` as the identity. Links are unique within each feed (10 of 10) and look like `http://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64189` (press release) and `http://www.rbi.org.in/scripts/NotificationUser.aspx?Id=13785&Mode=0` (notification). The `summary` is an HTML `<table>` with the document's text, 1,596 characters on the first press release and 2,201 on the first notification, so strip HTML before using it.

## Units

Text only, no numbers. The `published` value is a date and time with **no time zone**, for example `Fri, 11 Dec 2026 19:10:00`.

## Earliest date

Only the latest items are in the feed. Press releases: 10 items, all dated Friday 2026-12-11, from 17:00:00 to 19:10:00. Notifications: 10 items from Friday 2026-12-04 11:20:00 to Thursday 2026-12-10 18:00:00. There is no archive here. A busy day can scroll items out of a 10-item window between two nightly runs (the research saw press releases spanning two days), so a gap is possible. History starts the day collection starts.

## Rows per day

Not a daily series. The press-release feed held 10 items on one day in this capture; the notification feed held 10 items over 3 distinct dates (4, 8 and 10 December). On the first notification page several items share the same time (`Thu, 10 Dec 2026 18:00:00`).

## Quirks

- **The date has no time zone and `published_parsed` is None.** feedparser could not parse `Fri, 11 Dec 2026 19:10:00` (no zone) and gives `published_parsed = None` for all 10 items of both feeds. Do not use `published_parsed` for this source.
- **Phase 2 date rule:** store the raw `published` string; parse it as `Asia/Kolkata`. That the feed uses Indian time is an assumption: the times (17:00 to 19:10 on a working day) look like IST, but the feed does not say so (research, not re-observed).
- **No guid.** Dedupe on the link.
- **Notification summaries are long HTML** (the notification feed is 222,707 bytes for 10 items).
- **Titles contain real Unicode** (for example an en dash in `Reserve Bank of India (Rural Co-operative Banks – Concentration Risk Management) Repeal Directions, 2026`), so decode as UTF-8 and do not print to a Windows console without `-X utf8`.
- **Differences from the research:** the research capture of the press-release feed was 60,093 bytes and spanned 2026-12-10 15:40 to 2026-12-11 14:20; this capture, taken later, is 86,542 bytes of 11 December items. That is the feed moving on, not a change of format. Item counts (10 and 10) and the date shape matched.

## How to refetch

```
uv run python -X utf8 scripts/source_spike.py rss
uv run python -X utf8 scripts/source_spike.py rss --url https://rbi.org.in/pressreleases_rss.xml
```

The first form fetches the RBI, SEBI and PIB feeds, one request each (4 feeds in the default list). Spike usage on 2026-12-12 was 5 requests across these feeds and the PIB listing page. No account or key.

## Raw sample

Committed fixtures (the first items of the feed, cut at the byte level after a whole item; the byte-order mark is kept):

- `tests/fixtures/rss/rbi_press.xml`, sha256 `45affa7344727bf21fffb39c63003ed2e218cc5000e5e48ec25de080dd63396b` (3 of 10 items).
- `tests/fixtures/rss/rbi_notifications.xml`, sha256 `5269af9b83637484b407e13d291701742f3bafebdbcf610529324ecb370f3d6b` (2 of 10 items).

Git-ignored raw files on this PC (sha256 and fetch time from the manifest):

- `data/raw/spike/rss/rss_20261212T114548_b506ae.xml`, sha256 `7a44bd80e2502311f75bbe197b8e8db6b251e6e5d4b93b03699728706dcfa8ae`, fetched 2026-12-12T11:45:48Z.
- `data/raw/spike/rss/rss_20261212T114551_156d13.xml`, sha256 `66b977bd044b70c53b3d37d9a3cc7b338d07603667a82c448ddc2941be98c0fc`, fetched 2026-12-12T11:45:51Z.
