"""Proof that the shared fixtures in conftest.py block the network and redirect live paths."""

import socket
import threading
from pathlib import Path

import pytest

from mcx_research import db as db_module
from mcx_research import paths
from mcx_research.db import load_migrations
from mcx_research.store import events_cli

REAL_ROOT = Path(__file__).resolve().parents[1]


def test_outbound_connect_is_refused():
    with pytest.raises(RuntimeError, match="network access in tests"):
        socket.create_connection(("192.0.2.1", 443), timeout=1)


def test_socket_connect_is_refused():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(RuntimeError, match="network access in tests"):
            sock.connect(("192.0.2.1", 443))
        with pytest.raises(RuntimeError, match="network access in tests"):
            sock.connect_ex(("192.0.2.1", 443))
    finally:
        sock.close()


def test_dns_lookup_is_refused():
    with pytest.raises(RuntimeError, match="network access in tests"):
        socket.getaddrinfo("news.google.com", 443)


def test_loopback_is_allowed():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    accepted = []
    thread = threading.Thread(target=lambda: accepted.append(server.accept()[0]))
    thread.start()
    try:
        client = socket.create_connection(("127.0.0.1", port), timeout=5)
        client.close()
        thread.join(timeout=5)
        assert len(accepted) == 1
    finally:
        for sock in accepted:
            sock.close()
        server.close()


def test_tmp_db_is_migrated_and_isolated(tmp_db, tmp_path):
    highest = max(m.number for m in load_migrations())
    assert tmp_db.execute("PRAGMA user_version").fetchone()[0] == highest
    file = Path(tmp_db.execute("PRAGMA database_list").fetchone()["file"]).resolve()
    assert tmp_path.resolve() in file.parents
    assert REAL_ROOT / "data" not in file.parents


def test_live_paths_are_redirected(tmp_path_factory):
    root = tmp_path_factory.getbasetemp().resolve()
    for path in (paths.DB_PATH, paths.DATA_DIR, paths.LOGS_DIR):
        assert root in path.resolve().parents, path
    assert paths.EVENTS_SEED == REAL_ROOT / "data" / "events_seed.csv"
    assert events_cli.DB_PATH == paths.DB_PATH
    assert db_module.DB_PATH == paths.DB_PATH
    assert paths.DATA_DIR.is_dir() and paths.LOGS_DIR.is_dir()

    # The production default of the database opener points into tmp_path too.
    open_default = db_module.connect
    conn = open_default()
    try:
        file = Path(conn.execute("PRAGMA database_list").fetchone()["file"]).resolve()
    finally:
        conn.close()
    assert root in file.parents
    assert file == paths.DB_PATH.resolve()


def test_new_live_paths_are_redirected_too(tmp_path_factory):
    root = tmp_path_factory.getbasetemp().resolve()
    for name in ("RATE_STATE", "LEGACY_RATE_STATE", "UPDATE_LOCK", "RAW_BHAVCOPY_DIR"):
        assert root in getattr(paths, name).resolve().parents, name
