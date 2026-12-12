---
phase: 01-source-spike-and-local-store
plan: 02
subsystem: data
tags: [events, policy, budget, quality-control-order, anti-dumping, research]

requires: []
provides:
  - "Git-ignored draft data/raw/events_review/draft_policy.csv (20 verified policy-event candidates) for Ankesh's review in plan 01-10"
  - "Git-ignored evidence file data/raw/events_review/draft_policy_evidence.md (one Proof per row, plus unverified, out-of-range and global lists)"
affects: [01-07 events importer, 01-10 events review, phase 9 event study]

actuals:
  tokens: 0   # no tracked files changed; outputs are git-ignored review files plus this SUMMARY
  tasks: 2
  commits: 0  # orchestrator commits this SUMMARY (parallel-run override)

tech-stack:
  added: []
  patterns:
    - "Primary sources fetched with curl and read with pdftotext; draft written with the stdlib csv module"

key-files:
  created:
    - data/raw/events_review/draft_policy.csv (git-ignored)
    - data/raw/events_review/draft_policy_evidence.md (git-ignored)
    - .planning/phases/01-source-spike-and-local-store/01-02-SUMMARY.md
  modified: []

key-decisions:
  - "Event date = date printed on the source (Budget speech date, 'New Delhi, the ...' order date, DGTR 'Date:' line). Where the Gazette masthead date differs, it is recorded in notes"
  - "Budget-day aluminium duty changes stay in the Budget row's notes (2016-17, 2017-18, 2020-21), not as separate duty rows"
  - "The DGTR 2025 foil final findings are proposed as a trade_remedy row because the finding itself was opened; the Ministry of Finance ADD notifications (02/2025, 15/2025) stay unverified because CBIC could not be opened"
  - "The two similarly named 2023 QCOs (Ministry of Mines 'Aluminium and Aluminium Alloys', S.O. 3846(E); DPIIT 'Aluminium and Aluminium Alloy Products', S.O. 4241(E)) are kept as separate orders with their own amendment chains"

patterns-established:
  - "Draft review files: proposed rows only with an opened primary source and a <=40-word verbatim proof; everything else goes to named lists in the evidence file"

requirements-completed: [DATA-07]

coverage:
  - id: D1
    description: "Policy-category events draft (budget, duty, trade_remedy, quality_order) passes the plan's self-checks"
    requirement: DATA-07
    verification:
      - kind: other
        ref: "Task 1 self-check: '20 rows; 13 budget/duty; proofs: 20 ; bad lines: []' exit 0; Task 2 self-check: '20 rows; bad lines: []' exit 0; git check-ignore on both draft paths exit 0; git diff --quiet -- data/events_seed.csv exit 0"
        status: pass
    human_judgment: false
  - id: D2
    description: "Ankesh approves or rejects each drafted event before it enters data/events_seed.csv"
    verification: []
    human_judgment: true
    rationale: "CONTEXT.md requires Ankesh to review curated events before they are committed (plan 01-10)"

duration: ~35min
completed: 2026-12-12
status: complete
---

# Phase 01 Plan 02: Policy Events Draft Summary

**20 policy events drafted, each checked against a government PDF opened in this run: 13 Union Budgets (2016-17 to 2026-27, including both interim Budgets), 6 BIS aluminium Quality Control Orders and amendments from the Gazette, and 1 DGTR aluminium-foil anti-dumping final finding. All are waiting for Ankesh's review.**

## Performance

- **Duration:** about 35 min
- **Completed:** 2026-12-12
- **Tasks:** 2 of 2
- **Files:** 2 git-ignored review files under the main checkout's `data/raw/events_review/`, plus this SUMMARY

## Accomplishments

- Per-category counts: budget 13, duty 0, trade_remedy 1, quality_order 6 (20 rows in total).
- Unverified candidates (not proposed): 10. Out of range (before 2016): 1. Global candidates (need Ankesh, N3): 1.
- Every Budget date was read from the speech PDF on indiabudget.gov.in. All 13 dates in research Assumptions Log A1 are now confirmed. Weekend sessions are flagged in notes: 2020-02-01 and 2025-02-01 were Saturdays, and 2026-02-01 was a Sunday.
- The Budget speech annexes contain aluminium-relevant lines for 2016-17, 2017-18 and 2020-21. Those lines are recorded in the notes for those rows. The research's claim of an aluminium scrap duty change in Budget 2021-22 is not supported by the 2021-22 speech, which only cuts duty on iron and steel scrap.

## Task Commits

None. Under the parallel-run override, no git writes were made. The draft files are git-ignored, and the orchestrator commits this SUMMARY.

## Deviations from Plan

- **No duty-category rows.** CBIC (taxinformation.cbic.gov.in) rejected automated requests with "Request Rejected" (WAF) and API errors, and the legacy cbic.gov.in path returned 404. So no standalone customs or GST notification could be confirmed. This includes the research's foil ADD notifications 02/2025 and 15/2025, which are listed as unverified. Budget-day duty changes are still captured in the Budget rows.
- **Fetch budget.** About 50 page and PDF fetches were made, slightly over the ~45 guide. Most of the overrun came from finding the correct speech PDF paths on indiabudget.gov.in, where the archive pages link to several files.
- WebFetch got a 403 from indiabudget.gov.in, so curl with a browser User-Agent was used instead. No data left the machine apart from the GET requests.

## Issues Encountered

- `https://www.indiabudget.gov.in/doc/Budget_Speech.pdf` (the 2026-27 row) is the "current Budget" path. It will point to a later Budget once 2027-28 is published. This is noted in the row.
- Gazette masthead dates differ from order dates for S.O. 4241(E) (order dated 25 Sep 2023, masthead 27 Sep 2023) and S.O. 4696(E) (order dated 25 Oct 2024, masthead 28 Oct 2024). Both are noted in the rows. Ankesh may prefer the publication date.

## Next Phase Readiness

- Plan 01-10 can merge `data/raw/events_review/draft_policy.csv` into the review file. Nothing has been written to `data/events_seed.csv`.
- Open for Ankesh: whether to try the CBIC ADD notifications by hand in a browser, and decision N3 on global events.

## Self-Check: PASSED

- Both draft files exist under `C:/Users/Asus/Desktop/code/mcx/data/raw/events_review/` and are git-ignored.
- Task 1 and Task 2 self-checks exit 0. `git status --porcelain` lists nothing under `data/`, and `data/events_seed.csv` is unchanged.
