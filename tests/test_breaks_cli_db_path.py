"""breaks_cli must refuse a --db path that does not exist (WR-05)."""

from mcx_research.db import connect
from mcx_research.store import breaks_cli


def test_missing_db_is_refused_and_not_created(tmp_path, capsys):
    missing = tmp_path / "typo.db"
    rc = breaks_cli.main(["--db", str(missing), "list-flags"])
    assert rc != 0
    assert not missing.exists()
    assert "database not found" in capsys.readouterr().err


def test_missing_db_refused_for_confirm(tmp_path, capsys):
    missing = tmp_path / "typo.db"
    rc = breaks_cli.main(["--db", str(missing), "confirm", "x", "2024-01-02", "--reason", "r"])
    assert rc != 0
    assert not missing.exists()


def test_existing_db_still_works(tmp_path, capsys):
    db = tmp_path / "ok.db"
    connect(db).close()
    rc = breaks_cli.main(["--db", str(db), "list-flags"])
    assert rc == 0
    assert "0 open flags" in capsys.readouterr().out
