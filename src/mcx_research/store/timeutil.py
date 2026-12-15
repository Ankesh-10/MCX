"""One UTC timestamp format for every store writer: "YYYY-MM-DDTHH:MM:SSZ"."""

from __future__ import annotations

from datetime import datetime, timezone


def utc_text(now: datetime | None = None) -> str:
    """``now`` (assumed UTC when naive) or the current time, as "YYYY-MM-DDTHH:MM:SSZ"."""
    if now is None:
        now = datetime.now(timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
