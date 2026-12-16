"""Futures contract store, bhavcopy ledger, near-month view and raw gzip archive (offline)."""

import dataclasses
import gzip
import hashlib
import re
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from mcx_research.db import load_migrations
from mcx_research.loaders.mcx_bhavcopy import BhavSnapshot, parse_page
from mcx_research.pipeline.rawstore import save_gz
from mcx_research.store.futures import (
    latest_trade_date,
    near_month,
    record_unusable,
    stored_days,
    store_snapshot,
)

FIXTURE = Path(__file__).parent / "fixtures" / "mcx_bhavcopy" / "page_trimmed.html"
DAY = "2026-12-11"


@pytest.fixture(scope="module")
def snapshot() -> BhavSnapshot:
    return parse_page(FIXTURE.read_bytes(), today=date(2026, 12, 12))


def _store(conn, snap, **kwargs):
    kwargs.setdefault("raw_file", "mcx_bhavcopy/2026-12/bhavcopy_page_x.html.gz")
    kwargs.setdefault("raw_sha256", "a" * 64)
    return store_snapshot(conn, snap, **kwargs)


def _count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_store_fixture_snapshot(tmp_db, snapshot):
    report = _store(tmp_db, snapshot)
    assert report.inserted == 74
    assert _count(tmp_db, "mcx_futures_contracts") == 74
    ledger = tmp_db.execute("SELECT * FROM mcx_bhavcopy_days").fetchall()
    assert len(ledger) == 1
    row = ledger[0]
    assert row["trade_date"] == DAY
    assert row["status"] == "stored"
    assert row["source"] == "page"
    assert row["futcom_rows"] == 74
    assert row["raw_file"] == "mcx_bhavcopy/2026-12/bhavcopy_page_x.html.gz"
    assert row["raw_sha256"] == "a" * 64
    assert row["note"] is None


def test_restore_is_unchanged(tmp_db, snapshot):
    _store(tmp_db, snapshot)
    again = _store(tmp_db, snapshot)
    assert again.inserted == 0
    assert again.unchanged == 74
    assert again.revised == 0
    assert _count(tmp_db, "mcx_bhavcopy_days") == 1
    assert _count(tmp_db, "value_revisions") == 0


def test_changed_close_is_revised(tmp_db, snapshot):
    _store(tmp_db, snapshot)
    rows = [dict(r) for r in snapshot.rows]
    target = next(r for r in rows if r["symbol"] == "ALUMINIUM" and r["expiry_date"] == "2026-12-31")
    target["close"] = 298.5
    report = _store(tmp_db, dataclasses.replace(snapshot, rows=rows))
    assert report.revised == 1
    assert report.inserted == 0
    revisions = tmp_db.execute("SELECT * FROM value_revisions").fetchall()
    assert len(revisions) == 1
    assert revisions[0]["table_name"] == "mcx_futures_contracts"
    assert revisions[0]["column_name"] == "close"
    assert revisions[0]["old_value"] == "297.9" or float(revisions[0]["old_value"]) == 297.9
    assert float(revisions[0]["new_value"]) == 298.5
    stored = near_month(tmp_db, "ALUMINIUM")[0]
    assert stored["close"] == 298.5


def test_first_fetched_at_is_not_revised(tmp_db, snapshot):
    _store(tmp_db, snapshot)
    before = tmp_db.execute(
        "SELECT first_fetched_at FROM mcx_futures_contracts ORDER BY symbol, expiry_date LIMIT 1"
    ).fetchone()[0]
    _store(tmp_db, snapshot)
    after = tmp_db.execute(
        "SELECT first_fetched_at FROM mcx_futures_contracts ORDER BY symbol, expiry_date LIMIT 1"
    ).fetchone()[0]
    assert before == after


def test_near_month_aluminium(tmp_db, snapshot):
    _store(tmp_db, snapshot)
    rows = near_month(tmp_db, "ALUMINIUM")
    assert len(rows) == 1
    row = rows[0]
    assert row["trade_date"] == DAY
    assert row["expiry_date"] == "2026-12-31"
    assert row["close"] == 297.9
    assert row["open_interest"] == 4199
    assert row["volume"] == 1392
    mini = near_month(tmp_db, "ALUMINI")
    assert len(mini) == 1
    assert mini[0]["close"] == 299.5
    assert mini[0]["open_interest"] == 1984
    assert near_month(tmp_db, "ALUMINIUM", start="2026-12-12") == []
    assert len(near_month(tmp_db, "ALUMINIUM", start=DAY, end=DAY)) == 1
    assert near_month(tmp_db, "ALUMIN") == []  # exact match only


