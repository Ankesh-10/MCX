---
phase: 02-nightly-futures-and-news-collection
plan: 04
subsystem: infra
tags: [http-fetch, redirects, soft-block, wr-06, wr-10, spike-runner]

requires:
  - phase: 02-nightly-futures-and-news-collection
    provides: "02-02 RateGuard.record_block(cooldown_s=), loaders/guards.py cooldown constants; 02-03 offline conftest"
provides:
  - "loaders/http_fetch.py: Fetched, fetch(), is_mcx_url, MCX_HOST - one GET per hop, per-hop redirect allowlist, hard/soft MCX block classification"
  - "scripts/source_spike.py: fetch_once on top of http_fetch.fetch; Runner.mcx_fetch persists a 120 s cooldown on soft blocks"
affects: [02-05 review ledger, 02-06 tracer, bhavcopy and news loaders]

actuals:
  tokens: 16000
  tasks: 2
  commits: 0

tech-stack:
  added: []
  patterns:
    - "Every GET passes allow_redirects=False; the fetcher re-checks each Location (https + caller allowlist), max 3 hops"
    - "before_request=guard.acquire runs before every hop, so redirects are rate-limited too"
    - "Fetched.cooldown is only ever set for www.mcxindia.com; the caller decides what to record"

key-files:
  created:
    - src/mcx_research/loaders/http_fetch.py
    - tests/test_http_fetch.py
  modified:
    - scripts/source_spike.py
    - tests/test_source_spike.py

key-decisions:
  - "A redirect refused or over the hop limit on MCX also carries a soft cooldown (the plan named only too_many_redirects); MCX never needs a redirect"
  - "The spike exits 2 for outcome disallowed_redirect (as for a disallowed URL); a soft block exits 1 (a failure, not a hard block)"
  - "fetch_once defaults to max_hops=0 (no redirect); rss and gnews pass max_hops=3 with their own allowlists"

requirements-completed: [UPD-03, UPD-05]

plan_head_before: 0ef757957688963468ba39e5d2e58f869e4113fb
plan_head_after: 0ef757957688963468ba39e5d2e58f869e4113fb
duration: about 15 min
completed: 2026-12-15
status: complete
---

# Phase 2 Plan 04: Shared fetcher with redirect allowlist and MCX soft blocks Summary

**One shared fetcher (`loaders/http_fetch.py`) that sends one GET per hop, follows redirects only to allowed https hosts, and tells the caller whether an MCX failure is a hard block (600 s) or a soft block (120 s); the spike runner now runs on it.**

Research tool for personal use, not investment advice.

## Accomplishments

- `fetch()`: `allow_redirects=False` on every GET, `Location` resolved with `urljoin`, refused unless https and allowed (default: same host as the first URL), at most `max_hops` hops, refused redirects end as `disallowed_redirect` / `too_many_redirects` with an empty body. No retry loop anywhere. Byte cap with truncation, `bytes_total` keeps the true length.
- MCX classification: 403, 404 and HTML-where-JSON -> `blocked` / hard; 429, 5xx, timeout, connection error -> soft; other hosts never carry a cooldown.
- Spike: `fetch_once` delegates to the fetcher (manifest keys kept, `cooldown` and `hops` added; raw bytes still written before parsing and skipped when no body was read). `Runner.mcx_fetch` calls `record_block(reason, cooldown_s=MCX_SOFT_COOLDOWN_S)` on soft blocks. `cmd_rss` uses `check_rss_url` with 3 hops, `cmd_gnews` uses a new `check_gnews_url` (https news.google.com) with 3 hops. `Runner.http_fetch` passes `guard.acquire` as `before_request`.

## Review IDs fixed, with tests (plan 02-05 updates the review ledger from these)

| ID | Fix | Tests |
|----|-----|-------|
| WR-10 (redirects followed to any host) | allow_redirects=False, per-hop allowlist, 3 hops | `tests/test_http_fetch.py::test_redirect_to_other_host_is_refused`, `::test_redirect_to_plain_http_is_refused`, `::test_redirect_loop_stops`, `::test_relative_location_is_resolved`, `::test_redirect_to_allowed_host_is_followed`, `::test_default_allowlist_is_same_host_https`, `::test_every_get_disables_auto_redirects`; `tests/test_source_spike.py::test_rss_redirect_off_allowlist_not_parsed`, `::test_rss_redirect_to_allowed_host_is_followed_and_rate_limited`, `::test_gnews_redirect_to_other_host_refused`, `::test_get_never_auto_follows_redirects` |
| WR-06 (429/5xx/timeouts on MCX not cooled down) | `Fetched.cooldown == "soft"` -> `record_block(cooldown_s=120)` | `tests/test_http_fetch.py::test_mcx_soft_blocks`, `::test_mcx_hard_blocks`, `::test_other_host_statuses`, `::test_no_retry_after_failure`; `tests/test_source_spike.py::test_mcx_429_leaves_guard_in_cooldown`, `::test_mcx_5xx_is_soft_block`, `::test_mcx_timeout_is_soft_block`, `::test_mcx_403_still_hard_block`, `::test_soft_block_never_shortens_a_hard_one`, `::test_mcx_redirect_is_not_followed` |

## Deviations from Plan

**1. [Rule 2 - hardening] Disallowed or over-limit redirect on MCX carries a soft cooldown**
- The plan specified it for too_many_redirects only; a refused redirect from MCX is just as odd, so both are soft. No effect on other hosts.

**2. [Rule 1 - consistency] `_exit_for` returns 2 for outcome `disallowed_redirect`**
- Keeps the documented "2 = blocked or disallowed" exit code meaning; module docstring updated.

**3. `MCX_HOST` in the spike now aliases `http_fetch.MCX_HOST`; `MCX_COOLDOWN_S` aliases `MCX_HARD_COOLDOWN_S`** (same values).

Otherwise: none - plan executed as written. No per-task commits (no-commit mode).

## Verification

- `uv run --frozen pytest -q`: 224 passed, 3 skipped, about 52 s (about 45 s before; the extra time is the new tests and normal variation).
- `uv run --frozen python -X utf8 scripts/source_spike.py --help` lists all sub-commands.
- Acceptance greps: `http_fetch.fetch(` in the spike = 1; `MCX_SOFT_COOLDOWN_S` in the spike = 3; `allow_redirects=allow_redirects` = 0; `allow_redirects=False` in http_fetch.py = 2; retry-loop grep = 0.
- All tests use fake sessions; no network access, `data/mcx_research.db` not opened.

## Known Stubs

None.

## Threat Flags

None. T-02-10, T-02-11 and T-02-12 are mitigated by the tests above.

## Commits

0, no-commit mode (the orchestrator commits the files afterwards).

## Self-Check: PASSED

- FOUND: src/mcx_research/loaders/http_fetch.py, tests/test_http_fetch.py, scripts/source_spike.py, tests/test_source_spike.py
- No commits to check (no-commit mode).

---
*Phase: 02-nightly-futures-and-news-collection*
*Completed: 2026-12-15*
