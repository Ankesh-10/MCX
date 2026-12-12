# Phase 1: Source Spike and Local Store - Pattern Map

**Mapped:** 2026-12-12
**Files analyzed:** 27 new/modified
**Analogs found:** 9 with an in-repo analog / 27 (the rest have none; the skeleton is 44 lines of Python). All analogs below were checked as git-tracked (`git ls-files`). `app/` was not used.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `src/mcx_research/db.py` (modify: WAL, pragmas, row factory, `migrate()`) | store/config | CRUD | itself, `db.py:8-10` (extend) | exact (extend) |
| `src/mcx_research/store/__init__.py` | package marker | n/a | `src/mcx_research/loaders/__init__.py` | exact |
| `src/mcx_research/store/migrations/001_events.sql` + `__init__.py` | migration | batch/DDL | none (sketch in RESEARCH.md lines 433-455) | no analog |
| `src/mcx_research/store/events.py` (`parse_events_csv`, `import_events`, `list_events`) | service | file-I/O into CRUD | `config.py:9-19` (small loader, path as default arg) | role-partial |
| `src/mcx_research/store/upsert.py` (fill-only helper) | utility | CRUD | none (RESEARCH.md Pattern 2) | no analog |
| `src/mcx_research/events_cli.py` | CLI entry | request-response | `pipeline/update.py:1-16` | role-match |
| `src/mcx_research/dates.py` (UTC to IST, MM/DD/YYYY helper; optional) | utility | transform | none | no analog |
| `scripts/source_spike.py` | script | batch, network | `pipeline/update.py` (entry shape only) | partial |
| `docs/sources/*.md` + `README.md` | docs | n/a | `scripts/README.md` (plain prose, one-liner) | weak |
| `tests/test_env_smoke.py` | test | n/a | `tests/test_skeleton.py` | exact |
| `tests/test_db_migrations.py`, `test_db_guards.py`, `test_upsert_fill_only.py`, `test_events_import.py`, `test_seed_file.py`, `test_no_destructive_sql.py`, `test_source_notes.py`, `test_source_fixtures.py` | test | CRUD / file checks | `tests/test_skeleton.py` (style); `tmp_path` DB per RESEARCH.md 475-482 | role-match |
| `tests/fixtures/<source>/*` | fixture | file | none | no analog |
| `pyproject.toml` (modify) | config | n/a | itself | exact (edit) |
| `run.bat`, `update.bat` (modify) | config/script | n/a | themselves | exact (edit) |
| `.python-version`, `uv.lock` | config | n/a | none | no analog |
| `data/events_seed.csv` (fill after review) | data | file | itself (header `date,category,title,source_url,notes`) | exact |
| `.gitignore` (probably unchanged) | config | n/a | itself | exact |

## Pattern Assignments

### `src/mcx_research/db.py` (modify)

**Analog:** itself. Current whole file (lines 1-10):
```python
"""SQLite access (data/mcx_research.db). Schema is added in build phase 1."""

import sqlite3

from mcx_research.paths import DB_PATH


def connect(path=DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)
```
Conventions to keep: module docstring, absolute imports `from mcx_research.paths import ...`, `path=DB_PATH` default arg so tests can pass `tmp_path / "t.db"`, `mkdir(parents=True, exist_ok=True)`, type hints. Extend with the `connect()` and the atomic `apply()` migration runner from RESEARCH.md lines 419-431 and 194-207 (`isolation_level=None`, `PRAGMA journal_mode=WAL`, `busy_timeout`, `foreign_keys`, `recursive_triggers=ON`, then `migrate(conn)`). Split `.sql` files with `sqlite3.complete_statement()`. Read migrations with `importlib.resources.files("mcx_research.store.migrations")`. Do not use `executescript`.

### `src/mcx_research/store/events.py` (service, file-I/O into CRUD)

**Analog:** `src/mcx_research/config.py` (lines 3-19), which is the only existing "read a file, return data" module:
```python
import tomllib
from pathlib import Path

from mcx_research.paths import CONFIG_DIR

def _load(name: str, config_dir: Path = CONFIG_DIR) -> dict:
    with open(config_dir / name, "rb") as f:
        return tomllib.load(f)
```
Copy: paths come from `mcx_research.paths` (use `EVENTS_SEED`), the location is a defaulted argument for testability, and small private helper plus public wrappers. Use stdlib `csv.DictReader` with `utf-8-sig`, `datetime.date.fromisoformat`, and parameterised SQL taken from RESEARCH.md lines 461-468. Every SQL statement must have `?` placeholders. Return a small result object (inserted, filled, conflicts, rejected with reasons). No analog exists for the upsert or the validation; use RESEARCH.md.

### `src/mcx_research/events_cli.py` (CLI entry)

**Analog:** `src/mcx_research/pipeline/update.py` lines 1-16:
```python
"""Entry point for update.bat: `python -m mcx_research.pipeline.update`.
..."""
from mcx_research.config import load_watchlist

def main() -> None:
    ...
    print(f"Watchlist loaded ...")

if __name__ == "__main__":
    main()
```
Copy: docstring stating the `python -m` command, `main() -> None`, `if __name__ == "__main__": main()`. Use `argparse` for the `import|list` sub-commands (no analog). Print plain text, with UTF-8 safe output (Pitfall 6).

### `scripts/source_spike.py` (script, network batch)

**Analog:** none for network code. Only `scripts/README.md` ("One-off helper scripts (backfills, imports, checks)") sets its home. Reuse the `pipeline/update.py` main-guard shape and `paths.RAW_DIR` (`data/raw/`, git-ignored; spike goes under `RAW_DIR / "spike"`). Follow RESEARCH.md "Spike runner design" (sub-command per source, one MCX call per 10 s or more, stop on 403/404, raw saved before parse, `manifest.json`, `requests` with timeouts).