def test_near_month_skips_zero_volume_near(tmp_db, snapshot):
    _store(tmp_db, snapshot)
    lead = near_month(tmp_db, "LEAD")
    assert [r["expiry_date"] for r in lead] == ["2026-12-31"]
    assert all(r["expiry_date"] != "2027-01-29" for r in lead)

    # Synthetic: the nearest ALUMINIUM contract did not trade, so the next expiry is shown.
    rows = [dict(r) for r in snapshot.rows]
    near = next(r for r in rows if r["symbol"] == "ALUMINIUM" and r["expiry_date"] == "2026-12-31")
    near.update(volume=0, traded=0)
    conn2 = sqlite3.connect(":memory:", isolation_level=None)
    conn2.row_factory = sqlite3.Row
    for migration in load_migrations():
        for statement in migration.statements:
            conn2.execute(statement)
    _store(conn2, dataclasses.replace(snapshot, rows=rows))
    rolled = near_month(conn2, "ALUMINIUM")
    assert len(rolled) == 1
    assert rolled[0]["expiry_date"] == "2027-01-29"
    assert rolled[0]["close"] == 296.15
    conn2.close()


def test_near_month_ignores_expired_contracts(tmp_db, snapshot):
    rows = [dict(r) for r in snapshot.rows]
    expired = next(r for r in rows if r["symbol"] == "ALUMINIUM" and r["expiry_date"] == "2026-12-31")
    expired["expiry_date"] = "2026-12-10"  # before the trade date 2026-12-11
    _store(tmp_db, dataclasses.replace(snapshot, rows=rows))
    assert near_month(tmp_db, "ALUMINIUM")[0]["expiry_date"] == "2027-01-29"


def _ledger_insert(conn, day, status, note=None):
    conn.execute(
        "INSERT INTO mcx_bhavcopy_days (trade_date, status, source, note) VALUES (?, ?, 'past_date', ?)",
        (day, status, note),
    )


def test_ledger_upgrades_non_stored_row(tmp_db, snapshot):
    _ledger_insert(tmp_db, DAY, "no_data")
    _store(tmp_db, snapshot)
    row = tmp_db.execute("SELECT * FROM mcx_bhavcopy_days WHERE trade_date = ?", (DAY,)).fetchone()
    assert row["status"] == "stored"
    assert row["source"] == "page"
    assert row["futcom_rows"] == 74
    assert row["note"].startswith("was no_data")
    note = row["note"]
    _store(tmp_db, snapshot, raw_file="other.gz", raw_sha256="b" * 64)
    again = tmp_db.execute("SELECT * FROM mcx_bhavcopy_days WHERE trade_date = ?", (DAY,)).fetchone()
    assert again["status"] == "stored"
    assert again["note"] == note
    assert again["raw_sha256"] == "a" * 64  # a stored row is never changed by a ledger write


def test_ledger_upgrades_unusable_row_keeps_reason(tmp_db, snapshot):
    _ledger_insert(tmp_db, DAY, "unusable", "date_mismatch")
    _store(tmp_db, snapshot)
    row = tmp_db.execute("SELECT note, status FROM mcx_bhavcopy_days WHERE trade_date = ?", (DAY,)).fetchone()
    assert row["status"] == "stored"
    assert row["note"] == "was unusable: date_mismatch"


def test_ledger_status_values(tmp_db):
    _ledger_insert(tmp_db, "2026-12-01", "unusable", "date_mismatch")
    with pytest.raises(sqlite3.IntegrityError):
        _ledger_insert(tmp_db, "2026-12-02", "other")
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute(
            "INSERT INTO mcx_bhavcopy_days (trade_date, status, source) VALUES ('2026-12-03', 'stored', 'cache')"
        )


def test_delete_guards_futures(tmp_db, snapshot):
    _store(tmp_db, snapshot)
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        tmp_db.execute("DELETE FROM mcx_futures_contracts")
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        tmp_db.execute("DELETE FROM mcx_bhavcopy_days")
    assert _count(tmp_db, "mcx_futures_contracts") == 74


def test_latest_and_stored_days(tmp_db, snapshot):
    assert latest_trade_date(tmp_db) is None
    _store(tmp_db, snapshot)
    assert latest_trade_date(tmp_db) == DAY
    assert latest_trade_date(tmp_db, source="page") == DAY
    assert latest_trade_date(tmp_db, source="manual_csv") is None
    assert stored_days(tmp_db, since="2026-12-01") == {DAY}
    assert stored_days(tmp_db, since="2026-12-12") == set()


