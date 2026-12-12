Research tool for personal use, not investment advice.

# Yahoo Finance daily prices (via yfinance)

Captured: 2026-12-12T11:46:44Z to 2026-12-12T11:46:56Z (manifest source `yahoo`, six tickers, one call each; the manifest `fetched_at_utc` of each ticker is in "Raw sample"). That is about 17:16 IST, after the NSE close.

What this is: daily price bars for USD/INR, three Indian metal stocks and two indices. Facts below are what the capture shows. A fact taken from the research and not re-observed carries the suffix "(research, not re-observed)".

The call used for every ticker: `yfinance.download(ticker, period="max", interval="1d", auto_adjust=False, multi_level_index=False)`. Prices only. Never use `Ticker.info` or `Tickers.calendar`: the yfinance 1.8.0 release notes warn they risk spam-blocking, and none is needed (research, not re-observed).

## Columns

The saved CSV header is `Date,Adj Close,Close,High,Low,Open,Volume`, with one row per trading date, oldest first. All six tickers have exactly these columns. `Adj Close` is present because `auto_adjust=False` was used.

The index is a timezone-naive date (the exchange's local trading date). Zero duplicate dates in any ticker.

| Ticker | What it is | Earliest date | Rows (all / since 2016-01-01) | Latest row | Zero-volume rows | Rows with NaN Close |
|--------|------------|---------------|-------------------------------|------------|------------------|---------------------|
| `INR=X` | US dollar in Indian rupees | 2003-12-01 | 5,974 / 2,849 | 2026-12-12 (a Saturday), Close 92.42 | 5,974 (all) | 0 |
| `HINDALCO.NS` | Hindalco Industries | 1996-01-01 | 7,766 / 2,703 | 2026-12-11, Close 905.45 | 120 | 0 |
| `NATIONALUM.NS` | National Aluminium (NALCO) | 1999-04-28 | 6,896 / 2,703 | 2026-12-11, Close 296.30 | 64 | 0 |
| `VEDL.NS` | Vedanta | 1996-01-01 | 7,766 / 2,703 | 2026-12-11, Close 233.99 | 339 | 0 |
| `^CNXMETAL` | Nifty Metal index | 2011-07-12 | 3,780 / 2,684 | 2026-12-11, Close 11,642.25 | 981 | 0 |
| `^NSEI` | Nifty 50 index | 2007-09-17 | 4,719 / 2,696 | 2026-12-11, Close 25,921.80 | 1,333 | 0 |

## Units

Yahoo does not label units in the response; these are read from the tickers and the size of the numbers.

- `INR=X`: Rupees per one US dollar (92.42 on 2026-12-12). `Volume` is 0 on every row.
- `.NS` stocks: Rupees per share. `Volume` is shares traded (HINDALCO.NS 2026-12-11: 3,729,709).
- `^CNXMETAL` and `^NSEI`: index points. `Volume` is whatever Yahoo reports for the index (^NSEI 2026-12-11: 295,600); 981 and 1,333 rows are zero.
- `Adj Close` against `Close`: for the three stocks they differ on most rows since 2016 (HINDALCO.NS 96.1%, NATIONALUM.NS 99.1%, VEDL.NS 98.5%), because Yahoo adjusts for dividends and splits (for example HINDALCO.NS 1996-01-01: Close 78.22, Adj Close 57.76). For `INR=X`, `^CNXMETAL` and `^NSEI` the two columns are identical on every row since 2016. Prices are as Yahoo reports them: compare `Close` to `Close`, and decide in Phase 3 which column feeds the returns.

## Earliest date

The earliest date is in the table above. The first row of each series is the first row Yahoo returns for `period="max"`, not a statement about when the instrument started trading. The project only needs 2016 onward. Since 2016-01-01 the row counts are 2,849 (`INR=X`), 2,703 (the three stocks), 2,684 (`^CNXMETAL`) and 2,696 (`^NSEI`).

## Rows per day

- One row per trading date per ticker. No row means the exchange was closed (for example VEDL.NS has no row for 2026-05-01).
- Weekend rows exist. Since 2016: `INR=X` has one, 2026-12-12 (a Saturday) with Open, High, Low and Close all 92.42, which looks like a flat indicative bar. HINDALCO.NS, NATIONALUM.NS and VEDL.NS have 2019-10-27 (Sun), 2020-11-14 (Sat) and 2025-02-01 (Sat); `^NSEI` has 2025-02-01; `^CNXMETAL` has none. A trading calendar must not assume Monday to Friday.
- FX trades on weekdays when India is closed, so `INR=X` has days with no Indian row (research, not re-observed).
- Alignment with MCX spot: since 2016, 2,694 of the 2,795 MCX spot dates coincide with `^NSEI` dates (research, not re-observed).

## Quirks

- **No NaN Close rows in this capture.** The research saw a NaN Close and NaN Adj Close on the latest day (2026-12-11) for the three NSE stocks. This capture has none in the full history, and the latest closes are real numbers. This capture was taken after the NSE close, and the likely reason is the timing, not a change in Yahoo (an inference). The loader must still handle a NaN Close: reject it or store NULL, never overwrite a stored real value with it, and re-fetch an overlap window on every run so the next run fills it.
- **VEDL.NS price step on 2026-04-30.** Close 773.60 on 2026-04-29 and 271.55 on 2026-04-30, a fall of 64.9%. Adj Close, with `auto_adjust=False`, goes from 758.51 to 266.25 (the same 64.9%), so the adjusted column does not repair it; it is visible in both columns. The 2026-04-30 volume is 73,870,853 against 54,738,724 the day before. 2026-05-01 has no row. The capture does not say why the price stepped (the research guessed a corporate restructuring, an assumption). Phase 3 must flag it, not drop it, so it does not become a fake return.
- **Latest `INR=X` row is on a weekend** (2026-12-12), so "last row" is not "last trading day for India".
- **Stocks' zero-volume rows** are old history (120, 64 and 339 rows), not recent days.
- **Rate limits.** No block or error occurred in the capture (6 calls, all `ok`).

## How to refetch

```
uv run python -X utf8 scripts/source_spike.py yahoo
uv run python -X utf8 scripts/source_spike.py yahoo --tickers INR=X
```

One `yfinance.download` call per ticker (6 calls for the default list). The runner's Yahoo guard counts requests per IST day in `data/raw/spike/rate_state.json`; 6 were used on 2026-12-12. Run it after the NSE close (15:30 IST) if you want the day's final Close.

## Raw sample

Committed fixtures (header as captured plus whole data lines, the last 30 lines of each; VEDL also holds the 2026-04-27 to 2026-05-05 lines):

- `tests/fixtures/yahoo/INR_X.csv`, sha256 `dbe5e09fa371e840455b97c694fc9d140d5e4ee188ea0109c2756efe7902b7dc`
- `tests/fixtures/yahoo/HINDALCO_NS.csv`, sha256 `f1501e18130d647e3f24848ac761feb4f0b345e9c7e2caf28791136513ef5ccb`
- `tests/fixtures/yahoo/NATIONALUM_NS.csv`, sha256 `8820fb212a54a636d81ffe915764aaaaa9eac3ce2268e04b46dc8364bf9c47d8`
- `tests/fixtures/yahoo/VEDL_NS.csv`, sha256 `dc1af2bf94ea4d41412e1c2959e96462d44e002d96d72a5cdc8e6304c9a2ae44`
- `tests/fixtures/yahoo/CNXMETAL.csv`, sha256 `8027fe89e225386d4298a63f713c8ded75dd6ba2b93404e280afe038358db72e`
- `tests/fixtures/yahoo/NSEI.csv`, sha256 `c0e34fdc040bb76d0d5c00d33b30a91adeabbd0ef86ce6abc5a0ffbc52f310b4`

Git-ignored raw files on this PC (sha256 and fetch time from the manifest):

- `data/raw/spike/yahoo/INR-X_20261212T114648_f284f3.csv`, sha256 `ccd8397fa67290606363a7aceefb9e34ee5b61edf321e71a0bc4f9890461c0fd`, fetched 2026-12-12T11:46:44Z.
- `data/raw/spike/yahoo/HINDALCO-NS_20261212T114649_1de610.csv`, sha256 `47b193ab172f18e40f569e4f050e25541a246e91af657cee853e11e65d0300a7`, fetched 2026-12-12T11:46:48Z.
- `data/raw/spike/yahoo/NATIONALUM-NS_20261212T114651_6e5104.csv`, sha256 `5f9e70e1fa6edb0e2b55b51a8b4975e3d0308201382e401dceb635c5728b4c48`, fetched 2026-12-12T11:46:50Z.
- `data/raw/spike/yahoo/VEDL-NS_20261212T114653_72aabe.csv`, sha256 `1eb25162759f0dcd2041ed15533932b48208a30ded0404575310ef02a3dd9e47`, fetched 2026-12-12T11:46:52Z.
- `data/raw/spike/yahoo/-CNXMETAL_20261212T114655_205977.csv`, sha256 `d3ccb468b34bd0e1fc238414edb465802b16fe0e65f0652e8eb7fc3b4f6c18a3`, fetched 2026-12-12T11:46:54Z.
- `data/raw/spike/yahoo/-NSEI_20261212T114657_f4d02b.csv`, sha256 `63b6dbc96ce355760b94ba8428658b14ca2162e2329aaf39f2c64a0e8a9aa764`, fetched 2026-12-12T11:46:56Z.
