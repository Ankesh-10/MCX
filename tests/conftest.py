"""Shared test fixtures. Enforces the Phase 2 rules for every test:

- tests never touch the network (autouse ``_block_network``);
- tests never touch the live data/ and logs/ folders or the live database
  (autouse ``_redirect_live_paths`` plus the session guard ``_live_db_untouched``);
- later plans get a freshly migrated database from one fixture (``tmp_db``).

Research tool for personal use, not investment advice.
"""

import inspect
import ipaddress
import os
import re
import socket
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from mcx_research import db as _db_module
from mcx_research import paths as _paths

_NETWORK_MESSAGE = "network access in tests is blocked"

# Live locations as they were when the test run started: every Path attribute of
# mcx_research.paths that is DATA_DIR, LOGS_DIR or inside them. EVENTS_SEED is a
# tracked, read-only seed file that tests read, so it stays where it is.
_LIVE_DATA_DIR = _paths.DATA_DIR
_LIVE_LOGS_DIR = _paths.LOGS_DIR
_LIVE_ROOT = _paths.ROOT
_LIVE_DB = _paths.DB_PATH


def _is_live(value: object) -> bool:
    if not isinstance(value, Path):
        return False
    for base in (_LIVE_DATA_DIR, _LIVE_LOGS_DIR):
        if value == base or base in value.parents:
            return True
    return False


_LIVE: dict[str, Path] = {
    name: value
    for name, value in vars(_paths).items()
    if name.isupper() and name != "EVENTS_SEED" and _is_live(value)
}


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "allow_network: let one test make real network connections "
        "(no test in Phase 2 uses it)",
    )


# --------------------------------------------------------------------------- #
# Network blocker
# --------------------------------------------------------------------------- #

_REAL_CONNECT = socket.socket.connect
_REAL_CONNECT_EX = socket.socket.connect_ex
_REAL_CREATE_CONNECTION = socket.create_connection
_REAL_GETADDRINFO = socket.getaddrinfo


def _host_is_loopback(host: object) -> bool:
    if host is None:
        return True  # bind-style lookups carry no host
    if isinstance(host, bytes):
        host = host.decode("ascii", errors="replace")
    if not isinstance(host, str):
        return False
    if host == "" or host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def _address_host(address: object) -> object:
    if isinstance(address, tuple) and address:
        return address[0]
    if isinstance(address, str | bytes):
        return None  # a local (unix socket) path, not a network host
    return address


def _refuse(target: object) -> None:
    raise RuntimeError(f"{_NETWORK_MESSAGE}: {target!r}")


@pytest.fixture(autouse=True)
def _block_network(monkeypatch, request):
    """Refuse every non-loopback connection and DNS lookup unless marked allow_network."""
    if request.node.get_closest_marker("allow_network") is not None:
        yield
        return

    def connect(self, address, *args, **kwargs):
        if not _host_is_loopback(_address_host(address)):
            _refuse(address)
        return _REAL_CONNECT(self, address, *args, **kwargs)

    def connect_ex(self, address, *args, **kwargs):
        if not _host_is_loopback(_address_host(address)):
            _refuse(address)
        return _REAL_CONNECT_EX(self, address, *args, **kwargs)

    def create_connection(address, *args, **kwargs):
        if not _host_is_loopback(_address_host(address)):
            _refuse(address)
        return _REAL_CREATE_CONNECTION(address, *args, **kwargs)

    def getaddrinfo(host, *args, **kwargs):
        if not _host_is_loopback(host):
            _refuse(host)
        return _REAL_GETADDRINFO(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "create_connection", create_connection)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    yield


# --------------------------------------------------------------------------- #
# Live paths redirected into tmp_path
# --------------------------------------------------------------------------- #


_IN_SCRIPTS: dict[str, bool] = {}  # module file -> lives under scripts/ (resolved once per session)


def _in_scripts(file: str) -> bool:
    known = _IN_SCRIPTS.get(file)
    if known is None:
        try:
            known = (_LIVE_ROOT / "scripts") in Path(file).resolve().parents
        except OSError:
            known = False
        _IN_SCRIPTS[file] = known
    return known


