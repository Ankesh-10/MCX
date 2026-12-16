Research tool for personal use, not investment advice.

# MCX aluminium spot

Captured: 2026-12-11 data, fetched 2026-12-12T11:47:13Z (spot archive 2016 to today), 2026-12-12T11:47:23Z (pre-2016 probe) and 2026-12-12T11:47:33Z (recent spot), all from the manifest `data/raw/spike/manifest.json`.

What this is: the MCX "spot market price" series for aluminium, read through the `mcx-data` library's endpoints `GetSpotMarketArchive` (history) and `GetSpotMarketPrice` (latest). Facts below are what the capture shows. A fact taken from the research and not re-observed carries the suffix "(research, not re-observed)".

## Columns

Archive response envelope keys: `IsSuccess` (true), `Message` ("Request was successful"), `Data` (list of rows), `Metadata` (null in this capture).

Raw fields of each row (11, the same in the archive and the recent response):

| Raw field | Example (2026-12-11) | Meaning |
|-----------|----------------------|---------|
| `symbol` | `ALUMINIUM` | commodity name (see Quirks for ALUMINIUM vs ALUMINI) |
| `unit` | `1 KGS` | price unit |
| `location` | `RAIPUR` | spot centre the price belongs to |
| `todaysSpotPrice` | `305.0` (float) | the one price of the row |
| `date` | `/Date(1796990082370)/` | epoch milliseconds, a true UTC instant |
| `FormattedDate` | `11 Dec 2026` | the date as MCX shows it (IST) |
| `FormattedTime` | `17:24` | the time as MCX shows it (IST) |
| `change` | `-1.0` (float) | a change figure; meaning unclear, see Quirks |
| `_changeSign` | `-` | one of `+`, `-`, `=` |
| `enSymbol`, `enlocation` | `null` in the archive | filled in the recent response only |

The `mcx-data` library renames these to `Commodity, Unit, Location, Spot Price (Rs.), Up/Down, Date` and drops `FormattedDate` and `FormattedTime` (research, not re-observed: the spike read the raw JSON and did not run the library). Phase 2 should read `FormattedDate` from the raw JSON or convert the epoch to IST.

The recent response is a nested envelope: `Data.Data` (30 rows, every commodity and location) and `Data.Summary` (`AsOn` epoch ms, `Count` 30, `Status` null). It holds both `ALUMINIUM` and `ALUMINI` at RAIPUR, each at 305.0 on 2026-12-11. The archive response is a flat `Data` list for the one product asked for.

## Units

- `unit` is `1 KGS` on all 4,496 archive rows, so the price is Rupees per kg (read from the unit string). On 2026-12-11 aluminium spot was 305.00.
- Spot has one price per row (`todaysSpotPrice`). There is no open, high, low or close, so this series is a single indicative value per session and is drawn as a line, not as candles.
- Spot and futures are different things. On 2026-12-11 spot at RAIPUR was 305.00 and the near-month ALUMINIUM future (31DEC2026) closed at 297.90 in the bhavcopy capture, about 2.4% apart. That is one day only; do not generalise it. Do not splice spot with futures.

## Earliest date

- The 2016 capture asked from 01/01/2016 and the first row is 2016-01-01 (a Friday, MUMBAI), the last 2026-12-11.
- The pre-2016 probe (manifest source `mcx-spot-pre2016`) asked from 01/01/2005 to 31/12/2015 and got HTTP 200 with 9,121 rows on 2,983 distinct dates. The earliest row is **2005-11-08**, the latest 2015-12-31, all MUMBAI. So MCX spot history for aluminium goes back to 2005-11-08. Nothing earlier was asked for in a range that started before 2005-01-01, so the true start is the first row returned, not a statement about what MCX holds.
- The 2016 capture is 4,496 rows on 2,795 distinct dates. Distinct dates per year: 2016 259, 2017 255, 2018 256, 2019 245, 2020 256, 2021 253, 2022 257, 2023 256, 2024 257, 2025 257, 2026 (to 12-11) 244.

