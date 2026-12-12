from mcx_research import FRAMING_LINE
from mcx_research.db import connect, load_migrations, schema_version
from mcx_research.paths import EVENTS_SEED
from mcx_research.store.events import (
    ImportReport,
    import_events,
    list_events,
)
from mcx_research.store.events_cli import main

HEADER = "date,category,title,source_url,notes\n"


def _write(tmp_path, body: str, name: str = "events.csv"):
    path = tmp_path / name
    path.write_text(HEADER + body, encoding="utf-8")
    return path


THREE_ROWS = (
    "2020-03-27,rbi,Fixture event A,https://example.org/a,\n"
    "2019-03-01,mcx,Fixture event B,https://example.org/b,\n"
    "2019-03-01,mcx,Fixture event C,https://example.org/c,\n"
)


def test_cli_import_then_list_end_to_end(tmp_path, capsys):
    db = tmp_path / "t.db"
    csv_path = _write(tmp_path, THREE_ROWS)
    assert main(["--db", str(db), "import", "--csv", str(csv_path)]) == 0
    capsys.readouterr()
    assert main(["--db", str(db), "list"]) == 0
    out = capsys.readouterr().out
    assert FRAMING_LINE in out
    assert out.index("Fixture event B") < out.index("Fixture event C")
    assert out.index("Fixture event C") < out.index("Fixture event A")
    assert "3 events" in out


def test_reimport_adds_zero_rows(tmp_path):
    conn = connect(tmp_path / "t.db")
    csv_path = _write(tmp_path, THREE_ROWS)
    first = import_events(conn, csv_path)
    before = [tuple(r) for r in list_events(conn)]
    second = import_events(conn, csv_path)
    after = [tuple(r) for r in list_events(conn)]
    assert first.inserted == 3
    assert second.inserted == 0
    assert second.unchanged == 3
    assert before == after


def test_header_only_and_single_row(tmp_path):
    conn = connect(tmp_path / "t.db")
    report = import_events(conn, _write(tmp_path, "", "empty.csv"))
    assert isinstance(report, ImportReport)
    assert report.inserted == 0
    assert list_events(conn) == []
    one = import_events(
        conn, _write(tmp_path, "2020-01-01,rbi,Only event,https://example.org/x,\n", "one.csv")
    )
    assert one.inserted == 1


def test_same_date_title_normalisation(tmp_path):
    conn = connect(tmp_path / "t.db")
    csv_path = _write(
        tmp_path,
        "2020-05-01,rbi,RBI cuts repo rate,https://example.org/1,\n"
        "2020-05-01,rbi,\"rbi  cuts repo-rate!\",https://example.org/2,\n",
    )
    assert import_events(conn, csv_path).inserted == 1
    other = _write(
        tmp_path, "2020-05-01,rbi,Different title,https://example.org/3,\n", "other.csv"
    )
    assert import_events(conn, other).inserted == 1
    assert len(list_events(conn)) == 2


def test_bad_rows_rejected_with_reason(tmp_path):
    conn = connect(tmp_path / "t.db")
    csv_path = _write(
        tmp_path,
        "2020-13-01,rbi,Bad month,https://example.org/1,\n"
        "2020-01-01,rbi,,https://example.org/2,\n",
    )
    report = import_events(conn, csv_path)
    assert report.inserted == 0
    assert len(report.rejected) == 2
    assert "line 2" in report.rejected[0][1] and "bad date" in report.rejected[0][1]
    assert "line 3" in report.rejected[1][1] and "empty title" in report.rejected[1][1]
    assert list_events(conn) == []


def test_seed_file_header():
    first = EVENTS_SEED.read_text(encoding="utf-8-sig").splitlines()[0]
    assert first == "date,category,title,source_url,notes"


def test_fresh_db_reaches_latest_migration(tmp_path):
    db = tmp_path / "t.db"
    conn = connect(db)
    latest = max(m.number for m in load_migrations())
    assert schema_version(conn) == latest
    tables = {
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert "events" in tables
    conn.close()
    again = connect(db)
    assert schema_version(again) == latest
    again.close()
