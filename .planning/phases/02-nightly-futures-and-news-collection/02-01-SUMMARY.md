---
phase: 02-nightly-futures-and-news-collection
plan: 01
subsystem: data-sources
tags: [mcx, bhavcopy, past-date, rate-guard, fixture]

requires:
  - phase: 01-source-spike-and-local-store
    provides: RateGuard, scripts/source_spike.py mcx-bhavcopy-past, source notes, fixture tests
provides:
  - "Recorded outcome 'Past-date bhavcopy: works' (the D-02 gate line plan 02-12 reads)"
  - "Trimmed past-date fixture tests/fixtures/mcx_bhavcopy/past_date.json with README entry and test"
  - "Confirmed past-date request format, envelope shape and Date values"
affects: [02-12 futures catch-up, 02-02 to 02-05 guard changes, futures loader design]

actuals:
  tokens: 5000
  tasks: 2
  commits: 0

tech-stack:
  added: []
  patterns:
    - "One-shot live MCX request through the unmodified RateGuard, answer read offline with python -I"

key-files:
  created:
    - tests/fixtures/mcx_bhavcopy/past_date.json
  modified:
    - docs/sources/mcx_bhavcopy.md
    - docs/sources/README.md
    - .planning/phases/01-source-spike-and-local-store/01-UAT.md
    - tests/fixtures/README.md
    - tests/test_source_fixtures.py

key-decisions:
  - "Past-date bhavcopy works for a recent date: plan 02-12 builds the 30-day catch-up (D-02, D-03)"
  - "Fixture written with CRLF line endings, like the other JSON fixtures, so its sha256 matches after a Windows checkout (repo has text=auto)"

patterns-established:
  - "The past-date answer lists the contract expiring that day (7 contracts per aluminium symbol, not 6); is_traded must be applied per row"

requirements-completed: [DATA-03]

plan_head_before: 47a43e56a34b15ffb5f1192448dcda7186f8d768
plan_head_after: 47a43e56a34b15ffb5f1192448dcda7186f8d768

duration: 3min (Tasks 2 and 3; Task 1 was the earlier human checkpoint)
completed: 2026-12-15
status: complete
---

# Phase 2 Plan 01: Past-date bhavcopy retry Summary

**The one past-date MCX bhavcopy retry worked: GetDateWiseBhavCopy at the page-relative URL returned HTTP 200 JSON with 168 FUTCOM rows, all dated 11/30/2026, for the requested 2026-11-30, so the 30-day catch-up (D-02) goes ahead.**

Outcome label (the D-02 gate line, `docs/sources/mcx_bhavcopy.md`): `Past-date bhavcopy: works`.

## Performance

- **Duration:** about 3 min for Tasks 2 and 3 (live request at 2026-12-15T06:24:22Z warm-up, 06:24:28Z request)
- **Tasks:** 2 of 2 executed here (Task 1 was the human checkpoint, answered before this run); Task 3 ran
- **Files modified:** 5 modified, 1 created (excluding git-ignored data/)

## Accomplishments

- Sent exactly one warm-up plus one request through the unmodified Phase 1 RateGuard, never repeated, no other MCX request.
- Classified the answer "works" (HTTP 200, JSON, rows present, every row Date equals the requested date) and wrote the outcome and every fact into the source note, the sources README and UAT item 2.
- Saved a trimmed fixture (17 rows, 8,422 bytes) and replaced the old "no fixture" test with `test_past_date_bhavcopy_fixture_matches_the_retry`.

## Decisions

- **Ankesh's Task 1 reply, verbatim:** "go" (D = 2026-11-30, confirmed 2026-12-15 11:44 IST and again at 11:53 IST).
- **Pre-flight facts (recorded from the dispatch):** IST now 2026-12-15 Tuesday. D = 2026-11-30 (Monday), D2 = 2026-11-27 (Friday). `data/raw/spike/rate_state.json` MCX entry had `ist_date` 2026-12-12 (so 0 of 12 used on 2026-12-15) and `blocked_until` in the past. `rate_guard.py` and `scripts/source_spike.py` were unchanged against HEAD (checked again after the request: still unchanged).
- **Exact command run (once, exit 0):** `uv run --frozen python -X utf8 scripts/source_spike.py mcx-bhavcopy-past --date 2026-11-30 --date-format dd/mm/yyyy`
- Task 3 ran, because the label is "works" (D-02).

## Step 2 facts (read offline with `python -I`, json only)

