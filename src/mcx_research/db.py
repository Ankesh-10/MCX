"""SQLite access (data/mcx_research.db) and the numbered-migration runner.

db.py and the store package are the only places that contain SQL (D-03).
Schema changes are numbered, additive-only scripts (D-04) recorded in
PRAGMA user_version.
"""

import re
import sqlite3
import time
from collections.abc import Sequence
from importlib import resources
from pathlib import Path
from typing import NamedTuple

from mcx_research.paths import DB_PATH

_MIGRATION_NAME = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")


class Migration(NamedTuple):
    number: int
    name: str
    statements: tuple[str, ...]


def split_statements(sql_text: str) -> list[str]:
    """Split a .sql file into single statements.

    Lines accumulate until sqlite3.complete_statement() is true, so a
    CREATE TRIGGER body containing semicolons stays one statement.
    Blank chunks and chunks holding only `--` comments are dropped.
    """
    statements: list[str] = []
    buffer = ""
    for line in sql_text.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            statements.append(buffer.strip())
            buffer = ""
    if buffer.strip():
        statements.append(buffer.strip())

    def has_code(chunk: str) -> bool:
        return any(
            ln.strip() and not ln.strip().startswith("--") for ln in chunk.splitlines()
        )

    return [s for s in statements if has_code(s)]


def load_migrations() -> list[Migration]:
    """Read NNN_name.sql files shipped in mcx_research.store.migrations."""
    found: dict[int, Migration] = {}
    for entry in resources.files("mcx_research.store.migrations").iterdir():
        match = _MIGRATION_NAME.match(entry.name)
        if not match:
            continue
        number = int(match.group(1))
        if number in found:
            raise ValueError(f"duplicate migration number {number:03d}")
        text = entry.read_text(encoding="utf-8")
        found[number] = Migration(number, entry.name, tuple(split_statements(text)))
    return [found[n] for n in sorted(found)]


def schema_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def migrate(
    conn: sqlite3.Connection, migrations: Sequence[Migration] | None = None
) -> int:
    """Apply missing migrations in order, each in its own transaction."""
    if migrations is None:
        migrations = load_migrations()
    highest = max((m.number for m in migrations), default=0)
    current = schema_version(conn)
    if current > highest:
        raise RuntimeError(
            f"database schema version {current} is newer than this code (max {highest})"
        )
    for migration in sorted(migrations, key=lambda m: m.number):
        if migration.number <= current:
            continue
        conn.execute("BEGIN IMMEDIATE")
        try:
            # Re-read inside the lock: another process may have applied it.
            if schema_version(conn) >= migration.number:
                conn.execute("ROLLBACK")
                continue
            for statement in migration.statements:
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {int(migration.number)}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return schema_version(conn)


def _enable_wal(conn: sqlite3.Connection, wait_seconds: float = 5.0) -> None:
    """Switch to WAL, retrying while another process is switching the same file.

    SQLite does not run the busy handler for the very first journal-mode
    change on a new file, so two connects racing on it can see "database is
    locked" even with a busy timeout. The retry is bounded; after that the
    error is raised unchanged.
    """
    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            return
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc) or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None, timeout=5.0)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=5000")
        _enable_wal(conn)
        conn.execute("PRAGMA foreign_keys=ON")
        # So REPLACE-style writes fire delete guards (research Pattern 3).
        conn.execute("PRAGMA recursive_triggers=ON")
        migrate(conn)
    except Exception:
        conn.close()
        raise
    return conn
