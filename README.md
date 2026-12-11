# MCX Aluminium Research

Private research app for MCX aluminium: why prices move, and whether moves can be predicted. Free data only, runs on this PC. Research tool for personal use, not investment advice.

The full plan is in [docs/PLAN.md](docs/PLAN.md).

## Run it

1. Install Python 3.11 or newer (tick "Add Python to PATH").
2. Double-click `run.bat`. The first run creates `.venv` and installs packages, then opens the app in the browser.
3. `update.bat` fetches new data; schedule it nightly in Task Scheduler if you like. Output goes to `logs/update.log`.

## Folder layout

```
app/                  Streamlit UI: Home.py and one file per page in pages/
config/               settings.toml and watchlist.toml (what is tracked, on/off)
data/                 Local only, not in git
  mcx_research.db     SQLite database (created on first update)
  raw/                Downloaded files kept as-is (bhavcopy CSVs etc.)
  exports/            CSVs downloaded from the app
  events_seed.csv     Hand-curated key events (this one is in git)
docs/                 PLAN.md and the detailed plan documents
logs/                 update.log and fetch logs, not in git
notebooks/            Scratch analysis
scripts/              One-off helper scripts
src/mcx_research/     The Python package
  loaders/            One module per source: MCX, Yahoo, FRED, news, events
  pipeline/           Fetch-and-store; update.py runs everything
  analysis/           Returns, correlations, lead/lag, event studies
  models/             Direction model and baselines
  config.py, db.py, paths.py
tests/                pytest tests
```

## Development

```powershell
.venv\Scripts\python.exe -m pip install -e .[dev]
.venv\Scripts\python.exe -m pytest
```
