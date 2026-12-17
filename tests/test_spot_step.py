"""The MCX spot step: two-chunk backfill, resume after a crash, nightly window, budget and blocks.

Offline. The MCX session is a fake that answers GetSpotMarketArchive with generated envelopes and
counts every request (the warm-up included); the database, guard state and raw archive live in
tmp_path; time is a fake clock.

Research tool for personal use, not investment advice.
"""

import json
import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from mcx_research import db as _db
from mcx_research.loaders.guards import MCX_HARD_COOLDOWN_S, make_guards
from mcx_research.pipeline import spot as step
from mcx_research.pipeline.common import RunContext
from mcx_research.pipeline.spot import (
    BACKFILL_SOURCE,
    NIGHTLY_WINDOW_DAYS,
    SERIES_KEY,
    SOURCE,
    SPOT_URL,
    run_spot,
)
from mcx_research.store.runs import log_fetch, start_run
from mcx_research.store.timeutil import utc_text
from mcx_research.store.watchlist import sync_seed

IST = ZoneInfo("Asia/Kolkata")
WARMUP_URL = "https://www.mcxindia.com/"
WATCHLIST = {"instruments": {"mcx_aluminium": {"source": "mcx", "symbol": "ALUMINIUM", "enabled": True}}}
JSON_TYPE = "application/json; charset=utf-8"
CHUNK1 = ("2005-01-01", "2015-12-31")
CHUNK2 = ("2016-01-01", "2026-12-15")


def ist(year, month, day, hour=8, minute=0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=IST)


def session_row(day: date, price: float, symbol: str = "ALUMINIUM") -> dict:
    when = datetime(day.year, day.month, day.day, 11, 0, tzinfo=IST)
    return {
        "_changeSign": "=", "symbol": symbol, "unit": "1 KGS", "location": "MUMBAI",
        "todaysSpotPrice": price, "date": f"/Date({int(when.timestamp() * 1000)})/",
        "FormattedDate": day.strftime("%d %b %Y"), "FormattedTime": "11:00", "change": 0.0,
    }


def envelope(rows, ok=True) -> bytes:
    return json.dumps({"IsSuccess": ok, "Message": "Request was successful", "Data": rows}).encode()


class FakeResponse:
    def __init__(self, status=200, body=b"", ctype=JSON_TYPE):
        self.status_code = status
        self.content = body
        self.headers = {"content-type": ctype}
        self.url = ""


def default_answer(params) -> FakeResponse:
    """Two sessions per request: the first and last requested day (priced by day number)."""
    first = datetime.strptime(params["fromDate"], "%d/%m/%Y").date()
    last = datetime.strptime(params["toDate"], "%d/%m/%Y").date()
    rows = [session_row(d, 100.0 + d.toordinal() % 40) for d in (first, last)]
    rows.append(session_row(last, 55.0, symbol="ALUMINI"))  # the mini must never be stored
    return FakeResponse(200, envelope(rows))


class FakeSession:
    def __init__(self, env):
        self.env = env

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.env.requests.append((url, dict(params) if params else None))
        assert url == SPOT_URL, url
        item = self.env.answers.pop(0) if self.env.answers else default_answer
        if isinstance(item, Exception):
            raise item
        return item(params)

    def close(self):
        pass


