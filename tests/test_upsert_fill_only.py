"""Fill-only upsert: blanks never overwrite, changed real values follow policy rec."""

import datetime
import json
import sqlite3

import numpy as np
import pandas as pd
import pytest

from mcx_research.db import connect
from mcx_research.store import upsert
from mcx_research.store.upsert import (
    REVISION_POLICY,
    UpsertReport,
    clean_value,
    is_blank,
    upsert_rows,
)

KEYS = ("series", "date")
VALUES = ("close", "volume")


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    # Phase 1 has no price table (Phase 2 adds real ones by migration), so the
    # test brings its own series-shaped table.
    c.execute(
        "CREATE TABLE test_series (series TEXT NOT NULL, date TEXT NOT NULL, "
        "close REAL, volume REAL, PRIMARY KEY (series, date))"
    )
    yield c
    c.close()


def _row(conn, series="AL", date="2026-01-02"):
    found = conn.execute(
        "SELECT * FROM test_series WHERE series=? AND date=?", (series, date)
    ).fetchone()
    return None if found is None else dict(found)


def _up(conn, rows, run_id=None):
    return upsert_rows(conn, "test_series", KEYS, VALUES, rows, run_id=run_id)


def _base(**extra):
    row = {"series": "AL", "date": "2026-01-02", "close": 305.0, "volume": 10.0}
    row.update(extra)
    return row


def test_policy_constant_is_rec():
    assert REVISION_POLICY == "rec"
    assert isinstance(UpsertReport().summary_line(), str)


@pytest.mark.parametrize("blank", [None, "", "   ", float("nan"), pd.NA])
def test_blank_values_never_overwrite(conn, blank):
    _up(conn, [_base()])
    before = _row(conn)
    report = _up(conn, [_base(close=blank, volume=blank)])
    assert _row(conn) == before
    assert report.skipped_blank == 2
    assert report.revised == 0
    assert report.filled == 0
    assert conn.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0] == 0


def test_fill_null_with_real_value(conn):
    _up(conn, [_base(close=None)])
    assert _row(conn)["close"] is None
    report = _up(conn, [_base(close=301.5)])
    assert _row(conn)["close"] == 301.5
    assert report.filled == 1
    assert report.inserted == 0


def test_new_key_inserts_and_is_idempotent(conn):
    first = _up(conn, [_base()])
    assert first.inserted == 1
    second = _up(conn, [_base()])
    assert second.unchanged == 1
    assert second.inserted == 0
    assert conn.execute("SELECT COUNT(*) FROM test_series").fetchone()[0] == 1


def test_exact_equality_no_tolerance(conn):
    _up(conn, [_base(close=305.0)])
    same = _up(conn, [_base(close=305.0)])
    assert same.unchanged == 1 and same.revised == 0
    diff = _up(conn, [_base(close=305.01)])
    assert diff.revised == 1
    assert _row(conn)["close"] == 305.01


def test_changed_real_value_replaced_with_revision_row(conn):
    _up(conn, [_base(close=305.0)])
    report = _up(conn, [_base(close=306.5)], run_id="run-7")
    assert report.revised == 1
    assert report.kept == 0
    assert _row(conn)["close"] == 306.5
    rows = conn.execute("SELECT * FROM value_revisions").fetchall()
    assert len(rows) == 1
    rev = dict(rows[0])
    assert rev["table_name"] == "test_series"
    assert json.loads(rev["row_key"]) == ["AL", "2026-01-02"]
    assert rev["column_name"] == "close"
    assert rev["old_value"] == 305.0
    assert rev["new_value"] == 306.5
    assert rev["run_id"] == "run-7"
    assert datetime.datetime.fromisoformat(rev["changed_at"]).tzinfo is not None


def test_revision_chain_keeps_every_value(conn):
    _up(conn, [_base(close=1.0)])
    _up(conn, [_base(close=2.0)])
    _up(conn, [_base(close=3.0)])
    pairs = [
        (r["old_value"], r["new_value"])
        for r in conn.execute("SELECT * FROM value_revisions ORDER BY revision_id")
    ]
    assert pairs == [(1.0, 2.0), (2.0, 3.0)]


def test_clean_value_rules():
    assert clean_value(float("nan")) is None
    out = clean_value(np.float64(2.5))
    assert out == 2.5 and type(out) is float
    out_int = clean_value(np.int64(3))
    assert out_int == 3 and type(out_int) is int
    assert clean_value(" x ") == "x"
    assert clean_value(None) is None
    assert clean_value(pd.NA) is None
    assert clean_value(pd.NaT) is None
    assert clean_value("   ") is None
    assert clean_value(7) == 7
    with pytest.raises(TypeError):
        clean_value(datetime.datetime(2026, 1, 1))
    with pytest.raises(TypeError):
        clean_value(datetime.date(2026, 1, 1))
    with pytest.raises(TypeError):
        clean_value(pd.Timestamp("2026-01-01"))


