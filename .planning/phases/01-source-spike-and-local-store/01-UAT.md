---
status: testing
phase: 01-source-spike-and-local-store
source: [01-VERIFICATION.md]
started: 2026-12-12T00:00:00+05:30
updated: 2026-12-15T12:00:00+05:30
---

## Current Test

number: 1
name: Double-click run.bat in the main folder on Ankesh's PC, then run it a second time.
expected: |
  First run lists the 45 events; second run reports 'inserted 0'.
awaiting: user response

## Tests

### 1. Double-click run.bat in the main folder on Ankesh's PC, then run it a second time.
expected: First run lists the 45 events; second run reports 'inserted 0'.
result: [pending]

### 2. Decide whether to approve the one-request past-date bhavcopy retry on or after 2026-12-13 IST (docs/sources/mcx_bhavcopy.md, 'Next step').
expected: Ankesh says go or no-go. If go: one warm-up plus one request to the page-relative URL; the note is then updated with the date format, envelope and how far back history goes.
result: pass - go given in Phase 2 discuss (D-01); one request on 2026-12-15 for 2026-11-30 (D-08): works (HTTP 200, 168 FUTCOM rows, all dated 2026-11-30); recorded in docs/sources/mcx_bhavcopy.md

### 3. Browser check of the MCX circulars for the 2019-03-01 and 2021-03-01 spot-location changes (and the Raipur delivery centre).
expected: Circulars confirm the location-change dates seen in the spot capture (MUMBAI to THANE 2019-03-01, THANE to RAIPUR 2021-03-01); optionally add them to events_seed.csv as category 'mcx'.
result: [pending]

## Summary

total: 3
passed: 1
issues: 0
pending: 2
skipped: 0
blocked: 0

## Gaps
