---
phase: "3"
slug: "ten-year-history-on-one-calendar"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-17"
---

# Phase 3 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options] testpaths = ["tests"]` |
| **Quick run command** | `uv run --frozen pytest -q tests/test_spot_loader.py tests/test_yahoo_loader.py tests/test_calendar.py tests/test_returns.py -x` |
| **Full suite command** | `uv run --frozen pytest -q` |
| **Estimated runtime** | ~25 seconds |

Autouse fixtures already block the network and redirect `data/`, `logs/` and the live DB; `tmp_db` gives a migrated DB. `test_no_destructive_sql.py` and `test_db_migrations.py` automatically cover migration 008.

---

## Sampling Rate

- **After every task commit:** Run the quick run command plus the touched test file
- **After every plan wave:** Run `uv run --frozen pytest -q`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

Filled in from the plans (task IDs assigned by the planner). Requirement → test map from 03-RESEARCH.md:

| Requirement | Behavior | Test Type | Automated Command | File Exists | Status |
|-------------|----------|-----------|-------------------|-------------|--------|
| DATA-02 | Spot parse: IST date from epoch, ALUMINI excluded, duplicate collapse by epoch | unit | `uv run --frozen pytest tests/test_spot_loader.py -x` | ❌ W0 | ⬜ pending |
| DATA-02 | Known dates (2019-02-28 134.75 MUMBAI, 2019-03-01 152.30 THANE, 2021-03-01 175.10 RAIPUR, 2026-11-08 Sunday present, 2019-03-04 absent, pre-2016 00:20 IST row) | unit (fixture) | `uv run --frozen pytest tests/test_spot_known_dates.py -x` | ❌ W0 | ⬜ pending |
| DATA-02 | `v_mcx_spot_daily` = last session, one row per date | integration | `uv run --frozen pytest tests/test_spot_store.py -x` | ❌ W0 | ⬜ pending |
| DATA-02 | Backfill chunks + ledger; resume after crash, 0 duplicates; guard ≤ 12/day | integration | `uv run --frozen pytest tests/test_spot_step.py -x` | ❌ W0 | ⬜ pending |
| DATA-04 | Yahoo frame → rows: NaN Close dropped, dividends kept, Adj Close ignored, dates tz-naive local | unit | `uv run --frozen pytest tests/test_yahoo_loader.py -x` | ❌ W0 | ⬜ pending |
| DATA-04 | Full vs 10-day overlap fetch, revisions logged, NaN never overwrites, split → re-base, rate limit → blocked | integration | `uv run --frozen pytest tests/test_yahoo_step.py -x` | ❌ W0 | ⬜ pending |
| DATA-04 | `Ticker.info` never touched (tz cache pre-seeded) | unit | `uv run --frozen pytest tests/test_yahoo_loader.py -k info -x` | ❌ W0 | ⬜ pending |
| both | Calendar: weekend MCX session kept, carry-forward ≤ 2 days with filled flag, beyond → NaN | unit | `uv run --frozen pytest tests/test_calendar.py -x` | ❌ W0 | ⬜ pending |
| both | Returns: simple, NaN across filled/missing, dividend added, break days blank only those returns | unit | `uv run --frozen pytest tests/test_returns.py -x` | ❌ W0 | ⬜ pending |
| both | D-07 move flags written, never blanking; confirm moves to return_breaks | integration | `uv run --frozen pytest tests/test_move_flags.py -x` | ❌ W0 | ⬜ pending |
| both | Migration 008: tables, no-delete triggers, seed rows | integration | `uv run --frozen pytest tests/test_history_migration.py -x` | ❌ W0 | ⬜ pending |
| both | STEPS isolation: spot crash does not stop other steps | integration | `uv run --frozen pytest tests/test_update_isolation.py -x` | ✅ (extend) | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/fixtures/mcx_spot/pre2016_trimmed.json` — whole rows cut from the raw spike file (2005-11-08..16 incl. the 287.00 Saturday, the 2006-02-01 00:20 row, the 2009-12-22 00:15 pair, one ordinary Saturday); provenance in `tests/fixtures/README.md`
- [ ] `tests/fixtures/yahoo/actions_*.csv` — frames with `Dividends`/`Stock Splits` columns, synthetic action rows labelled as synthetic
- [ ] Fake `Ticker.history` injectable via `Deps` and a fake MCX session for the spot step
- [ ] Test files in the map above

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| First real backfill on Ankesh's PC (2-3 MCX requests, 6 Yahoo calls) lands ~2,800+ spot days and six series from 2016 | DATA-02, DATA-04 | Live network; tests never touch it | Run `update.bat` (or the `--steps mcx_spot,yahoo` option) with Ankesh present; check fetch_log rows and counts |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
