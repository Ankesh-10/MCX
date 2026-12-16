import threading
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from mcx_research import FRAMING_LINE
from mcx_research.db import connect, load_migrations, schema_version
from mcx_research.paths import EVENTS_SEED
from mcx_research.store.events import (
    EVENT_CATEGORIES,
    EventRow,
    ImportReport,
    import_events,
    list_events,
    validate_row,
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
    # Policy: the whole file is one unit. A good row next to a bad one is not stored.
    mixed = _write(
        tmp_path,
        "2020-01-01,rbi,Good row,https://example.org/1,\n"
        "2020-13-01,rbi,Bad month,https://example.org/2,\n",
        "mixed.csv",
    )
    mixed_report = import_events(conn, mixed)
    assert mixed_report.inserted == 0
    assert len(mixed_report.rejected) == 1
    assert list_events(conn) == []


def test_iso_week_date_is_a_line_rejection_not_a_crash(tmp_path, capsys):
    # WR-04 (phase 01 review): 2026-W01-1 is 10 characters and date.fromisoformat
    # accepts it, but the table CHECK refuses it and used to raise IntegrityError.
    conn = connect(tmp_path / "t.db")
    csv_path = _write(
        tmp_path,
        "2026-W01-1,rbi,Week date row,https://example.org/1,\n"
        "2020-01-01,rbi,Good row,https://example.org/2,\n",
    )
    report = import_events(conn, csv_path)
    assert report.inserted == 0
    assert len(report.rejected) == 1
    assert "line 2" in report.rejected[0][1] and "bad date" in report.rejected[0][1]
    assert list_events(conn) == []
    # validate_row shares the same shape check.
    reason = validate_row(
        EventRow(7, "2026-W01-1", "rbi", "t", "", ""), date(2026, 12, 1)
    )
    assert reason is not None and "bad date" in reason
    # The CLI reports it as a rejected line and returns 1 instead of a traceback.
    db = tmp_path / "cli.db"
    assert main(["--db", str(db), "import", "--csv", str(csv_path)]) == 1
    assert "bad date" in capsys.readouterr().out


def test_edited_seed_title_is_reported_as_possible_duplicate(tmp_path, capsys):
    # WR-05 (phase 01 review): the title is part of the identity, so editing it adds
    # a new event. The import says so, and still imports (it warns, never blocks).
    conn = connect(tmp_path / "t.db")
    first = _write(tmp_path, "2020-05-01,duty,Budget cut,https://example.org/1,\n", "a.csv")
    first_report = import_events(conn, first)
    assert first_report.inserted == 1 and first_report.possible_duplicates == []
    edited = _write(
        tmp_path, "2020-05-01,duty,Budget cut duty,https://example.org/9,\n", "b.csv"
    )
    report = import_events(conn, edited)
    assert report.inserted == 1 and report.rejected == []
    assert len(report.possible_duplicates) == 1
    note = report.possible_duplicates[0]
    assert "line 2" in note and "'Budget cut'" in note and "similar title" in note
    assert len(list_events(conn)) == 2
    # Same date and same source_url, but a clearly different title, is reported too.
    same_url = _write(
        tmp_path, "2020-05-01,duty,Wholly unrelated words,https://example.org/1,\n", "c.csv"
    )
    assert "same source_url" in import_events(conn, same_url).possible_duplicates[0]
    # A different date is never a duplicate, and neither are two similar rows that
    # arrive together in one fresh file (only older stored events count).
    other_day = _write(
        tmp_path, "2020-05-02,duty,Budget cut duty,https://example.org/5,\n", "d.csv"
    )
    assert import_events(conn, other_day).possible_duplicates == []
    fresh = connect(tmp_path / "fresh.db")
    assert import_events(fresh, _write(tmp_path, THREE_ROWS, "e.csv")).possible_duplicates == []
    # The CLI prints the warning and still exits 0.
    db = tmp_path / "cli.db"
    assert main(["--db", str(db), "import", "--csv", str(first)]) == 0
    capsys.readouterr()
    assert main(["--db", str(db), "import", "--csv", str(edited)]) == 0
    assert "possible duplicate:" in capsys.readouterr().out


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


TODAY = date(2026, 12, 12)


def _ev(**kw) -> EventRow:
    base = dict(
        line_no=2,
        date="2020-01-01",
        category="rbi",
        title="A title",
        source_url="https://example.org/x",
        notes="",
    )
    base.update(kw)
    return EventRow(**base)


def test_category_must_be_known(tmp_path):
    assert "global" not in EVENT_CATEGORIES
    assert validate_row(_ev(category="global"), TODAY) is not None
    assert validate_row(_ev(category="Budget "), TODAY) is None
    assert validate_row(_ev(category=""), TODAY) is None
    conn = connect(tmp_path / "t.db")
    csv_path = _write(tmp_path, "2020-02-01, Budget ,Budget day,https://example.org/b,\n")
    assert import_events(conn, csv_path, today_ist=TODAY).inserted == 1
    assert list_events(conn)[0]["category"] == "budget"


def test_date_bounds():
    assert validate_row(_ev(date="2016-01-01"), TODAY) is None
    assert "2016" in validate_row(_ev(date="2015-12-31"), TODAY)
    assert validate_row(_ev(date=TODAY.isoformat()), TODAY) is None
    assert validate_row(_ev(date=(TODAY + timedelta(days=1)).isoformat()), TODAY)


def test_date_bounds_use_ist_today(tmp_path):
    from datetime import datetime

    ist_today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    conn = connect(tmp_path / "t.db")
    ok = _write(tmp_path, f"{ist_today.isoformat()},rbi,Today event,https://example.org/t,\n")
    assert import_events(conn, ok).inserted == 1
    tomorrow = ist_today + timedelta(days=1)
    bad = _write(
        tmp_path, f"{tomorrow.isoformat()},rbi,Future event,https://example.org/f,\n", "bad.csv"
    )
    report = import_events(conn, bad)
    assert report.inserted == 0 and len(report.rejected) == 1


def test_length_bounds():
    assert validate_row(_ev(title="x" * 300), TODAY) is None
    assert validate_row(_ev(title="x" * 301), TODAY)
    assert validate_row(_ev(notes="n" * 2000), TODAY) is None
    assert validate_row(_ev(notes="n" * 2001), TODAY)
    long_url = "https://e.org/" + "u" * 1986
    assert len(long_url) == 2000
    assert validate_row(_ev(source_url=long_url), TODAY) is None
    assert validate_row(_ev(source_url=long_url + "u"), TODAY)
    assert validate_row(_ev(source_url="ftp://example.org/x"), TODAY)
    assert validate_row(_ev(source_url="example.org/x"), TODAY)
    assert validate_row(_ev(source_url=""), TODAY) is None
    assert validate_row(_ev(title=""), TODAY)


def test_blank_source_url_stored_as_null(tmp_path):
    conn = connect(tmp_path / "t.db")
    import_events(conn, _write(tmp_path, "2020-01-01,rbi,No url,,\n"), today_ist=TODAY)
    assert list_events(conn)[0]["source_url"] is None


def test_any_reject_writes_nothing(tmp_path, capsys):
    db = tmp_path / "t.db"
    csv_path = _write(
        tmp_path,
        "2020-01-01,rbi,Good one,https://example.org/1,\n"
        "2020-01-02,global,Bad category,https://example.org/2,\n"
        "2020-01-03,rbi,Another good,https://example.org/3,\n",
    )
    conn = connect(db)
    report = import_events(conn, csv_path)
    assert report.inserted == 0
    assert len(report.rejected) == 1
    assert "line 3" in report.rejected[0][1] and "category" in report.rejected[0][1]
    assert list_events(conn) == []
    conn.close()
    assert main(["--db", str(db), "import", "--csv", str(csv_path)]) == 1
    out = capsys.readouterr().out
    assert "rejected: line 3" in out
    assert "inserted 0," in out


def test_policy_d_conflict_reported_not_applied(tmp_path, capsys):
    db = tmp_path / "t.db"
    conn = connect(db)
    first = _write(tmp_path, "2020-03-27,rbi,Repo cut,https://example.org/a,first note\n")
    import_events(conn, first)
    edited = _write(
        tmp_path, "2020-03-27,rbi,Repo cut,https://example.org/a,edited note\n", "edited.csv"
    )
    report = import_events(conn, edited)
    assert report.conflicts == ["line 2: notes differs (stored kept)"]
    assert report.inserted == 0 and report.filled == 0 and report.unchanged == 0
    assert list_events(conn)[0]["notes"] == "first note"
    conn.close()
    assert main(["--db", str(db), "import", "--csv", str(edited)]) == 0
    out = capsys.readouterr().out
    assert "conflicts 1" in out
    assert "line 2: notes differs" in out


def test_policy_d_category_change_is_conflict(tmp_path):
    conn = connect(tmp_path / "t.db")
    import_events(conn, _write(tmp_path, "2020-03-27,rbi,Repo cut,https://example.org/a,\n"))
    other = _write(
        tmp_path, "2020-03-27,mcx,Repo cut,https://example.org/a,\n", "other.csv"
    )
    report = import_events(conn, other)
    assert len(report.conflicts) == 1 and "category" in report.conflicts[0]
    assert list_events(conn)[0]["category"] == "rbi"


def test_policy_d_fill_blank(tmp_path):
    conn = connect(tmp_path / "t.db")
    import_events(conn, _write(tmp_path, "2020-03-27,rbi,Repo cut,https://example.org/a,\n"))
    assert list_events(conn)[0]["notes"] is None
    filled = _write(
        tmp_path, "2020-03-27,rbi,Repo cut,https://example.org/a,now has a note\n", "f.csv"
    )
    report = import_events(conn, filled)
    assert report.filled == 1
    assert report.conflicts == [] and report.unchanged == 0
    assert list_events(conn)[0]["notes"] == "now has a note"


def test_blank_incoming_never_blanks_stored(tmp_path):
    conn = connect(tmp_path / "t.db")
    import_events(
        conn, _write(tmp_path, "2020-03-27,rbi,Repo cut,https://example.org/a,keep me\n")
    )
    blank = _write(tmp_path, "2020-03-27,,Repo cut,,\n", "blank.csv")
    report = import_events(conn, blank)
    assert report.unchanged == 1 and report.filled == 0 and report.conflicts == []
    stored = list_events(conn)[0]
    assert (stored["category"], stored["source_url"], stored["notes"]) == (
        "rbi",
        "https://example.org/a",
        "keep me",
    )


def test_reimport_identical_is_unchanged(tmp_path, capsys):
    db = tmp_path / "t.db"
    csv_path = _write(tmp_path, THREE_ROWS)
    assert main(["--db", str(db), "import", "--csv", str(csv_path)]) == 0
    capsys.readouterr()
    conn = connect(db)
    second = import_events(conn, csv_path)
    assert (second.inserted, second.unchanged, second.filled) == (0, 3, 0)
    assert second.conflicts == []
    conn.close()
    assert main(["--db", str(db), "import", "--csv", str(csv_path)]) == 0
    assert "inserted 0," in capsys.readouterr().out


def test_concurrent_imports(tmp_path):
    db = tmp_path / "t.db"
    csv_path = _write(tmp_path, THREE_ROWS)
    barrier = threading.Barrier(2)
    reports: list[ImportReport] = []
    errors: list[BaseException] = []

    def run():
        try:
            c = connect(db)
            try:
                barrier.wait(timeout=10)
                reports.append(import_events(c, csv_path))
            finally:
                c.close()
        except BaseException as exc:  # noqa: BLE001 - surfaced by the assert below
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert errors == []
    assert sorted(r.inserted for r in reports) == [0, 3]
    conn = connect(db)
    assert len(list_events(conn)) == 3


def test_duplicate_key_inside_one_file(tmp_path):
    conn = connect(tmp_path / "t.db")
    same = _write(
        tmp_path,
        "2020-05-01,rbi,RBI cuts repo rate,https://example.org/1,\n"
        "2020-05-01,rbi,\"rbi  cuts repo-rate!\",https://example.org/1,\n",
    )
    report = import_events(conn, same)
    assert (report.inserted, report.unchanged, report.conflicts) == (1, 1, [])
    differing = _write(
        tmp_path,
        "2020-06-01,rbi,Policy day,https://example.org/1,\n"
        "2020-06-01,rbi,Policy day,https://example.org/2,\n",
        "d.csv",
    )
    report2 = import_events(conn, differing)
    assert report2.inserted == 1
    assert len(report2.conflicts) == 1 and "line 3" in report2.conflicts[0]
