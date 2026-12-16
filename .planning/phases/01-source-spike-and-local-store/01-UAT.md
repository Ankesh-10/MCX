---
status: complete
phase: 01-source-spike-and-local-store
source: [01-VERIFICATION.md]
started: 2026-12-12T00:00:00+05:30
updated: 2026-12-16T11:30:00+05:30
---

## Current Test

[testing complete]

## Tests

### 1. Double-click run.bat in the main folder on Ankesh's PC, then run it a second time.
expected: First run lists the 45 events; second run reports 'inserted 0'.
result: pass - 2026-12-16 run twice on this PC via cmd (pause answered): both runs exit 0, each prints 'read 45, inserted 0, unchanged 45, filled 0, conflicts 0, rejected 0' and lists '45 events' (the first-ever 'inserted 45' happened on 2026-12-12); the run migrated the live DB to user_version 7 with 45 events

### 2. Decide whether to approve the one-request past-date bhavcopy retry on or after 2026-12-13 IST (docs/sources/mcx_bhavcopy.md, 'Next step').
expected: Ankesh says go or no-go. If go: one warm-up plus one request to the page-relative URL; the note is then updated with the date format, envelope and how far back history goes.
result: pass - go given in Phase 2 discuss (D-01); one request on 2026-12-15 for 2026-11-30 (D-08): works (HTTP 200, 168 FUTCOM rows, all dated 2026-11-30); recorded in docs/sources/mcx_bhavcopy.md

### 3. Browser check of the MCX circulars for the 2019-03-01 and 2021-03-01 spot-location changes (and the Raipur delivery centre).
expected: Circulars confirm the location-change dates seen in the spot capture (MUMBAI to THANE 2019-03-01, THANE to RAIPUR 2021-03-01); optionally add them to events_seed.csv as category 'mcx'.
result: pass - 2026-12-16 browser check on mcxindia.com circulars: MCX/TRD/003/2019 (2019-01-02, price quote Ex-Warehouse Thane district from the March 2019 contract) and MCX/MCXCCL/968/2020 (2020-12-23, Thane to Raipur, spot polling at Raipur from 2021-03-01); recorded in docs/sources/mcx_spot.md. Adding them to events_seed.csv is left to Ankesh (seed rows are human-approved).

## Summary

total: 3
passed: 3
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps
