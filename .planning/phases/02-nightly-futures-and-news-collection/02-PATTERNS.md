# Phase 2: Nightly Futures and News Collection - Pattern Map

**Mapped:** 2026-12-12
**Files analyzed:** 33 new/modified (sources, migrations, tests, scripts)
**Analogs found:** 27 / 33 (all analog paths verified git-tracked via `git ls-files`)

Research tool for personal use, not investment advice.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `src/mcx_research/loaders/rate_guard.py` (mod: WR-01/02/03/06, IN-01) | utility | file-I/O | itself (`rate_guard.py` 111-154) | self |
| `src/mcx_research/loaders/guards.py` (new, moved `make_guards`) | utility/config | file-I/O | `scripts/source_spike.py` 410-418 | exact (move) |
| `src/mcx_research/loaders/http_fetch.py` (new, moved `fetch_once` + redirect loop) | service | request-response | `scripts/source_spike.py` 160-262, 602-604 | exact (move) |
| `src/mcx_research/loaders/classify.py` (new) | utility | transform | `scripts/source_spike.py` 244-245 (HTML sniff) | partial |
| `src/mcx_research/loaders/mcx_quirks.py` (mod: `parse_expiry`, tolerant `is_traded`) | utility | transform | itself, lines 54-71 | self |
| `src/mcx_research/loaders/mcx_bhavcopy.py` (new) | loader | request-response + transform | `scripts/source_spike.py` 53, 340-353, 453-484 | role-match |
| `src/mcx_research/loaders/google_news.py` (new) | loader | request-response | `scripts/source_spike.py` 585-598 (`cmd_gnews`) | role-match |
| `src/mcx_research/loaders/rss_feeds.py` (new) | loader | request-response | `scripts/source_spike.py` 284-300, 602-621 | role-match |
| `src/mcx_research/store/upsert.py` (mod: WR-09 dup-key check) | store | CRUD | itself, lines 95-167 | self |
| `src/mcx_research/store/watchlist.py` (new) | store | CRUD (insert-only) | `src/mcx_research/store/events.py` | role-match |
| `src/mcx_research/store/runs.py` (new: fetch_runs/fetch_log) | store | CRUD | `store/events.py` + `upsert.py` txn style | role-match |
| `src/mcx_research/store/futures.py` (new) | store | CRUD (batch upsert) | `store/upsert.py` `upsert_rows` | exact |
| `src/mcx_research/store/news.py` (new) | store | CRUD (insert-only) | `store/events.py` import path | role-match |
| `src/mcx_research/store/announcements.py` (new) | store | CRUD (insert-only) | `store/events.py` import path | role-match |
| `store/migrations/004_watchlist.sql` .. `008_announcements.sql` | migration | schema | `002_events_guards.sql`, `001_events.sql`, `003_value_revisions.sql` | exact |
| `src/mcx_research/pipeline/update.py` (rewrite) | orchestrator | batch | current placeholder (entry-point shape only) | weak |
| `src/mcx_research/pipeline/lock.py` (new) | utility | file-I/O | `rate_guard._save` (temp+replace) / none for msvcrt | no analog |
| `src/mcx_research/pipeline/rawstore.py` (new) | utility | file-I/O | `rate_guard._save` 86-99; `source_spike.py` 120-131 (`_atomic_write_text`) | role-match |
| `src/mcx_research/paths.py` (mod: RATE_STATE, UPDATE_LOCK, RAW_BHAVCOPY_DIR) | config | - | itself | self |
| `config/watchlist.toml` (mod: `[searches.*]`, `[feeds.*]`) | config | - | itself, `[instruments.*]` | exact |
| `update.bat` (mod, IN-05) | script | batch | itself | self |
| `scripts/register_nightly_task.ps1`, `register_task.bat` (new) | script | batch | `update.bat` / `run.bat` (wrapper style) | partial |
| `tests/test_rate_guard.py` (mod) | test | - | itself | self |
| `tests/test_upsert_fill_only.py` (mod: dup-key test) | test | - | itself | self |
| `tests/test_mcx_bhavcopy_loader.py`, `test_news_loader.py`, `test_rss_feeds.py` (new) | test | transform | `tests/test_source_fixtures.py`, `tests/test_mcx_quirks.py` | role-match |
| `tests/test_watchlist_sync.py`, `test_fetch_log.py`, `test_futures_store.py`, `test_news_store.py`, `test_announcements_store.py` (new) | test | CRUD | `tests/test_upsert_fill_only.py` (tmp-db fixture), `tests/test_db_guards.py` | role-match |
| `tests/test_update_lock.py`, `test_pipeline_update.py` (new) | test | batch | `tests/test_rate_guard.py` FakeTime style | partial |
| `tests/test_no_destructive_sql.py` (unchanged; constrains all new code) | test | - | itself | - |

