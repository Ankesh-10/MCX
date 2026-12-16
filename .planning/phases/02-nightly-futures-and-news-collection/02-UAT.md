---
status: testing
phase: 02-nightly-futures-and-news-collection
source: [02-VERIFICATION.md]
started: 2026-12-16T14:05:00+05:30
updated: 2026-12-16T14:05:00+05:30
---

## Current Test

number: 2
name: Unattended morning run (08:00 IST, 2026-12-17)
expected: |
  A run with started_by=scheduler that nobody started; its bhavcopy line shows the 2026-12-16
  session (or snapshot_stored); new headlines and announcements are in the database.
awaiting: the 08:00 IST run on 2026-12-17

## Tests

### 1. A scheduler-started run finishes
expected: LastTaskResult 0, 1 or 3 (not 3221225786); an 'update start ... started_by=scheduler' line and its matching 'update end ... exit=N' line with feed and news lines between them; the fetch_runs row is finished.
result: pass
evidence: |
  The 14:00 IST trigger on 2026-12-16 ran on its own (nobody started it).
  logs/update.log: 'update start 2026-12-16 14:00:05 IST started_by=scheduler pid=29308' ...
  'update end 2026-12-16 14:01:09 IST exit=1 duration=64.6s'. Get-ScheduledTaskInfo: LastRunTime
  14:00:00, LastTaskResult 1, NextRunTime 20:30.
  fetch_runs: run 4 'partial', finished 08:31:09Z. Run 3 (the 11:00 run killed by a console close)
  was reaped by run 4: 'failed', note 'interrupted: process ended without finishing (reaped by run 4)'.
  MCX: page step skipped (snapshot_stored for 2026-12-15); the WR-06 later-run catch-up stored past
  dates 2026-12-04, 12-03, 12-02 (163 rows each), 3 dates = warm-up + 3 within the run budget of 4
  (CR-R1 fix live), about 10 s apart.
  Feeds: rbi_press +3, rbi_notifications 0, sebi 0, pib_press +12. News: 3 searches ok (+2, +12, +14);
  Google News answered 429 on the 4th search, so it and the next were skipped (cooldown, by design).
  Exit 1 = partial, an expected outcome (a source was rate-limited; the run itself completed).

### 2. Unattended morning run (08:00 IST, 2026-12-17)
expected: A run with started_by=scheduler that nobody started; its bhavcopy line shows the 2026-12-16 session (or snapshot_stored); new headlines and announcements are in the database.
result: pending

### 3. Optional: missed start is caught up
expected: After sleep or power-off through a start time, the task runs once it can (StartWhenAvailable) and appears in logs/update.log.
result: pending (optional)

## Summary

total: 3
passed: 1
issues: 0
pending: 2
skipped: 0

## Gaps

None.
