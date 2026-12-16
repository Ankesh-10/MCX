Research tool for personal use, not investment advice.

# MCX bhavcopy (daily futures and options prices)

Captured: 2026-12-12T11:47:53Z (manifest source `mcx-bhavcopy`, the page with the 2026-12-11 snapshot). The past-date probe was fetched 2026-12-12T11:49:08Z (manifest source `mcx-bhavcopy-past`). Two page scripts were read at 2026-12-12T11:48:30Z and 2026-12-12T11:48:40Z (manifest source `mcx-asset`).

What this is: MCX's daily bhavcopy (end-of-day prices for every contract). Facts below are what the capture shows. A fact taken from the research and not re-observed carries the suffix "(research, not re-observed)".

Past-date bhavcopy: works for a recent date. The one retry on 2026-12-15 IST asked the page-relative URL `/market-data/bhavcopy/GetDateWiseBhavCopy` for 2026-11-30 and got HTTP 200 JSON, 168 FUTCOM rows, every row dated 11/30/2026. The first probe's 404 was a wrong URL, not missing history. How far back history goes is still unknown. See "Quirks", "Retry result".

## Columns

How the data arrives: `GET https://www.mcxindia.com/market-data/bhavcopy` returns an HTML page (7,112,893 bytes) that holds the whole day's bhavcopy as JSON inside `<div id="bhavcopy-data" style="display:none;">`. The page also has a hidden input `hdnUCDate` with value `11/12/2026` (dd/mm/yyyy, the latest session). The page gives today's (latest) snapshot only: in the capture all 17,815 rows have the same `Date` (`12/11/2026`). `mcx-data` 1.2.0 has no date parameter (research, not re-observed).

The 17 raw columns as captured, with the Python type of the value:

| Column | Type | Example (ALUMINIUM 31DEC2026) |
|--------|------|-------------------------------|
| `sLTT` | null | `None` (null on the aluminium rows) |
| `Date` | str | `12/11/2026` (MM/DD/YYYY) |
| `Symbol` | str | `ALUMINIUM    ` (right-padded) |
| `ExpiryDate` | str | `31DEC2026` |
| `Open` | float | 297.15 |
| `High` | float | 300.25 |
| `Low` | float | 295.0 |
| `Close` | float | 297.9 |
| `PreviousClose` | float | 299.55 |
| `Volume` | int | 1392 |
| `VolumeInThousands` | str | `6960.000 KGS  ` |
| `Value` | float | 20683.75 |
| `OpenInterest` | int | 4199 |
| `DateDisplay` | str | `11 Dec 2026` |
| `InstrumentName` | str | `FUTCOM` |
| `StrikePrice` | float | 0.0 |
| `OptionType` | str | `-` (for futures) |

`mcx-data` drops `sLTT` and `DateDisplay` (research, not re-observed). Size of the capture: 17,815 rows, OPTFUT 16,914, OPTIDX 734, FUTCOM 161, FUTIDX 6; 29 distinct FUTCOM symbols (ALUMINI, ALUMINIUM, CARDAMOM, COPPER, COTTON, COTTONOIL, CRUDEOIL, CRUDEOILM, ELECDMBL, GOLD, GOLDGUINEA, GOLDM, GOLDPETAL, GOLDTEN, KAPAS, LEAD, LEADMINI, MENTHAOIL, NATGASMINI, NATURALGAS, NICKEL, SILVER, SILVER100, SILVERM, SILVERMIC, STEELREBAR, SUNOIL, ZINC, ZINCMINI). The only aluminium rows are FUTCOM; there are no option rows for aluminium.

## Units

- Prices (`Open`, `High`, `Low`, `Close`, `PreviousClose`) are Rupees per kg, on the same scale as spot (ALUMINIUM near-month close 297.90 against spot 305.00 on 2026-12-11). The unit is not stated in the response; this is read from the size of the numbers (research, not re-observed).
- `Volume` is a count of lots, an integer in this capture (plan 01-08 found it an integer, not text; the loader should still accept text).
- `VolumeInThousands` is text such as `6960.000 KGS  ` (trailing spaces). It is the traded quantity in thousands of kg, which is tonnes.
- `Value` is consistent with Rupees lakh (for ALUMINIUM near-month: 6,960 tonnes at about Rs 297 per kg is about Rs 2,068 million, and `Value` is 20683.75). MCX does not state the unit in the response; this is inferred from the numbers.
- ALUMINIUM and ALUMINI are different contracts (lot evidence). For ALUMINIUM near-month `Volume` is 1,392 and `VolumeInThousands` is 6,960, a factor of 5 (this holds for all three traded ALUMINIUM months: 373 and 1,865, 8 and 40). For ALUMINI near-month `Volume` is 3,519 and `VolumeInThousands` is 3,519, a factor of 1 (878 and 878, 69 and 69). So one ALUMINIUM lot is 5 tonnes and one ALUMINI lot is 1 tonne. This is derived from the observed values, not read from an MCX contract specification.
- **ALUMINIUM is the standard aluminium contract. ALUMINI is the mini.** The watchlist uses `ALUMINIUM`.