### `tests/test_*.py` (tests)

**Analog:** `tests/test_skeleton.py` lines 1-12:
```python
from mcx_research.config import load_settings, load_watchlist
from mcx_research.paths import DB_PATH, ROOT

def test_root_is_project_folder():
    assert (ROOT / "pyproject.toml").exists()
    assert DB_PATH == ROOT / "data" / "mcx_research.db"
```
Copy: flat plain functions, no classes, no conftest, imports from `mcx_research.*` (works via `pythonpath = ["src"]`), and `ROOT`-relative file checks. DB tests use pytest `tmp_path` and `connect(tmp_path / "t.db")` (never the real `DB_PATH`). Keep `test_skeleton.py` passing unchanged. No network in any test.

### `pyproject.toml` (modify)

**Analog:** itself (lines 1-30). Changes per CONTEXT.md: `requires-python = ">=3.12"` (currently `>=3.11`, line 9); delete `streamlit` (line 11) and `plotly` (line 14); pin `mcx-data==1.2.0`; add `[tool.setuptools.package-data] "mcx_research.store.migrations" = ["*.sql"]`; keep `[tool.setuptools.packages.find] where = ["src"]` and `[tool.pytest.ini_options]`; dev extra `dev = ["pytest"]` (lines 22-23) already works with `uv sync --extra dev`.

### `run.bat` / `update.bat` (modify)

**Analog:** themselves. Pattern to keep (run.bat lines 3-8, 13-15; update.bat lines 3-9):
```bat
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    ... 
) 
...
:error
echo Setup failed. ...
pause
```
and update.bat's `".venv\Scripts\python.exe" -m mcx_research.pipeline.update >> logs\update.log 2>&1`. Edits: replace the `pip install -e .` block (run.bat 6-8) with `uv sync --frozen --python 3.14`; remove the Streamlit line (run.bat line 10) and the `app\Home.py` reference; change the error text "Python 3.11+" to 3.14 / uv; add `set PYTHONUTF8=1` to both (Pitfall 6). Needs Ankesh's confirmation (N2: uv required).

## Shared Patterns

### Paths
**Source:** `src/mcx_research/paths.py` lines 5-12 (`ROOT`, `DATA_DIR`, `RAW_DIR`, `DB_PATH`, `EVENTS_SEED`, `LOGS_DIR`). **Apply to:** every new module and script. Never hard-code paths. Do not add new path constants elsewhere; add them here if needed (for example `FIXTURES_DIR` is better placed in tests).

### Config-style loaders
**Source:** `config.py` lines 9-19: a private `_load` plus public wrappers with a defaulted dir argument. **Apply to:** the events parser (file location injectable).

### Package layout
**Source:** `loaders/__init__.py`, `pipeline/__init__.py` etc. exist as empty markers. **Apply to:** `store/` and `store/migrations/` (needs `__init__.py` for `importlib.resources`).

### SQL only in the store; parameterised; never destructive
**Source:** none in repo (RESEARCH.md Patterns 1-3, Security V5). **Apply to:** all SQL lives in `db.py` and `store/`. The only f-string SQL allowed is `PRAGMA user_version={int}`. The static test must scan `src/**/*.py` and migration `.sql` for `DELETE FROM`, `DROP `, `TRUNCATE`, `REPLACE INTO`, `OR REPLACE`, `RENAME`.

### Git-ignored data
**Source:** `.gitignore` lines 10-20 (`data/*`, `!data/events_seed.csv`, `data/raw/*`, `*.db`). **Apply to:** raw spike output goes to `data/raw/spike/`; committed fixtures go to `tests/fixtures/`, not `data/`.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `store/migrations/001_events.sql` | migration | DDL | No SQL exists in repo; use RESEARCH.md lines 433-456 |
| `store/upsert.py` | utility | CRUD | No upsert or SQL code; use RESEARCH.md Pattern 2 |
| `scripts/source_spike.py` and any `loaders/*` | loader/script | network batch | `loaders/` is empty; no network code exists. Use RESEARCH.md source findings and spike design |
| `dates.py` | utility | transform | No date helpers; use `zoneinfo.ZoneInfo("Asia/Kolkata")` (tests listed in RESEARCH.md Pitfall 2) |
| `docs/sources/*.md` | docs | n/a | No source-note template exists; only `docs/PLAN.md`, `docs/REPORT.md` as tone. Required headings per RESEARCH.md: Columns, Units, Earliest date, Rows per day, Quirks; add the "research tool, not investment advice" framing |
| `tests/fixtures/**` | fixtures | file | None exist; trimmed samples per RESEARCH.md Wave 0 list |
| `.python-version`, `uv.lock` | config | n/a | None exist (`.python-version` = `3.14`) |

## Notes for the planner

- Code in the repo is tiny and uniform: docstring, absolute imports, type hints, `main()` guard. There is no logging, error-handling, validation or auth pattern to copy (nothing in the skeleton does any), so use RESEARCH.md for those.
- `pipeline/update.py` stays a placeholder this phase (Phase 2 owns the pipeline). Do not wire the spike into it.
- Items needing Ankesh's confirmation before the plan locks them: N1 revision policy, N2 uv, N3 events list review, N5 delete triggers (see RESEARCH.md).

## Metadata

**Analog search scope:** all git-tracked files outside `.planning/` and `app/` (`git ls-files`): `src/mcx_research/**`, `tests/`, `pyproject.toml`, `run.bat`, `update.bat`, `scripts/`, `config/`, `data/events_seed.csv`, `.gitignore`.
**Files scanned:** 14 read in full.
**Pattern extraction date:** 2026-12-12