## Pattern Assignments

### `loaders/rate_guard.py` modifications (WR-01/02/03/06, IN-01)

**Analog:** itself. Keep class shape, `FakeTime` injection (`clock`, `sleep`).

Current unlocked read-modify-write to wrap in a sidecar OS lock (lines 111-154):
```python
def acquire(self) -> None:
    state = self._load()
    entry = self._entry(state)
    now = self._clock()
    ...
    last = entry["last_request_at"]
    if last is not None and self.min_interval_s > 0:
        wait = self.min_interval_s - (now - last)      # WR-03: clamp with min(self.min_interval_s, ...)
        if wait > 0:
            self._sleep(wait)
            now = self._clock()
    ...
    state[self.name] = entry
    self._save(state)

def record_block(self, reason: str) -> None:           # WR-06: add cooldown_s=None param
    entry["blocked_until"] = self._clock() + self.block_cooldown_s
```
Atomic save to keep (lines 86-99): `tempfile.mkstemp(dir=..., prefix=name+".", suffix=".tmp")` then `os.replace`; wrap `os.replace` in a `PermissionError` retry. Unreadable state keeps raising `GuardRefused` (lines 70-84). Lock the sibling `<state>.lock` with `msvcrt.locking(fd, LK_NBLCK, 1)` in a bounded poll loop (RESEARCH Pattern 3). Make `block_cooldown_s` a required keyword (IN-01).

**Tests:** extend `tests/test_rate_guard.py`: helper `make(tmp_path, ft, name="mcx", **kw)` with `FakeTime` (lines 12-32); WR-03 test advances `ft.now -= 3600` and asserts `ft.sleeps[-1] <= min_interval_s`.

---

### `loaders/guards.py` (config, moved from spike)

**Analog:** `scripts/source_spike.py` lines 410-418:
```python
def make_guards(out_dir: Path, clock=time.time, sleep=time.sleep) -> dict:
    state = Path(out_dir) / "rate_state.json"
    kw = {"clock": clock, "sleep": sleep}
    return {
        "mcx": RateGuard(state, "mcx", min_interval_s=10, daily_cap=12, block_cooldown_s=600, **kw),
        "gnews": RateGuard(state, "gnews", min_interval_s=8, block_cooldown_s=600, **kw),
        "rss": RateGuard(state, "rss", min_interval_s=3, **kw),
        "yahoo": RateGuard(state, "yahoo", min_interval_s=2, **kw),
    }
```
New signature `make_guards(state_path: Path = RATE_STATE, ...)`; script keeps a thin wrapper. Copy legacy `data/raw/spike/rate_state.json` to `RATE_STATE` once if absent (cap count 11/12 must survive). Give `rss`/`yahoo` an explicit cooldown (IN-01).

---

### `loaders/http_fetch.py` (service, request-response)

**Analog:** `scripts/source_spike.py` `fetch_once` (160-262). One GET, no retry, raw bytes saved before parsing, classification by outcome.

