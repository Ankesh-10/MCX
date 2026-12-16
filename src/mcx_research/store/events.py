"""Curated events: read the CSV, import it idempotently, list it in order."""

import csv
import difflib
import hashlib
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from mcx_research.paths import EVENTS_SEED
from mcx_research.store.upsert import clean_value, is_blank

EVENTS_HEADER = ("date", "category", "title", "source_url", "notes")

# India-only v1: no "global" category (plan 01-07). Compared after strip().lower().
EVENT_CATEGORIES = (
    "budget",
    "duty",
    "trade_remedy",
    "quality_order",
    "rbi",
    "mcx",
    "other_india",
)
EARLIEST_EVENT_DATE = date(2016, 1, 1)
MAX_TITLE = 300
MAX_NOTES = 2000
MAX_URL = 2000
# Titles at or above this similarity (difflib ratio of normalised titles) on the
# same date are reported as a possible duplicate. A warning only, never a block.
DUPLICATE_TITLE_SIMILARITY = 0.6

# Shape check before date.fromisoformat: on Python 3.11+ fromisoformat also accepts
# ISO week dates such as 2026-W01-1 (10 characters), which the table CHECK refuses.
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}\Z", re.ASCII)


def parse_iso_date(text: str) -> date:
    """Parse exactly YYYY-MM-DD (ASCII digits); raise ValueError otherwise."""
    if not _ISO_DATE.match(text):
        raise ValueError(f"not YYYY-MM-DD: {text!r}")
    return date.fromisoformat(text)


@dataclass(frozen=True)
class EventRow:
    line_no: int
    date: str
    category: str
    title: str
    source_url: str
    notes: str


@dataclass
class ImportReport:
    read: int = 0
    inserted: int = 0
    unchanged: int = 0
    filled: int = 0
    conflicts: list[str] = field(default_factory=list)
    rejected: list[tuple[int, str]] = field(default_factory=list)
    # WR-05: new rows that sit next to an older stored event (same date, similar
    # title or same source_url). Informational: the import is not blocked.
    possible_duplicates: list[str] = field(default_factory=list)

    def summary_line(self) -> str:
        return (
            f"read {self.read}, inserted {self.inserted}, unchanged {self.unchanged}, "
            f"filled {self.filled}, conflicts {len(self.conflicts)}, "
            f"rejected {len(self.rejected)}"
        )


def normalise_title(title: str) -> str:
    text = unicodedata.normalize("NFKC", title).casefold()
    text = "".join(
        " " if unicodedata.category(ch)[0] in ("P", "S") else ch for ch in text
    )
    return " ".join(text.split())


def _possible_duplicate_of(
    conn: sqlite3.Connection, row: EventRow, key: str, max_old_id: int
) -> list[str]:
    """Messages for stored events (from before this import) that row may duplicate."""
    new_title = normalise_title(row.title)
    new_url = clean_value(row.source_url)
    notes = []
    for old in conn.execute(
        "SELECT event_id, title, source_url FROM events "
        "WHERE date = ? AND event_key <> ? AND event_id <= ?",
        (row.date, key, max_old_id),
    ):
        same_url = new_url is not None and old["source_url"] == new_url
        similar = (
            difflib.SequenceMatcher(None, new_title, normalise_title(old["title"])).ratio()
            >= DUPLICATE_TITLE_SIMILARITY
        )
        if similar or same_url:
            why = "same date, similar title" if similar else "same date, same source_url"
            notes.append(
                f"line {row.line_no}: possible duplicate of stored event "
                f"#{old['event_id']} '{old['title']}' ({why}); titles and dates are "
                "identities, so an edited row adds a new event"
            )
    return notes


def event_key(date_text: str, title: str) -> str:
    # A dedup key, not a security use.
    payload = f"{date_text}|{normalise_title(title)}".encode("utf-8")
    return hashlib.sha1(payload, usedforsecurity=False).hexdigest()


def read_events_csv(
    path: Path = EVENTS_SEED,
) -> tuple[list[EventRow], list[tuple[int, str]]]:
    rows: list[EventRow] = []
    rejected: list[tuple[int, str]] = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != EVENTS_HEADER:
            raise ValueError(
                f"missing or unexpected header: {reader.fieldnames!r} "
                f"(need {','.join(EVENTS_HEADER)})"
            )
        for line_no, raw in enumerate(reader, start=2):
            values = {k: (v or "").strip() for k, v in raw.items() if k is not None}
            date_text = values["date"]
            try:
                parse_iso_date(date_text)
            except ValueError:
                rejected.append(
                    (line_no, f"line {line_no}: bad date '{date_text}' (need YYYY-MM-DD)")
                )
                continue
            if not values["title"]:
                rejected.append((line_no, f"line {line_no}: empty title"))
                continue
            rows.append(
                EventRow(
                    line_no,
                    date_text,
                    values["category"],
                    values["title"],
                    values["source_url"],
                    values["notes"],
                )
            )
    return rows, rejected


