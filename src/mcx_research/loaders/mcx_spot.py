"""Parse the MCX spot archive answer into session rows (pure: no network, no database).

The archive endpoint returns an envelope ``{"IsSuccess", "Message", "Data", "Metadata"}`` whose
``Data`` rows are sessions of the spot price, newest first, for one product at one location.
Rules (03-CONTEXT D-01):

- Every session is dated from its ``/Date(<ms>)/`` epoch converted to India time, never from the
  UTC text; ``FormattedDate`` is only a cross-check (a disagreement becomes a warning).
- Only the standard ALUMINIUM contract is kept; the ALUMINI mini never enters the series.
- A publication repeated within ``DUP_WINDOW_MS`` (same IST date, same location, same price) is
  collapsed to one row; every other session of a day stays (last-session-per-date is the view's
  job, not the parser's). A bad Saturday print such as 287.00 on 2005-11-12 is kept here so the
  flagger can see it.

``parse_archive`` returns ``(rows, warnings)``. The row keys are exactly the session columns that
``store/spot.py`` writes.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone

from mcx_research.loaders.mcx_quirks import IST, clean_symbol, ist_date_from_epoch_ms, to_float

# Two publications of one price at one place on one IST day this close together are one session.
DUP_WINDOW_MS = 10_000

_EPOCH_RE = re.compile(r"^/Date\((-?\d+)\)/$")
_MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
_FORMATTED_RE = re.compile(r"^\s*(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})\s*$")


class SpotValidationError(Exception):
    """The archive answer failed the envelope check; nothing from it may be stored.

    reason is a short machine code (bad_envelope); message says what was wrong.
    """

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(f"{reason}: {message}")
        self.reason = reason
        self.message = message


def _formatted_to_iso(text: object) -> str | None:
    """ISO date for a FormattedDate such as '01 Feb 2006' (explicit month map, no locale)."""
    match = _FORMATTED_RE.match(str(text)) if text is not None else None
    if match is None:
        return None
    month = _MONTHS.get(match.group(2).upper())
    if month is None:
        return None
    try:
        return datetime(int(match.group(3)), month, int(match.group(1))).date().isoformat()
    except ValueError:
        return None


def _epoch_ms(value: object) -> int | None:
    match = _EPOCH_RE.match(value.strip()) if isinstance(value, str) else None
    return int(match.group(1)) if match else None


def parse_archive(obj: object, product: str = "ALUMINIUM") -> tuple[list[dict], list[str]]:
    """Session rows for ``product`` from one archive envelope, sorted by session time.

    Raises SpotValidationError('bad_envelope') when the envelope is not a successful answer
    holding a row list. Unusable rows are skipped with a warning, never raised.
    """
    if not isinstance(obj, dict) or obj.get("IsSuccess") is not True or not isinstance(obj.get("Data"), list):
        raise SpotValidationError(
            "bad_envelope", "the answer is not an envelope with IsSuccess true and a Data list"
        )
    wanted = clean_symbol(product)
    warnings: list[str] = []
    rows: list[dict] = []
    for index, raw in enumerate(obj["Data"]):
        if not isinstance(raw, dict):
            warnings.append(f"row {index} is not an object; skipped")
            continue
        if clean_symbol(str(raw.get("symbol") or "")) != wanted:
            continue  # other symbols, and above all ALUMINI, never enter the series
        ms = _epoch_ms(raw.get("date"))
        if ms is None:
            warnings.append(f"row {index} has no readable /Date(ms)/ value; skipped")
            continue
        price = to_float(raw.get("todaysSpotPrice"))
        if price is None or not math.isfinite(price) or price <= 0:
            warnings.append(f"row {index} ({raw.get('FormattedDate')}) has no positive price; skipped")
            continue
        location = str(raw.get("location") or "").strip().upper()
        unit = raw.get("unit")
        unit = unit.strip() if isinstance(unit, str) else ""
        if not location or not unit:
            warnings.append(f"row {index} ({raw.get('FormattedDate')}) has no location or unit; skipped")
            continue
        ist_date = ist_date_from_epoch_ms(ms)
        ist_time = datetime.fromtimestamp(ms / 1000, timezone.utc).astimezone(IST).strftime("%H:%M:%S")
        shown = _formatted_to_iso(raw.get("FormattedDate"))
        if shown is not None and shown != ist_date:
            warnings.append(
                f"row {index}: FormattedDate {raw.get('FormattedDate')!r} is {shown} but the epoch "
                f"is {ist_date} IST; the epoch date is used"
            )
        rows.append(
            {
                "product": wanted,
                "session_ms": ms,
                "ist_date": ist_date,
                "ist_time": ist_time,
                "location": location,
                "unit": unit,
                "price": price,
                "change_raw": raw.get("change"),
                "change_sign": raw.get("_changeSign"),
                "formatted_date": raw.get("FormattedDate"),
                "formatted_time": raw.get("FormattedTime"),
            }
        )

    rows.sort(key=lambda r: r["session_ms"])  # stable: equal instants keep their input order
    kept: list[dict] = []
    for row in rows:
        last = kept[-1] if kept else None
        if (
            last is not None
            and row["ist_date"] == last["ist_date"]
            and row["location"] == last["location"]
            and row["price"] == last["price"]
            and row["session_ms"] - last["session_ms"] <= DUP_WINDOW_MS
        ):
            continue  # the same publication seen twice
        kept.append(row)

    # One row per session_ms (the table key): the last row seen for an instant wins, the rest warn.
    # `kept` is sorted and the sort is stable, so "last" means last in the archive's own order.
    unique: dict[int, dict] = {}
    for row in kept:
        earlier = unique.get(row["session_ms"])
        if earlier is not None:
            warnings.append(
                f"session_ms {row['session_ms']} appears twice ({earlier['location']} {earlier['price']} "
                f"and {row['location']} {row['price']}); the last one is kept"
            )
        unique[row["session_ms"]] = row
    return list(unique.values()), warnings
