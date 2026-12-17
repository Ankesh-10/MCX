---
phase: 03-ten-year-history-on-one-calendar
verified: 2026-12-17T12:00:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-01-PLAN.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-01-SUMMARY.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-02-PLAN.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-02-SUMMARY.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-03-PLAN.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-03-SUMMARY.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-04-PLAN.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-04-SUMMARY.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-05-PLAN.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-05-SUMMARY.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-06-PLAN.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-06-SUMMARY.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-07-PLAN.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-07-SUMMARY.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-08-PLAN.md"
  - ".planning/phases/03-ten-year-history-on-one-calendar/03-08-SUMMARY.md"
  - "docs/calendar_and_returns.md"
  - "src/mcx_research/analysis/calendar.py"
  - "src/mcx_research/analysis/history.py"
  - "src/mcx_research/analysis/returns.py"
  - "src/mcx_research/pipeline/flags.py"
  - "src/mcx_research/pipeline/spot.py"
  - "src/mcx_research/pipeline/update.py"
  - "src/mcx_research/pipeline/yahoo.py"
  - "src/mcx_research/store/history_report.py"
  - "src/mcx_research/store/migrations/008_history.sql"
covered_digest: "v4:sha256:2935e64793b1d6a3b9826f98390d389bf70cf6f318217bb6d9773190aa6a029e"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 3: Ten-Year History on One Calendar Verification Report

**Phase Goal:** About 10 years of MCX aluminium spot and the Indian market series are in the local database and updated every night, and any of them can be lined up on one MCX trading-day calendar, with returns calculated the same way everywhere
**Verified:** 2026-12-17
**Status:** passed
**Re-verification:** No, initial verification

Research tool for personal use, not investment advice.

## Goal Achievement

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | About 10 years of MCX aluminium spot, exactly one value per trading day; one documented rule for the location changes; labelled indicative spot | VERIFIED | `v_mcx_spot_daily` in `008_history.sql` takes `ROW_NUMBER() ... PARTITION BY product, ist_date ORDER BY session_ms DESC`, rn=1: one row per date, last session wins. Series is seeded as "MCX aluminium spot (indicative)". Location switches (2019-03-01 Thane, 2021-03-01 Raipur) are seeded as `return_breaks` with MCX circular citations and documented in `docs/calendar_and_returns.md` (lines 37-38) and `docs/sources/mcx_spot.md`. Backfill chunks start 2005-01-01 (more than 10 years). Tests: `test_spot_known_dates.py` (known dates and location switches), `test_spot_store.py`, `test_history_end_to_end.py`. First live backfill was human-approved on 2026-12-17 (not re-run here, per instructions). |
| 2 | Daily history for USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal, Nifty 50; nightly run keeps every series current | VERIFIED | All six are seeded in `series` (migration 008) and in `config/watchlist.toml`. `pipeline/update.py` `STEPS` runs `mcx_bhavcopy -> mcx_spot -> yahoo -> move_flags -> ...`; `update.bat` calls the update module, and Task Scheduler runs update.bat (earlier phase, `register_task.bat`). `pipeline/yahoo.py` uses a 10-trade-date overlap refetch, revision logging, NaN never overwrites, split re-base, rate-limit blocking, and per-ticker isolation (`test_yahoo_step.py`, `test_update_isolation.py`). Spot has a 14-day nightly window after 18:30 IST (`test_spot_step.py`). First live backfill human-approved. |
| 3 | Any tracked series can be lined up on the MCX trading-day calendar by a documented holiday and gap rule; carry-forward capped; nothing filled silently beyond the cap; returns from one shared module | VERIFIED | `analysis/calendar.py`: calendar = spot dates plus stored bhavcopy days (not weekday arithmetic); `align()` carries forward only while `fill_age <= CARRY_LIMIT` (2) and flags `filled`. `analysis/returns.py` `daily_returns` is the single return definition (uses `fresh_value`, so filled values never become return observations; dividends added; breaks blank returns only). `analysis/history.py` `load_aligned` / `load_returns` are the only readers and contain no SQL (`test_history_module_contains_no_sql_statements`). Rule is written in `docs/calendar_and_returns.md`. Tests: `test_calendar.py`, `test_returns.py`, `test_history_end_to_end.py`. |
| 4 | Checks on known dates confirm correct MCX trading day with no time-zone shift; an interrupted backfill resumes without duplicates | VERIFIED | Known-date tests: 2019-02-28 MUMBAI 134.75, 2019-03-01 THANE 152.30, 2021-03-01 RAIPUR 175.10, Sunday 2026-11-08 present, 2019-03-04 absent, 2006-02-01 early session dated by IST (`test_spot_known_dates.py`); INR Saturday lands on the next MCX day, Sunday session on calendar (`test_history_end_to_end.py`). Resume: `test_resume_after_crash_asks_only_chunk_two`, `history_backfill` ledger table, upserts keyed on primary keys; `test_second_ingestion_inserts_nothing_and_output_is_identical`. |