## Earliest date

- The page holds one day only: 2026-12-11 in this capture. The saved history therefore starts the day collection starts (docs/PLAN.md says the same).
- Past dates: the server returned data for 2026-11-30 when asked on 2026-12-15 (see Quirks, "Retry result"). MCX's page script offers a date picker with minimum 2003-01-01 (research, not re-observed: this comes from `BhavCopy.js`, which was read in an earlier research session and not re-fetched in this phase). How far back the server goes is untested: only one recent date (D-08) was tried.

## Rows per day

- One snapshot per trading day, all instruments: 17,815 rows on 2026-12-11.
- FUTCOM has 161 rows (29 symbols). ALUMINIUM has 6 contracts and ALUMINI has 6 contracts, the same six expiries: 31DEC2026, 29JAN2027, 26FEB2027, 31MAR2027, 30JUN2027, 30SEP2027. That is 12 aluminium rows per day.
- Each daily row is one contract. Keep every contract row; derive the near month in a view later.

## Quirks

- **Date is MM/DD/YYYY.** `"12/11/2026"` is 11 December 2026 (month first). `DateDisplay` carries `11 Dec 2026`. The page's `hdnUCDate` is dd/mm/yyyy (`11/12/2026`), so the two formats differ on the same page. `mcx_quirks.parse_bhavcopy_date` uses `%m/%d/%Y`.
- **Symbols are padded.** `Symbol` is right-padded with spaces to a fixed width (13 characters in this capture: `ALUMINIUM    `, `ALUMINI      `). Strip before comparing; `mcx_quirks.clean_symbol` does. Note `ALUMINI` is a prefix of `ALUMINIUM`, so match the stripped name exactly, never by prefix.
- **Far contracts are untraded settlement rows.** Only the nearest three expiries traded for each of ALUMINIUM and ALUMINI (31DEC2026, 29JAN2027, 26FEB2027). 31MAR2027, 30JUN2027 and 30SEP2027 have `Open`, `High`, `Low` all 0.0, `Volume` 0, `OpenInterest` 0 and `Close` equal to `PreviousClose`. That is a settlement price, not a trade, and must not be treated as one. `mcx_quirks.is_traded` is the test.
- **Near-month rule.** The near month is the nearest expiry with `Volume > 0` and `OpenInterest > 0`. Expiry is the last business day of the month (31DEC2026, 29JAN2027, 26FEB2027 observed), so the roll is monthly.
- **ALUMINIUM near-month on 2026-12-11:** Open 297.15, High 300.25, Low 295.00, Close 297.90, PreviousClose 299.55, Volume 1392, Value 20683.75, OpenInterest 4199. ALUMINI near-month: Open 300.15, High 301.90, Low 296.50, Close 299.50, PreviousClose 301.15, Volume 3519, OpenInterest 1984.
- **The page is large (7.1 MB).** The fetch took one warm-up request plus one page request. If a fetched page lacks the `bhavcopy-data` element, the spike runner treats it as a possible challenge page and starts the cooldown (not exercised live).
- **Past-date bhavcopy: the facts.**
  - The probe (manifest source `mcx-bhavcopy-past`, 2026-12-12T11:49:08Z) requested `GET https://www.mcxindia.com/GetDateWiseBhavCopy?InstrumentName=FUTCOM&fromDate=01%2F03%2F2019`. Parameters: `InstrumentName=FUTCOM`, `fromDate=01/03/2019`, written dd/mm/yyyy because the date-format function could not be located.
  - The answer was HTTP 404 with content type `text/html`, 66,750 bytes, sha256 `84d8a6ce9fdd17438ee2cf7e45b74eb04e2b669e264eee4960df4185df3283b0`. It was MCX's own HTML 404 page, not an access-denied page. No rows came back.
  - `GetData` in the saved `data.js` (manifest source `mcx-asset`, sha256 `f341883da990ff537ce68f0e26a74d982a1470ba75ce3c6c344674bccc6be01d`) builds the URL as `location.origin + path + MethodName`, where `path` is `location.pathname`. On the page `/market-data/bhavcopy` that gives `/market-data/bhavcopy/GetDateWiseBhavCopy`, not the root-relative `/GetDateWiseBhavCopy` that was tried. So the 404 most likely says "wrong URL", not "no history". That conclusion is an inference from the script; it has not been tried.
  - The method name `GetDateWiseBhavCopy`, its parameters (`InstrumentName`, `fromDate`), the commodity-wise range method `GetCommoditywiseBhavCopy` and the 2003-01-01 minimum come from `BhavCopy.js` (research, not re-observed).
  - The `fromDate` format is unknown. `convertDateFormat` is not defined in `data.js` or `market-data.js`, the two scripts read. Other scripts named on the page: `/assets/js/global.js`, `/assets/customjs/Developer.js`, `/assets/js/header.js`.
  - Not retried: the project rule is no retry after a block, MCX was in its 600 second cooldown and 11 of the 12 daily MCX requests were used.
  - **Retry result (D-01, D-08, 2026-12-15 IST):** Ankesh said "go" (date 2026-11-30, confirmed twice on 2026-12-15, 11:44 and 11:53 IST). One warm-up plus one request ran at 2026-12-15T06:24:22Z and 06:24:28Z through the unmodified Phase 1 RateGuard (MCX count 2 of 12 that IST day). Command: `uv run --frozen python -X utf8 scripts/source_spike.py mcx-bhavcopy-past --date 2026-11-30 --date-format dd/mm/yyyy` (exit 0, not repeated).
    - Request: `GET https://www.mcxindia.com/market-data/bhavcopy/GetDateWiseBhavCopy?InstrumentName=FUTCOM&fromDate=30%2F11%2F2026`. Parameters: `InstrumentName=FUTCOM`, `fromDate=30/11/2026` (dd/mm/yyyy; with day 30 a month-first reading is impossible, so this format is confirmed as the one the server reads as day first).
    - Answer: HTTP 200, content type `application/json; charset=utf-8`, 56,589 bytes, sha256 `47ef296e9eb322171e15781ab93f98e475add4ae45302d6e72e7d68c1da06476`, manifest outcome `ok`.
    - Envelope: top-level keys `IsSuccess` (true), `Message` ("Request was successful"), `Data` (a plain list of rows, not the nested `{"Data": {"Data": [...]}}` form), `Metadata` (null). The rows have the same 17 columns as the page's snapshot (`sLTT` null, `Date`, `Symbol`, `ExpiryDate`, `Open`, `High`, `Low`, `Close`, `PreviousClose`, `Volume`, `VolumeInThousands`, `Value`, `OpenInterest`, `DateDisplay`, `InstrumentName`, `StrikePrice`, `OptionType`), symbols still right-padded.
    - Rows: 168, all `InstrumentName` FUTCOM, 29 distinct symbols (the same 29 as the page). ALUMINIUM 7 rows and ALUMINI 7 rows (14 aluminium rows).
    - Date values: one distinct value, `11/30/2026` (MM/DD/YYYY), on all 168 rows; `DateDisplay` is `30 Nov 2026` on all. Parsed with `%m/%d/%Y` it equals the requested date 2026-11-30. So the server honoured `fromDate`.
    - Difference from the page snapshot: the past-date answer has 7 contracts per aluminium symbol, not 6, because it includes the contract expiring that day (30NOV2026) alongside 31DEC2026, 29JAN2027, 26FEB2027, 31MAR2027, 30JUN2027 and 30SEP2027. ALUMINIUM 30NOV2026 had Volume 60, OpenInterest 49 on its last day. The near-month rule (nearest expiry with Volume > 0 and OpenInterest > 0) therefore picks the expiring 30NOV2026 contract on that date, a thin one (Volume 60) next to 31DEC2026 (Volume 1480). One day shows that the expiry-day contract is present; whether it is always present on expiry day is not established. Also on that date ALUMINIUM 26FEB2027 is an untraded settlement row, while ALUMINI 26FEB2027 traded (Volume 1), so which far months trade varies by day and `mcx_quirks.is_traded` must be applied per row.
    - ALUMINIUM on 2026-11-30: 30NOV2026 (expiring) Open 307.00, High 311.35, Low 305.00, Close 305.80, PreviousClose 308.20, Volume 60, OpenInterest 49; 31DEC2026 Open 304.05, High 304.55, Low 298.80, Close 300.70, PreviousClose 303.55, Volume 1480, OpenInterest 4577.
    - D-08 trade-off: one recent date (2026-11-30, 15 days back) was tested. It says recent gaps can be filled by date. It does not say how far back history goes; that stays unknown, and one request does not establish it.
    - Phase 2 next: the label is "works", so plan 02-12 builds the 30-day catch-up (D-02, D-03). Keep the manual bhavcopy CSV import from docs/PLAN.md as the fallback if MCX changes or blocks the site.
