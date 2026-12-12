# Phase 2: Nightly Futures and News Collection - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-12
**Phase:** 02-nightly-futures-and-news-collection
**Areas discussed:** MCX bhavcopy + backfill (chosen); Watchlist storage and Review fixes (asked as required confirmations)

Areas offered: MCX bhavcopy + backfill, Watchlist storage, News and feed rules, Schedule + review fixes. Ankesh chose MCX bhavcopy + backfill.

---

## MCX bhavcopy + backfill

**Past-date retry**

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, one retry | 2 MCX requests on/after 13 Dec IST; if it fails, plan as "history starts the day collection starts" | ✓ |
| No, skip it | No more MCX tests; manual CSV import stays the fallback | |

**Raw file**

| Option | Description | Selected |
|--------|-------------|----------|
| Keep compressed | Gzipped page each night, about 1 MB a day | ✓ |
| Keep aluminium rows only | Tiny, other commodities unrecoverable | |
| Don't keep raw | Database rows only | |

**Contracts stored**

| Option | Description | Selected |
|--------|-------------|----------|
| All futures (FUTCOM) | About 161 rows a day, 29 commodities | ✓ |
| ALUMINIUM + ALUMINI | 12 rows a day | |
| ALUMINIUM only | 6 rows a day | |

**Catch-up of missed nights**

| Option | Description | Selected |
|--------|-------------|----------|
| Fill recent gaps only | Missed days from the last few weeks, within the cap | ✓ |
| Also backfill years | Slow multi-year pull | |
| No catch-up | Log the gap only | |

**Retry timing**

| Option | Description | Selected |
|--------|-------------|----------|
| First task of execution | Plan both outcomes now | ✓ |
| Before planning | Wait for the result, then plan | |

**Gap window**

| Option | Description | Selected |
|--------|-------------|----------|
| Last 30 days | Small request budget | ✓ |
| Last 7 days | Short outages only | |
| Back to collection start | Any gap filled eventually | |

---

## Watchlist storage (roadmap open decision, required confirmation)

| Option | Description | Selected |
|--------|-------------|----------|
| TOML seed + database | File is the starting list; database is the live list; app edits only the database | ✓ |
| TOML file only | One file; Tracking page would rewrite it | |

---

## Phase 1 review warnings

| Option | Description | Selected |
|--------|-------------|----------|
| Fix the ones Phase 2 touches | WR-01/02/03/06/09/10 and IN-05 as the first plan | ✓ |
| Fix all 10 | Including the events-import ones | |
| Fix none now | Handle only when a loader trips | |

---

## Claude's Discretion

- Google News query strings, dedupe across searches, old-result handling
- RBI/SEBI/PIB date parsing and PIB filtering (following the source notes)
- Task Scheduler time and registration method
- Fetch log tables, HTML-error detection, news table layout and FTS5 timing

Ankesh chose "Ready for context" rather than discussing news and schedule.

## Deferred Ideas

- Multi-year futures backfill through the past-date bhavcopy
- MCX spot one-value-per-date rule (Phase 3)
- WR-04, WR-05, WR-07, WR-08
- ROADMAP Phase 1 SC4 wording