def _watched_modules():
    """Production modules whose globals and function defaults may hold live paths.

    Path.resolve() is a filesystem call on Windows; resolving all ~1,500 loaded modules before
    every test made the suite ~30x slower (02-REVIEW WR-02), so each file is resolved once.
    """
    for name, module in list(sys.modules.items()):
        if module is None:
            continue
        if name == "mcx_research" or name.startswith("mcx_research."):
            yield name, module
            continue
        file = getattr(module, "__file__", None)
        if file and _in_scripts(file):
            yield name, module


def _module_functions(name, module):
    for value in list(vars(module).values()):
        if inspect.isfunction(value):
            yield value
        elif inspect.isclass(value) and value.__module__ == name:
            for member in list(vars(value).values()):
                func = getattr(member, "__func__", member)
                if inspect.isfunction(func):
                    yield func


@pytest.fixture(autouse=True)
def _redirect_live_paths(monkeypatch, tmp_path_factory):
    """Point every live data/ and logs/ path into pytest's temp folder for one test.

    A fresh folder next to (not inside) the test's own tmp_path, so tests that list
    tmp_path still see only what they wrote.
    """
    base = tmp_path_factory.mktemp("live")
    mapping = {
        live: base / live.relative_to(_LIVE_ROOT) for live in set(_LIVE.values())
    }

    def remap(value):
        return mapping.get(value, value) if isinstance(value, Path) else value

    for name, live in _LIVE.items():
        monkeypatch.setattr(_paths, name, mapping[live])
    mapping[_LIVE_DATA_DIR].mkdir(parents=True, exist_ok=True)
    mapping[_LIVE_LOGS_DIR].mkdir(parents=True, exist_ok=True)

    for name, module in _watched_modules():
        if module is _paths:
            continue
        for attr, value in list(vars(module).items()):
            if isinstance(value, Path) and value in mapping:
                monkeypatch.setattr(module, attr, mapping[value])
        for func in _module_functions(name, module):
            defaults = func.__defaults__
            if defaults and any(remap(d) is not d for d in defaults):
                monkeypatch.setattr(func, "__defaults__", tuple(remap(d) for d in defaults))
            kwdefaults = func.__kwdefaults__
            if kwdefaults and any(remap(d) is not d for d in kwdefaults.values()):
                monkeypatch.setattr(
                    func, "__kwdefaults__", {k: remap(v) for k, v in kwdefaults.items()}
                )
    yield


# --------------------------------------------------------------------------- #
# Pipeline tests run "online"
# --------------------------------------------------------------------------- #


@pytest.fixture(autouse=True)
def _online_probe(monkeypatch):
    """Make the run-start network wait see an always-online network, without any connection.

    update.run_update waits for the network before any source (plan 02-13). The real probe opens a
    TCP connection, which the blocker above refuses, so every pipeline test would wait 300 s and
    end as failed. Tests of the offline path pass ``Deps.network_probe`` explicitly instead.
    """
    from mcx_research.pipeline import update  # inside the fixture: conftest import stays cheap

    monkeypatch.setattr(update, "default_network_probe", lambda: True)


# --------------------------------------------------------------------------- #
# Session guard on the live database
# --------------------------------------------------------------------------- #


def _stat_triplet(path: Path):
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return (False, 0, 0)
    return (True, st.st_size, st.st_mtime_ns)


_LIVE_UPDATE_LOG = _LIVE_LOGS_DIR / "update.log"


# one start line: "=== update start 2026-12-16 11:00:36 IST started_by=scheduler pid=34528 ==="
_SCHEDULER_START = re.compile(
    rb"update start (?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}(?::\d{2})?)[^\n]*?started_by=scheduler"
    rb"(?:[^\n]*?pid=(?P<pid>\d+))?"
)
_ANY_START = re.compile(
    rb"update start (?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}(?::\d{2})?)[^\n]*?started_by=(?P<by>\w+)"
    rb"(?:[^\n]*?pid=(?P<pid>\d+))?"
)
_ACTIVE_RUN_MAX_AGE = timedelta(hours=6)  # a run older than this without an end line is a dead run


