"""The watchlist in the database (D-06): the TOML file seeds it, the database is the truth.

This module is the only writer of ``watchlist_items``. The seed copy is insert-only: an item
that already exists is never touched (so an ``enabled`` flip or edited params survive), and a
name removed from the TOML stays in the database (D-10: the table refuses DELETE).

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime

from mcx_research.store.timeutil import utc_text

# TOML table name -> (kind, source). A source of None means "read it from the entry".
_SEED_TABLES = (
    ("instruments", "instrument", None),
    ("searches", "search", "google_news"),
    ("feeds", "feed", "rss"),
)


@dataclass(frozen=True)
class WatchItem:
    item_id: int
    item_key: str
    kind: str
    source: str
    params: dict
    enabled: bool


def _params_for(kind: str, entry: dict) -> dict:
    if kind == "instrument":
        params = {"symbol": entry.get("symbol")}
    elif kind == "search":
        params = {"query": entry.get("query"), "window_days": entry.get("window_days", 7)}
    else:
        params = {"publisher": entry.get("publisher"), "url": entry.get("url")}
    return {k: v for k, v in params.items() if v is not None}


def _seed_rows(watchlist: dict):
    for table, kind, fixed_source in _SEED_TABLES:
        entries = watchlist.get(table) or {}
        if not isinstance(entries, dict):
            continue
        for name, entry in entries.items():
            if not isinstance(entry, dict):
                continue
            source = fixed_source or str(entry.get("source") or "mcx")
            yield (
                f"{kind}:{name}",
                kind,
                source,
                json.dumps(_params_for(kind, entry), sort_keys=True, ensure_ascii=False),
                1 if entry.get("enabled", True) else 0,
            )


def sync_seed(conn: sqlite3.Connection, watchlist: dict, *, now: datetime | None = None) -> int:
    """Copy the TOML watchlist into ``watchlist_items``; return how many rows were inserted."""
    created_at = utc_text(now)
    inserted = 0
    conn.execute("BEGIN IMMEDIATE")
    try:
        for item_key, kind, source, params, enabled in _seed_rows(watchlist):
            cur = conn.execute(
                "INSERT INTO watchlist_items(item_key, kind, source, params, enabled, origin, created_at) "
                "VALUES (?,?,?,?,?, 'seed', ?) ON CONFLICT(item_key) DO NOTHING",
                (item_key, kind, source, params, enabled, created_at),
            )
            inserted += max(cur.rowcount, 0)
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return inserted


def enabled_items(conn: sqlite3.Connection, kind: str, source: str | None = None) -> list[WatchItem]:
    """Enabled items of one kind (optionally one source), in item_id order."""
    sql = (
        "SELECT item_id, item_key, kind, source, params, enabled FROM watchlist_items "
        "WHERE enabled = 1 AND kind = ?"
    )
    args: list = [kind]
    if source is not None:
        sql += " AND source = ?"
        args.append(source)
    sql += " ORDER BY item_id"
    items = []
    for row in conn.execute(sql, args).fetchall():
        try:
            params = json.loads(row["params"])
        except (TypeError, ValueError):
            params = {}
        items.append(
            WatchItem(
                item_id=row["item_id"],
                item_key=row["item_key"],
                kind=row["kind"],
                source=row["source"],
                params=params if isinstance(params, dict) else {},
                enabled=bool(row["enabled"]),
            )
        )
    return items