**Score:** 4/4 truths verified (0 behavior-unverified)

### Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `src/mcx_research/store/migrations/008_history.sql` | VERIFIED | Tables, no-delete triggers, view, seed series and breaks |
| `src/mcx_research/analysis/calendar.py`, `returns.py`, `history.py` | VERIFIED | Substantive (92/48/142 lines), wired (history imports both) |
| `src/mcx_research/pipeline/spot.py`, `yahoo.py`, `flags.py` | VERIFIED | Registered in `STEPS` in `update.py` |
| `src/mcx_research/store/history_report.py` | VERIFIED | Read-only (`mode=ro`), tested unchanged-file |
| `docs/calendar_and_returns.md` | VERIFIED | Carry limit, calendar rule, break list |

### Key Link Verification

| From | To | Status |
|------|----|--------|
| `update.py` STEPS | `run_spot`, `run_yahoo`, `run_flags` | WIRED |
| `history.py` | `calendar.align_many`, `returns.daily_returns`, store readers | WIRED |
| `load_calendar` | `v_mcx_spot_daily` via `read_spot_daily`, bhavcopy `stored_days` | WIRED |

### Data-Flow Trace (Level 4)

Spot and Yahoo rows flow loader -> store (`mcx_spot_sessions`, `series_daily`, `corporate_actions`) -> readers -> `history.py` -> frames. The live backfill (human-approved) confirmed real data, not fixtures. Status: FLOWING.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full offline suite | `uv run --frozen pytest -q -x` | 836 passed, 3 skipped (skips: PowerShell/Windows-only/NaN-capture conditional) | PASS |

No network calls were made and the live database was not opened.

### Probe Execution

No probes declared for this phase. SKIPPED.

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| DATA-02 | 03-01..03-08 | ~10 years of daily MCX aluminium spot, one value per trading day | SATISFIED | Truth 1, 4 |
| DATA-04 | 03-01..03-08 | Daily history for USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal, Nifty 50 | SATISFIED | Truth 2 |

Orphaned requirements: none. REQUIREMENTS.md maps only DATA-02 and DATA-04 to Phase 3, and both are claimed by every plan. Both checkboxes and the traceability rows still read Pending and need updating by the orchestrator.

### Anti-Patterns Found

None. No TBD/FIXME/XXX markers in `src/` or the calendar doc.

### Human Verification Required

None outstanding. The live first backfill (plan 03-08 task 3) was run and approved by Ankesh on 2026-12-17; per instructions it was treated as human-verified and not re-run. Note that the exact row counts were not recorded in 03-08-SUMMARY.md, so that evidence rests on the approval statement.

### Gaps Summary

No gaps. Minor housekeeping (non-blocking): `03-VALIDATION.md` still has `status: draft`, `nyquist_compliant: false` and an unticked sign-off checklist even though the listed tests exist and pass; ROADMAP.md Phase 3 checkbox and REQUIREMENTS.md DATA-02/DATA-04 are still unticked; 03-08 files are uncommitted.

---

_Verified: 2026-12-17_
_Verifier: Claude (gsd-verifier)_
