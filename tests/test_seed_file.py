"""Checks on the real, reviewed events seed (data/events_seed.csv). No network."""

from datetime import datetime
from zoneinfo import ZoneInfo

from mcx_research.db import connect
from mcx_research.paths import EVENTS_SEED
from mcx_research.store.events import (
    EVENTS_HEADER,
    event_key,
    import_events,
    list_events,
    read_events_csv,
    validate_row,
)


def _today_ist():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def test_seed_header_and_rows():
    with open(EVENTS_SEED, encoding="utf-8", newline="") as f:
        first = f.readline().rstrip("\r\n")
    assert first == ",".join(EVENTS_HEADER) == "date,category,title,source_url,notes"
    rows, rejected = read_events_csv(EVENTS_SEED)
    assert rejected == []
    assert len(rows) >= 1


def test_every_row_valid():
    rows, rejected = read_events_csv(EVENTS_SEED)
    assert rejected == []
    today = _today_ist()
    problems = [m for r in rows if (m := validate_row(r, today))]
    assert problems == []


def test_every_row_has_source_and_2016_plus():
    rows, _ = read_events_csv(EVENTS_SEED)
    for r in rows:
        assert r.source_url.startswith(("https://", "http://")), r.line_no
        assert r.date >= "2016-01-01", r.line_no


def test_no_duplicate_keys():
    rows, _ = read_events_csv(EVENTS_SEED)
    keys = [event_key(r.date, r.title) for r in rows]
    assert len(keys) == len(set(keys))


def test_seed_reimport_adds_zero(tmp_path):
    rows, _ = read_events_csv(EVENTS_SEED)
    n = len(rows)
    conn = connect(tmp_path / "seed.db")
    first = import_events(conn, EVENTS_SEED)
    assert first.inserted == n and first.rejected == []
    before = [tuple(r) for r in list_events(conn)]
    second = import_events(conn, EVENTS_SEED)
    assert second.inserted == 0
    assert second.unchanged == n
    after = [tuple(r) for r in list_events(conn)]
    assert after == before
    assert len(after) == n
    dates = [r[1] for r in after]
    assert dates == sorted(dates)
    conn.close()
