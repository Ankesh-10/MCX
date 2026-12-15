"""The one write helper for series tables: fill-only upsert.

Blank incoming values (None, empty text, NaN, pandas NA/NaT) never overwrite a
stored value. A stored NULL takes an incoming real value. A differing real value
follows Ankesh's N1 answer of 2026-12-12, "rec": the newest real value replaces
the stored one, and the old and new values are appended to value_revisions in
the same transaction (migration 003). Events use their own policy D in
store/events.py, not this one.
"""

import json
import math
import re
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd

REVISION_POLICY = "rec"

_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]*$")


def is_blank(value: object) -> bool:
    """True for None, NaN, pandas NA/NaT and text that is empty after strip."""
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, float | np.floating):
        return math.isnan(value)
    if isinstance(value, str):
        return not value.strip()
    return False


def clean_value(value: object) -> int | float | str | None:
    """Turn an incoming value into something SQLite can store unambiguously."""
    if is_blank(value):
        return None
    if isinstance(value, np.generic):
        value = value.item()
        if is_blank(value):
            return None
    if isinstance(value, datetime | date | pd.Timestamp):
        raise TypeError("convert dates to ISO text first")
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool | int | float):
        return value
    raise TypeError(f"unsupported value type {type(value).__name__}")


@dataclass
class UpsertReport:
    inserted: int = 0
    unchanged: int = 0
    filled: int = 0
    revised: int = 0
    kept: int = 0
    skipped_blank: int = 0

    def summary_line(self) -> str:
        return (
            f"inserted {self.inserted}, unchanged {self.unchanged}, "
            f"filled {self.filled}, revised {self.revised}, kept {self.kept}, "
            f"skipped blank {self.skipped_blank}"
        )


def _check_identifiers(
    conn: sqlite3.Connection,
    table: str,
    key_cols: Sequence[str],
    value_cols: Sequence[str],
) -> None:
    for name in (table, *key_cols, *value_cols):
        if not isinstance(name, str) or not _IDENTIFIER.match(name):
            raise ValueError(f"bad identifier {name!r}")
    if not key_cols:
        raise ValueError("at least one key column is required")
    if set(key_cols) & set(value_cols):
        raise ValueError("a column cannot be both key and value")
    existing = {
        r[0] for r in conn.execute("SELECT name FROM pragma_table_info(?)", (table,))
    }
    if not existing:
        raise ValueError(f"unknown table {table!r}")
    for name in (*key_cols, *value_cols):
        if name not in existing:
            raise ValueError(f"unknown column {name!r} in table {table!r}")


def upsert_rows(
    conn: sqlite3.Connection,
    table: str,
    key_cols: Sequence[str],
    value_cols: Sequence[str],
    rows: Iterable[Mapping[str, object]],
    *,
    run_id: str | None = None,
) -> UpsertReport:
    """Insert new rows and fill or revise stored ones; all rows or none.

    skipped_blank counts blank incoming value cells that were not written.
    unchanged counts stored rows where no cell was filled or revised.
    A batch that holds the same (cleaned) key twice raises ValueError before
    anything is written (WR-09); callers de-duplicate first.
    """
    _check_identifiers(conn, table, key_cols, value_cols)
    # Identifiers passed the check above, so they are the only text put into SQL.
    where = " AND ".join(f"{c} = ?" for c in key_cols)
    select_sql = f"SELECT {', '.join(value_cols)} FROM {table} WHERE {where}"
    # Materialise first (rows may be a generator) and clean every key once,
    # before the write transaction, so a bad or repeated key writes nothing.
    batch = list(rows)
    keys: list[list[object]] = []
    first_seen: dict[tuple[object, ...], int] = {}
    for index, row in enumerate(batch):
        key = []
        for col in key_cols:
            cleaned = clean_value(row.get(col))
            if cleaned is None:
                raise ValueError(f"blank key column {col!r}")
            key.append(cleaned)
        as_tuple = tuple(key)
        if as_tuple in first_seen:
            raise ValueError(
                f"duplicate key in batch for {table}: {as_tuple!r} "
                f"(rows {first_seen[as_tuple]} and {index}); "
                "de-duplicate the rows before calling upsert_rows"
            )
        first_seen[as_tuple] = index
        keys.append(key)
    report = UpsertReport()
    changed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("BEGIN IMMEDIATE")
    try:
        for row, key in zip(batch, keys):
            incoming = {c: clean_value(row.get(c)) for c in value_cols}
            stored = conn.execute(select_sql, key).fetchone()
            if stored is None:
                present = {c: v for c, v in incoming.items() if v is not None}
                report.skipped_blank += len(incoming) - len(present)
                cols = [*key_cols, *present]
                marks = ", ".join("?" for _ in cols)
                conn.execute(
                    f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({marks})",
                    [*key, *present.values()],
                )
                report.inserted += 1
                continue
            touched = False
            for idx, col in enumerate(value_cols):
                new = incoming[col]
                old = stored[idx]
                if new is None:
                    report.skipped_blank += 1
                elif old is None:
                    conn.execute(
                        f"UPDATE {table} SET {col} = ? WHERE {where}", [new, *key]
                    )
                    report.filled += 1
                    touched = True
                elif old != new:
                    conn.execute(
                        f"UPDATE {table} SET {col} = ? WHERE {where}", [new, *key]
                    )
                    conn.execute(
                        "INSERT INTO value_revisions(table_name, row_key, column_name, "
                        "old_value, new_value, changed_at, run_id) "
                        "VALUES (?,?,?,?,?,?,?)",
                        (table, json.dumps(key), col, old, new, changed_at, run_id),
                    )
                    report.revised += 1
                    touched = True
            if not touched:
                report.unchanged += 1
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return report