- **MCX website pages versus the library endpoints.** The MCX website itself (`www.mcxindia.com` pages fetched by a web tool) returned HTTP 403 in the events research of plan 01-03 (one request, MCX was not contacted again). The `mcx-data` endpoints answered with HTTP 200 for every request in plan 01-06, within the rate guard, with no 403 in 11 MCX requests. So a 403 seen through a web tool says nothing about whether the library endpoints work; keep the guard on every MCX request anyway.
- **Where the capture differs from the research.** None for this source: 17,815 rows, 12 aluminium rows and the contract list matched the research.

## How to refetch

```
uv run python -X utf8 scripts/source_spike.py mcx-bhavcopy
```

One warm-up GET plus one page request, 2 MCX requests. Guard limits, enforced by `RateGuard` and shared across runs: 10 seconds between MCX requests, at most 12 MCX requests per IST day, stop on a 403 or 404, then a 600 second cooldown. Never loop retries against MCX. The page returns today's snapshot only, so a missed day cannot be re-fetched through this page; the date-wise endpoint can fetch a past date (see "Retry result"), and that is how Phase 2 plans to catch up missed nights. The catch-up runs after a new snapshot and, since 2026-12-16, on the later daily runs too (at most 4 past dates per run, 12 MCX requests per IST day in all). Whether Phase 2 also keeps the daily raw file is a separate call (see README, N4).

