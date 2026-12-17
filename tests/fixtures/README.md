Fixtures are trimmed copies of real responses; values are never edited.

Rule: each fixture is the latest "ok" live capture of one source, reduced by dropping whole rows or items only. No field value, key name, symbol padding or date string is changed. Provenance comes from `data/raw/spike/manifest.json` (plan 01-06). Raw captures stay on this PC, outside git. Every fixture is at most 50 KB.

Research tool for personal use, not investment advice.

## MCX spot

### tests/fixtures/mcx_spot/archive_trimmed.json

- fixture sha256: `cf09b1977e3c3b25e13df91d67e5ba2bab3737ac7bbeb5099f94a53d734308e6`
- source raw_file: `mcx_spot/mcx-spot-archive_20261212T114713_ada5f7.json` (manifest source `mcx-spot-archive`)
- source sha256: `bb8312e30d097f3d6a986efc733f0362f7565685d483d83192ed967de1b9a0d9`
- fetched_at_utc: `2026-12-12T11:47:13Z`
- kept: the original envelope (`IsSuccess`, `Message`, `Data`, `Metadata`) with `Data` cut from 4,496 rows to 31: the 5 earliest rows of 2016, every row from 2019-02-26 to 2019-03-04 (the 2019-03-04 date has no rows in the capture), every row from 2021-02-24 to 2021-03-03, one weekend-dated row (08 Nov 2026, a Sunday), and the latest 5 rows (07 to 11 Dec 2026). Original order (newest first) is kept.

### tests/fixtures/mcx_spot/pre2016_trimmed.json

- fixture sha256: `166a0f45ff6b3a003e339fd11d7ee23849c33d29f22d59f954ed851d1d57900a`
- source raw_file: `mcx_spot/mcx-spot-pre2016_20261212T114723_64c4ac.json` (manifest source `mcx-spot-pre2016`)
- source sha256: `1bf6fa1032ea07fbee19799176d089dac1e6626c1e5fa35fa6319bcf78475739`
- fetched_at_utc: `2026-12-12T11:47:23Z`
- kept: the original envelope (`IsSuccess`, `Message`, `Data`, `Metadata`) with `Data` cut from 9,121 rows to 22 whole rows in original order (newest first): every row dated 2005-11-08 to 2005-11-16 (India date; includes the Saturday 12 Nov 2005 print of 287.00), every row of 2006-02-01 (includes the 00:20 IST session whose UTC date is 2006-01-31), every row of 2009-12-22 (includes the 00:15 pair 303 ms apart and the 11:08 pair), and every row of one ordinary Saturday, 2010-09-18. Written with CRLF line endings. No value changed.

### tests/fixtures/mcx_spot/known_dates_trimmed.json

- fixture sha256: `1195f2867638fca3d812f950168f04aa10c76b4c0324e55d6e19a2d1ee57b2dd`
- source raw_file: `mcx_spot/mcx-spot-archive_20261212T114713_ada5f7.json` (manifest source `mcx-spot-archive`)
- source sha256: `bb8312e30d097f3d6a986efc733f0362f7565685d483d83192ed967de1b9a0d9`
- fetched_at_utc: `2026-12-12T11:47:13Z`
- kept: the original envelope with `Data` cut from 4,496 rows to 13 whole rows in original order: every row dated (India date) 2019-02-27 to 2019-03-05 (no row exists for 2019-03-04, so its absence is meaningful), 2021-02-26, 2021-03-01 and 2026-11-08 (a Sunday). Written with CRLF line endings. No value changed.

### tests/fixtures/mcx_spot/recent.json

- fixture sha256: `a3b3566ff23924e9886e2f39756bdd572550414292153af5f6208bc9984dbc27`
- source raw_file: `mcx_spot/mcx-spot-recent_20261212T114733_e9afb4.json` (manifest source `mcx-spot-recent`)
- source sha256: `15ab42182351b1d6c6932e4738204e0551b0e30c8912fcc6d59dc1811e003913`
- fetched_at_utc: `2026-12-12T11:47:33Z`
- kept: the full response (30 rows, all commodities and locations, under 50 KB once pretty-printed). Nothing dropped.

## MCX bhavcopy

### tests/fixtures/mcx_bhavcopy/today_aluminium.json