class Env:
    def __init__(self, tmp_path, conn):
        self.tmp_path = tmp_path
        self.conn = conn
        self.now = ist(2026, 12, 15).timestamp()
        self.clock = lambda: self.now
        self.guards = make_guards(
            tmp_path / "rate_state.json", clock=self.clock, sleep=lambda s: None, carry_over=False
        )
        self.raw_root = tmp_path / "raw"
        self.requests: list = []
        self.answers: list = []
        self.ctx: RunContext | None = None

    def build_session(self):
        self.requests.append((WARMUP_URL, None))
        return FakeSession(self)

    @property
    def archive_params(self) -> list[dict]:
        return [p for url, p in self.requests if url == SPOT_URL]

    def mcx_state(self) -> dict:
        return json.loads((self.tmp_path / "rate_state.json").read_text(encoding="utf-8"))["mcx"]

    def run(self, moment: datetime, *answers):
        self.now = moment.timestamp()
        self.requests.clear()
        self.answers = list(answers)
        self.ctx = RunContext(
            conn=self.conn, run_id=start_run(self.conn, "cli"), session=None, guards=self.guards,
            started_by="cli", log=logging.getLogger("test"), clock=self.clock, raw_root=self.raw_root,
            mcx_session_factory=self.build_session,
        )
        results = run_spot(self.ctx)
        for r in results:  # like update.py: one fetch_log row per result
            log_fetch(
                self.conn, self.ctx.run_id, source=r.source, label=r.label, started_at=utc_text(moment),
                status=r.status, reason=r.reason, message=r.message, http_status=r.http_status,
                rows_fetched=r.rows_fetched, rows_new=r.rows_new, rows_changed=r.rows_changed,
                min_date=r.min_date, max_date=r.max_date, raw_file=r.raw_file,
            )
        return results

    def sessions(self):
        return [tuple(r) for r in self.conn.execute(
            "SELECT product, session_ms, ist_date, price FROM mcx_spot_sessions ORDER BY session_ms"
        ).fetchall()]

    def ledger(self):
        return [tuple(r) for r in self.conn.execute(
            "SELECT chunk_from, chunk_to FROM history_backfill ORDER BY chunk_from"
        ).fetchall()]

    def revisions(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0]


@pytest.fixture
def env(tmp_path, tmp_db):
    sync_seed(tmp_db, WATCHLIST)
    return Env(tmp_path, tmp_db)


@pytest.fixture
def backfilled(env):
    env.run(ist(2026, 12, 15, 9))
    return env


@pytest.fixture(autouse=True)
def _no_mcxdata_fetch(monkeypatch):
    """The step must never call mcx-data's fetch functions (their retries bypass the daily cap)."""
    try:
        import mcxdata
    except ImportError:
        return

    def boom(*a, **k):
        raise AssertionError("mcxdata fetch function was called")

    for name in ("get_spot_archive", "fetch_archive", "get_spot", "get_bhavcopy"):
        if hasattr(mcxdata, name):
            monkeypatch.setattr(mcxdata, name, boom)


# --------------------------------------------------------------------------- #
# Task 1: the backfill chunks
# --------------------------------------------------------------------------- #


def test_backfill_chunks_store_and_ledger(env):
    results = env.run(ist(2026, 12, 15, 9))
    assert [r.source for r in results] == [BACKFILL_SOURCE, BACKFILL_SOURCE]
    assert [r.label for r in results] == ["2005-01-01..2015-12-31", "2016-01-01..2026-12-15"]
    for r in results:
        assert r.status == "ok" and r.rows_new == 2 and r.rows_fetched == 2
        assert r.raw_file and r.min_date and r.max_date
    assert env.ledger() == [CHUNK1, CHUNK2]
    rows = env.sessions()
    assert len(rows) == 4 and {r[0] for r in rows} == {"ALUMINIUM"}  # the mini is not stored
    assert len(env.conn.execute("SELECT * FROM history_backfill").fetchall()) == 2


def test_backfill_cold_run_uses_three_requests_with_exact_params(env):
    env.run(ist(2026, 12, 15, 9))
    assert [url for url, _ in env.requests] == [WARMUP_URL, SPOT_URL, SPOT_URL]
    first, second = env.archive_params
    assert first == {
        "Product": "ALUMINIUM", "Location": "ALL", "fromDate": "01/01/2005", "toDate": "31/12/2015",
        "Session": "0", "culture": "en",
    }
    assert second["fromDate"] == "01/01/2016" and second["toDate"] == "15/12/2026"
    assert second["Session"] == "0" and second["culture"] == "en" and second["Location"] == "ALL"
    assert env.mcx_state()["count"] == 3  # the warm-up is counted by the guard


