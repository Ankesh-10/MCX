"""SQLite access (data/mcx_research.db). Schema is added in build phase 1."""

import sqlite3

from mcx_research.paths import DB_PATH


def connect(path=DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)
