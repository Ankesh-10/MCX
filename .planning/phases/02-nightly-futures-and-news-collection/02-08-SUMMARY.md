---
phase: 02-nightly-futures-and-news-collection
plan: 08
subsystem: scheduling
tags: [task-scheduler, powershell, windows, update-bat]
requires:
  - phase: 02-05
    provides: "update.bat forwards %*, --started-by, exit codes 0/1/2/3, run lock"
provides:
  - "One-time Task Scheduler registration script with -Remove and -DryRun (D-09)"
  - "register_task.bat double-click wrapper"
  - "README section 'Nightly updates'"
affects: [02-14]
tech-stack:
  added: []
  patterns: ["Task registered as current user, Interactive logon, Limited run level; no stored secret"]
key-files:
  created:
    - scripts/register_nightly_task.ps1
    - register_task.bat
    - tests/test_register_task_script.py
  modified:
    - README.md
    - scripts/README.md
key-decisions:
  - "Dry run prints the settings it reads back, but never mentions the wake setting, so the static ban on that word stays a plain grep"
metrics:
  tasks: 2
  files: 5
status: complete
commits: 0
actuals:
  tasks: 2
  commits: 0
---

# Phase 2 Plan 08: Task Scheduler registration Summary

One script (run once via `register_task.bat`) registers a task that runs `update.bat --started-by scheduler` at 08:00, 14:00, 20:30 and at sign-in, with catch-up, battery, network, no-overlap and 1 h limit settings, as the current user with no stored secret.

Commits: 0, no-commit mode (the orchestrator commits afterwards).

## What was built

- `scripts/register_nightly_task.ps1`: params `-Times` (default 08:00, 14:00, 20:30), `-TaskName`, `-Remove`, `-DryRun`. ASCII only so Windows PowerShell 5.1 reads it correctly. `-Remove` is tolerant of a missing task.
- `register_task.bat`: runs the script with `-NoProfile -ExecutionPolicy Bypass -File`, forwards `%*`, pauses only when started with no arguments, returns the script's exit code.
- `tests/test_register_task_script.py`: 6 tests (required switches, D-09 times, no credential/wake/elevation words, ASCII, PowerShell parse with 0 errors, wrapper contents). None creates a task.
- README: new "Nightly updates" section (schedule, set up, remove, dry run, log location, exit code table), folder layout entry; `scripts/README.md` entry.

## Dry run output (`-DryRun`, nothing registered)

```
DRY RUN: nothing is registered. Task name: MCX Research nightly update
Runs as: DESKTOP-H5RDRFI\Ankesh (LogonType Interactive, RunLevel Limited)
Action:  cmd.exe /c ""C:\Users\Asus\Desktop\code\mcx\update.bat" --started-by scheduler"
Start in: C:\Users\Asus\Desktop\code\mcx
Triggers:
  - daily at 08:00
  - daily at 14:00
  - daily at 20:30
  - at log-on of DESKTOP-H5RDRFI\Ankesh
Settings:
  StartWhenAvailable:         True
  DisallowStartIfOnBatteries: False
  StopIfGoingOnBatteries:     False
  RunOnlyIfNetworkAvailable:  True
  MultipleInstances:          IgnoreNew
  ExecutionTimeLimit:         PT1H
Research tool for personal use, not investment advice.
```

Exit code 0. Afterwards `Get-ScheduledTask -TaskName 'MCX Research nightly update'` printed nothing: no task exists.

## Verification

- `uv run --frozen pytest tests/test_register_task_script.py -q`: 6 passed.
- `uv run --frozen pytest -q`: 266 passed, 3 skipped.
- Acceptance greps: `register_task.bat` in README 4 (>=2), `## Nightly updates` 1, `register_nightly_task.ps1` in scripts/README 1, banned words in the script 0.

## Deviations from Plan

None - plan executed as written. The tests were written together with the script rather than as a separate failing-first step (all assertions are static, so there is no behaviour to fail against before the file exists). The `-DryRun` output omits a wake-setting line deliberately (the plan bans that word in the script text).

## Notes for plan 02-14

Registration is Ankesh's step: double-click `register_task.bat`, then optionally `Start-ScheduledTask -TaskName 'MCX Research nightly update'` and check `Get-ScheduledTaskInfo`. Registration without admin rights is assumed to work (RESEARCH A2); if it reports access denied, re-run from an elevated prompt.

## Known Stubs

None.

## Threat Flags

None. Mitigations T-02-23, T-02-24 and T-02-26 are present (no credential switch, Limited run level, IgnoreNew + 1 h limit) and checked statically.

## Self-Check: PASSED

All five files exist; no git commits were made by design (no-commit mode).