def test_is_blank():
    for blank in (None, "", "  ", float("nan"), np.float64("nan"), pd.NA, pd.NaT):
        assert is_blank(blank), blank
    for real in (0, 0.0, "x", False, 1.5):
        assert not is_blank(real), real


@pytest.mark.parametrize(
    "table, keys, values",
    [
        ("test series", KEYS, VALUES),
        ("test_series; DROP", KEYS, VALUES),
        ('test_series"', KEYS, VALUES),
        ("test_series", ("series", "da te"), VALUES),
        ("test_series", KEYS, ("close;",)),
        ("test_series", KEYS, ("clo'se",)),
        ("test_series", KEYS, ("no_such_column",)),
        ("no_such_table", KEYS, VALUES),
        ("test_series", ("nokey",), VALUES),
        ("Test_Series", KEYS, VALUES),
    ],
)
def test_bad_identifiers_rejected(conn, table, keys, values):
    with pytest.raises(ValueError):
        upsert_rows(conn, table, keys, values, [_base()])
    assert conn.execute("SELECT COUNT(*) FROM test_series").fetchone()[0] == 0
    assert not conn.in_transaction


def test_upsert_is_one_transaction(conn):
    rows = [_base(), _base(series=None, date="2026-01-03")]
    with pytest.raises(ValueError):
        _up(conn, rows)
    assert conn.execute("SELECT COUNT(*) FROM test_series").fetchone()[0] == 0
    assert not conn.in_transaction


def test_transaction_rolls_back_revisions_too(conn):
    _up(conn, [_base(close=1.0)])
    rows = [_base(close=2.0), _base(series="", date="2026-01-03")]
    with pytest.raises(ValueError):
        _up(conn, rows)
    assert _row(conn)["close"] == 1.0
    assert conn.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0] == 0


def test_datetime_value_raises_and_stores_nothing(conn):
    with pytest.raises(TypeError):
        _up(conn, [_base(close=datetime.datetime(2026, 1, 1))])
    assert conn.execute("SELECT COUNT(*) FROM test_series").fetchone()[0] == 0


def test_nan_never_reaches_sqlite(conn):
    _up(conn, [_base(close=float("nan"), volume=np.float64("nan"))])
    stored = _row(conn)
    assert stored["close"] is None and stored["volume"] is None


def test_numpy_values_are_stored_as_python_numbers(conn):
    _up(conn, [_base(close=np.float64(1.25), volume=np.int64(9))])
    typeof = conn.execute(
        "SELECT typeof(close), typeof(volume) FROM test_series"
    ).fetchone()
    assert tuple(typeof) == ("real", "real")


def test_revision_trail_append_only(conn):
    _up(conn, [_base(close=1.0)])
    _up(conn, [_base(close=2.0)])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM value_revisions")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE value_revisions SET new_value = 99")
    assert conn.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0] == 1


def test_duplicate_key_in_batch_raises(conn):
    with pytest.raises(ValueError) as caught:
        _up(conn, [_base(close=1.0), _base(close=2.0)])
    assert "duplicate key" in str(caught.value)
    assert "test_series" in str(caught.value)
    assert conn.execute("SELECT COUNT(*) FROM test_series").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0] == 0
    assert not conn.in_transaction


def test_duplicate_key_after_cleaning_raises(conn):
    with pytest.raises(ValueError, match="duplicate key"):
        _up(conn, [_base(), _base(series="  AL  ")])
    assert conn.execute("SELECT COUNT(*) FROM test_series").fetchone()[0] == 0
    with pytest.raises(ValueError, match="duplicate key"):
        _up(conn, [_base(series=np.str_("AL")), _base()])
    assert conn.execute("SELECT COUNT(*) FROM test_series").fetchone()[0] == 0


def test_duplicate_key_with_stored_row_changes_nothing(conn):
    _up(conn, [_base(close=305.0)])
    with pytest.raises(ValueError, match="duplicate key"):
        _up(conn, [_base(close=306.0), _base(close=307.0)])
    assert _row(conn)["close"] == 305.0
    assert conn.execute("SELECT COUNT(*) FROM value_revisions").fetchone()[0] == 0
    assert not conn.in_transaction


def test_duplicate_key_in_generator_batch_raises(conn):
    with pytest.raises(ValueError, match="duplicate key"):
        _up(conn, (_base(close=c) for c in (1.0, 2.0)))
    assert conn.execute("SELECT COUNT(*) FROM test_series").fetchone()[0] == 0


def test_distinct_keys_still_upsert(conn):
    report = _up(conn, [_base(), _base(date="2026-01-03")])
    assert report.inserted == 2
    assert report.revised == 0
    assert conn.execute("SELECT COUNT(*) FROM test_series").fetchone()[0] == 2


def test_module_exports_only_chosen_policy():
    assert not hasattr(upsert, "POLICIES")
