---
phase: "2"
slug: "nightly-futures-and-news-collection"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-12"
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Source: 02-RESEARCH.md "## Validation Architecture".

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` (`testpaths = ["tests"]`, `pythonpath = ["src"]`) |
| **Quick run command** | `uv run --frozen pytest -x -q` |
| **Full suite command** | `uv run --frozen pytest -q` (baseline 156 passed, 3 skipped) |
| **Estimated runtime** | ~5-15 seconds |
| **Network rule** | No test touches the network: root `tests/conftest.py` autouse blocker; fetchers take injected session/clock/sleep |

---

## Sampling Rate

- **After every task (executors run no-commit; see plans):** Run `uv run --frozen pytest -x -q`
- **After every plan wave:** Run `uv run --frozen pytest -q`
- **Before `/gsd-verify-work`:** Full suite must be green, plus the human checklist below
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Requirement / Decision | Behavior | Test Type | Automated Command | File Exists | Status |
|------------------------|----------|-----------|-------------------|-------------|--------|
| DATA-03 | Fixture page parses to all FUTCOM rows; near-month view gives ALUMINIUM 297.9 / OI 4199; raw rows kept per contract | unit | `uv run --frozen pytest tests/test_bhavcopy_loader.py tests/test_futures_store.py -q` | ✅ | ✅ green |
| DATA-03 | Validation gate (date mismatch, duplicates, truncation, missing div) stores nothing | unit | `uv run --frozen pytest tests/test_bhavcopy_loader.py tests/test_bhavcopy_step.py -q` | ✅ | ✅ green |
| DATA-03 / D-05 | Raw gz saved before parse, kept on gate failure, round-trips | unit | `uv run --frozen pytest tests/test_futures_store.py tests/test_bhavcopy_step.py -q` | ✅ | ✅ green |
| DATA-05 | Google News parse, suffix strip, UTC/IST, story key; two searches -> 1 headline, 2 hits, first-fetched kept | unit | `uv run --frozen pytest tests/test_google_news.py -q` | ✅ | ✅ green |
| DATA-06 | RBI/SEBI/PIB fixtures -> announcements; link dedupe; overlap warning | unit | `uv run --frozen pytest tests/test_rss_feeds.py tests/test_pipeline_tracer.py -q` | ✅ | ✅ green |
| UPD-03 | Each failure shape x each source -> fetch_log row with reason; other sources still stored | integration (fakes) | `uv run --frozen pytest tests/test_update_isolation.py tests/test_pipeline_tracer.py -q` | ✅ | ✅ green |
| UPD-05 | Run twice -> counts unchanged; second process blocked by run lock (exit 3); overlapping runs without the lock stay unique | integration/multiprocess | `uv run --frozen pytest tests/test_update_concurrency.py tests/test_update_entry.py -q` | ✅ | ✅ green |
| WR-01/02/03/06 | Shared guard state, cross-process lock, clock step clamp, cooldown matrix | unit/multiprocess | `uv run --frozen pytest tests/test_rate_guard.py tests/test_rate_guard_concurrency.py -q` | ✅ | ✅ green |
| WR-09 | Duplicate keys in one batch raise, nothing written | unit | `uv run --frozen pytest tests/test_upsert_fill_only.py -q` | ✅ | ✅ green |
| WR-10 | Per-hop redirect allowlist | unit | `uv run --frozen pytest tests/test_http_fetch.py tests/test_source_spike.py -q` | ✅ | ✅ green |
| IN-05 | update.bat: static checks, plus run for real: exit code and args pass through, output goes to log, missing .venv exits 2, no prompt | static + smoke | `uv run --frozen pytest tests/test_update_entry.py tests/test_update_bat_behaviour.py -q` | ✅ | ✅ green |
| D-06 | Watchlist seed sync insert-only; DB flips survive | unit | `uv run --frozen pytest tests/test_seed_sync.py tests/test_pipeline_tracer.py -q` | ✅ | ✅ green |
| Schema | Migrations 004+ additive, apply from version 3 | unit | `uv run --frozen pytest tests/test_db_migrations.py tests/test_no_destructive_sql.py -q` | ✅ | ✅ green |
| UPD-02 | Registration script parses and carries the required flags, no stored password | static | `uv run --frozen pytest tests/test_register_task_script.py -q` | ✅ | ✅ green |
| D-02 | 30-day catch-up within budget, stops on block | unit | `uv run --frozen pytest tests/test_bhavcopy_catchup.py -q` | ✅ | ✅ green (see audit note on WR-06 work in progress) |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/conftest.py` — autouse network blocker, fake clock/sleep, tmp-DB fixture
- [x] Trimmed full-shape bhavcopy page HTML fixture; HTML "Access Denied" bodies for feed/JSON cases
- [x] Test files for every row above exist (the plan names test_pipeline_isolation / test_pipeline_idempotent / test_update_bat became test_update_isolation / test_update_concurrency / test_update_entry + test_update_bat_behaviour)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| D-01 past-date retry | D-01 / 01-UAT item 2 | One live MCX request, date-gated, must not be automated | Run the recorded command on/after 2026-12-13 IST; record outcome in `docs/sources/mcx_bhavcopy.md` |
| Task registered, runs, catches up | UPD-02 | Needs the real Windows scheduler | Ankesh runs the registration script, `Start-ScheduledTask`, checks `fetch_runs`/`fetch_log` and `data/raw/mcx_bhavcopy/` next morning |
| Double run creates nothing new on real data | UPD-05 | Proved offline with fakes and on real data once (02-VERIFICATION); repeat is optional | Run `update.bat` twice; second run reports zero new rows |
| Scheduled run fires with the app closed, next-morning rows | UPD-02, SC2 | Needs real time passing and the real scheduler | Ankesh follows the human_verification steps in 02-VERIFICATION.md |
| Sleep/wake catch-up (StartWhenAvailable) | UPD-02, SC2 | Windows scheduler behaviour, not testable offline | Sleep the PC through a start time, wake it, read logs\\update.log |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 30s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** validated 2026-12-16

## Validation Audit 2026-12-16

| Metric | Count |
|---|---|
| Gaps found | 1 |
| Resolved | 1 |
| Escalated | 0 |

## Validation Audit 2026-12-18

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
