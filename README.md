# MCX Aluminium Research

Private research app for MCX aluminium: why prices move, and whether moves can be predicted. Free data only, runs on this PC. Research tool for personal use, not investment advice.

The full plan is in [docs/PLAN.md](docs/PLAN.md).

## Run it

1. Install Python 3.14 (tick "Add Python to PATH") and [uv](https://docs.astral.sh/uv/).
2. Double-click `run.bat`. The first run builds `.venv` from `uv.lock`, then lists the curated events stored on this PC. The app pages arrive in a later phase.
3. `update.bat` fetches new data; schedule it nightly in Task Scheduler if you like. Output goes to `logs/update.log`.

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

## Development

```powershell
uv sync --frozen --python 3.14
uv run --frozen pytest
```
