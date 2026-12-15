"""Insert-only archive of Google News headlines, with the searches that found each one.

A headline is what Google showed when it was first seen: a later fetch of the same story (same
Google entry id) never changes the stored row, so this is not upsert_rows. Uniqueness is the
database's job (story_key UNIQUE, hits primary key), so two overlapping runs cannot create
duplicates even if the run lock failed. Every search that finds a story adds one hit row; rows
are never deleted (D-10 triggers on both tables).

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from mcx_research.loaders.google_news import HeadlineRow
from mcx_research.store.timeutil import utc_text


@dataclass(frozen=True)
class NewsInsertReport:
    new: int  # headlines stored for the first time
    hits_added: int  # (headline, search) pairs recorded for the first time
    fetched: int  # rows offered


def insert_headlines(
    conn: sqlite3.Connection,
    rows: Iterable[HeadlineRow],
    *,
    item_id: int,
    run_id: int | None,
    now: datetime | None = None,
) -> NewsInsertReport:
    """Store new headlines and record that search ``item_id`` found every one of ``rows``.

    One transaction. First value wins: an existing story keeps its stored title, times and
    first run. Returns the counts.
    """
    first_fetched_at = utc_text(now)
    new = hits = fetched = 0
    conn.execute("BEGIN IMMEDIATE")
    try:
        for row in rows:
            fetched += 1
            cur = conn.execute(
                "INSERT INTO news_headlines(story_key, title, title_raw, title_key, outlet, outlet_url, "
                "link, published_at, published_date_ist, first_fetched_at, age_days_at_fetch, first_run_id) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(story_key) DO NOTHING",
                (
                    row.story_key,
                    row.title,
                    row.title_raw,
                    row.title_key,
                    row.outlet,
                    row.outlet_url,
                    row.link,
                    row.published_at,
                    row.published_date_ist,
                    first_fetched_at,
                    row.age_days_at_fetch,
                    run_id,
                ),
            )
            new += max(cur.rowcount, 0)
            headline_id = conn.execute(
                "SELECT headline_id FROM news_headlines WHERE story_key = ?", (row.story_key,)
            ).fetchone()[0]
            cur = conn.execute(
                "INSERT INTO news_headline_hits(headline_id, item_id, first_seen_at) VALUES (?,?,?) "
                "ON CONFLICT(headline_id, item_id) DO NOTHING",
                (headline_id, item_id, first_fetched_at),
            )
            hits += max(cur.rowcount, 0)
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return NewsInsertReport(new=new, hits_added=hits, fetched=fetched)
