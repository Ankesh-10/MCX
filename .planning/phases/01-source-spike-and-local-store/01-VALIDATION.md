---
phase: "1"
slug: "source-spike-and-local-store"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: true) (#2117)
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-12"
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.2.0 |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` (`testpaths = ["tests"]`, `pythonpath = ["src"]`) |
| **Quick run command** | `uv run --frozen pytest -x -q` |
| **Full suite command** | `uv run --frozen pytest -q` |
| **Estimated runtime** | ~15 seconds (no network in tests) |

---

## Sampling Rate

- **After every task commit:** Run `uv run --frozen pytest -x -q`
- **After every plan wave:** Run `uv run --frozen pytest -q`
- **Before `/gsd-verify-work`:** Full suite must be green, plus the one-time fresh-install drill (clean clone, `uv sync --frozen --python 3.14`, `pytest -q`) and human review of the spike evidence
- **Max feedback latency:** 30 seconds
- **Network rule:** no test touches the live network; live checks live only in the spike script and its manual run

---

## Per-Task Verification Map

Filled by the planner/executor per task. Criterion → test file mapping from RESEARCH.md:

| Criterion | Behavior | Test Type | Automated Command | File Exists | Status |
|-----------|----------|-----------|-------------------|-------------|--------|
| SC1 | Imports, Python 3.14, SQLite FTS5 + WAL, `uv.lock` present | smoke | `uv run --frozen pytest tests/test_env_smoke.py -q` | ✅ | ✅ green |
| SC1 | Fresh install from lockfile | manual-once | `uv sync --frozen --python 3.14` in a clean clone, then `pytest -q` | manual | ⬜ manual-only |
| SC2 | Every v1 source has raw sample + note with required headings | unit (files) | `uv run --frozen pytest tests/test_source_notes.py -q` | ✅ | ✅ green |
| SC2 | Fixtures parse to documented columns; UTC→IST date helper; location switch; ALUMINIUM ≠ ALUMINI | unit | `uv run --frozen pytest tests/test_source_fixtures.py -q` | ✅ | ✅ green |
| SC3 | Import → list ordered by date; works on header-only/1-row file; re-import inserts 0 | unit | `uv run --frozen pytest tests/test_events_import.py -q` | ✅ | ✅ green |
| SC3 | Real reviewed seed: re-import adds 0, every row has source_url, year ≥ 2016 | unit | `uv run --frozen pytest tests/test_seed_file.py -q` | ✅ | ✅ green |
| SC4 | NULL/''/NaN upserts leave stored row identical | unit | `uv run --frozen pytest tests/test_upsert_fill_only.py -q` | ✅ | ✅ green |
| SC4 | DELETE / blanking UPDATE / INSERT OR REPLACE raise | unit | `uv run --frozen pytest tests/test_db_guards.py -q` | ✅ | ✅ green |
| SC4 | No destructive SQL in `src/` | unit (static) | `uv run --frozen pytest tests/test_no_destructive_sql.py -q` | ✅ | ✅ green |
| D-01/D-04 | WAL, user_version migrations, atomic rollback, idempotent connect | unit | `uv run --frozen pytest tests/test_db_migrations.py -q` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/test_env_smoke.py`, `tests/test_db_migrations.py`, `tests/test_db_guards.py`, `tests/test_upsert_fill_only.py`, `tests/test_events_import.py`, `tests/test_seed_file.py`, `tests/test_no_destructive_sql.py`, `tests/test_source_notes.py`, `tests/test_source_fixtures.py`
- [x] `tests/fixtures/` trimmed samples (spot, bhavcopy, Yahoo incl. NaN-Close row, RSS items from RBI/SEBI/PIB/Google News)
- [x] pytest available via `uv sync` (dev group/extra)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Fresh install from lockfile on Ankesh's PC | DATA-07 / SC1 | Needs a clean clone and real network to PyPI | Clone to a temp folder, `uv sync --frozen --python 3.14`, `uv run pytest -q` |
| Live source spike run | DATA-01 / SC2 | Live network, MCX rate limits | Run the spike script per source; review notes and raw samples |
| Events list content | DATA-01 / SC3 | Each event needs a human-checked source URL | Ankesh reviews the draft list before `data/events_seed.csv` is committed |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 30s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-12-16 (validate-phase audit: 9/9 automated rows green, 136 passed / 3 data-dependent skips; fresh-install drill stays manual-only)

## Validation Audit 2026-12-16

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
