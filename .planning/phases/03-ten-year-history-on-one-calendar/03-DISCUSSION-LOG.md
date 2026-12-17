# Phase 3: Ten-Year History on One Calendar - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-17
**Phase:** 3-Ten-Year History on One Calendar
**Areas discussed:** MCX spot: one value a day, Stock and FX prices

---

## MCX spot: one value a day

**One value when a day has several sessions**

| Option | Description | Selected |
|--------|-------------|----------|
| Last session | Latest published price of the day; closest to a close; matches 2023+ | ✓ |
| Average of sessions | Mean of the day's sessions; a blend no one saw | |
| First session | Earliest price of the day | |

**Location jumps (2019-03-01 +13.0%, 2021-03-01 -5.0%)**

| Option | Description | Selected |
|--------|-------------|----------|
| Blank those 2 returns | Prices as published; the two returns set to no value with a documented reason | ✓ |
| Adjusted continuous series | Older prices scaled to remove the jump | |
| Keep the jumps | Use as real moves | |

**How far back to store**

| Option | Description | Selected |
|--------|-------------|----------|
| Everything from 2005 | One extra request; history never lost | ✓ |
| From 2016 only | Exactly 10 years | |

**Label**

| Option | Description | Selected |
|--------|-------------|----------|
| "MCX aluminium spot (indicative)" | Name and Rs/kg unit stored, location kept per day | ✓ |
| You decide | Planner picks wording | |

---

## Stock and FX prices

**Which column feeds returns**

| Option | Description | Selected |
|--------|-------------|----------|
| Adj Close for returns | Dividend days are not fake drops | ✓ |
| Close everywhere | Simpler; ex-dividend days show as small falls | |

**Vedanta 2026-04-30 (-64.9%)**

| Option | Description | Selected |
|--------|-------------|----------|
| Blank that return, flagged | Same rule as the MCX location days; one shared break list | ✓ |
| Keep it | Use as a real move | |

**Auto-flag future large moves**

| Option | Description | Selected |
|--------|-------------|----------|
| Flag for review only | Large moves logged; only confirmed days go on the break list | ✓ |
| No auto-flag | Hand-written list only | |

**Nightly re-fetch overlap**

| Option | Description | Selected |
|--------|-------------|----------|
| Last 10 trading days | Fills a missing latest close and short corrections | ✓ |
| Last 30 days | Wider net | |
| You decide | Planner picks | |

**Follow-up: how to keep returns dividend-adjusted** (raised by Claude: Yahoo rescales all past Adj Close after each dividend, so a 10-day re-fetch would leave stale values)

| Option | Description | Selected |
|--------|-------------|----------|
| Store Close + dividends | Real Close never changes; adjusted returns computed from the dividend list | ✓ |
| Re-fetch full history weekly | Keep Yahoo's Adj Close; every dividend rewrites thousands of values | |
| You decide | Planner picks | |

**User's choice:** Store Close + dividends.

---

## Claude's Discretion

- Calendar and gap rules (trading-day base, carry-forward limit, simple vs log returns, returns across gaps, USD/INR alignment)
- Running the backfill (separate command vs nightly, resume, known-date checks)
- Table design and the large-move threshold

## Deferred Ideas

None.