Core to move:
```python
host = (urlparse(url).hostname or "").lower()
is_mcx = host == MCX_HOST
try:
    resp = session.get(url, params=params, headers=headers, timeout=timeout, allow_redirects=allow_redirects)
except Exception as exc:  # one request only: classify, never retry
    timed_out = isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower()
    entry["outcome"] = "timeout" if timed_out else "http_error"
    return entry
...
if status == 403 or (status == 404 and is_mcx):
    entry["outcome"] = "blocked" if is_mcx else "http_error"
...
head = body.lstrip(b"\xef\xbb\xbf \t\r\n")[:15].lower()
looks_html = "html" in ctype.lower() or head.startswith((b"<!doctype", b"<html"))
```
Changes: `allow_redirects=False` plus manual loop (max 3 hops) re-running `check_rss_url` per hop (WR-10); 429/5xx/reset/timeout on MCX return `blocked` with soft cooldown (WR-06). Redirect allowlist source (line 602-604):
```python
def check_rss_url(url: str) -> bool:
    p = urlparse(url)
    return p.scheme == "https" and (p.hostname or "").lower() in RSS_ALLOWED_HOSTS and not p.username
```
Constants to carry: `RSS_ALLOWED_HOSTS` (line 66), `MCX_HOST`, `MCX_BHAV_HEADERS` (49), `BHAV_DIV_RE` (53).

---

### `loaders/mcx_bhavcopy.py` (loader, request-response + transform)

**Analog:** `scripts/source_spike.py` lines 53, 340-353 (`Runner.mcx_session` warm-up counted via `guard.acquire()`), 403-407, 453-484 (`_bhav_enrich`), plus `loaders/mcx_quirks.py` helpers.

Extraction regex (line 53):
```python
BHAV_DIV_RE = re.compile(r'<div[^>]+id=["\']bhavcopy-data["\'][^>]*>(.*?)</div>', re.DOTALL)
```
Session warm-up (lines 403-407):
```python
def _real_mcx_session():
    from mcxdata.session import get_session
    session, _kind = get_session()
    return session
```
Reuse from `mcx_quirks.py`: `parse_bhavcopy_date` (54-56, `%m/%d/%Y`), `clean_symbol` (59-61), `is_traded` (69-71; fix for text volume, IN-03). Add `parse_expiry("31DEC2026")` via explicit month map. Parse by column name; validate per RESEARCH Pattern 6 (hdnUCDate `%d/%m/%Y` cross-check, FUTCOM >= 50 rows, unique `(symbol, expiry)`). Loader must NOT import sqlite3 (`test_sql_only_in_store`). Fixture: `tests/fixtures/mcx_bhavcopy/today_aluminium.json` (15 rows).

---

### `loaders/google_news.py` and `loaders/rss_feeds.py` (loader, request-response)

**Analog:** `scripts/source_spike.py` `cmd_gnews` (585-598), `cmd_rss` (607-621), `_feed_note` (284-300); guards `gnews` (8 s) and `rss` (3 s). Fixtures `tests/fixtures/rss/{gnews,rbi_press,rbi_notifications,sebi,pib}.xml`. Per RESEARCH Pattern 4: bytes -> `classify` -> `feedparser.parse(bytes)`; story key = `entry.id`; strip ` - <outlet>` suffix only when it matches `source.title`; date rules per publisher (RBI naive IST, SEBI `%d %b, %Y %z`, PIB none). Pure functions returning dataclasses, mirroring `EventRow` (below).

---

### `store/upsert.py` WR-09 (store, CRUD)

**Analog:** itself. Add before `conn.execute("BEGIN IMMEDIATE")` (line 115): materialise `rows = list(rows)`, build each key with the same `clean_value` loop used at lines 118-123, raise `ValueError` listing first duplicates. Style to copy for key building:
```python
key = []
for col in key_cols:
    cleaned = clean_value(row.get(col))
    if cleaned is None:
        raise ValueError(f"blank key column {col!r}")
    key.append(cleaned)
```
`upsert_rows` opens its own `BEGIN IMMEDIATE` (line 115) and rolls back on `BaseException` (164-166): never call it inside an outer transaction. Pass ISO strings (dates raise `TypeError`, line 46-47). Test: copy fixture style from `tests/test_upsert_fill_only.py` lines 25-47 (`connect(tmp_path / "t.db")`, own `test_series` table, `_up(conn, rows)`).

