"""MCX source quirks found in the Phase 1 spike, as small pure helpers.

Every helper here is pure: no network, no database. Phase 2 loaders reuse them so that no
loader misreads an MCX date or picks the mini contract by mistake.

Quirks encoded:
- MCX spot times are UTC instants. "/Date(<ms>)/" and mcx-data's "YYYY-MM-DD HH:MM:SS"
  text both need converting to Asia/Kolkata before taking the calendar date.
- Bhavcopy dates are MM/DD/YYYY (month first), for example "12/11/2026" is 2026-12-11.
- Bhavcopy symbols are right-padded with spaces ("ALUMINIUM    ").
- ALUMINIUM (the standard contract) and ALUMINI (the mini) are different instruments.
- Bhavcopy expiry dates read like "31DEC2026" and are parsed with an explicit month map.
- Bhavcopy numbers can arrive as text ("1,234", "", "-"); the converters never raise on them.
- Far-month bhavcopy rows with zero volume were not traded (open, high and low are 0).
- The spot location for aluminium switched over the years (MUMBAI, THANE, RAIPUR).

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

_EPOCH_MS_FORM = re.compile(r"^/Date\((-?\d+)\)/$")


def ist_date_from_epoch_ms(value: str | int) -> str:
    """ISO India date for an MCX epoch value: "/Date(<ms>)/" text or an int of milliseconds."""
    if isinstance(value, bool):
        raise ValueError(f"not an epoch-ms value: {value!r}")
    if isinstance(value, int):
        ms = value
    else:
        match = _EPOCH_MS_FORM.match(value.strip())
        if match is None:
            raise ValueError(f"not an MCX /Date(ms)/ value: {value!r}")
        ms = int(match.group(1))
    instant = datetime.fromtimestamp(ms / 1000, timezone.utc)
    return instant.astimezone(IST).date().isoformat()


def ist_date_from_mcx_utc(text: str) -> str:
    """ISO India date for mcx-data's "YYYY-MM-DD HH:MM:SS" text, which is UTC wall-clock."""
    try:
        naive = datetime.strptime(text.strip(), "%Y-%m-%d %H:%M:%S")
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"not a 'YYYY-MM-DD HH:MM:SS' UTC time: {text!r}") from exc
    return naive.replace(tzinfo=timezone.utc).astimezone(IST).date().isoformat()


def parse_bhavcopy_date(text: str) -> str:
    """ISO date for a bhavcopy date, which is month first (MM/DD/YYYY)."""
    return datetime.strptime(text.strip(), "%m/%d/%Y").date().isoformat()


def clean_symbol(text: str) -> str:
    """Strip the right-padding and upper-case a raw MCX symbol."""
    return text.strip().upper()


def is_aluminium(symbol: str) -> bool:
    """True for the standard ALUMINIUM contract only; the ALUMINI mini is a different lot size."""
    return clean_symbol(symbol) == "ALUMINIUM"


_MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
_EXPIRY_FORM = re.compile(r"^(\d{2})([A-Z]{3})(\d{4})$")


def parse_expiry(text: str) -> str:
    """ISO date for a bhavcopy expiry such as "31DEC2026" (explicit month map, no locale)."""
    match = _EXPIRY_FORM.match(str(text).strip().upper())
    if match is None or match.group(2) not in _MONTHS:
        raise ValueError(f"not a DDMMMYYYY expiry date: {text!r}")
    try:
        return date(int(match.group(3)), _MONTHS[match.group(2)], int(match.group(1))).isoformat()
    except ValueError as exc:
        raise ValueError(f"not a real expiry date: {text!r}") from exc


def to_float(value: object) -> float | None:
    """A float from a number or text such as "1,234"; None for blank, "-" or unreadable text."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        try:
            number = float(value)
        except OverflowError:  # a JSON integer with hundreds of digits
            return None
    elif isinstance(value, str):
        cleaned = value.replace(",", "").strip()
        if not cleaned or cleaned == "-":
            return None
        try:
            number = float(cleaned)
        except ValueError:
            return None
    else:
        return None
    # NaN, inf and overflow ("1e999") are blank, never stored (02-REVIEW IN-05)
    return number if math.isfinite(number) else None


def to_int(value: object) -> int | None:
    """An int from a number or text such as " 3519 " or "1,234"; None when not a whole number."""
    number = to_float(value)
    if number is None or number != int(number):  # to_float already blanks NaN, inf and overflow
        return None
    return int(number)


def is_traded(row: Mapping[str, object]) -> bool:
    """True when the bhavcopy row traded (volume above zero); volume may be text or blank."""
    return (to_float(row.get("Volume")) or 0) > 0


def location_changes(rows: Iterable[tuple[str, str]]) -> list[tuple[str, str, str]]:
    """(date, old_location, new_location) wherever the location differs from the previous row.

    Rows are (ISO date, location) pairs; they are sorted by date first (stable, so rows of one
    date keep their input order).
    """
    ordered = sorted(rows, key=lambda pair: pair[0])
    changes: list[tuple[str, str, str]] = []
    for (_, previous), (date, current) in zip(ordered, ordered[1:]):
        if current != previous:
            changes.append((date, previous, current))
    return changes
