"""Success criterion 1: the environment installs cleanly and the launchers match the lock."""

import importlib
import importlib.metadata
import sqlite3
import sys
import tomllib

from mcx_research.paths import ROOT


def test_python_is_314():
    assert sys.version_info[:2] == (3, 14)


def test_core_imports():
    for name in ("pandas", "numpy", "sklearn", "mcxdata", "yfinance", "feedparser", "requests"):
        assert importlib.import_module(name) is not None


def test_mcx_data_pinned():
    assert importlib.metadata.version("mcx-data") == "1.2.0"


def test_sqlite_fts5_and_wal(tmp_path):
    assert sqlite3.sqlite_version_info >= (3, 35, 0)
    conn = sqlite3.connect(tmp_path / "smoke.db")
    try:
        mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        assert mode.lower() == "wal"
        conn.execute("CREATE VIRTUAL TABLE t USING fts5(a)")
    finally:
        conn.close()


def test_lock_and_python_version_committed():
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    packages = {p["name"]: p["version"] for p in lock["package"] if "version" in p}
    assert packages.get("mcx-data") == "1.2.0"
    assert (ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.14"
    # N2 = uv-required: there is no pip fallback lock file.
    assert not (ROOT / "requirements.lock.txt").exists()


def test_no_rejected_ui_dependency():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    names = [d.lower() for d in project["dependencies"]]
    assert not any(n.startswith(("streamlit", "plotly")) for n in names)
    assert project["requires-python"] == ">=3.12"


def test_launchers_use_locked_install():
    run = (ROOT / "run.bat").read_text(encoding="utf-8")
    assert "uv sync --frozen --python 3.14" in run
    assert "PYTHONUTF8=1" in run
    assert "events_cli" in run
    assert "streamlit" not in run.lower()
    update = (ROOT / "update.bat").read_text(encoding="utf-8")
    assert "PYTHONUTF8=1" in update
    assert "-X utf8" in update
