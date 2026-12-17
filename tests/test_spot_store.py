"""Spot session store and the v_mcx_spot_daily view (offline, tmp_db only).

Research tool for personal use, not investment advice.
"""

from mcx_research.store.spot import latest_spot_date, read_sessions, read_spot_daily, store_sessions

# 2020-03-10 in IST: epoch ms for 09:00, 17:30 and 17:30:04 IST (UTC+5:30)
BASE = 1583810400000  # 2020-03-10 09:00:00 IST


def _row(ms, price, location="MUMBAI", ist_date="2020-03-10", ist_time="09:00"):
    return {
        "product": "ALUMINIUM",
        "session_ms": ms,
        "ist_date": ist_date,
        "ist_time": ist_time,
        "location": location,
        "unit": "Rs/kg",
        "price": price,
        "change_raw": 0.5,
        "change_sign": "+",
        "formatted_date": "10 Mar 2020",
        "formatted_time": ist_time,
    }


def _batch():
    return [
        _row(BASE, 140.0),
        _row(BASE + 8 * 3600_000 + 30 * 60_000, 141.5, ist_time="17:30"),
        _row(BASE + 8 * 3600_000 + 30 * 60_000 + 4000, 141.5, ist_time="17:30"),
        _row(BASE + 86_400_000, 142.0, location="THANE", ist_date="2020-03-11"),
    ]


def test_daily_view_one_row_per_date_latest_session(tmp_db):
    report = store_sessions(tmp_db, _batch())
    assert report.inserted == 4
    daily = read_spot_daily(tmp_db)
    assert [d["trade_date"] for d in daily] == ["2020-03-10", "2020-03-11"]
    first = daily[0]
    assert first["session_ms"] == BASE + 8 * 3600_000 + 30 * 60_000 + 4000
    assert first["price"] == 141.5
    assert first["location"] == "MUMBAI"
    assert daily[1]["location"] == "THANE"
    assert latest_spot_date(tmp_db) == "2020-03-11"
    assert len(read_sessions(tmp_db, "ALUMINIUM", "2020-03-10", "2020-03-10")) == 3


def test_restore_inserts_nothing_and_no_revisions(tmp_db):
    store_sessions(tmp_db, _batch())
    before = tmp_db.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0]
    report = store_sessions(tmp_db, _batch())
    assert report.inserted == 0
    assert report.revised == 0
    assert tmp_db.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0] == before


def test_empty_db_has_no_latest_date(tmp_db):
    assert latest_spot_date(tmp_db) is None
    assert read_spot_daily(tmp_db) == []


def test_date_range_filters(tmp_db):
    store_sessions(tmp_db, _batch())
    assert [d["trade_date"] for d in read_spot_daily(tmp_db, start="2020-03-11")] == ["2020-03-11"]
    assert [d["trade_date"] for d in read_spot_daily(tmp_db, end="2020-03-10")] == ["2020-03-10"]