def test_latest_ignores_non_stored_rows(tmp_db, snapshot):
    _store(tmp_db, snapshot)
    _ledger_insert(tmp_db, "2026-12-14", "no_data")
    _ledger_insert(tmp_db, "2026-12-15", "unusable", "date_mismatch")
    assert latest_trade_date(tmp_db) == DAY
    assert stored_days(tmp_db, since="2026-12-01") == {DAY, "2026-12-14", "2026-12-15"}
    assert stored_days(tmp_db, since="2026-12-01", statuses={"no_data"}) == {"2026-12-14"}


def test_save_gz_atomic_and_named_safely(tmp_path):
    fixed = datetime(2026, 12, 12, 11, 47, 53, tzinfo=timezone.utc)
    rel, digest = save_gz(b"abc", root=tmp_path, now=fixed)
    assert re.fullmatch(r"mcx_bhavcopy/2026-12/bhavcopy_page_20261212T114753_[0-9a-f]{6}\.html\.gz", rel)
    path = tmp_path / rel
    assert path.is_file()
    assert gzip.decompress(path.read_bytes()) == b"abc"
    assert digest == hashlib.sha256(path.read_bytes()).hexdigest()
    assert not list(tmp_path.rglob("*.tmp"))
    rel2, _ = save_gz(b"abc", root=tmp_path, now=fixed)
    assert rel2 != rel


def test_save_gz_default_root_is_the_redirected_raw_dir():
    # conftest redirects paths.RAW_DIR (and function defaults) into a temp folder for each test.
    from mcx_research import paths

    rel, _ = save_gz(b"x")
    assert (paths.RAW_DIR / rel).is_file()


def test_migration_005_header():
    text = next(m for m in load_migrations() if m.number == 5)
    assert text.name == "005_mcx_futures.sql"
    source = (
        Path(__file__).parents[1] / "src" / "mcx_research" / "store" / "migrations" / "005_mcx_futures.sql"
    ).read_text(encoding="utf-8")
    header = "\n".join(line for line in source.splitlines() if line.startswith("--"))
    assert "never edited" in header
    assert "Additive statements only" in header
    assert "D-10" in header


def _ledger(conn, day="2026-12-11"):
    return conn.execute(
        "SELECT status, raw_file, raw_sha256, note FROM mcx_bhavcopy_days WHERE trade_date = ?", (day,)
    ).fetchone()


def test_retried_unusable_date_keeps_its_first_raw_file(tmp_db):
    """02-REVIEW IN-R4: a repeat failure never drops the reference to the earlier raw file."""
    record_unusable(tmp_db, DAY, reason="too_few_rows", raw_file="first.gz", raw_sha256="1" * 64,
                    attempted_on="2026-12-15")
    record_unusable(tmp_db, DAY, reason="bad_value", raw_file="second.gz", raw_sha256="2" * 64,
                    attempted_on="2026-12-18")
    record_unusable(tmp_db, DAY, reason="bad_value", raw_file="third.gz", raw_sha256="3" * 64,
                    attempted_on="2026-12-21")
    # the same file again is not listed twice
    record_unusable(tmp_db, DAY, reason="bad_value", raw_file="third.gz", raw_sha256="3" * 64,
                    attempted_on="2026-12-24")
    row = _ledger(tmp_db)
    assert (row["raw_file"], row["raw_sha256"]) == ("first.gz", "1" * 64)
    assert row["note"] == "bad_value; later raw files: second.gz, third.gz; attempts=4; last=2026-12-24"


def test_retried_unusable_date_fills_a_missing_raw_file(tmp_db):
    """No file on the first attempt: the first later file becomes the ledger's raw file."""
    record_unusable(tmp_db, DAY, reason="http_404", raw_file=None, raw_sha256=None, attempted_on="2026-12-15")
    record_unusable(tmp_db, DAY, reason="too_few_rows", raw_file="second.gz", raw_sha256="2" * 64,
                    attempted_on="2026-12-18")
    row = _ledger(tmp_db)
    assert (row["raw_file"], row["raw_sha256"]) == ("second.gz", "2" * 64)
    assert row["note"] == "too_few_rows; attempts=2; last=2026-12-18"
    # a retry with no file at all keeps what is stored
    record_unusable(tmp_db, DAY, reason="http_404", raw_file=None, raw_sha256=None, attempted_on="2026-12-21")
    row = _ledger(tmp_db)
    assert (row["raw_file"], row["raw_sha256"]) == ("second.gz", "2" * 64)
    assert row["note"] == "http_404; attempts=3; last=2026-12-21"