- fixture sha256: `19be1b4e8fdf59557a64c85da59bf0d5fcb203c6ecb08756d0d0b853075086e4`
- source raw_file: `mcx_bhavcopy/mcx-bhavcopy_20261212T114753_42f953.html` (manifest source `mcx-bhavcopy`; the page the data was read from)
- source sha256 (of that html, from the manifest): `6b544c2b34512fb90b552bba017fa742b96f33ae0ded1a87ca97617c63530aa3`
- extracted JSON actually trimmed: `mcx_bhavcopy/mcx-bhavcopy_20261212T114753_42f953.json` (the manifest `json_file`, 17,815 rows), sha256 `0bcf41b5792004326d28a09ca7d869fe608658c66cfd87169be35e9a67b78482`
- fetched_at_utc: `2026-12-12T11:47:53Z`
- kept: all 12 rows whose stripped Symbol is ALUMINIUM or ALUMINI (6 contracts each), plus the first 3 FUTCOM rows of one other symbol (CARDAMOM) to test filtering. Symbols keep their right-padding.

### tests/fixtures/mcx_bhavcopy/past_date.json

- fixture sha256: `1bbc1e299767fa8a8bde374161ad910ed34320c213087d32b67a48ec3d5a8bf6`
- source raw_file: `mcx_bhavcopy/mcx-bhavcopy-past_20261215T062428_6c6245.json` (manifest source `mcx-bhavcopy-past`; request `GET https://www.mcxindia.com/market-data/bhavcopy/GetDateWiseBhavCopy?InstrumentName=FUTCOM&fromDate=30%2F11%2F2026`)
- source sha256 (from the manifest): `47ef296e9eb322171e15781ab93f98e475add4ae45302d6e72e7d68c1da06476`
- fetched_at_utc: `2026-12-15T06:24:28Z`
- requested date D: 2026-11-30 (every row's `Date` is `11/30/2026`)
- kept: the original envelope (`IsSuccess`, `Message`, `Data`, `Metadata`) with `Data` (a plain list) cut from 168 rows to 17: all 14 rows whose stripped Symbol is ALUMINIUM or ALUMINI (7 contracts each, including the 30NOV2026 contract that expired that day), plus the first 3 FUTCOM rows of CARDAMOM to test filtering. Symbols keep their right-padding. Written with CRLF line endings like the other JSON fixtures.

### tests/fixtures/mcx_bhavcopy/page_trimmed.html

- fixture sha256: `84d56701408ae1b760348f75328c41ef8fd62e811b0864ed3bb692525d5d7998`
- source raw_file: `mcx_bhavcopy/mcx-bhavcopy_20261212T114753_42f953.html` (manifest source `mcx-bhavcopy`; the whole page capture, 7,112,893 bytes)
- source sha256 (from the manifest): `6b544c2b34512fb90b552bba017fa742b96f33ae0ded1a87ca97617c63530aa3`
- fetched_at_utc: `2026-12-12T11:47:53Z`
- kept: a minimal HTML document holding the original `<div id="bhavcopy-data" style="display:none;">` tag, its JSON row list cut from 17,815 rows to 79 whole row objects in original order (every FUTCOM row whose stripped Symbol is ALUMINI, ALUMINIUM, CARDAMOM, COPPER, CRUDEOIL, CRUDEOILM, GOLD, LEAD, NICKEL, SILVER, ZINC or ZINCMINI: 74 rows; the first 3 OPTFUT rows; the first 2 FUTIDX rows), the original `</div>` close, and the original `<input type="hidden" id="hdnUCDate" value="11/12/2026" />` element. Symbols keep their right-padding, every value and number format is untouched. Written with CRLF line endings between the wrapper lines (row JSON is one line), like the other fixtures.

## Yahoo

Source: `yfinance.download` captures from plan 01-06 (one `ok` capture per ticker). Each fixture keeps the CSV header exactly as captured and whole data lines only.

### tests/fixtures/yahoo/INR_X.csv

- fixture sha256: `dbe5e09fa371e840455b97c694fc9d140d5e4ee188ea0109c2756efe7902b7dc`
- source raw_file: `yahoo/INR-X_20261212T114648_f284f3.csv` (manifest source `yahoo`, ticker `INR=X`)
- source sha256: `ccd8397fa67290606363a7aceefb9e34ee5b61edf321e71a0bc4f9890461c0fd`
- fetched_at_utc: `2026-12-12T11:46:44Z`
- kept: the header line as captured and 30 of 5974 data lines, whole lines in original order: the last 30 data lines (ending 2026-12-12); 0 line(s) with an empty or NaN Close in the capture (none, so none kept for that rule). Line endings and number text are untouched.

### tests/fixtures/yahoo/HINDALCO_NS.csv

- fixture sha256: `f1501e18130d647e3f24848ac761feb4f0b345e9c7e2caf28791136513ef5ccb`
- source raw_file: `yahoo/HINDALCO-NS_20261212T114649_1de610.csv` (manifest source `yahoo`, ticker `HINDALCO.NS`)
- source sha256: `47b193ab172f18e40f569e4f050e25541a246e91af657cee853e11e65d0300a7`
- fetched_at_utc: `2026-12-12T11:46:48Z`
- kept: the header line as captured and 30 of 7766 data lines, whole lines in original order: the last 30 data lines (ending 2026-12-11); 0 line(s) with an empty or NaN Close in the capture (none, so none kept for that rule). Line endings and number text are untouched.

### tests/fixtures/yahoo/NATIONALUM_NS.csv

- fixture sha256: `8820fb212a54a636d81ffe915764aaaaa9eac3ce2268e04b46dc8364bf9c47d8`
- source raw_file: `yahoo/NATIONALUM-NS_20261212T114651_6e5104.csv` (manifest source `yahoo`, ticker `NATIONALUM.NS`)
- source sha256: `5f9e70e1fa6edb0e2b55b51a8b4975e3d0308201382e401dceb635c5728b4c48`
- fetched_at_utc: `2026-12-12T11:46:50Z`
- kept: the header line as captured and 30 of 6896 data lines, whole lines in original order: the last 30 data lines (ending 2026-12-11); 0 line(s) with an empty or NaN Close in the capture (none, so none kept for that rule). Line endings and number text are untouched.

### tests/fixtures/yahoo/VEDL_NS.csv

- fixture sha256: `dc1af2bf94ea4d41412e1c2959e96462d44e002d96d72a5cdc8e6304c9a2ae44`
- source raw_file: `yahoo/VEDL-NS_20261212T114653_72aabe.csv` (manifest source `yahoo`, ticker `VEDL.NS`)
- source sha256: `1eb25162759f0dcd2041ed15533932b48208a30ded0404575310ef02a3dd9e47`
- fetched_at_utc: `2026-12-12T11:46:52Z`
- kept: the header line as captured and 36 of 7766 data lines, whole lines in original order: the last 30 data lines (ending 2026-12-11); 0 line(s) with an empty or NaN Close in the capture (none, so none kept for that rule); every line dated 2026-04-27 to 2026-05-05 (6 lines). Line endings and number text are untouched.

### tests/fixtures/yahoo/actions_VEDL_NS.csv

- SYNTHETIC fixture (not a real capture; the never-edit rule applies to real captures only). Built for the Yahoo loader tests (plan 03-03).
- fixture sha256: `9aebdc61fbd33d97d53f80f0e5b3b293100e0f25088ac0ab536a55b8494ffac0`
- built from: the 36 committed lines of `yahoo/VEDL_NS.csv` (real OHLC values, unchanged), with two columns `Dividends` and `Stock Splits` appended (0.0 on every real line) as `yfinance` returns them with `actions=True`.
- synthetic action values: a dividend of 11.0 on 2026-05-04 (real price line, invented dividend); one extra line `2026-12-12` with an empty Adj Close, Close, High, Low, Open and Volume and a dividend of 4.5 (a NaN-Close row that carries a dividend).
- row counts: 36 real price lines + 1 synthetic line.

### tests/fixtures/yahoo/actions_HINDALCO_NS.csv

- SYNTHETIC fixture (not a real capture; the never-edit rule applies to real captures only). Built for the Yahoo loader tests (plan 03-03).
- fixture sha256: `67984b50b8d9d815b263ec26a736f719fcff8c205d0d7881b5305b229b493403`
- built from: the 30 committed lines of `yahoo/HINDALCO_NS.csv` (real OHLC values, unchanged), with `Dividends` and `Stock Splits` columns appended (0.0 on every real line).
- synthetic action values: a dividend of 3.5 on 2026-11-02 and a stock split of 2.0 on 2026-11-11 (both invented).
- row counts: 30 lines.

### tests/fixtures/yahoo/CNXMETAL.csv

- fixture sha256: `8027fe89e225386d4298a63f713c8ded75dd6ba2b93404e280afe038358db72e`
- source raw_file: `yahoo/-CNXMETAL_20261212T114655_205977.csv` (manifest source `yahoo`, ticker `^CNXMETAL`)
- source sha256: `d3ccb468b34bd0e1fc238414edb465802b16fe0e65f0652e8eb7fc3b4f6c18a3`
- fetched_at_utc: `2026-12-12T11:46:54Z`
- kept: the header line as captured and 30 of 3780 data lines, whole lines in original order: the last 30 data lines (ending 2026-12-11); 0 line(s) with an empty or NaN Close in the capture (none, so none kept for that rule). Line endings and number text are untouched.

### tests/fixtures/yahoo/NSEI.csv

- fixture sha256: `c0e34fdc040bb76d0d5c00d33b30a91adeabbd0ef86ce6abc5a0ffbc52f310b4`
- source raw_file: `yahoo/-NSEI_20261212T114657_f4d02b.csv` (manifest source `yahoo`, ticker `^NSEI`)
- source sha256: `63b6dbc96ce355760b94ba8428658b14ca2162e2329aaf39f2c64a0e8a9aa764`
- fetched_at_utc: `2026-12-12T11:46:56Z`
- kept: the header line as captured and 30 of 4719 data lines, whole lines in original order: the last 30 data lines (ending 2026-12-11); 0 line(s) with an empty or NaN Close in the capture (none, so none kept for that rule). Line endings and number text are untouched.

## Feeds (Google News, RBI, SEBI, PIB)

Source: raw feed bytes from plan 01-06. Each fixture is cut at the byte level after a whole item, so the channel header and the closing tags are the capture's own.

### tests/fixtures/rss/rbi_press.xml

- fixture sha256: `45affa7344727bf21fffb39c63003ed2e218cc5000e5e48ec25de080dd63396b`
- source raw_file: `rss/rss_20261212T114548_b506ae.xml` (manifest source `rss`, RBI press releases; url `https://rbi.org.in/pressreleases_rss.xml`)
- source sha256: `7a44bd80e2502311f75bbe197b8e8db6b251e6e5d4b93b03699728706dcfa8ae`
- fetched_at_utc: `2026-12-12T11:45:48Z`
- kept: the capture's bytes from the start through the closing tag of item 3 of 10 (the first 3 items), then the capture's own closing channel and rss tags. Cut at the byte level, nothing re-serialised.

### tests/fixtures/rss/rbi_notifications.xml

- fixture sha256: `5269af9b83637484b407e13d291701742f3bafebdbcf610529324ecb370f3d6b`
- source raw_file: `rss/rss_20261212T114551_156d13.xml` (manifest source `rss`, RBI notifications; url `https://rbi.org.in/notifications_rss.xml`)
- source sha256: `66b977bd044b70c53b3d37d9a3cc7b338d07603667a82c448ddc2941be98c0fc`
- fetched_at_utc: `2026-12-12T11:45:51Z`
- kept: the capture's bytes from the start through the closing tag of item 2 of 10 (the first 2 items), then the capture's own closing channel and rss tags. Cut at the byte level, nothing re-serialised.

### tests/fixtures/rss/sebi.xml

- fixture sha256: `8d1880463a6da907d5ccaba70b7f9d2a656cfee366999ba540cf95645806188b`
- source raw_file: `rss/rss_20261212T114554_1e726b.xml` (manifest source `rss`, SEBI; url `https://www.sebi.gov.in/sebirss.xml`)
- source sha256: `83c0bf0907e51e178d95558da4120393c6621423984a2656f87876e0c009b0a2`
- fetched_at_utc: `2026-12-12T11:45:54Z`
- kept: the capture's bytes from the start through the closing tag of item 3 of 30 (the first 3 items), then the capture's own closing channel and rss tags. Cut at the byte level, nothing re-serialised.

### tests/fixtures/rss/pib.xml

- fixture sha256: `fd9ef7124a61eda7a107ea259e7349c4a656d8265f3643badd478573f033ead1`
- source raw_file: `rss/rss_20261212T114557_dfb1b3.xml` (manifest source `rss`, PIB press releases (reg=3); url `https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3`)
- source sha256: `9d8ac67ca254b29d0ef6c4999984f4455965b7c1b6c81671b4556ca60b2015e7`
- fetched_at_utc: `2026-12-12T11:45:57Z`
- kept: the capture's bytes from the start through the closing tag of item 3 of 20 (the first 3 items), then the capture's own closing channel and rss tags. Cut at the byte level, nothing re-serialised.

### tests/fixtures/rss/gnews.xml

- fixture sha256: `5788a33989ebf5007e143454f6889c18183e166afbf2ccabea2066ae3a362d0f`
- source raw_file: `gnews/gnews_20261212T114617_3c7bc9.xml` (manifest source `gnews`, Google News query: the first saved query (MCX aluminium); url `https://news.google.com/rss/search?q=MCX+aluminium&hl=en-IN&gl=IN&ceid=IN:en`)
- source sha256: `d2348e10184827be212578e9448775ae50c37b5a9faa1423982daf94d7b7d7ed`
- fetched_at_utc: `2026-12-12T11:46:18Z`
- kept: the capture's bytes from the start through the closing tag of item 3 of 82 (the first 3 items), then the capture's own closing channel and rss tags. Cut at the byte level, nothing re-serialised.