| Fact | Value |
|------|-------|
| Full URL | `https://www.mcxindia.com/market-data/bhavcopy/GetDateWiseBhavCopy?InstrumentName=FUTCOM&fromDate=30%2F11%2F2026` |
| Params | `InstrumentName=FUTCOM`, `fromDate=30/11/2026` (dd/mm/yyyy) |
| HTTP status / content type | 200, `application/json; charset=utf-8` |
| Bytes / sha256 | 56,589 / `47ef296e9eb322171e15781ab93f98e475add4ae45302d6e72e7d68c1da06476` |
| Raw file | `data/raw/spike/mcx_bhavcopy/mcx-bhavcopy-past_20261215T062428_6c6245.json` (git-ignored) |
| Manifest outcome | `ok`, rows 168, fetched_at_utc 2026-12-15T06:24:28Z |
| Envelope | top-level keys `IsSuccess` (true), `Message` ("Request was successful"), `Data` (plain list of rows), `Metadata` (null) |
| Row count | 168, all `InstrumentName` FUTCOM, 29 distinct symbols |
| ALUMINIUM / ALUMINI rows | 7 and 7 (14), contracts 30NOV2026, 31DEC2026, 29JAN2027, 26FEB2027, 31MAR2027, 30JUN2027, 30SEP2027 |
| Distinct Date values | one: `11/30/2026` on all 168 rows (`DateDisplay` `30 Nov 2026`) |
| Date equals D | yes, all 168 rows parse with `%m/%d/%Y` to 2026-11-30 |
| Guard state after | MCX count 2 of 12 for 2026-12-15 |
| Manifest | 25 to 27 entries: one `mcx-warmup` and one `mcx-bhavcopy-past`, no other new entry |

Findings worth carrying into plan 02-12:

- The envelope here is a plain list in `Data`; the Phase 1 helper `_json_data_rows` accepts both shapes.
- The contract expiring on the requested day (30NOV2026) is present, so a past-date answer has 7 aluminium contracts per symbol, not the 6 of the page snapshot. ALUMINIUM 30NOV2026 had Volume 60 and OpenInterest 49, so the near-month rule picks it on that date.
- Far months differ in whether they traded (ALUMINIUM 26FEB2027 was an untraded settlement row, ALUMINI 26FEB2027 traded 1 lot), so `is_traded` must be applied per row, per day.
- Limits of the evidence: one date, 15 days back (D-08). How far back history goes is still unknown, and whether the expiry-day contract is always listed is not established.

## Deviations from Plan

None in the plan's tasks. Two execution-environment notes:

- **No-commit mode:** per the dispatch, nothing was committed (protected-branch guard on `main`), so `commits: 0` in the frontmatter and `plan_head_before` equals `plan_head_after`. The files are uncommitted on purpose and the orchestrator commits them. The `0` is not a missing-commit problem.
- **Task 1 checkpoint:** answered by the orchestrator before this run, with the reply recorded above.

## Issues Encountered

None. The first full pytest run after the edits passed.

## Known Stubs

None.

## Threat Flags

None. No new endpoint, auth path or schema; the raw capture and guard state stayed under git-ignored `data/raw/spike/`, and `git status --porcelain` lists nothing under `data/`.

## Verification

- `uv run --frozen pytest -q`: 156 passed, 3 skipped.
- `grep -cE '^Past-date bhavcopy: (works|does not work|blocked, untested)' docs/sources/mcx_bhavcopy.md` = 1; `not given yet` = 0; `D-08` = 3; `A retry needs Ankesh` (README) = 0; `result: [pending]` in 01-UAT.md = 2.
- `git diff --quiet HEAD -- src/mcx_research/loaders/rate_guard.py scripts/source_spike.py` exits 0.

## Next Phase Readiness

- Plan 02-12 can read the line `Past-date bhavcopy: works` and use `tests/fixtures/mcx_bhavcopy/past_date.json` for the catch-up parser.
- Plans 02-02 to 02-05 (D-07 guard changes, WR-01 state relocation) were waiting on this retry; it ran before them, as required. The updated MCX guard count (2 of 12 on 2026-12-15) lives in `data/raw/spike/rate_state.json` and is carried over by plan 02-02.

## Self-Check: PASSED

- FOUND: `tests/fixtures/mcx_bhavcopy/past_date.json` (8,422 bytes, sha256 `1bbc1e29...a8bf6` appears in `tests/fixtures/README.md`)
- FOUND: the outcome line in `docs/sources/mcx_bhavcopy.md`, the updated bullet in `docs/sources/README.md`, UAT item 2 result in `01-UAT.md`
- No commits to check (no-commit mode).

---
*Phase: 02-nightly-futures-and-news-collection*
*Completed: 2026-12-15*