def validate_row(row: EventRow, today_ist: date) -> str | None:
    """Return None if the row is acceptable, else the reason it is rejected."""
    prefix = f"line {row.line_no}: "
    try:
        when = parse_iso_date(row.date)
    except ValueError:
        return f"{prefix}bad date '{row.date}' (need YYYY-MM-DD)"
    if when < EARLIEST_EVENT_DATE or when > today_ist:
        return (
            f"{prefix}date {row.date} outside "
            f"{EARLIEST_EVENT_DATE.isoformat()} to {today_ist.isoformat()}"
        )
    category = row.category.strip().lower()
    if category and category not in EVENT_CATEGORIES:
        return f"{prefix}unknown category '{row.category}' (allowed: {', '.join(EVENT_CATEGORIES)})"
    title = row.title.strip()
    if not title:
        return f"{prefix}empty title"
    if len(title) > MAX_TITLE:
        return f"{prefix}title longer than {MAX_TITLE} characters"
    if len(row.notes.strip()) > MAX_NOTES:
        return f"{prefix}notes longer than {MAX_NOTES} characters"
    url = row.source_url.strip()
    if url:
        if not url.startswith(("http://", "https://")):
            return f"{prefix}source_url must start with http:// or https://"
        if len(url) > MAX_URL:
            return f"{prefix}source_url longer than {MAX_URL} characters"
    return None


def import_events(
    conn: sqlite3.Connection,
    path: Path = EVENTS_SEED,
    origin: str = "seed",
    *,
    today_ist: date | None = None,
) -> ImportReport:
    """Import the events CSV all-or-nothing, merging by policy D.

    Policy D (Ankesh, N1, 2026-12-12: "Events: first"): the first non-blank value
    wins, a differing non-blank value is reported as a conflict and not applied,
    and a stored blank is filled.
    """
    if today_ist is None:
        today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    rows, rejected = read_events_csv(path)
    report = ImportReport(read=len(rows) + len(rejected), rejected=list(rejected))
    for row in rows:
        reason = validate_row(row, today_ist)
        if reason:
            report.rejected.append((row.line_no, reason))
    if report.rejected:
        report.rejected.sort()
        return report
    recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute("BEGIN IMMEDIATE")
    try:
        max_old_id = conn.execute("SELECT COALESCE(MAX(event_id), 0) FROM events").fetchone()[0]
        for row in rows:
            incoming = {
                "category": clean_value(row.category.lower()),
                "source_url": clean_value(row.source_url),
                "notes": clean_value(row.notes),
            }
            key = event_key(row.date, row.title)
            cur = conn.execute(
                "INSERT INTO events(event_key, date, category, title, source_url, "
                "notes, origin, recorded_at) VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(event_key) DO NOTHING",
                (
                    key,
                    row.date,
                    incoming["category"],
                    row.title,
                    incoming["source_url"],
                    incoming["notes"],
                    origin,
                    recorded_at,
                ),
            )
            if cur.rowcount:
                report.inserted += 1
                report.possible_duplicates.extend(
                    _possible_duplicate_of(conn, row, key, max_old_id)
                )
                continue
            stored = conn.execute(
                "SELECT category, source_url, notes FROM events WHERE event_key = ?",
                (key,),
            ).fetchone()
            touched = False
            for column in ("category", "source_url", "notes"):
                new = incoming[column]
                old = stored[column]
                if new is None:
                    continue
                if is_blank(old):
                    conn.execute(
                        f"UPDATE events SET {column} = ? WHERE event_key = ?", (new, key)
                    )
                    report.filled += 1
                    touched = True
                elif old != new:
                    report.conflicts.append(
                        f"line {row.line_no}: {column} differs (stored kept)"
                    )
                    touched = True
            if not touched:
                report.unchanged += 1
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return report


def list_events(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT event_id, date, category, title, source_url, notes "
        "FROM events ORDER BY date ASC, event_id ASC"
    ).fetchall()