To fetch one past date (one warm-up plus one request, the same guard): `uv run --frozen python -X utf8 scripts/source_spike.py mcx-bhavcopy-past --date YYYY-MM-DD --date-format dd/mm/yyyy`.

To read a page script (for example to look for `convertDateFormat`), `scripts/source_spike.py mcx-asset --path /assets/js/global.js`; from Git Bash set `MSYS_NO_PATHCONV=1` first or the path is rewritten to `C:/Program Files/Git/...` and refused.

## Raw sample

Committed fixture: `tests/fixtures/mcx_bhavcopy/today_aluminium.json`, sha256 `19be1b4e8fdf59557a64c85da59bf0d5fcb203c6ecb08756d0d0b853075086e4` (the 12 ALUMINIUM and ALUMINI rows plus 3 CARDAMOM rows, symbols still padded). Past-date fixture: `tests/fixtures/mcx_bhavcopy/past_date.json` (the 14 ALUMINIUM and ALUMINI rows of the 2026-11-30 retry plus 3 other FUTCOM rows, symbols still padded); see `tests/fixtures/README.md`.

Git-ignored raw files on this PC (sha256 from the manifest and the fixtures README):

- `data/raw/spike/mcx_bhavcopy/mcx-bhavcopy_20261212T114753_42f953.html`, sha256 `6b544c2b34512fb90b552bba017fa742b96f33ae0ded1a87ca97617c63530aa3`, fetched 2026-12-12T11:47:53Z.
- `data/raw/spike/mcx_bhavcopy/mcx-bhavcopy_20261212T114753_42f953.json` (the 17,815 extracted rows), sha256 `0bcf41b5792004326d28a09ca7d869fe608658c66cfd87169be35e9a67b78482`.
- `data/raw/spike/mcx_bhavcopy/mcx-bhavcopy-past_20261212T114908_770314.json` (the 404 page, saved with a .json name), sha256 `84d8a6ce9fdd17438ee2cf7e45b74eb04e2b669e264eee4960df4185df3283b0`.
- `data/raw/spike/mcx_bhavcopy/mcx-bhavcopy-past_20261215T062428_6c6245.json` (the 2026-11-30 retry, 168 rows, 56,589 bytes), sha256 `47ef296e9eb322171e15781ab93f98e475add4ae45302d6e72e7d68c1da06476`, fetched 2026-12-15T06:24:28Z.
