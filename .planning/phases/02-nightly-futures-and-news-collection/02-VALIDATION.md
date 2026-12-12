---
phase: "2"
slug: "nightly-futures-and-news-collection"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
status: draft
nyquist_compliant: false
wave_0_complete: false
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

| Requirement / Decision | Behavior | Test Type | Automated Command | File Exists |
|------------------------|----------|-----------|-------------------|-------------|
| DATA-03 | Fixture page parses to all FUTCOM rows; near-month view gives ALUMINIUM 297.9 / OI 4199 | unit | `uv run --frozen pytest tests/test_bhavcopy_loader.py tests/test_futures_store.py -q` | ❌ W0 |
| DATA-03 | Validation gate (date mismatch, duplicates, truncation, missing div) stores nothing | unit | `uv run --frozen pytest tests/test_bhavcopy_loader.py -q` | ❌ W0 |
| DATA-03 / D-05 | Raw gz saved before parse and round-trips | unit | `uv run --frozen pytest tests/test_rawstore.py -q` | ❌ W0 |
| DATA-05 | Google News parse, suffix strip, UTC/IST, story key; two searches -> 1 headline, 2 hits | unit | `uv run --frozen pytest tests/test_google_news.py tests/test_news_store.py -q` | ❌ W0 |
| DATA-06 | RBI/SEBI/PIB fixtures -> announcements; link dedupe; overlap warning | unit | `uv run --frozen pytest tests/test_rss_feeds.py tests/test_announcements_store.py -q` | ❌ W0 |
| UPD-03 | Each failure shape -> fetch_log row with reason; other sources still stored | integration (fakes) | `uv run --frozen pytest tests/test_pipeline_isolation.py -q` | ❌ W0 |
| UPD-05 | Run twice -> counts unchanged; second process blocked by run lock; concurrent inserts unique | integration | `uv run --frozen pytest tests/test_pipeline_idempotent.py tests/test_update_lock.py tests/test_concurrent_writes.py -q` | ❌ W0 |
| WR-01/02/03/06 | Shared guard state, cross-process lock, clock step clamp, cooldown matrix | unit/multiprocess | `uv run --frozen pytest tests/test_rate_guard.py tests/test_rate_guard_concurrency.py -q` | partly |
| WR-09 | Duplicate keys in one batch raise, nothing written | unit | `uv run --frozen pytest tests/test_upsert_fill_only.py -q` | partly |
| WR-10 | Per-hop redirect allowlist | unit | `uv run --frozen pytest tests/test_http_fetch.py tests/test_source_spike.py -q` | partly |
| IN-05 | update.bat runs venv python, no prompt, exit code passed through | static | `uv run --frozen pytest tests/test_update_bat.py -q` | ❌ W0 |
| D-06 | Watchlist seed sync insert-only; DB flips survive | unit | `uv run --frozen pytest tests/test_watchlist_store.py -q` | ❌ W0 |
| Schema | Migrations 004+ additive, apply from version 3 | unit | `uv run --frozen pytest tests/test_db_migrations.py tests/test_no_destructive_sql.py -q` | ✅ add cases |
| UPD-02 | Registration script parses and carries the required flags, no stored password | static | `uv run --frozen pytest tests/test_register_task_script.py -q` | ❌ W0 |
| D-02 (conditional) | 30-day catch-up within budget, stops on block | unit | `uv run --frozen pytest tests/test_bhavcopy_catchup.py -q` | only if D-01 works |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/conftest.py` — autouse network blocker, fake clock/sleep, tmp-DB fixture
- [ ] Trimmed full-shape bhavcopy page HTML fixture; HTML "Access Denied" bodies for feed/JSON cases
- [ ] Test files marked ❌ W0 above (created by the plan that builds each feature)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| D-01 past-date retry | D-01 / 01-UAT item 2 | One live MCX request, date-gated, must not be automated | Run the recorded command on/after 2026-12-13 IST; record outcome in `docs/sources/mcx_bhavcopy.md` |
| Task registered, runs, catches up | UPD-02 | Needs the real Windows scheduler | Ankesh runs the registration script, `Start-ScheduledTask`, checks `fetch_runs`/`fetch_log` and `data/raw/mcx_bhavcopy/` next morning |
| Double run creates nothing new | UPD-05 | Real data end-to-end | Run `update.bat` twice; second run reports zero new rows |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