---

### `store/futures.py` (store, batch upsert)

**Analog:** `store/upsert.py::upsert_rows`. Call:
```python
upsert_rows(conn, "mcx_futures_contracts",
            key_cols=("trade_date", "symbol", "expiry_date"),
            value_cols=(...non-key columns, not first_fetched_at...),
            rows, run_id=str(run_id))
```
Note `run_id` is typed `str | None` in `upsert_rows` (line 102); convert. Ledger row `mcx_bhavcopy_days`: plain `INSERT ... ON CONFLICT(trade_date) DO NOTHING` in own `BEGIN IMMEDIATE`/`COMMIT`/`ROLLBACK`. Do not use `INSERT OR REPLACE` (static scan).

---

### `store/watchlist.py`, `store/news.py`, `store/announcements.py`, `store/runs.py` (insert-only stores)

**Analog:** `store/events.py` (first-value-wins import; imports `from mcx_research.store.upsert import clean_value, is_blank`; header uses frozen dataclass rows and a report dataclass with `summary_line()`):
```python
@dataclass(frozen=True)
class EventRow: ...
@dataclass
class ImportReport:
    read: int = 0
    inserted: int = 0
    ...
    def summary_line(self) -> str: ...

def event_key(date_text: str, title: str) -> str:
    payload = f"{date_text}|{normalise_title(title)}".encode("utf-8")
    return hashlib.sha1(payload, usedforsecurity=False).hexdigest()
```
Copy: dataclass report + `summary_line`, `normalise_title` NFKC/casefold for `title_key`, `hashlib.sha1(..., usedforsecurity=False)` when a hash key is needed. Transaction pattern from `upsert.py` 115-166: `conn.execute("BEGIN IMMEDIATE")` / try / `COMMIT` / `except BaseException: ROLLBACK; raise` (connection is `isolation_level=None`, see `db.connect`). Count new rows with `cursor.rowcount` after `INSERT ... ON CONFLICT(key) DO NOTHING`. Annotate connections via a type alias exported from `db.py` (no `import sqlite3` outside `db.py`/`store/`; `store/` may import it, as `events.py` and `upsert.py` do).

---

### Migrations `004`..`008` (migration, schema)

**Analog:** `store/migrations/002_events_guards.sql` (guard triggers) and `001_events.sql`/`003_value_revisions.sql` (tables). Header comment convention and trigger form:
```sql
-- Committed migrations are never edited. A fix is always a new numbered file.
-- Additive statements only (D-04). ...
CREATE TRIGGER events_no_delete
BEFORE DELETE ON events
BEGIN
    SELECT RAISE(ABORT, 'events are never deleted');
END;
CREATE TRIGGER events_identity_fixed
BEFORE UPDATE OF event_key, date, title, origin, recorded_at ON events
WHEN NEW.event_key IS NOT OLD.event_key OR ...
BEGIN
    SELECT RAISE(ABORT, 'event identity is never rewritten');
END;
```
Constraints from `tests/test_no_destructive_sql.py` (17-32): every statement must begin `CREATE [UNIQUE] TABLE|INDEX|TRIGGER|VIEW`, `ALTER TABLE .. ADD COLUMN`, or `INSERT INTO`; no `DELETE FROM`, `DROP`, `REPLACE INTO`, `OR REPLACE`, `RENAME TO`, `TRUNCATE`; comments are stripped before scanning; no `CREATE VIRTUAL TABLE` (FTS5 deferred to Phase 8). Number files uniquely (`db.load_migrations` raises on duplicates; regex `^(\d{3})_[a-z0-9_]+\.sql$`, db.py:18). Full DDL drafts: `02-RESEARCH.md` Pattern 1.

---

### `pipeline/update.py` (orchestrator, batch)

**Analog:** current `pipeline/update.py` (entry shape `def main()` + `if __name__ == "__main__":`), `db.connect()` for migrations, `config.load_watchlist()`. Everything else follows RESEARCH Pattern 5 (no codebase analog for per-source isolation). `update.bat` runs `-m mcx_research.pipeline.update` and ends `exit /b %errorlevel%`, so the module must `sys.exit(main())` with exit codes 0/1/2/3. No `sqlite3` import (use `db.connect`, `store/*` functions). Never prompt; all HTTP calls have timeouts.

