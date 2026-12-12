"""Migration runner: atomic, idempotent, race-safe, WAL, refuses newer schemas.

All tests use tmp_path databases and no network.
"""

import sqlite3
import threading

import pytest

from mcx_research.db import (
    Migration,
    connect,
    load_migrations,
    migrate,
    schema_version,
    split_statements,
)


def _master(conn):
    return [
        tuple(r)
        for r in conn.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
        )
    ]


def test_fresh_db_reaches_latest_version(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert schema_version(conn) == max(m.number for m in load_migrations())
    conn.close()


def test_second_connect_is_noop(tmp_path):
    db = tmp_path / "t.db"
    first = connect(db)
    version = schema_version(first)
    master = _master(first)
    first.close()
    second = connect(db)
    assert schema_version(second) == version
    assert _master(second) == master
    second.close()


def test_failed_migration_rolls_back(tmp_path):
    conn = sqlite3.connect(tmp_path / "raw.db", isolation_level=None)
    migrations = [
        Migration(1, "ok", ("CREATE TABLE a(x)",)),
        Migration(2, "bad", ("CREATE TABLE c(x)", "THIS IS NOT SQL")),
    ]
    with pytest.raises(sqlite3.OperationalError):
        migrate(conn, migrations)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
    tables = {
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert "a" in tables
    assert "c" not in tables
    conn.close()


def test_newer_schema_is_refused(tmp_path):
    db = tmp_path / "future.db"
    raw = sqlite3.connect(db)
    raw.execute("PRAGMA user_version = 999")
    raw.commit()
    raw.close()
    with pytest.raises(RuntimeError, match="newer than this code"):
        connect(db)
    # Nothing was written: the version is still 999 and no events table exists.
    check = sqlite3.connect(db)
    assert check.execute("PRAGMA user_version").fetchone()[0] == 999
    assert (
        check.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name = 'events'"
        ).fetchone()[0]
        == 0
    )
    check.close()


def test_split_statements_keeps_trigger_body():
    text = (
        "-- header comment\n"
        "CREATE TABLE t(x);\n"
        "\n"
        "CREATE TRIGGER trg BEFORE DELETE ON t\n"
        "BEGIN\n"
        "    SELECT RAISE(ABORT, 'a');\n"
        "    SELECT RAISE(ABORT, 'b');\n"
        "END;\n"
    )
    statements = split_statements(text)
    assert len(statements) == 2
    assert statements[1].startswith("CREATE TRIGGER")
    assert statements[1].rstrip().endswith("END;")


def test_migration_files_numbered():
    migrations = load_migrations()
    assert migrations
    assert [m.number for m in migrations] == list(range(1, len(migrations) + 1))
    for m in migrations:
        assert len(m.statements) >= 1, m.name


def test_racing_connects(tmp_path):
    db = tmp_path / "race.db"
    barrier = threading.Barrier(2)
    versions: list[int] = []
    errors: list[BaseException] = []

    def worker():
        try:
            barrier.wait(timeout=10)
            conn = connect(db)
            versions.append(schema_version(conn))
            conn.close()
        except BaseException as exc:  # collect, assert in the main thread
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert errors == []
    latest = max(m.number for m in load_migrations())
    assert versions == [latest, latest]


def test_wal_reader_not_blocked(tmp_path):
    db = tmp_path / "wal.db"
    writer = connect(db)
    reader = connect(db)
    assert reader.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
    writer.execute("BEGIN IMMEDIATE")
    writer.execute(
        "INSERT INTO events(event_key, date, title, recorded_at) "
        "VALUES ('k1', '2020-01-01', 'T', 'now')"
    )
    # Writer holds an open transaction; the reader must not block or error.
    assert reader.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
    writer.execute("COMMIT")
    assert reader.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
    writer.close()
    reader.close()


def test_connection_pragmas(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA recursive_triggers").fetchone()[0] == 1
    conn.close()
