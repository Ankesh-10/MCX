"""D-06 seed rules: config/watchlist.toml seeds the database watchlist, insert only; the database
is the truth (plan 02-07). Offline: feed bytes come from tests/fixtures/rss through a fake session,
databases live in tmp_path.

Research tool for personal use, not investment advice.
"""

import tomllib
from pathlib import Path

import pytest

from mcx_research.config import load_watchlist
from mcx_research.db import connect
from mcx_research.loaders.guards import make_guards
from mcx_research.paths import CONFIG_DIR
from mcx_research.pipeline.update import EXIT_OK, EXIT_PARTIAL, Deps, run_update
from mcx_research.store.watchlist import enabled_items, sync_seed


# these tests count the feeds' own log rows and exit codes; the MCX step has its own tests
pytestmark = pytest.mark.usefixtures("feeds_only_steps")

RBI_URL = "https://rbi.org.in/pressreleases_rss.xml"
RBI_BYTES = (Path(__file__).parent / "fixtures" / "rss" / "rbi_press.xml").read_bytes()
ONLY_RBI = {"feeds": {"rbi_press": {"publisher": "RBI", "url": RBI_URL, "enabled": True}}}


class FakeResponse:
    def __init__(self, status=200, body=b"", ctype="text/xml"):
        self.status_code = status
        self.content = body
        self.headers = {"content-type": ctype}
        self.url = ""


class FakeSession:
    def __init__(self, routes):
        self.routes = dict(routes)
        self.gets: list[str] = []

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.gets.append(url)
        return self.routes[url]


class FakeClock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        self.now += 60.0
        return self.now


def make_deps(tmp_path, session, load):
    return Deps(
        connect=lambda: connect(tmp_path / "t.db"),
        session_factory=lambda: session,
        guards_factory=lambda clock, sleep: make_guards(
            tmp_path / "rate_state.json", clock=clock, sleep=lambda s: None, carry_over=False
        ),
        load_watchlist=load,
        clock=FakeClock(),
        sleep=lambda s: None,
    )


def rows(tmp_path, sql, args=()):
    conn = connect(tmp_path / "t.db")
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def test_seed_sync_is_insert_only(tmp_db):
    watchlist = {"feeds": {"rbi_press": {"publisher": "RBI", "url": RBI_URL, "enabled": True}}}
    assert sync_seed(tmp_db, watchlist) == 1

    tmp_db.execute(
        "UPDATE watchlist_items SET enabled = 0, params = ? WHERE item_key = 'feed:rbi_press'",
        ('{"publisher": "RBI", "url": "https://rbi.org.in/my_own.xml"}',),
    )
    # the seed still says enabled = true with a different url, and has one new entry
    watchlist["feeds"]["rbi_press"]["url"] = "https://rbi.org.in/other.xml"
    watchlist["feeds"]["sebi"] = {
        "publisher": "SEBI", "url": "https://www.sebi.gov.in/sebirss.xml", "enabled": True,
    }
    assert sync_seed(tmp_db, watchlist) == 1

    kept = tmp_db.execute(
        "SELECT enabled, params FROM watchlist_items WHERE item_key = 'feed:rbi_press'"
    ).fetchone()
    assert kept["enabled"] == 0
    assert "my_own.xml" in kept["params"] and "other.xml" not in kept["params"]
    assert [i.item_key for i in enabled_items(tmp_db, "feed")] == ["feed:sebi"]
    # a name that left the seed stays in the database
    del watchlist["feeds"]["rbi_press"]
    assert sync_seed(tmp_db, watchlist) == 0
    assert tmp_db.execute("SELECT COUNT(*) FROM watchlist_items").fetchone()[0] == 2


def test_seed_instruments_copied(tmp_db):
    assert sync_seed(tmp_db, load_watchlist()) >= 5
    state = {
        r["item_key"]: r["enabled"]
        for r in tmp_db.execute("SELECT item_key, enabled FROM watchlist_items WHERE kind = 'instrument'")
    }
    assert state == {
        "instrument:mcx_aluminium": 1,
        "instrument:mcx_copper": 0,
        "instrument:mcx_zinc": 0,
        "instrument:mcx_lead": 0,
        "instrument:mcx_nickel": 0,
        "instrument:usdinr": 1,
        "instrument:hindalco": 1,
        "instrument:nalco": 1,
        "instrument:vedanta": 1,
        "instrument:nifty_metal": 1,
        "instrument:nifty50": 1,
    }
    symbols = {
        r["item_key"]: r["params"]
        for r in tmp_db.execute("SELECT item_key, params FROM watchlist_items WHERE kind = 'instrument'")
    }
    assert '"ALUMINIUM"' in symbols["instrument:mcx_aluminium"]


def test_disabled_feed_is_not_fetched(tmp_path):
    session = FakeSession({RBI_URL: FakeResponse(200, RBI_BYTES)})
    deps = make_deps(tmp_path, session, lambda: ONLY_RBI)
    assert run_update("cli", deps=deps) == EXIT_OK
    assert session.gets == [RBI_URL]

    conn = connect(tmp_path / "t.db")
    try:
        conn.execute("UPDATE watchlist_items SET enabled = 0 WHERE item_key = 'feed:rbi_press'")
    finally:
        conn.close()

    # the seed still says enabled = true, but the database wins
    assert run_update("cli", deps=make_deps(tmp_path, session, lambda: ONLY_RBI)) == EXIT_OK
    assert session.gets == [RBI_URL]  # no second GET
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM fetch_log")[0]["n"] == 1  # none for the second run


def test_bad_watchlist_toml_does_not_stop_run(tmp_path):
    session = FakeSession({RBI_URL: FakeResponse(200, RBI_BYTES)})
    assert run_update("cli", deps=make_deps(tmp_path, session, lambda: ONLY_RBI)) == EXIT_OK

    def broken():
        return tomllib.loads("[broken")  # raises tomllib.TOMLDecodeError

    code = run_update("scheduler", deps=make_deps(tmp_path, session, broken))
    assert code == EXIT_PARTIAL
    assert session.gets == [RBI_URL, RBI_URL]  # the feed in the database still ran

    log = rows(
        tmp_path,
        "SELECT source, status, reason, message FROM fetch_log WHERE run_id = "
        "(SELECT MAX(run_id) FROM fetch_runs) ORDER BY log_id",
    )
    assert [(r["source"], r["status"], r["reason"]) for r in log] == [
        ("watchlist_seed", "error", "seed_unreadable"),
        ("rbi_press", "ok", None),
    ]
    assert "\n" not in log[0]["message"]
    assert rows(tmp_path, "SELECT status FROM fetch_runs ORDER BY run_id DESC LIMIT 1")[0]["status"] == "partial"
    assert rows(tmp_path, "SELECT COUNT(*) AS n FROM announcements")[0]["n"] == 3


def test_seed_header_says_database_is_truth():
    lines = (CONFIG_DIR / "watchlist.toml").read_text(encoding="utf-8").splitlines()
    header = []
    for line in lines:
        if not line.startswith("#"):
            break
        header.append(line)
    text = "\n".join(header).lower()
    assert "seed" in text and "database" in text