def test_backfill_raw_file_saved_with_chunk_dates(env):
    results = env.run(ist(2026, 12, 15, 9))
    first = env.raw_root / results[0].raw_file
    assert first.is_file() and first.name.endswith(".json.gz")
    assert "spot_archive_2005-01-01_2015-12-31" in first.name
    assert "spot_archive_2016-01-01_2026-12-15" in results[1].raw_file
    assert first.parent.parent.name == "mcx_spot"


def test_raw_saved_before_parse_when_answer_is_bad(env):
    results = env.run(ist(2026, 12, 15, 9), lambda p: FakeResponse(200, envelope([], ok=False)))
    assert results[0].status == "blocked" and results[0].raw_file
    assert (env.raw_root / results[0].raw_file).is_file()
    assert env.sessions() == [] and env.ledger() == []


# --------------------------------------------------------------------------- #
# Task 2: resume, nightly window, budget, blocks
# --------------------------------------------------------------------------------- #


def clean_state(tmp_path):
    conn = _db.connect(tmp_path / "clean.db")
    try:
        sync_seed(conn, WATCHLIST)
        (tmp_path / "clean_env").mkdir()
        clean = Env(tmp_path / "clean_env", conn)
        clean.run(ist(2026, 12, 15, 9))
        return clean.sessions(), clean.ledger()
    finally:
        conn.close()


def test_resume_after_crash_asks_only_chunk_two(env, tmp_path):
    results = env.run(ist(2026, 12, 15, 9), default_answer, ConnectionError("reset"))
    assert [r.status for r in results] == ["ok", "error"]
    assert env.ctx.mcx_stopped and results[1].bad
    assert env.ledger() == [CHUNK1]
    assert len(env.sessions()) == 2

    results = env.run(ist(2026, 12, 15, 9, 10))  # past the soft cooldown
    assert len(env.archive_params) == 1
    assert env.archive_params[0]["fromDate"] == "01/01/2016"
    assert [r.status for r in results] == ["ok"]
    assert env.ledger() == [CHUNK1, CHUNK2]
    assert env.revisions() == 0
    sessions, ledger = clean_state(tmp_path)
    assert env.sessions() == sessions and env.ledger() == ledger
    keys = {(r[0], r[1]) for r in env.sessions()}
    assert len(keys) == len(env.sessions())


def test_nightly_window_after_evening_cutoff(backfilled):
    env = backfilled
    # latest stored is today (12-15), so only the time rule applies
    results = env.run(ist(2026, 12, 15, 19, 0))
    assert len(env.archive_params) == 1
    params = env.archive_params[0]
    assert params["fromDate"] == (date(2026, 12, 15) - timedelta(days=NIGHTLY_WINDOW_DAYS)).strftime("%d/%m/%Y")
    assert params["toDate"] == "15/12/2026"
    assert [r.source for r in results] == [SOURCE]
    assert results[0].status == "ok" and results[0].reason == "window_refreshed"
    assert results[0].label == "2026-12-01..2026-12-15"
    # a second run the same evening sends nothing
    again = env.run(ist(2026, 12, 15, 21, 0))
    assert env.archive_params == [] and [r.reason for r in again] == ["not_due"]
    assert again[0].status == "skipped"


def test_window_not_due_before_cutoff_when_current(backfilled):
    env = backfilled
    results = env.run(ist(2026, 12, 15, 14, 0))
    assert env.requests == []
    assert results[0].status == "skipped" and results[0].reason == "not_due"


def test_window_due_when_latest_older_than_expected_session(backfilled):
    env = backfilled
    results = env.run(ist(2026, 12, 17, 9, 0))  # expected session 12-16, latest stored 12-15
    assert len(env.archive_params) == 1 and results[0].status == "ok"
    assert env.archive_params[0]["fromDate"] == "01/12/2026"


