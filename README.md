# MCX Aluminium Research

Private research app for MCX aluminium: why prices move, and whether moves can be predicted. Free data only, runs on this PC. Research tool for personal use, not investment advice.

The full plan is in [docs/PLAN.md](docs/PLAN.md).

## Run it

1. Install Python 3.14 (tick "Add Python to PATH") and [uv](https://docs.astral.sh/uv/).
2. Double-click `run.bat`. The first run builds `.venv` from `uv.lock`, then lists the curated events stored on this PC. The app pages arrive in a later phase.
3. `update.bat` fetches new data. Set it up to run on its own once: see [Nightly updates](#nightly-updates). Output goes to `logs/update.log`.

## Nightly updates

One update run collects the MCX futures bhavcopy (the daily snapshot that cannot be fetched for past days), announcements from RBI, SEBI and PIB, and Google News headlines. That history only builds up if the update runs every day, so it is meant to run by itself.

**Schedule:** 08:00, 14:00 and 20:30 India time, and every time you sign in. The MCX part runs once per day; the later runs only refresh news and feeds.

**Set it up once:** double-click `register_task.bat`. No password is asked. The task runs while you are signed in (a locked screen counts). If the laptop was off or asleep at a start time, the update runs at the next sign-in or wake. It also runs on battery, waits for a network, never starts a second copy at the same time, and is stopped after 1 hour.

- See what it would register without changing anything: `register_task.bat -DryRun`
- Remove it: `register_task.bat -Remove` (your data and logs stay)
- Running `update.bat` by hand at any time is safe.

**Where to look:** `logs\update.log` has a start line and an end line for every run. In Task Scheduler, the task "MCX Research nightly update" shows "Last Run Result", which is the exit code:

| Code | Meaning |
|------|---------|
| 0 | All sources worked |
| 1 | Some source failed, the rest were stored |
| 2 | Everything failed, or the run crashed or `.venv` is missing |
| 3 | Skipped because another update was already running |

## History backfill and checks

The history load puts about ten years of prices on one calendar so "why did aluminium move on this day?" can be answered from stored data. It loads:

- **MCX aluminium spot** from 2005-11-08, labelled "MCX aluminium spot (indicative)". Every raw session is kept; the day's value is the latest session of that day, and the place (Mumbai, Thane, Raipur) is kept with it.
- **Six Yahoo series:** USD/INR, Hindalco, NALCO, Vedanta, Nifty Metal and Nifty 50.

**First load, run once:** close any other update, then in a terminal in the project folder run

```
update.bat --steps mcx_spot,yahoo
```

This uses 2 to 3 MCX requests and 6 Yahoo calls, with the same limits as the nightly run (a pause between requests and a daily cap, shared with the nightly update). It takes a few minutes. It is safe to stop and run again: finished chunks are remembered and it carries on. If a source blocks you or the daily cap is reached, do not retry in a loop. Wait for the cooldown or the next day and run the same command again. `update.bat` writes its output to `logs\update.log`, not to the screen.

**Check what is stored** (this only reads, it never changes the database):

```
.venv\Scripts\python.exe -m mcx_research.store.history_report
```

It lists each series with its number of days, first and last date, the open review flags and the last fetch results. Running the load a second time should add no new rows for old dates; only the newest days may change.

**Big-move flags.** After each load, any day where a series moved by more than its review size is listed as a flag for you to look at. A flag is only a note: nothing is blanked until you confirm it. Review them with:

```
.venv\Scripts\python.exe -m mcx_research.store.breaks_cli list-flags
.venv\Scripts\python.exe -m mcx_research.store.breaks_cli confirm SERIES_KEY DATE --reason "why"
.venv\Scripts\python.exe -m mcx_research.store.breaks_cli dismiss SERIES_KEY DATE --note "why"
```

Confirm means "this jump is not a real market move" (for example a place or contract change); the return on that day is then left blank. Dismiss means "this is a real move, leave it". A mistaken confirm is switched off with `deactivate-break`, nothing is deleted. `list-breaks` shows the confirmed ones.

**Three break days are already recorded:** aluminium spot on 2019-03-01 (price location moved from Mumbai to Thane), aluminium spot on 2021-03-01 (Thane to Raipur), and Vedanta on 2026-04-30 (the price fell 64.9% in one day, cause not stated). Returns on those days are blank, because the step is a change in how the price is quoted, not a market move.

**Stock splits.** When a company splits its shares, Yahoo rescales all its old prices. The app notices this (a new split, or the old prices no longer matching the stored ones) and fetches that ticker's whole history once again. The old stored prices are then revised once and the revisions are recorded. This is an assumption, not something tested on a real split yet, so check the fetch results in the report after the first split.

How dates are lined up and how a daily return is worked out is written in [docs/calendar_and_returns.md](docs/calendar_and_returns.md).

## Folder layout

```
app/                  Old UI pages from the first skeleton, unused (the frontend is chosen in Phase 4)
config/               settings.toml and watchlist.toml (what is tracked, on/off)
data/                 Local only, not in git
  mcx_research.db     SQLite database (created on first run)
  raw/                Downloaded files kept as-is (bhavcopy CSVs etc.)
  exports/            CSVs downloaded from the app
  events_seed.csv     Hand-curated key events (this one is in git)
docs/                 PLAN.md and the detailed plan documents
register_task.bat     One-time setup of the nightly update in Task Scheduler (-DryRun, -Remove)
logs/                 update.log and fetch logs, not in git
notebooks/            Scratch analysis
scripts/              One-off helper scripts
src/mcx_research/     The Python package
  loaders/            One module per source: MCX, Yahoo, Google News and official RSS, events
  store/              SQL, migrations and the events importer (the only place with SQL)
  pipeline/           Fetch-and-store; update.py runs everything
  analysis/           Returns, correlations, lead/lag, event studies
  models/             Direction model and baselines
  config.py, db.py, paths.py
tests/                pytest tests
```

## Events seed

`data/events_seed.csv` is the curated list of key events. In the seed, the **date and the title are the identity of an event**. Fixing a typo in a title, rewording it beyond case and punctuation, or changing a date does not edit the stored event: the import adds a new event next to the old one, and stored events are never deleted. The import prints `possible duplicate: ...` when a new row shares a date with an older, similar event, so you can spot this. Fill-in of blank category, source_url and notes on an existing row still works. A way to retire a stored event is not built yet.

## Development

```powershell
uv sync --frozen --python 3.14
uv run --frozen pytest
```
