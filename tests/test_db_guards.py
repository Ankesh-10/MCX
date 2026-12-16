"""Guard triggers (migration 002): the database itself refuses deleting events,
blanking stored values, rewriting identity, and replace-style writes.

The destructive statements below live only in this test file on purpose; the
static scan in test_no_destructive_sql.py reads src/ only (D-04, T-01-10).
"""

import sqlite3

import pytest

from mcx_research.db import connect, load_migrations, schema_version
from mcx_research.store.events import import_events, list_events

HEADER = "date,category,title,source_url,notes\n"

ROW = "2020-03-27,rbi,Fixture event A,https://example.org/a,Original note\n"


def _seeded(tmp_path):
    conn = connect(tmp_path / "t.db")
    csv_path = tmp_path / "events.csv"
    csv_path.write_text(HEADER + ROW, encoding="utf-8")
    assert import_events(conn, csv_path).inserted == 1
    return conn


def _all_rows(conn):
    return [tuple(r) for r in conn.execute("SELECT * FROM events ORDER BY event_id")]


def test_connect_sets_recursive_triggers(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert conn.execute("PRAGMA recursive_triggers").fetchone()[0] == 1


def test_guard_migration_is_applied(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert max(m.number for m in load_migrations()) >= 2
    assert schema_version(conn) >= 2
    triggers = {
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")
    }
    assert {"events_no_delete", "events_no_blank", "events_identity_fixed"} <= triggers


def test_delete_is_refused(tmp_path):
    conn = _seeded(tmp_path)
    before = _all_rows(conn)
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        conn.execute("DELETE FROM events")
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        conn.execute("DELETE FROM events WHERE event_id = 1")
    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
    assert _all_rows(conn) == before


@pytest.mark.parametrize("column", ["category", "source_url", "notes"])
@pytest.mark.parametrize("blank", [None, ""])
def test_blanking_is_refused(tmp_path, column, blank):
    conn = _seeded(tmp_path)
    before = _all_rows(conn)
    with pytest.raises(sqlite3.IntegrityError, match="never blanked"):
        conn.execute(f"UPDATE events SET {column} = ? WHERE event_id = 1", (blank,))
    assert _all_rows(conn) == before


@pytest.mark.parametrize("column", ["category", "source_url", "notes"])
@pytest.mark.parametrize("blank", [" ", "\t", "  \t\r\n "])
def test_whitespace_blanking_is_refused(tmp_path, column, blank):
    # WR-08 (phase 01 review): migration 007 closes the gap where 002 accepted ' '.
    conn = _seeded(tmp_path)
    before = _all_rows(conn)
    with pytest.raises(sqlite3.IntegrityError, match="never blanked"):
        conn.execute(f"UPDATE events SET {column} = ? WHERE event_id = 1", (blank,))
    assert _all_rows(conn) == before


def test_trim_guard_migration_is_applied(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert max(m.number for m in load_migrations()) >= 7
    names = {
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")
    }
    assert "events_no_blank_trim" in names


def test_stored_whitespace_counts_as_blank_and_can_be_filled(tmp_path):
    conn = _seeded(tmp_path)
    # A whitespace-only value already in the table (written before 007 existed, or
    # by an INSERT) is blank, so it may still be filled with a real value.
    conn.execute(
        "INSERT INTO events(event_key, date, category, title, source_url, notes, "
        "origin, recorded_at) VALUES ('k', '2020-04-01', ' ', 'Ws event', '\t', ' ', "
        "'seed', '2020-04-01T00:00:00+00:00')"
    )
    row_id = conn.execute("SELECT event_id FROM events WHERE event_key = 'k'").fetchone()[0]
    conn.execute("UPDATE events SET notes = ? WHERE event_id = ?", ("filled", row_id))
    conn.execute("UPDATE events SET category = 'rbi' WHERE event_id = ?", (row_id,))
    assert conn.execute(
        "SELECT notes FROM events WHERE event_id = ?", (row_id,)
    ).fetchone()[0] == "filled"


@pytest.mark.parametrize("column", ["date", "title"])
def test_identity_rewrite_refused(tmp_path, column):
    conn = _seeded(tmp_path)
    before = _all_rows(conn)
    new_value = "2021-01-01" if column == "date" else "A different title"
    with pytest.raises(sqlite3.IntegrityError, match="identity"):
        conn.execute(f"UPDATE events SET {column} = ? WHERE event_id = 1", (new_value,))
    assert _all_rows(conn) == before


def test_replace_write_refused(tmp_path):
    conn = _seeded(tmp_path)
    before = _all_rows(conn)
    key = before[0][1]
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT OR REPLACE INTO events(event_key, date, category, title, "
            "source_url, notes, origin, recorded_at) VALUES (?,?,?,?,?,?,?,?)",
            (key, "2020-03-27", None, "Fixture event A", None, None, "seed", "x"),
        )
    assert _all_rows(conn) == before


def test_filling_a_blank_is_allowed(tmp_path):
    conn = connect(tmp_path / "t.db")
    csv_path = tmp_path / "events.csv"
    csv_path.write_text(
        HEADER + "2020-03-27,rbi,Fixture event A,https://example.org/a,\n",
        encoding="utf-8",
    )
    import_events(conn, csv_path)
    assert conn.execute("SELECT notes FROM events").fetchone()[0] is None
    conn.execute("UPDATE events SET notes = ? WHERE event_id = 1", ("filled",))
    assert conn.execute("SELECT notes FROM events").fetchone()[0] == "filled"
    # Replacing a non-blank value with another non-blank value is not blanking.
    conn.execute("UPDATE events SET notes = ? WHERE event_id = 1", ("refined",))
    assert conn.execute("SELECT notes FROM events").fetchone()[0] == "refined"


def test_reimport_with_blanks_leaves_row_identical(tmp_path):
    conn = _seeded(tmp_path)
    before = _all_rows(conn)
    blank_csv = tmp_path / "blank.csv"
    blank_csv.write_text(HEADER + "2020-03-27,,Fixture event A,,\n", encoding="utf-8")
    report = import_events(conn, blank_csv)
    assert report.inserted == 0
    assert _all_rows(conn) == before
    assert len(list_events(conn)) == 1
