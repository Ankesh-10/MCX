# MCX aluminium research app: short report

12 December 2026. Research tool for personal use, not investment advice.

## Where the project stands

- **What it is:** a private app on your PC that explains why MCX aluminium moves and tests whether its direction can be predicted. Free data only.
- **Scope for v1:** the Indian market only. The app tracks:
  - MCX aluminium spot and futures
  - USD/INR
  - Hindalco, NALCO, Vedanta, Nifty Metal and Nifty 50
  - Indian news, and RBI, PIB and SEBI announcements
  - your curated list of events

  Global series (COMEX, foreign producers, US rates) wait for v2.
- **Code:** only the empty project skeleton exists. Nothing is built yet.
- **Agreed:**
  - the 7 pages from PLAN.md
  - one data loader per source feeding one update pipeline, where a broken source is skipped and logged
  - 5 days as the main prediction horizon
  - 51 v1 requirements, in `.planning/REQUIREMENTS.md`
- **Still open, for you to decide:**
  - the frontend (not Streamlit)
  - the database
  - where the watchlist is stored
  - the model design

## What the research found

- **The tools work on your PC.** All the Python libraries install on your Python 3.14.3, and every free source returned data in a live test.
- **MCX "spot" is not a futures price.** It is an indicative price from MCX's spot polling, and the location it quotes has moved over time: Mumbai, then Thane from 2019, then Raipur from 2021. The app has to merge these carefully and label the series "indicative".
- **Futures and open interest can't be backfilled.** The free daily bhavcopy only gives today's file, so history starts the day collection starts. The nightly update should be switched on early.
- **The model will probably show only a small edge.** With about 230 test days in 2026 and overlapping 5-day windows, a 55–58% hit rate can't be told apart from a coin flip. The real noise band is about ±14 points, not the ±6 in PLAN.md. The app should show this honestly.
- **Free sources fail quietly.** They often return empty data instead of an error, so every update checks freshness and row counts.

## MCX trading basics

**What MCX is.** The Multi Commodity Exchange of India, in Mumbai, is India's largest commodity derivatives exchange. It is regulated by SEBI. Clearing and settlement go through MCX Clearing Corporation (MCXCCL). Trading needs a broker registered with MCX.

**Aluminium contracts.**

| | Aluminium | Aluminium Mini |
|---|---|---|
| Lot size | 5 tonnes | 1 tonne |
| Price quoted in | ₹ per kg | ₹ per kg |
| Tick size | ₹0.05/kg (₹250 per lot) | ₹0.05/kg (₹50 per lot) |

Figures were current at the time of writing. Check the latest contract specification on mcxindia.com before relying on them.

**Key terms**

| Term | What it means |
|---|---|
| Futures contract | An agreement to buy or sell aluminium at a set price on a future date. On MCX each contract is named by its expiry month, e.g. ALUMINIUM 31DEC2026. |
| Expiry | The last day a contract trades, normally the last calendar day of its month. Traders who don't want delivery close or "roll" before then. |
| Near month | The contract expiring soonest. It is usually the most traded, and the app uses it as "the" futures price. |
| Rollover | Closing the near-month position and opening the next month's. When the next contract becomes the main one, its different price creates an artificial jump in a continuous series. The app handles this. |
| Spot price | The price for immediate delivery, polled by MCX from the physical market. It is not traded on the exchange itself. |
| Basis | Futures price minus spot price. |
| Open interest (OI) | The number of open contracts not yet closed. Rising OI with a rising price suggests new buying. Falling OI suggests positions being closed. |
| Volume | The number of lots traded in the day. |
| Bhavcopy | The exchange's daily file of every contract's open, high, low, close, volume and OI. It is the app's source for futures data. |
| Margin | The deposit a broker blocks to hold a futures position. It is a percentage of the contract value set by MCX and can rise when markets are volatile. Futures are leveraged, so losses can exceed the margin. |
| Mark-to-market (MTM) | Profit or loss on an open position, settled to your account at the end of every day. |
| Settlement | Aluminium contracts can end in physical delivery at MCX-approved warehouses. Most traders close before expiry to avoid this. |
| Daily price limit | A maximum daily move, after which trading pauses and the limit is widened. |

**Trading hours.** Monday to Friday, 9:00 am to 11:30 pm IST. Trading runs to 11:55 pm while the US is on standard time, roughly November to March. The evening session overlaps with US and London trading, which is why global news moves MCX at night.

**What moves MCX aluminium.**

- **Global price:** LME and COMEX aluminium. Indian prices follow world prices, which is why COMEX is a candidate v2 input.
- **USD/INR:** a weaker rupee makes imported metal dearer in rupees, so a USD/INR rise lifts MCX prices even if world prices are flat.
- **Indian policy:** import duties, anti-dumping duties, GST changes and Budget announcements.
- **Supply and costs:** power and coal costs (aluminium smelting is energy-hungry), China's output and exports, and alumina and bauxite prices.
- **Demand:** autos, construction, power cables and packaging, plus the general mood in metal stocks (Nifty Metal, Hindalco, NALCO, Vedanta).
- **Rates and liquidity:** RBI policy and global interest rates affect the rupee and commodity demand.

---

Sources: project research in `.planning/research/` (12 Dec 2026). MCX contract details should be confirmed on mcxindia.com.
