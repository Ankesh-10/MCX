---
phase: 01-source-spike-and-local-store
plan: 03
subsystem: data
tags: [events, rbi, mcx, other_india, research]

requires: []
provides:
  - "Git-ignored draft data/raw/events_review/draft_market.csv (26 verified rbi/other_india event candidates) for Ankesh's review in plan 01-10"
  - "Git-ignored evidence file data/raw/events_review/draft_market_evidence.md (one Proof per row, plus unverified, out-of-range, global and MCX-browser-check lists)"
affects: [01-07 events importer, 01-10 events review, phase 9 event study]

actuals:
  tokens: 0   # no tracked files changed; outputs are git-ignored review files plus this SUMMARY
  tasks: 2
  commits: 0  # orchestrator commits this SUMMARY (parallel-run override)

tech-stack:
  added: []
  patterns:
    - "Primary pages opened with the web fetch tool. One RBI PDF was read with a stdlib zlib stream decoder. Draft written with the stdlib csv module"

key-files:
  created:
    - data/raw/events_review/draft_market.csv (git-ignored)
    - data/raw/events_review/draft_market_evidence.md (git-ignored)
    - .planning/phases/01-source-spike-and-local-store/01-03-SUMMARY.md
  modified: []

key-decisions:
  - "Each RBI row cites the MPC resolution (or, for 2016-04-05, the pre-MPC policy statement) and uses the date printed on it. MPC minutes, published about two weeks later, are not used as row sources"
  - "2016-10-04 cites the RBI MSF notification RBI/2016-2017/77 of the same date, which restates the MPC decision, because the resolution page itself was not found"
  - "Demonetisation (2016-11-08) cites the RBI notice, because PIB returned 403 to the fetch tool"
  - "The NFMIMS row (2021-03-31) cites the Ministry of Mines NFMIMS portal, because the DGFT notification PDF was not found. Its notes flag the garbled Chapter 76 wording for Ankesh to check"
  - "Three off-cycle actions are included: 2020-03-27, 2020-05-22 and 2022-05-04"

patterns-established:
  - "Same pattern as plan 01-02: a row is proposed only when its primary source was opened and a verbatim quote of 40 words or fewer is recorded. Everything else goes to the named lists in the evidence file"

requirements-completed: [DATA-07]

coverage:
  - id: D1
    description: "Market-category events draft (rbi, mcx, other_india) passes the plan's self-check"
    requirement: DATA-07
    verification:
      - kind: other
        ref: "Task 2 self-check: '26 rows; bad lines: []' exit 0; git check-ignore on both draft paths exit 0; git status --porcelain lists nothing under data/; git diff --quiet -- data/events_seed.csv exit 0; every evidence 'Source opened' URL equals its row's source_url; longest proof quote is 36 words"
        status: pass
    human_judgment: false
  - id: D2
    description: "Ankesh approves or rejects each drafted event before it enters data/events_seed.csv, and checks the MCX circulars in a browser"
    verification: []
    human_judgment: true
    rationale: "CONTEXT.md requires Ankesh to review curated events before they are committed (plan 01-10). MCX circulars could not be opened automatically"

duration: ~40min
completed: 2026-12-12
status: complete
---

# Phase 01 Plan 03: Market Events Draft Summary

**26 market events are drafted, each checked on a primary page opened in this run. They are 24 RBI policy repo-rate changes, all on rbi.org.in, from 2016-04-05 (6.50%) to 2026-12-04 (6.00%), including 3 off-cycle actions, and 2 other_india events: the 2016 demonetisation and the 2021 copper/aluminium NFMIMS import registration. There are no MCX rows: MCX's site answered the first request with 403, so the circulars are listed for Ankesh to check by hand.**

## Performance

- **Duration:** about 40 min
- **Completed:** 2026-12-12
- **Tasks:** 2 of 2
- **Files:** 2 git-ignored review files under the main checkout's `data/raw/events_review/`, plus this SUMMARY

## Accomplishments

- **Rows by category:** rbi 24, mcx 0, other_india 2 (26 in total).
- **Evidence file lists:**
  - 7 unverified candidates (not proposed)
  - 0 out of range (before 2016)
  - 0 global candidates (need Ankesh, N3)
  - 4 MCX items for Ankesh to check in a browser
- **MCX requests:** 1 of the 4 allowed went to www.mcxindia.com. It returned HTTP 403, and MCX was not contacted again.
- **Rate history is complete:** the repo-rate chain is continuous across the rows (6.75 -> 6.50 -> 6.25 -> 6.00 -> 6.25 -> 6.50 -> 6.25 -> 6.00 -> 5.75 -> 5.40 -> 5.15 -> 4.40 -> 4.00 -> 4.40 -> 4.90 -> 5.40 -> 5.90 -> 6.25 -> 6.50 -> 6.25 -> 6.00 -> 5.50 -> 5.25 -> 5.50 -> 6.00). So no rate change from 2016 to today appears to be missing. Meetings that held the rate are not rows.
- **New 2026 hikes found:** the RBI moved to tightening in 2026, with +25 bp on 2026-10-07 and +50 bp on 2026-12-04, both under a "calibrated tightening" stance. Neither is in the research notes.
- No row falls on a weekend.

## Task Commits

None. Under the parallel-run override, no git writes were made. The draft files are git-ignored, and the orchestrator commits this SUMMARY.

## Deviations from Plan

- **No mcx rows.** The only automated MCX request (the aluminium product page) returned 403. Web search did not surface the 2019 THANE or 2021 RAIPUR location-change circulars. These items, plus contract and delivery-centre changes, are listed under "MCX items for Ankesh to check in a browser".
- **COVID lockdown (2020-03-24) not proposed.** PIB and the MHA PDF returned 403, and the NDMA order pages returned 404. A curl retry of the PIB page was blocked by the session's permission classifier and was not pursued.
- **Fetch budget:** 40 web fetches, within the guide of about 45.

## Issues Encountered

- The 2021-03-31 NFMIMS row cites the Ministry of Mines **copper** NFMIMS page. On that page the Chapter 76 sentence is garbled ("specific iron & mines items appearing in Chapter 76"). The aluminium page `imports.gov.in/MIMSA/al` returned 404. Ankesh should confirm the aluminium scope on the DGFT notification before approving this row.
- Rows for 2016-10-04 (MSF notification) and 2016-11-08 (RBI notice) cite secondary RBI documents on rbi.org.in, not the MPC resolution or the PIB release.

## Next Phase Readiness

- Plan 01-10 can merge `data/raw/events_review/draft_market.csv` with `draft_policy.csv` into the review file. Nothing has been written to `data/events_seed.csv`.
- Open for Ankesh:
  - the 4 MCX browser checks (MUMBAI to THANE 2019-03-01, THANE to RAIPUR 2021-03-01, Raipur delivery centre, contract and spec changes)
  - the lockdown candidate (open the PIB link by hand)
  - decision N3 on global events

## Self-Check: PASSED

- Both draft files exist under `C:/Users/Asus/Desktop/code/mcx/data/raw/events_review/` and are git-ignored.
- The Task 2 self-check prints "26 rows; bad lines: []" and exits 0. `git status --porcelain` lists nothing under `data/`, and `data/events_seed.csv` is unchanged.
- The evidence file has all four required list headings, the MCX request count, and the per-category counts at the top.
