One-off helper scripts (backfills, imports, checks). Day-to-day entry points are `run.bat` and `update.bat` in the project root.

- `register_nightly_task.ps1`: one-time Task Scheduler registration of the nightly update, run through `register_task.bat` in the project root (`-DryRun` shows it, `-Remove` undoes it)
- `source_spike.py`: throttled live capture of each v1 source into data/raw/spike (run with `python -X utf8`, one sub-command per source)