---

### `pipeline/rawstore.py` (utility, file-I/O)

**Analog:** `rate_guard._save` (86-99) for temp-file + `os.replace`, with cleanup on failure:
```python
fd, tmp_name = tempfile.mkstemp(dir=self.state_path.parent, prefix=self.state_path.name + ".", suffix=".tmp")
try:
    with os.fdopen(fd, "wb") as fh: ...
    os.replace(tmp_name, self.state_path)
except BaseException:
    if os.path.exists(tmp_name):
        os.unlink(tmp_name)
    raise
```
Write gzip bytes under `RAW_BHAVCOPY_DIR/YYYY-MM/`, filename generated (never from response data), return POSIX path relative to `RAW_DIR`.

---

### `pipeline/lock.py` (utility, file-I/O)

**No analog in codebase.** Use RESEARCH Pattern 5/3 (`msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)` on `data/update.lock`; auto-released on crash, verified). Reuse the same helper from `rate_guard` for the sidecar lock to avoid two implementations (suggest a small shared `loaders`-level or `paths`-neutral module).

---

### `paths.py` (config)

**Analog:** itself. Add alongside existing constants (`RAW_DIR = DATA_DIR / "raw"`, `DB_PATH = DATA_DIR / "mcx_research.db"`): `RATE_STATE = DATA_DIR / "rate_state.json"`, `UPDATE_LOCK = DATA_DIR / "update.lock"`, `RAW_BHAVCOPY_DIR = RAW_DIR / "mcx_bhavcopy"`. `LOGS_DIR` already exists.

---

### `config/watchlist.toml` and `config.load_watchlist`

**Analog:** itself. Existing shape:
```toml
[instruments.mcx_aluminium]
source = "mcx"
symbol = "ALUMINIUM"
enabled = true
```
Add `[searches.<name>]` (`query`, `window_days`, `enabled`) and `[feeds.<name>]` (`publisher`, `url`, `enabled`) tables; `load_watchlist()` returns the dict unchanged (config.py:18-19). Add a header note that the DB wins after first sync (D-06). A test must keep the existing `tests/test_skeleton.py` expectations (check before editing the file).

---

### `update.bat` (IN-05)

**Analog:** itself (lines 4-12): `cd /d "%~dp0"`, `set PYTHONUTF8=1`, venv guard, `".venv\Scripts\python.exe" -X utf8 -m mcx_research.pipeline.update >> logs\update.log 2>&1`, `exit /b %errorlevel%`. Keep unchanged; overlap protection and timestamps move into Python (`UpdateLock`, logging format `%(asctime)s %(levelname)s %(message)s`). Never call `uv`.

---

### `scripts/register_nightly_task.ps1` and wrapper `.bat`

**Analog (partial):** `update.bat`/`run.bat` for the `.bat` wrapper style (`cd /d "%~dp0"`, `exit /b`). The PowerShell body is given in `02-RESEARCH.md` Pattern 8 (no PowerShell analog exists in repo). Static test: script contains `-StartWhenAvailable`, `-AllowStartIfOnBatteries`, `-MultipleInstances IgnoreNew`, no `-Password`/`-Credential`.

---

### Tests (new)

**Fixture-driven loader tests:** analog `tests/test_source_fixtures.py` and `tests/test_mcx_quirks.py` (pure functions, recorded fixtures under `tests/fixtures/`; never live network). **DB tests:** analog `tests/test_upsert_fill_only.py`:
```python
@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    yield c
    c.close()
```
**Guard/trigger tests:** `tests/test_db_guards.py` (delete/identity triggers on events; copy for watchlist/contracts/headlines/announcements triggers). **Migration tests:** `tests/test_db_migrations.py`. **Time-dependent code:** `FakeTime` in `tests/test_rate_guard.py` lines 12-32.

## Shared Patterns

