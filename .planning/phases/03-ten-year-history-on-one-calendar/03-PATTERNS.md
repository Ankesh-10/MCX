# Phase 3: Ten-Year History on One Calendar - Pattern Map

**Mapped:** 2026-12-17
**Files analyzed:** 27 new or modified
**Analogs found:** 22 exact or role-match / 27 (the rest are the pandas analysis modules and their docs, which have no code analog)

Research tool for personal use, not investment advice.

All analog paths below were checked as git-tracked source (they appear in `git ls-files`). None is a gitignored mirror.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/mcx_research/store/migrations/008_history.sql` | migration | CRUD | `store/migrations/005_mcx_futures.sql` (+ `002_events_guards.sql` for triggers) | exact |
| `src/mcx_research/loaders/mcx_spot.py` | loader (pure parser) | transform | `src/mcx_research/loaders/mcx_bhavcopy.py` + `loaders/mcx_quirks.py` | role-match |
| `src/mcx_research/loaders/yahoo.py` | loader (wrapper, injectable) | request-response | `loaders/mcx_bhavcopy.py` (pure parse) + `pipeline/update.py` `Deps` (injection) | partial |
| `src/mcx_research/pipeline/spot.py` | pipeline step | request-response, batch | `pipeline/bhavcopy.py` (`_run`, `_catchup_one`, `_failure`) | exact |
| `src/mcx_research/pipeline/yahoo.py` | pipeline step | request-response, per-item | `pipeline/feeds.py` (`run_feeds` / `_run_item`) | role-match |
| `src/mcx_research/pipeline/flags.py` | pipeline epilogue | transform | `pipeline/bhavcopy.py` gap-note logic (`possible_gap_days`) | partial |
| `src/mcx_research/pipeline/update.py` (modify) | orchestrator | event-driven | itself (`STEPS`, `build_parser`, `run_update`) | exact |
| `src/mcx_research/store/spot.py` | store | CRUD | `store/futures.py` | exact |
| `src/mcx_research/store/prices.py` | store | CRUD | `store/futures.py` | exact |
| `src/mcx_research/store/series.py` | store | CRUD | `store/futures.py` ledger functions (`_record_ledger_only`) | role-match |
| `src/mcx_research/store/breaks_cli.py` | CLI | request-response | `src/mcx_research/store/events_cli.py` | role-match (not read; use as the CLI shape) |
| `config/watchlist.toml` (modify) | config | seed | itself (`[instruments.mcx_aluminium]`) | exact |
| `src/mcx_research/analysis/calendar.py` | utility | transform | none (RESEARCH Code Examples) | no analog |
| `src/mcx_research/analysis/returns.py` | utility | transform | none (RESEARCH Code Examples) | no analog |
| `docs/calendar_and_returns.md` | doc | n/a | `docs/sources/mcx_spot.md`, `docs/sources/README.md` | role-match |
| `tests/test_history_migration.py` | test | CRUD | `tests/test_futures_store.py`, `tests/test_db_migrations.py` | exact |
| `tests/test_spot_loader.py`, `tests/test_spot_known_dates.py` | test | transform | `tests/test_bhavcopy_loader.py` | exact |
| `tests/test_spot_store.py` | test | CRUD | `tests/test_futures_store.py` | exact |
| `tests/test_spot_step.py` | test | request-response | `tests/test_bhavcopy_step.py`, `tests/test_bhavcopy_catchup.py` | exact |
| `tests/test_yahoo_loader.py`, `tests/test_yahoo_step.py` | test | request-response | `tests/test_bhavcopy_step.py` (Env, Clock, fakes) | role-match |
| `tests/test_calendar.py`, `tests/test_returns.py` | test | transform | `tests/test_mcx_quirks.py` (pure unit style) | role-match |
| `tests/test_move_flags.py` | test | CRUD | `tests/test_futures_store.py` | role-match |
| `tests/test_update_isolation.py` (extend) | test | event-driven | itself | exact |
| `tests/fixtures/mcx_spot/pre2016_trimmed.json` | fixture | n/a | `tests/fixtures/mcx_spot/archive_trimmed.json` | exact |
| `tests/fixtures/yahoo/actions_*.csv` | fixture | n/a | `tests/fixtures/yahoo/VEDL_NS.csv` | exact |
| `tests/fixtures/README.md` (modify) | doc | n/a | itself (provenance rule) | exact |

## Pattern Assignments

### `src/mcx_research/store/migrations/008_history.sql` (migration, CRUD)

**Analog:** `src/mcx_research/store/migrations/005_mcx_futures.sql`

**Header comment convention** (005 lines 1-9): "Committed migrations are never edited. A fix is always a new numbered file." then the additive-only note, the D-10 guard note, and the `first_fetched_at` note. Copy this opening and adapt the wording.

**Table pattern** (005 lines 11-36):
```sql
CREATE TABLE mcx_futures_contracts (
    trade_date         TEXT NOT NULL CHECK (trade_date  GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    ...
    first_fetched_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (trade_date, symbol, expiry_date)
) WITHOUT ROWID;

CREATE INDEX idx_mcx_contracts_symbol ON mcx_futures_contracts(symbol, trade_date);
```

**No-delete trigger** (005 lines 40-44), one per new table:
```sql
CREATE TRIGGER mcx_futures_contracts_no_delete
BEFORE DELETE ON mcx_futures_contracts
BEGIN
    SELECT RAISE(ABORT, 'futures contract rows are never deleted');
END;
```

**Identity-fixed trigger** (for `series`), from `002_events_guards.sql` lines 21-30:
```sql
CREATE TRIGGER events_identity_fixed
BEFORE UPDATE OF event_key, date, title, origin, recorded_at ON events
WHEN NEW.event_key   IS NOT OLD.event_key
  OR NEW.date        IS NOT OLD.date
BEGIN
    SELECT RAISE(ABORT, 'event identity is never rewritten');
END;
```

**View with window function** (005 lines 63-72): the `v_mcx_near_month` shape (`ROW_NUMBER() OVER (PARTITION BY ... ORDER BY ...)` inside a subquery, `WHERE rn = 1`) is the exact template for `v_mcx_spot_daily` (D-01, last session per IST date). Keep it as a separate view so the rule stays reversible.

**Constraints:** `tests/test_no_destructive_sql.py` scans the migration: only `CREATE`, `ALTER ... ADD COLUMN` and `INSERT INTO` statements, no `UPDATE`/`DELETE` outside a trigger event clause. Seed rows (7 `series`, 3 `return_breaks`) must be plain `INSERT INTO`. Note one difference from 005: `mcx_bhavcopy_days` is not WITHOUT ROWID and uses a single-column PK. Either is fine for the ledger tables.

---

### `src/mcx_research/store/spot.py` and `src/mcx_research/store/prices.py` (store, CRUD)

**Analog:** `src/mcx_research/store/futures.py`

**Imports and key/value tuples** (lines 19-49): module docstring ending with the framing line; `from __future__ import annotations`; `from mcx_research.store.upsert import UpsertReport, upsert_rows`; key and value column tuples as module constants. The default-timestamp column is deliberately not in the value list.
```python
CONTRACT_KEYS = ("trade_date", "symbol", "expiry_date")
CONTRACT_VALUES = ("open", "high", ..., "option_type")  # first_fetched_at is NOT listed
```

**Core write pattern** (lines 84-91): one `upsert_rows` call per batch, `run_id` passed as `str`:
```python
report = upsert_rows(
    conn, "mcx_futures_contracts", CONTRACT_KEYS, CONTRACT_VALUES, snapshot.rows,
    run_id=None if run_id is None else str(run_id),
)
```
The upsert raises `ValueError` on a duplicate key inside a batch (`upsert.py` lines 128-133), so the spot loader must collapse duplicates before calling (see Pitfall 3 in RESEARCH). It is a single `BEGIN IMMEDIATE`/`COMMIT`/`ROLLBACK` (`upsert.py` lines 138-184), which is the resume-without-duplicates mechanism.

**Ledger write after the data commit** (lines 92-102): a second short transaction, so a crash loses only the ledger row. Copy this for `history_backfill`:
```python
conn.execute("BEGIN IMMEDIATE")
try:
    conn.execute(_LEDGER_UPSERT, (...))
    conn.execute("COMMIT")
except BaseException:
    conn.execute("ROLLBACK")
    raise
```

**Reader pattern** (lines 255-275): parameterised SQL, optional `start`/`end` appended with `AND`, `ORDER BY trade_date`, returns `[dict(row) for row in ...]` (rows are `sqlite3.Row`). Use for `read_spot_daily`, `read_series`, `tail_dates`.

**Latest-date helper** (lines 234-242): `SELECT MAX(trade_date) ... ` returning `row[0] if row and row[0] is not None else None`. Copy for `latest_spot_date` and the 10th-last-date lookup (D-08: `ORDER BY trade_date DESC LIMIT 1 OFFSET 9`).

**No SQL outside `store/`:** the pipeline steps and analysis must call these functions, never `conn.execute`. Exception to check: `analysis/` reads frames via store readers.

---

### `src/mcx_research/store/series.py` (store, CRUD: series metadata, breaks, flags, ledger)

**Analog:** `src/mcx_research/store/futures.py` `_record_ledger_only` (lines 105-132) for insert-only-never-downgrade rows:
```python
conn.execute("BEGIN IMMEDIATE")
try:
    cur = conn.execute("INSERT INTO ... VALUES (...) ON CONFLICT(trade_date) DO NOTHING", (...))
    added = cur.rowcount == 1
    conn.execute("COMMIT")
except BaseException:
    conn.execute("ROLLBACK")
    raise
return added
```
Use for `move_flags` (insert 'open'; confirm/dismiss are status UPDATEs on a status column only) and for `return_breaks` (`active` switched 0, never DELETE). `breaks_cli.py` follows `store/events_cli.py` (argparse `main(argv)` returning an exit code); read it before writing.

---

### `src/mcx_research/loaders/mcx_spot.py` (loader, pure transform)

**Analog:** `src/mcx_research/loaders/mcx_bhavcopy.py` for the shape (pure `parse_*` returning typed rows plus warnings, a `*ValidationError` with `.reason` and `.message`), and `loaders/mcx_quirks.py` for helpers.

**Reuse, do not re-implement** (`mcx_quirks.py`):
- `ist_date_from_epoch_ms(value)` lines 33-45 (accepts `"/Date(ms)/"` text or int)
- `clean_symbol`, `is_aluminium` lines 62-69 (never ALUMINI)
- `to_float` lines 90-110 (NaN, inf, "-" and blank all become None)
- `location_changes(rows)` lines 126-137

**Imports pattern** (mcx_quirks.py lines 20-26): `from __future__ import annotations`, `from zoneinfo import ZoneInfo`, `IST = ZoneInfo("Asia/Kolkata")`. The loader code to copy is the RESEARCH "Spot rows: parse, IST date, collapse" block (it already uses these helpers). Add `SpotValidationError(reason, message)` modelled on `BhavcopyValidationError` (see its `reason`/`message` attributes used at `pipeline/bhavcopy.py` lines 314-323).

---

### `src/mcx_research/loaders/yahoo.py` (loader, request-response wrapper)

**Analog:** none for yfinance. Closest structural patterns:
- Injectable outside world: `Deps` dataclass in `pipeline/update.py` lines 161-174 (`mcx_session_factory: Callable = _default_mcx_session`). Add `yahoo_history: Callable = <default fetch_daily>` to `Deps` and thread it through `RunContext` in `pipeline/common.py` (same way `mcx_session_factory` is a field at line 69). Tests then pass a fake that returns a DataFrame and whose `.info` raises.
- Default wrappers resolve lazily inside the function (update.py lines 102-115: `from mcxdata.session import ...` inside the body), so importing the module never touches the network.

Core call comes from RESEARCH Pattern 4 (`Ticker.history(auto_adjust=False, actions=True, repair=False, keepna=False)`, tz-cache pre-seed, `hide_exceptions = False`). Use `scripts/source_spike.py` only as a reference for the working yfinance call.

---

### `src/mcx_research/pipeline/spot.py` (step, request-response)

**Analog:** `src/mcx_research/pipeline/bhavcopy.py` (exact for MCX etiquette)

**Imports pattern** (lines 32-61): `from mcx_research import paths`; `MCX_SOFT_COOLDOWN_S` from `loaders.guards`; `fetch, is_mcx_url` from `loaders.http_fetch`; `GuardRefused` from `loaders.rate_guard`; `RunContext, StepResult` from `pipeline.common`; `save_gz` from `pipeline.rawstore`; `one_line` from `pipeline.runlog`; `count_fetches_since` from `store.runs`; `utc_text` from `store.timeutil`; `enabled_items` from `store.watchlist`.

**Result helper and stop** (lines 158-165):
```python
def _result(status, reason=None, message=None, **fields) -> StepResult:
    return StepResult(source=SOURCE, status=status, reason=reason, message=message, **fields)

def _stop(ctx, result):
    ctx.mcx_stopped = True
    return result
```
Define `source="mcx_spot"` for the nightly window and `"mcx_spot_backfill"` with `label="2005-01-01..2015-12-31"` for chunks (see `_cresult`, lines 420-424, which sets `label`).

**Failure mapping** (lines 168-192): copy `_failure` unchanged (hard cooldown -> `record_block(reason)` + `blocked`; soft -> `record_block(reason, cooldown_s=MCX_SOFT_COOLDOWN_S)` + `error`). Better: lift it into `pipeline/common.py` or import it, rather than duplicating a third copy (`_past_fetch_failure`, lines 435-474, is a second copy).

**Skip gates before any request** (lines 229-271): enabled-item check, `mcx.remaining_today()` against the needed count, `mcx.next_allowed_at() > ctx.clock()` giving `blocked`/`guard_cooldown`, `blocked`/`daily_cap`.

**Session and fetch** (lines 273-293; also the CR-R1 version at 482-507, which respects `ctx.has_mcx_session`):
```python
mcx.acquire()                      # the warm-up is a counted request
try:
    session = ctx.mcx_session()
except GuardRefused:
    raise
except Exception as exc:
    mcx.record_block("session_failed", cooldown_s=MCX_SOFT_COOLDOWN_S)
    return _stop(ctx, _result("error", "session_failed", one_line(f"{type(exc).__name__}: {exc}")))
fetched = fetch(session, URL, params={...}, headers=..., expect="json", timeout=..., allowed=is_mcx_url, max_hops=0, before_request=mcx.acquire)
```
Wrap in `except GuardRefused as exc: return _stop(ctx, _result("blocked", "guard_refused", one_line(exc)))`. For the archive request use params `Product=ALUMINIUM, Location=ALL, Session=0, culture=en, fromDate/toDate dd/mm/yyyy` per `docs/sources/mcx_spot.md`.

**Raw first, then parse** (lines 301-328): `root = ctx.raw_root if ctx.raw_root is not None else paths.RAW_DIR`; `save_gz(fetched.body, root=root, subdir="mcx_spot", stem="spot_archive_<from>_<to>", suffix=".json.gz", now=datetime.fromtimestamp(now, timezone.utc))`; an `OSError` becomes `raw_save_failed`; a validation error becomes `blocked` for an envelope/HTML failure and `error` otherwise; any other exception becomes `parse_error`. Always attach `raw_file=`.

**Store and report** (lines 345-360): `rows_fetched`, `rows_new=report.inserted`, `rows_changed=report.revised + report.filled`, `min_date`, `max_date`, `raw_file`, `http_status`.

**Window and due checks:** `count_fetches_since(ctx.conn, source=SOURCE, reason=..., since_utc=utc_text(midnight_ist))` (lines 245-251) with `midnight_ist = datetime.combine(today, dtime(0, 0), tzinfo=IST)`. Reuse `expected_session(today)` (lines 119-124) by importing it from `pipeline.bhavcopy`.

**Two-step run with isolation** (lines 195-224, `run_bhavcopy`): first result, optional extra work in `try/except Exception` that sets `ctx.mcx_stopped = True` and appends a `*_crashed` StepResult so the first result survives.

**Budget arithmetic** (lines 602-608): `left = mcx.remaining_today()`; when `not ctx.has_mcx_session`, the warm-up costs one request out of the budget.

---

### `src/mcx_research/pipeline/yahoo.py` (step, per-item request-response)

**Analog:** `src/mcx_research/pipeline/feeds.py`

**Per-item loop with isolation** (lines 159-202): iterate `enabled_items(ctx.conn, "instrument", "yahoo")` (signature as used at `bhavcopy.py` line 229), build one `StepResult(source="yahoo", item_id=item.item_id, label=symbol, ...)` per ticker, wrap each in `try/except GuardRefused` -> `blocked`/`guard_refused` and `except Exception` -> `error`/`unexpected_error` with `one_line(...)`, set `result.duration_ms`, `ctx.log.info(...)`.
```python
except Exception as exc:
    result = StepResult(
        source=name, status="error", reason="unexpected_error",
        message=one_line(f"{type(exc).__name__}: {exc}"),
        item_id=item.item_id, label=...,
    )
```

**Guard use:** `ctx.guards["yahoo"].acquire()` before each ticker (guard defined at `loaders/guards.py` line 85, `min_interval_s=2`). On `YFRateLimitError`, `guards["yahoo"].record_block("rate_limited")` and stop the remaining tickers, mirroring `refused_hosts` handling in `run_feeds` (lines 162-181), which marks later same-host items `blocked` with `stopped_after_<reason>` instead of asking again.

**Storing:** `store/prices.py` functions with `run_id=ctx.run_id`. NaN-Close rows are dropped before the upsert; dividends from those rows still go to `corporate_actions`.

---

### `src/mcx_research/pipeline/update.py` (modify: STEPS, optional `--steps`)

**Analog:** itself.

**STEPS list** (lines 181-185), insert after bhavcopy and before feeds:
```python
STEPS = [
    ("mcx_bhavcopy", run_bhavcopy),
    ("mcx_spot", run_spot),       # new
    ("yahoo", run_yahoo),         # new
    ("feeds", run_feeds),
    ("google_news", run_news),
]
```
Update the comment block above it (lines 177-180) and add imports in the style of lines 36-39.

**Isolation** (lines 302-310): the loop already wraps each step in `try/except Exception` and converts it to `_crash_result(name, exc)`. Nothing new is needed. `run_update` reads `list(STEPS)` at call time, so tests can monkeypatch `update.STEPS`.

**Optional `--steps`** (lines 331-342, `build_parser`): add an argument beside `--started-by`, validate against `[n for n, _ in STEPS]`, and thread a `steps` parameter through `main` -> `_default_run` -> `run_update` (those two are looked up at call time so tests can replace them, lines 345-349 and 390).

**Deps / RunContext:** add the yahoo injectable to `Deps` (lines 161-174) and `RunContext` (common.py lines 61-71), and pass it in the `RunContext(...)` call at lines 263-266.

**Existing tests that will need updating:** any test that counts `fetch_log` rows or STEPS. The `feeds_only_steps` fixture (conftest.py lines 386-398) monkeypatches STEPS to feeds only, so feed tests are protected. Check `tests/test_update_isolation.py` and `tests/test_pipeline_tracer.py` for hard-coded step lists.

---

### `config/watchlist.toml` (modify: six Yahoo seed entries)

**Analog:** same file, lines 7-10:
```toml
[instruments.mcx_aluminium]
source = "mcx"
symbol = "ALUMINIUM"
enabled = true
```
Add six entries with `source = "yahoo"`, the exact ticker as `symbol`, `enabled = true` (`INR=X`, `HINDALCO.NS`, `NATIONALUM.NS`, `VEDL.NS`, `^CNXMETAL`, `^NSEI`). TOML table names must be bare keys, so use names like `usdinr`, `hindalco`. `store/watchlist.py` stores only `symbol` in params for instruments (line 37-39). `tests/test_seed_file.py` and `tests/test_seed_sync.py` may assert on the seed contents; check them.

---

### `src/mcx_research/analysis/calendar.py` and `returns.py` (utility, transform)

**Analog:** none in the codebase (`analysis/__init__.py` is empty). Use the RESEARCH "Calendar alignment and returns" code (`align`, `daily_returns`) and Patterns 5 as the specification. Conventions to inherit from the repo: `from __future__ import annotations`, module docstring ending with the framing line, no SQL (read through `store/` readers), pandas 3 rules (use `.day_of_week` not `.weekday`, no chained assignment). The calendar base reads `v_mcx_spot_daily` dates plus `mcx_bhavcopy_days WHERE status = 'stored'` (via `store.futures.stored_days(conn, "0000-01-01", statuses={"stored"})`, lines 245-252). Do not reuse `possible_gap_days` or `catchup_candidates` (they use weekday arithmetic, which Phase 3 forbids).

---

### Tests

**`tests/test_spot_step.py`, `tests/test_yahoo_step.py`**

**Analog:** `tests/test_bhavcopy_step.py`. Copy the scaffolding (lines 14-110): `IST`, `FIXTURES`, `ist(...)`, `Clock` (settable epoch), `FakeResponse` (`status_code`, `content`, `headers["content-type"]`, `url`), `FakeMcxSession` (queue of responses or exceptions, records `gets`, has `close`), and `Env` (one DB, one guard state file, one raw root; each `run()` builds a fresh `RunContext`). Guards come from `make_guards(tmp_path / "rate_state.json", clock=clock, sleep=...)`. Watchlist: `{"instruments": {"mcx_aluminium": {"source": "mcx", "symbol": "ALUMINIUM", "enabled": True}}}` then `sync_seed(conn, WATCHLIST)`. Reuse the helpers by importing from `tests/test_bhavcopy_step.py`, or move them to `conftest.py` if the planner prefers. `tests/test_bhavcopy_catchup.py` shows the budget tests (cap of 12, warm-up counted, stop on block) needed for the "two chunks, resume after a crash" test.

**`tests/test_spot_store.py`, `tests/test_history_migration.py`**

**Analog:** `tests/test_futures_store.py`. Use the `tmp_db` fixture (conftest.py lines 371-378, a migrated DB in `tmp_path`), a `_count(conn, table)` helper (lines 34-35), and assertions such as `report.inserted == N`. For triggers assert `pytest.raises(sqlite3.IntegrityError)` on a `DELETE` (see how `tests/test_db_guards.py` asserts the events guards). `tests/test_db_migrations.py` and `tests/test_no_destructive_sql.py` cover migration 008 automatically; check whether `test_db_migrations.py` hard-codes a migration count or latest number.

**`tests/test_spot_loader.py`, `tests/test_spot_known_dates.py`**

**Analog:** `tests/test_bhavcopy_loader.py` and `tests/test_mcx_quirks.py` (pure, fixture-driven, no DB). Load fixtures as `Path(__file__).parent / "fixtures" / "mcx_spot" / "<name>.json"`.

**`tests/test_calendar.py`, `tests/test_returns.py`:** pure unit tests in the `tests/test_mcx_quirks.py` style, building small `pd.Series`/`DatetimeIndex` inputs inline.

**Network safety:** `tests/conftest.py` autouse `_block_network` (line 97) and `_redirect_live_paths` (line 178) mean any accidental real call fails. New test modules need no extra setup. The guard `_live_db_untouched` (line 335) fails the session if `data/mcx_research.db` changes, so never open it.

**Fixtures:** `tests/fixtures/mcx_spot/pre2016_trimmed.json` follows `archive_trimmed.json` (whole real rows only, same envelope `IsSuccess`/`Data`); `tests/fixtures/yahoo/actions_*.csv` follows the committed CSVs but with `Dividends` and `Stock Splits` columns, labelled synthetic in `tests/fixtures/README.md`. Check `tests/test_source_fixtures.py`, which may glob fixture folders and assert on every file there.

---

## Shared Patterns

### Fill-only revision-logged writes
**Source:** `src/mcx_research/store/upsert.py` lines 95-184
**Apply to:** every table written by `store/spot.py`, `store/prices.py`, `store/series.py`
New values insert; a blank never overwrites; a changed real value updates and appends to `value_revisions` (`table_name, row_key (json), column_name, old_value, new_value, changed_at, run_id`); the whole batch commits or rolls back; a repeated key in one batch raises `ValueError`. Identifiers are checked against `pragma_table_info`, so value columns must exist in the table.

### No-delete guard triggers
**Source:** `005_mcx_futures.sql` lines 40-44, 57-61; `002_events_guards.sql`
**Apply to:** every new table in 008 (raw sessions, series_daily, corporate_actions, return_breaks, move_flags, history_backfill, series)

### One StepResult per source item, one fetch_log row each
**Source:** `pipeline/common.py` lines 21-43; `pipeline/update.py` `record()` lines 269-288
**Apply to:** `spot.py`, `yahoo.py`
Statuses `ok|empty|skipped|error|blocked`; `bad` is `error|blocked|empty`; a skipped result never makes a run partial. Always give a short `reason` code and a `one_line(...)` message.

### MCX request etiquette
**Source:** `pipeline/bhavcopy.py` `_failure` (168-192), `_catchup_one` (477-575), `loaders/guards.py` lines 80-84
**Apply to:** `pipeline/spot.py`
Never call `mcxdata.get_spot_archive`/`fetch_archive` (its own retries bypass the cap); use `fetch(..., allowed=is_mcx_url, max_hops=0, before_request=mcx.acquire)`; count the warm-up; set `ctx.mcx_stopped` on any failure.

### Raw response saved before parsing
**Source:** `pipeline/rawstore.py` lines 15-51; used at `bhavcopy.py` lines 301-311 and 427-432
**Apply to:** `pipeline/spot.py` (subdir `mcx_spot`). Returns `(relative_posix_path, sha256)`. Yahoo has no raw HTTP body to save; do not invent one.

### Run-time lookups through `paths`, never import-time binding
**Source:** `pipeline/update.py` lines 79-99 and `bhavcopy.py` line 302 (`ctx.raw_root if ctx.raw_root is not None else paths.RAW_DIR`)
**Apply to:** every new step and store that touches `data/` or `logs/`, so the test redirect works.

### Docstring and framing line
**Source:** every module in `src/mcx_research/` ends its docstring with "Research tool for personal use, not investment advice."
**Apply to:** all new `.py` and docs files (`docs/calendar_and_returns.md` too; `tests/test_source_notes.py` and `tests/test_skeleton.py` may enforce it).

### Time handling
**Source:** `store/timeutil.py` (`utc_text`), `loaders/mcx_quirks.py` (`IST`, `ist_date_from_epoch_ms`)
**Apply to:** all dating. IST from the epoch, never the UTC text; Yahoo dates are the exchange-local calendar date (tz-naive), never converted to UTC.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `src/mcx_research/analysis/calendar.py` | utility | transform | `analysis/` is empty; no pandas module exists. Use RESEARCH Pattern 5 and its `align` code |
| `src/mcx_research/analysis/returns.py` | utility | transform | Same. Use RESEARCH `daily_returns` |
| `src/mcx_research/loaders/yahoo.py` (yfinance call) | loader | request-response | No existing yfinance code outside `scripts/source_spike.py`; the injectable-fake pattern comes from `Deps`/`RunContext` |
| `src/mcx_research/pipeline/flags.py` | epilogue | transform | No existing anomaly flagger; it calls `analysis.returns.daily_returns` and writes through `store/series.py` |

## Metadata

**Analog search scope:** `src/mcx_research/` (loaders, pipeline, store, analysis), `config/`, `tests/` (conftest, step, store, loader tests), `src/mcx_research/store/migrations/`
**Files read:** CONTEXT, RESEARCH, `pipeline/bhavcopy.py`, `pipeline/update.py`, `pipeline/common.py`, `pipeline/feeds.py`, `pipeline/rawstore.py` (excerpt), `store/futures.py`, `store/upsert.py` (lines 85-184), `store/watchlist.py` (excerpt), `loaders/mcx_quirks.py`, `loaders/guards.py` (excerpt), `005_mcx_futures.sql`, `002_events_guards.sql` (excerpt), `config/watchlist.toml`, `tests/conftest.py` (excerpts), `tests/test_bhavcopy_step.py` (head), `tests/test_futures_store.py` (head)
**Not read (planner or executor should open before editing):** `store/events_cli.py`, `store/runs.py`, `tests/test_update_isolation.py`, `tests/test_seed_file.py`, `tests/test_source_fixtures.py`, `tests/test_db_migrations.py`, `tests/test_bhavcopy_catchup.py`, `loaders/mcx_bhavcopy.py`
**Pattern extraction date:** 2026-12-17