## Rows per day

Rows are newest first. A date can have several rows, one per session, so Phase 2 must reduce to one value per date with an explicit rule (not decided here).

| Era | Rows per date (mean) | Typical session times (IST) |
|-----|----------------------|-----------------------------|
| 2016 | 2.33 | about 10:00 to 11:00 and 17:00 to 19:00 |
| 2017 and 2018 | 1.96 each | about 10:00 and 17:00 to 19:00 |
| 2019 to 2022 | 2.00, 1.79, 1.99, 1.64 | about 12:00 and 16:00 (2020 also 13:00) |
| 2023 to 2026 | 1.00 to 1.01 | mostly 17:00 to 18:00 |

(The session times are the most common IST hours of `FormattedTime` in each year of the capture, not a published schedule.)

- Rows per date in the 2016 capture: 1 row on 1,219 dates, 2 on 1,507, 3 on 18, 4 on 47, 5 on 3, 6 on 1.
- On the 1,507 two-row dates the two prices differ on 1,457 of them. The mean absolute difference is Rs 1.53 and the largest is Rs 25.80.
- 100 pairs of rows fall within 10 seconds of each other with an identical price (98 in 2016, 2 in 2019). They are duplicate publications of the same session.
- The pre-2016 era is denser: mean rows per date was 2.2 in 2005 and 2006, 1.8 in 2008, 2.7 in 2009 and 3.6 to 3.9 from 2010 to 2015 (4 rows on 1,516 of the 2,983 dates).
- Weekends: 2016 onward has 6 weekend dates, 2016-10-30 (Sun), 2019-10-27 (Sun), 2020-02-01 (Sat), 2020-11-14 (Sat), 2023-11-12 (Sun) and 2026-11-08 (Sun). Before 2016 there are 388 weekend dates (387 Saturdays and 1 Sunday), so a trading calendar must not assume Monday to Friday.

## Quirks