### SQL location and transactions
**Source:** `src/mcx_research/db.py` (connect 121-135), `store/upsert.py` 115-166
**Apply to:** every store module, pipeline
- All SQL only in `db.py` and `store/` (`test_sql_only_in_store` walks every `ast.Import`, including `TYPE_CHECKING`).
- `connect()` returns `isolation_level=None`, `row_factory=sqlite3.Row`, WAL, `busy_timeout=5000`, `foreign_keys=ON`, `recursive_triggers=ON`, runs migrations. Transactions are explicit `BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK`.
- Finish a source step's data commit before writing its `fetch_log` row (upsert opens its own transaction).

### Additive-only, no history deletion
**Source:** `tests/test_no_destructive_sql.py` 17-32; `002_events_guards.sql`
**Apply to:** all migrations and all `src/` string literals
Forbidden tokens: `DELETE FROM`, `DROP ...`, `TRUNCATE`, `REPLACE INTO`, `OR REPLACE`, `RENAME TO`. Use `ON CONFLICT ... DO NOTHING` or the fill-only upsert. Add `BEFORE DELETE` guard triggers on new history tables.

### Blank handling and value cleaning
**Source:** `store/upsert.py` `is_blank` / `clean_value` (27-52)
**Apply to:** all store writers: convert dates to ISO text first; blank never overwrites.

### Rate guard on every external request
**Source:** `loaders/rate_guard.py` `acquire()` / `record_block()`; `GuardRefused`
**Apply to:** MCX (10 s spacing, 12/IST day, cooldown), Google News (8 s), RSS (3 s). Never loop retries against MCX; after any non-ok MCX outcome stop MCX for that run.

### Raw before parse, one GET, no retry
**Source:** `scripts/source_spike.py` `fetch_once` 160-262
**Apply to:** bhavcopy loader (gz raw saved first, D-05), feed/news fetchers (raw not kept).

### Pure loaders, fixtures for tests
**Source:** `loaders/mcx_quirks.py` docstring ("Every helper here is pure: no network, no database")
**Apply to:** `mcx_bhavcopy.py`, `google_news.py`, `rss_feeds.py` parse functions take bytes and return typed rows.

### Framing line
**Source:** module docstrings end with "Research tool for personal use, not investment advice."; `mcx_research.FRAMING_LINE`
**Apply to:** new module docstrings, CLI/log run header, source notes updated by D-01.

### Execution constraint
No per-task commit steps in plans (Phase 1 ran no-commit mode, orchestrator commits). D-01 retry is a date-gated first task (>= 2026-12-13 IST), run before D-07 code changes, through unmodified guard.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `pipeline/lock.py` | utility | file-I/O | No OS-lock code exists; use RESEARCH Pattern 3/5 (`msvcrt.locking`) |
| `pipeline/update.py` (isolation loop, exit codes) | orchestrator | batch | Only a placeholder exists; use RESEARCH Pattern 5 |
| `loaders/classify.py` | utility | transform | Only a 2-line HTML sniff exists (`source_spike.py` 244-245); feedparser does not flag HTML, so write explicit checks (RESEARCH Pattern 4) |
| `scripts/register_nightly_task.ps1` | script | batch | No PowerShell in repo; RESEARCH Pattern 8 |
| D-02 past-date parser | loader | request-response | Response shape unknown until D-01 retry; fixture `past_date.json` absent |
| `store/runs.py` fetch_log writer | store | CRUD | No log tables yet; pair `upsert.py` txn style with RESEARCH Pattern 1 DDL |

## Metadata

**Analog search scope:** `src/mcx_research/**`, `scripts/`, `tests/`, `config/`, `update.bat` (all via `git ls-files`)
**Files scanned/read:** about 14 (full: `upsert.py`, `rate_guard.py`, `db.py`, `mcx_quirks.py`, `pipeline/update.py`, `config.py`, `paths.py`, `update.bat`, `002_events_guards.sql`, `watchlist.toml`; partial: `events.py`, `source_spike.py`, tests)
**Pattern extraction date:** 2026-12-12