def _log_time(raw: bytes) -> datetime | None:
    """The local time in an ``update start`` line (the log is written in the PC's IST time)."""
    text = raw.decode("ascii", "replace")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _scheduled_run_since(offset: int, since: datetime | None = None) -> bool:
    """True when logs/update.log gained one ``update start ... started_by=scheduler`` line after
    ``offset`` (and, when ``since`` is given and the line's time is readable, stamped at or after
    ``since``, the session start). Only update.bat writes that file (stdout redirect), never a
    test process. Both words must sit on the same line (02-REVIEW IN-R1)."""
    try:
        with open(_LIVE_UPDATE_LOG, "rb") as handle:
            handle.seek(offset)
            tail = handle.read()
    except OSError:
        return False
    for match in _SCHEDULER_START.finditer(tail):
        stamp = _log_time(match.group("ts"))
        if since is None or stamp is None or stamp >= since.replace(microsecond=0) - timedelta(minutes=1):
            return True
    return False


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        import subprocess

        try:
            done = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"],
                capture_output=True, text=True, timeout=15, stdin=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return f'"{pid}"' in done.stdout
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _scheduled_run_active(offset: int, now: datetime | None = None, pid_alive=_pid_alive) -> bool:
    """True when the last ``update start`` line before ``offset`` is a scheduler run that has no
    ``update end`` line yet, began within the last few hours and whose process still exists: a run
    that started before the session but may still write the database during it. A start line
    with no end line from a run that died (a stale line) does not count."""
    try:
        with open(_LIVE_UPDATE_LOG, "rb") as handle:
            handle.seek(max(0, offset - 262_144))
            head = handle.read(offset - handle.tell()) if offset else b""
    except OSError:
        return False
    starts = list(_ANY_START.finditer(head))
    if not starts:
        return False
    last = starts[-1]
    if last.group("by") != b"scheduler" or b"update end" in head[last.end():]:
        return False
    stamp = _log_time(last.group("ts"))
    now = now or datetime.now()
    if stamp is None or not timedelta(0) <= now - stamp <= _ACTIVE_RUN_MAX_AGE:
        return False
    pid = last.group("pid")
    return bool(pid) and pid_alive(int(pid))


@pytest.fixture(scope="session", autouse=True)
def _live_db_untouched():
    """Fail the run if the live database or its -wal file changed. Never opens them.

    A change made by the scheduled task during the session (it runs at 08:00, 14:00, 20:30 IST and
    at log-on) is reported as a warning instead (02-REVIEW WR-08): it is not a test fault.
    """
    wal = _LIVE_DB.with_name(_LIVE_DB.name + "-wal")
    before = (_stat_triplet(_LIVE_DB), _stat_triplet(wal))
    log_offset = _stat_triplet(_LIVE_UPDATE_LOG)[1]
    session_start = datetime.now()
    active_at_start = _scheduled_run_active(log_offset, session_start)
    yield
    after = (_stat_triplet(_LIVE_DB), _stat_triplet(wal))
    if before != after and (active_at_start or _scheduled_run_since(log_offset, session_start)):
        import warnings

        warnings.warn(
            "data/mcx_research.db changed during the test session, but logs/update.log shows a "
            "scheduled update ran meanwhile; not treated as a test fault",
            stacklevel=1,
        )
    elif before != after:
        pytest.fail(
            "data/mcx_research.db changed during the test session; a test reached "
            "the live database (or a scheduled update ran at the same time; "
            "re-run to confirm)",
            pytrace=False,
        )


# --------------------------------------------------------------------------- #
# Fresh migrated database
# --------------------------------------------------------------------------- #


@pytest.fixture
def tmp_db(tmp_path):
    """A connection to a fresh, fully migrated SQLite database inside tmp_path."""
    conn = _db_module.connect(tmp_path / "test.db")
    try:
        yield conn
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# Feed-only pipeline
# --------------------------------------------------------------------------- #


@pytest.fixture
def feeds_only_steps(monkeypatch):
    """Run the update with only the feeds step.

    The feed tests count fetch_log rows and exit codes for the feeds alone; the MCX step has its
    own tests (tests/test_bhavcopy_step.py), and without this fixture it adds one more log row
    to every run. Test modules apply it with ``pytestmark = pytest.mark.usefixtures(...)``.
    """
    from mcx_research.pipeline import update
    from mcx_research.pipeline.feeds import run_feeds

    monkeypatch.setattr(update, "STEPS", [("feeds", run_feeds)])
