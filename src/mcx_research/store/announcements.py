"""Insert-only archive of official announcements (RBI, SEBI, PIB feeds).

An announcement is what the feed said when it was first seen: a feed re-sending the same link
is not a revision, so this is not upsert_rows. Uniqueness is the database's job (link_key
UNIQUE), so two overlapping runs cannot create duplicates even if the run lock failed. Rows are
never deleted (D-10 trigger announcements_no_delete).

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from mcx_research.store.timeutil import utc_text


@dataclass(frozen=True)
class AnnouncementRow:
    publisher: str
    link_key: str
    link: str
    title: str
    summary_text: str | None
    published_raw: str | None
    published_at: str | None
    published_date: str | None
    date_precision: str


def insert_announcements(
    conn: sqlite3.Connection,
    rows: Iterable[AnnouncementRow],
    *,
    item_id: int | None,
    run_id: int | None,
    now: datetime | None = None,
) -> int:
    """Insert new announcements in one transaction; return how many were new. First value wins."""
    first_seen_at = utc_text(now)
    new = 0
    conn.execute("BEGIN IMMEDIATE")
    try:
        for row in rows:
            cur = conn.execute(
                "INSERT INTO announcements(publisher, item_id, link_key, link, title, summary_text, "
                "published_raw, published_at, published_date, date_precision, first_seen_at, "
                "first_run_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(link_key) DO NOTHING",
                (
                    row.publisher,
                    item_id,
                    row.link_key,
                    row.link,
                    row.title,
                    row.summary_text,
                    row.published_raw,
                    row.published_at,
                    row.published_date,
                    row.date_precision,
                    first_seen_at,
                    run_id,
                ),
            )
            new += max(cur.rowcount, 0)
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return new


def stored_link_keys(conn: sqlite3.Connection, item_id: int) -> set[str]:
    """Every link_key already stored for one watchlist item."""
    return {
        r[0] for r in conn.execute("SELECT link_key FROM announcements WHERE item_id = ?", (item_id,))
    }


def count_for_item(conn: sqlite3.Connection, item_id: int) -> int:
    """How many announcements are stored for one watchlist item."""
    return conn.execute("SELECT COUNT(*) FROM announcements WHERE item_id = ?", (item_id,)).fetchone()[0]