def test_window_revises_a_changed_price_once(backfilled):
    env = backfilled
    base = env.sessions()[-1]
    changed = session_row(date(2026, 12, 15), base[3] + 1.0)
    answer = lambda p: FakeResponse(200, envelope([changed]))
    results = env.run(ist(2026, 12, 15, 19, 0), answer)
    assert results[0].status == "ok" and results[0].rows_changed == 1 and results[0].rows_new == 0
    assert env.revisions() == 1
    assert env.sessions()[-1][3] == base[3] + 1.0


def test_window_empty_data_is_bad_and_stops(backfilled):
    env = backfilled
    results = env.run(ist(2026, 12, 15, 19, 0), lambda p: FakeResponse(200, envelope([])))
    assert results[0].status == "empty" and results[0].reason == "empty_window" and results[0].bad
    assert env.ctx.mcx_stopped


@pytest.mark.parametrize(
    "answer",
    [
        lambda p: FakeResponse(200, envelope([], ok=False)),
        lambda p: FakeResponse(200, b"<!DOCTYPE html><html>challenge</html>", "text/html"),
        lambda p: FakeResponse(403, b"denied", "text/html"),
    ],
)
def test_block_sets_hard_cooldown_and_stops(backfilled, answer):
    env = backfilled
    results = env.run(ist(2026, 12, 15, 19, 0), answer)
    assert results[0].status == "blocked" and results[0].bad
    assert env.ctx.mcx_stopped
    state = env.mcx_state()
    assert state["blocked_until"] == pytest.approx(env.now + MCX_HARD_COOLDOWN_S)


def test_daily_cap_refuses_before_any_request(env):
    env.guards["mcx"].acquire()  # prime the state file at the fake clock
    for _ in range(10):
        env.guards["mcx"].acquire()
    assert env.guards["mcx"].remaining_today() == 1
    results = env.run(ist(2026, 12, 15, 9))
    assert env.requests == []
    assert results[0].status == "blocked" and results[0].reason == "daily_cap"
    assert env.sessions() == [] and env.ctx.mcx_stopped


def test_daily_cap_all_used(env):
    for _ in range(12):
        env.guards["mcx"].acquire()
    results = env.run(ist(2026, 12, 15, 9))
    assert env.requests == [] and results[0].reason == "daily_cap"


def test_guard_cooldown_refuses_before_any_request(env):
    env.now = ist(2026, 12, 15, 9).timestamp()
    env.guards["mcx"].record_block("test", cooldown_s=300)
    results = env.run(ist(2026, 12, 15, 9, 1))
    assert env.requests == [] and results[0].reason == "guard_cooldown"


def test_skipped_without_item_or_when_stopped(tmp_path, tmp_db):
    env = Env(tmp_path, tmp_db)  # watchlist never seeded: no enabled instrument
    results = env.run(ist(2026, 12, 15, 9))
    assert results[0].status == "skipped" and results[0].reason == "no_enabled_mcx_item"
    assert env.requests == []

    sync_seed(tmp_db, WATCHLIST)
    env.ctx = RunContext(
        conn=tmp_db, run_id=start_run(tmp_db, "cli"), session=None, guards=env.guards,
        started_by="cli", log=logging.getLogger("test"), clock=env.clock, raw_root=env.raw_root,
        mcx_session_factory=env.build_session, mcx_stopped=True,
    )
    results = run_spot(env.ctx)
    assert results[0].status == "skipped" and results[0].reason == "mcx_stopped"
    assert env.requests == []


def test_mcxdata_fetch_functions_never_called():
    # the autouse fixture replaces them with raisers; the step must not import mcxdata at all
    import ast

    tree = ast.parse(open(step.__file__, encoding="utf-8").read())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert "mcxdata" not in imported
