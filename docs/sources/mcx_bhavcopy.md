Research tool for personal use, not investment advice.

# MCX bhavcopy (daily futures and options prices)

Captured: 2026-12-12T11:47:53Z (manifest source `mcx-bhavcopy`, the page with the 2026-12-11 snapshot). The past-date probe was fetched 2026-12-12T11:49:08Z (manifest source `mcx-bhavcopy-past`). Two page scripts were read at 2026-12-12T11:48:30Z and 2026-12-12T11:48:40Z (manifest source `mcx-asset`).

What this is: MCX's daily bhavcopy (end-of-day prices for every contract). Facts below are what the capture shows. A fact taken from the research and not re-observed carries the suffix "(research, not re-observed)".

Past-date bhavcopy: untested at the likely-correct URL. The one probe went to `/GetDateWiseBhavCopy` and got MCX's own HTML 404 page, which most likely means the URL was wrong, not that history is missing. See "Quirks" for the evidence and the retry that needs Ankesh's go-ahead.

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
- Past dates: MCX's page script offers a date picker with minimum 2003-01-01 (research, not re-observed: this comes from `BhavCopy.js`, which was read in an earlier research session and not re-fetched in this phase). Whether the server returns data that far back is untested; see Quirks.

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
  - **Next step, needs Ankesh's go-ahead (not given yet):** on or after 2026-12-13 IST, one warm-up plus one request: `uv run python -X utf8 scripts/source_spike.py mcx-bhavcopy-past --date 2019-03-01 --date-format dd/mm/yyyy` (the default endpoint is now the page-relative one). If it works, record the date format, the response envelope and how far back it goes here, and Phase 2 can backfill missed nights. Until then, plan as if history starts the day collection starts, and keep the manual bhavcopy CSV import from docs/PLAN.md as the fallback if MCX changes or blocks the site.
- **MCX website pages versus the library endpoints.** The MCX website itself (`www.mcxindia.com` pages fetched by a web tool) returned HTTP 403 in the events research of plan 01-03 (one request, MCX was not contacted again). The `mcx-data` endpoints answered with HTTP 200 for every request in plan 01-06, within the rate guard, with no 403 in 11 MCX requests. So a 403 seen through a web tool says nothing about whether the library endpoints work; keep the guard on every MCX request anyway.
- **Where the capture differs from the research.** None for this source: 17,815 rows, 12 aluminium rows and the contract list matched the research.

## How to refetch

```
uv run python -X utf8 scripts/source_spike.py mcx-bhavcopy
```

One warm-up GET plus one page request, 2 MCX requests. Guard limits, enforced by `RateGuard` and shared across runs: 10 seconds between MCX requests, at most 12 MCX requests per IST day, stop on a 403 or 404, then a 600 second cooldown. Never loop retries against MCX. The page returns today's snapshot only, so a missed day cannot be re-fetched through this page; that is why whether Phase 2 keeps the daily raw file is an open call (see README, N4).

To read a page script (for example to look for `convertDateFormat`), `scripts/source_spike.py mcx-asset --path /assets/js/global.js`; from Git Bash set `MSYS_NO_PATHCONV=1` first or the path is rewritten to `C:/Program Files/Git/...` and refused.

## Raw sample

Committed fixture: `tests/fixtures/mcx_bhavcopy/today_aluminium.json`, sha256 `19be1b4e8fdf59557a64c85da59bf0d5fcb203c6ecb08756d0d0b853075086e4` (the 12 ALUMINIUM and ALUMINI rows plus 3 CARDAMOM rows, symbols still padded). There is no fixture for a past date, because no past-date data was returned (see `tests/fixtures/README.md`, "Not created").

Git-ignored raw files on this PC (sha256 from the manifest and the fixtures README):

- `data/raw/spike/mcx_bhavcopy/mcx-bhavcopy_20261212T114753_42f953.html`, sha256 `6b544c2b34512fb90b552bba017fa742b96f33ae0ded1a87ca97617c63530aa3`, fetched 2026-12-12T11:47:53Z.
- `data/raw/spike/mcx_bhavcopy/mcx-bhavcopy_20261212T114753_42f953.json` (the 17,815 extracted rows), sha256 `0bcf41b5792004326d28a09ca7d869fe608658c66cfd87169be35e9a67b78482`.
- `data/raw/spike/mcx_bhavcopy/mcx-bhavcopy-past_20261212T114908_770314.json` (the 404 page, saved with a .json name), sha256 `84d8a6ce9fdd17438ee2cf7e45b74eb04e2b669e264eee4960df4185df3283b0`.