- **Which name is aluminium.** The capture only holds `symbol = ALUMINIUM` in the archive. The recent response lists `ALUMINIUM` and `ALUMINI` side by side. ALUMINIUM is the standard contract and ALUMINI the mini; the evidence is in `mcx_bhavcopy.md` (lot evidence). The seed config uses `ALUMINIUM`.
- **The time field is UTC.** `date` is an epoch-milliseconds instant. The `mcx-data` library shows it as text such as `2026-12-11 11:54:42`, which is UTC wall-clock time (research, not re-observed). In this capture, UTC plus 5 hours 30 minutes equals MCX's own `FormattedTime` and `FormattedDate` on all 4,496 rows, and the UTC date equals the IST date on all 4,496 rows (0 mismatches). That is luck, not a rule: a session before 05:30 IST would fall on the previous UTC date. Store the IST date (`FormattedDate`, or `mcx_quirks.ist_date_from_epoch_ms`), never the raw UTC text.
- **The location changes and the series jumps with it.** MUMBAI from 2016-01-01 to 2019-02-28 (1,690 rows), THANE from **2019-03-01** to 2021-02-26 (945 rows), RAIPUR from **2021-03-01** to 2026-12-11 (1,861 rows). The switch days are exact month boundaries. Using the last row of each date, the step at the switch is 134.75 (MUMBAI, 2019-02-28) to 152.30 (THANE, 2019-03-01), +13.02%, the largest daily move in the capture (the next largest is -9.21%), and 184.35 (THANE, 2021-02-26) to 175.10 (RAIPUR, 2021-03-01), -5.02%. These are location steps, not market moves. Both switches are confirmed by MCX circulars (browser check, 2026-12-16): MCX/TRD/003/2019 of 2019-01-02 changes aluminium from the March 2019 contract to compulsory delivery with the price quoted "Ex-Warehouse Thane district" (https://www.mcxindia.com/docs/default-source/circulars/english/2019/january/mcxtrd0032019---modifications-in-aluminium-zinc-futures-contractsgu8cbb88a3-0669-4061-a744-6ac1442b287b.pdf); MCX/MCXCCL/968/2020 of 2020-12-23 moves the base delivery centre from Thane to Raipur district (Chhattisgarh) from the March 2021 contract and switches the reference spot polling to Raipur from 2021-03-01 (https://www.mcxindia.com/docs/default-source/circulars/english/2020/december/circular-968---2020gu9f85c108-b846-4bf5-b550-19cec1cd3538.pdf). Phase 3 needs one documented rule, such as excluding those two return days. 2019-03-04 has no rows (a market holiday).
- **Up/Down is a sign flag.** The raw `_changeSign` is `+` (1,828 rows), `-` (1,773) or `=` (895). Using the last row per date it agrees with the sign of the day-to-day price change on 2,414 of 2,794 dates (86.4%), so do not use it as a price or as a check. The `change` float equals the day-to-day price difference (within 0.01) on only 225 of 2,794 dates, and its meaning is not known. For the same session on 2026-12-11 `change` is -1.0 in the archive and -0.6 in the recent response.
- **Zero-change days.** 7.3% of day-to-day moves are exactly zero (last row per date): prices are indicative and step-like.
- **Recent response holds every commodity.** `GetSpotMarketPrice` returned 30 rows for all commodities and locations, not one. A single row appears only after filtering to ALUMINIUM.
- **Weekend and holiday rows exist,** and a date with no row is a holiday, not a gap.
- Where the capture matches the research: 4,496 rows, 2,795 dates, the locations and the switch dates, the counts of weekend dates and the sign counts all matched exactly. The one difference is the research's wording that each session row was duplicated within 4 to 6 seconds throughout 2016 to 2018; the capture shows 100 such pairs, nearly all in 2016.

## How to refetch

```
uv run python -X utf8 scripts/source_spike.py mcx-spot
```

This runs one warm-up GET and three requests (spot archive from 2016, the pre-2016 probe, recent spot), 4 MCX requests in all. Guard limits, enforced by `RateGuard` and shared across runs through `data/raw/spike/rate_state.json`: 10 seconds between MCX requests, at most 12 MCX requests per IST day, stop on a 403 or 404, then a 600 second cooldown. Never loop retries against MCX. The endpoints are `https://www.mcxindia.com/GetSpotMarketArchive` (parameters `Product=ALUMINIUM`, `Location=ALL`, `fromDate` and `toDate` as dd/mm/yyyy, `Session=0`, `culture=en`) and `https://www.mcxindia.com/GetSpotMarketPrice?culture=en`.

## Raw sample

Committed fixtures (trimmed, whole rows only):

- `tests/fixtures/mcx_spot/archive_trimmed.json`, sha256 `cf09b1977e3c3b25e13df91d67e5ba2bab3737ac7bbeb5099f94a53d734308e6` (31 of 4,496 rows).
- `tests/fixtures/mcx_spot/recent.json`, sha256 `a3b3566ff23924e9886e2f39756bdd572550414292153af5f6208bc9984dbc27` (the full 30-row response).

Git-ignored raw files on this PC (sha256 from the manifest):

- `data/raw/spike/mcx_spot/mcx-spot-archive_20261212T114713_ada5f7.json`, sha256 `bb8312e30d097f3d6a986efc733f0362f7565685d483d83192ed967de1b9a0d9`, fetched 2026-12-12T11:47:13Z.
- `data/raw/spike/mcx_spot/mcx-spot-pre2016_20261212T114723_64c4ac.json`, sha256 `1bf6fa1032ea07fbee19799176d089dac1e6626c1e5fa35fa6319bcf78475739`, fetched 2026-12-12T11:47:23Z.
- `data/raw/spike/mcx_spot/mcx-spot-recent_20261212T114733_e9afb4.json`, sha256 `15ab42182351b1d6c6932e4738204e0551b0e30c8912fcc6d59dc1811e003913`, fetched 2026-12-12T11:47:33Z.
