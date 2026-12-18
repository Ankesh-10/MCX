---
phase: "1"
slug: "source-spike-and-local-store"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
threats_total: 29
threats_closed: 29
asvs_level: 1
block_on: high
created: "2026-12-16"
audited: "2026-12-16"
---

# Phase 1 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.
> Research tool for personal use, not investment advice.

Register authored at plan time (`<threat_model>` blocks of 01-01 to 01-11). Audited by gsd-security-auditor
(Sonnet) against the code at HEAD 50d8e06, after the Phase 2 work and the 2026-12-16 review fixes
(WR-04, WR-05, WR-07, WR-08, migration 007). No mitigation was weakened. Threat-related tests at that HEAD:
295 passed, 3 skipped (Yahoo NaN-Close fixture cases, not security checks).

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Internet → PC | MCX, Yahoo, Google News, RBI, SEBI, PIB responses fetched by the spike script | Public market data and headlines (untrusted input) |
| CSV seed → DB | `data/events_seed.csv` imported on every `run.bat` launch | Human-reviewed event rows |
| PyPI → venv | `uv sync --frozen` from `uv.lock` | Third-party packages (hash-pinned) |
| PC → git | What is committed vs kept local | `data/` and `logs/` stay local; fixtures are public data |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-01-01 | Tampering | store/events.py import | high | mitigate | `?` placeholders; interpolated SQL only from hard-coded/identifier-checked names (`events.py:257`, `db.py:94`, `upsert.py`) | closed |
| T-01-02 | Tampering | db.migrate | medium | mitigate | `BEGIN IMMEDIATE`, user_version recheck, ROLLBACK, newer schema refused (`db.py:79-98`; test_failed_migration_rolls_back, test_newer_schema_is_refused) | closed |
| T-01-03 | Info Disclosure | data/mcx_research.db | low | mitigate | `.gitignore` `data/*`, `*.db`; `git check-ignore` confirms db, WAL, raw, logs | closed |
| T-01-SC | Tampering | uv lock / sync | high | mitigate | `mcx-data==1.2.0`, uv.lock sha256 (40 packages, pypi.org), `--frozen` on the only install path; `uv lock --check --offline` exit 0 | closed |
| T-01-04 | Spoofing | draft policy rows | high | mitigate | Primary-source URL + proof quote per row; reviewed table matches seed exactly | closed |
| T-01-05 | Tampering | fetched pages | medium | mitigate | Fetched text is data; no eval/exec/pickle/subprocess in src or scripts | closed |
| T-01-06 | Spoofing | draft market rows | high | mitigate | As T-01-04 | closed |
| T-01-07 | DoS | MCX access (drafting) | medium | mitigate | Request log: 1 of 4 allowed, stopped on 403 | closed |
| T-01-08 | Tampering | run.bat install | high | mitigate | `uv sync --frozen --python 3.14`; no pip path | closed |
| T-01-09 | DoS | bat output encoding | medium | mitigate | `PYTHONUTF8=1`, `-X utf8`, stdout reconfigured | closed |
| T-01-10 | Tampering | events table | high | mitigate | Guard triggers 002 + 007, `recursive_triggers=ON`, static destructive-SQL scan (whole-text since WR-07), test_db_guards | closed |
| T-01-11 | Tampering | migrations | high | mitigate | test_migrations_are_additive_only (001-007), rollback and newer-schema tests | closed |
| T-01-12 | DoS | MCX access | high | mitigate | RateGuard 10 s / 12 per IST day / 600 s cooldown, shared locked state file, hard block on 403/404/HTML-for-JSON, no retries | closed |
| T-01-13 | Tampering | parsing responses | medium | mitigate | json/feedparser/html.parser/pandas only; 20 MB cap; timeouts; https allow-list incl. redirects (test_rss_url_override) | closed |
| T-01-14 | DoS | Google News | low | mitigate | 8 s spacing, stop on 429 (test_gnews_stops_on_429) | closed |
| T-01-15 | Info Disclosure | raw captures | low | mitigate | Only under git-ignored `data/raw/`; no upload code | closed |
| T-01-16 | Tampering | upsert identifiers | high | mitigate | Regex + `pragma_table_info` check; test_bad_identifiers_rejected | closed |
| T-01-17 | Tampering | stored values | high | mitigate | `is_blank` (None/NaN/NA/whitespace) never overwrites; test_blank_values_never_overwrite | closed |
| T-01-18 | Repudiation | changed values | medium | mitigate | `value_revisions` row in the same transaction | closed |
| T-01-19 | Tampering | events import | medium | mitigate | validate_row (ISO shape check since WR-04), all-or-nothing, conflicts reported only | closed |
| T-01-20 | Tampering | fixture trimming | medium | mitigate | 17 fixtures re-checked: whole-row subsets, sha256 and fetched_at_utc recorded | closed |
| T-01-21 | Info Disclosure | committed fixtures | low | accept | See Accepted Risks AR-01 | closed |
| T-01-22 | Repudiation | data notes | medium | mitigate | test_raw_sample_points_to_fixture (7 notes) | closed |
| T-01-23 | Tampering | reading captures | low | mitigate | Parsed as data only; tests block sockets/DNS | closed |
| T-01-24 | Spoofing | events_seed.csv | high | mitigate | Human approval recorded; 45 rows, all https primary sources; test_every_row_has_source_and_2016_plus | closed |
| T-01-25 | Tampering | seed import on launch | medium | mitigate | Full validation, all-or-nothing, policy D, guard triggers; re-import adds 0 | closed |
| T-01-26 | Tampering | Yahoo/feed fixtures | medium | mitigate | As T-01-20 | closed |
| T-01-27 | Tampering | feed text | low | mitigate | As T-01-23 | closed |
| T-01-28 | Info Disclosure | committed fixtures | low | accept | See Accepted Risks AR-01 | closed |

*Status: open · closed · open — below high threshold (non-blocking)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-01 | T-01-21, T-01-28 | Fixtures are public market prices and public headlines, each ≤ 50 KB (enforced by test), no personal data. A GitHub `origin` remote is now configured (the plan said "no remote"); nothing shows as pushed locally and `data/`, `logs/` stay untracked, so the risk stays acceptable: remote configured, content public, no personal data. | plan-time acceptance, re-checked 2026-12-16 | 2026-12-16 |
| AR-02 | T-01-SC (plans 02, 03, 05-11) | These plans installed no package; `uv.lock` and `pyproject.toml` unchanged since the approved install. | plan-time acceptance | 2026-12-16 |

*Accepted risks do not resurface in future audit runs.*

## Advisories (below threshold, not threats)

- The "How to refetch" snippets in `docs/sources/*.md` use `uv run` without `--frozen` (docs only, not an install path).
- `http_fetch.py` applies the 20 MB cap after reading the whole body (refuses, but does not bound memory).
- Phase 2 surface (nightly pipeline, scheduled task, raw gzip store) is covered by `02-SECURITY.md`, not here.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-16 | 29 | 29 | 0 | gsd-security-auditor (Sonnet), secure-phase State B |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-16

## Security Audit 2026-12-18

| Metric | Count |
|---|---|
| Threats found | 29 |
| Closed | 29 |
| Open | 0 |
