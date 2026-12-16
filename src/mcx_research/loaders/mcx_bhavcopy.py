"""Parse and validate the MCX bhavcopy page (the last session's FUTCOM rows).

The page at https://www.mcxindia.com/market-data/bhavcopy holds one hidden div,
``<div id="bhavcopy-data" style="display:none;">[...]</div>``, with every instrument row of
the last session as compact JSON, plus ``<input type="hidden" id="hdnUCDate" value="DD/MM/YYYY" />``.
Row ``Date`` values are month first (MM/DD/YYYY); hdnUCDate is day first.

``parse_page`` is the validation gate: it returns a snapshot only when the page passes every
check, and raises ``BhavcopyValidationError`` (with a machine reason code) otherwise, so
nothing from a truncated, challenge or format-changed page can reach the database (T-02-27).
All FUTCOM rows are kept (D-04); OPTFUT, OPTIDX and FUTIDX rows are only counted.

``parse_past_response`` is the same gate for the date-wise endpoint (plan 02-12): a JSON
envelope of rows for one requested day instead of the page. It shares the row conversion and the
column, duplicate and row-floor checks with ``parse_page``.

This module does no network access and holds no SQL: ``store/futures.py`` stores a snapshot.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from mcx_research.loaders.mcx_quirks import (
    clean_symbol,
    is_traded,
    parse_bhavcopy_date,
    parse_expiry,
    to_float,
    to_int,
)

# A page with fewer FUTCOM rows than this is treated as truncated (RESEARCH assumption A4:
# the real page held 161 FUTCOM rows). A named constant so it can be tuned.
MIN_FUTCOM_ROWS = 50
# The page shows the last session only; older than this many days means MCX did not refresh it.
MAX_AGE_DAYS = 10

INSTRUMENT = "FUTCOM"

# Validation reasons that describe ONE date's answer (the catch-up records that date as unusable).
# html_instead_of_json and not_json describe the server's state instead (the catch-up blocks).
PER_DATE_REASONS = frozenset({"date_mismatch", "too_few_rows", "missing_columns", "duplicate_contract"})
# 02-REVIEW WR-R1: a failed envelope that is CLEAN EMPTY (IsSuccess false, no rows, empty or
# known no-data message) may be how MCX answers a holiday. It is not in PER_DATE_REASONS (those are bad rows) but
# the catch-up treats it like one date's unusable answer: bounded retry, no cooldown.
EMPTY_FAILED_REASON = "empty_failed_envelope"
# 02-REVIEW WR-F1: a failed envelope is a clean empty answer ONLY when its Message is empty or is
# one of these short "no data" phrases, as the WHOLE message (case-insensitive, trailing full stop
# allowed). Every other text ("Request Rejected", "Please try after some time", ...) is a refusal
# and keeps CR-01's hard block. An allow-list, because the real holiday shape was never observed.
_NO_DATA_MESSAGE_RE = re.compile(
    r"(?:no (?:data|records?|record\(s\))(?: (?:found|available))?"
    r"|(?:data|records?) not found"
    r"|no record\(s\) found)"
    r"[.]?",
    re.IGNORECASE,
)

BHAV_DIV_RE = re.compile(
    r'<div[^>]+id=["\']bhavcopy-data["\'][^>]*>(.*?)</div>', re.DOTALL
)
# The hdnUCDate input: attribute order is not fixed, so match the whole tag then read value.
_HDN_TAG_RE = re.compile(r"<input\b[^>]*\bid=[\"']hdnUCDate[\"'][^>]*>", re.IGNORECASE)
_VALUE_ATTR_RE = re.compile(r"\bvalue=[\"']([^\"']*)[\"']", re.IGNORECASE)
_QUANTITY_RE = re.compile(r"^\s*(-?[\d,]*\.?\d+)")

# Columns every FUTCOM row must carry (read by name, never by position).
REQUIRED_COLUMNS = (
    "Date",
    "Symbol",
    "ExpiryDate",
    "Open",
    "High",
    "Low",
    "Close",
    "PreviousClose",
    "Volume",
    "VolumeInThousands",
    "Value",
    "OpenInterest",
    "InstrumentName",
)


class BhavcopyValidationError(ValueError):
    """The page failed the validation gate; nothing from it may be stored.

    reason is a short machine code: no_bhavcopy_div, not_json, too_few_rows,
    missing_columns, bad_value, mixed_dates, no_page_date, date_mismatch, future_date,
    stale_date, duplicate_contract; for a past-date answer also html_instead_of_json.
    """

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(f"{reason}: {message}")
        self.reason = reason
        self.message = message


@dataclass(frozen=True)
class BhavSnapshot:
    """One validated session: contract rows plus counts and non-fatal warnings."""

    trade_date: str
    page_date_text: str
    rows: list[dict]
    futcom_count: int
    other_count: int
    warnings: list[str] = field(default_factory=list)


def _extract_rows(body: bytes) -> tuple[list[dict], str]:
    """Gate steps 1: the div, its JSON, and the page date text."""
    text = body.decode("utf-8", errors="replace")
    div = BHAV_DIV_RE.search(text)
    if div is None:
        raise BhavcopyValidationError(
            "no_bhavcopy_div", "the page has no bhavcopy-data div (format change or challenge page)"
        )
    try:
        payload = json.loads(div.group(1))
    except ValueError as exc:
        raise BhavcopyValidationError("not_json", f"the bhavcopy-data div is not valid JSON ({exc})") from exc
    if not isinstance(payload, list) or not all(isinstance(r, dict) for r in payload):
        raise BhavcopyValidationError("not_json", "the bhavcopy-data JSON is not a list of rows")
    tag = _HDN_TAG_RE.search(text)
    value = _VALUE_ATTR_RE.search(tag.group(0)) if tag else None
    page_date_text = value.group(1).strip() if value else ""
    return payload, page_date_text


def _quantity_thousands(text: object) -> float | None:
    """The number in VolumeInThousands text such as '3519.000 KGS  '."""
    if isinstance(text, int | float):
        return to_float(text)
    match = _QUANTITY_RE.match(str(text)) if text is not None else None
    return to_float(match.group(1)) if match else None


def _contract_row(raw: dict, trade_date: str) -> dict:
    try:
        expiry = parse_expiry(raw["ExpiryDate"])
    except ValueError as exc:
        raise BhavcopyValidationError("bad_value", str(exc)) from exc
    return {
        "trade_date": trade_date,
        "symbol": clean_symbol(str(raw["Symbol"])),
        "expiry_date": expiry,
        "open": to_float(raw["Open"]),
        "high": to_float(raw["High"]),
        "low": to_float(raw["Low"]),
        "close": to_float(raw["Close"]),
        "previous_close": to_float(raw["PreviousClose"]),
        "volume": to_int(raw["Volume"]),
        "quantity_thousands": _quantity_thousands(raw["VolumeInThousands"]),
        "value": to_float(raw["Value"]),
        "open_interest": to_int(raw["OpenInterest"]),
        "traded": 1 if is_traded(raw) else 0,
        "instrument_name": str(raw["InstrumentName"]).strip(),
        "raw_symbol": raw["Symbol"],
        "raw_date": raw["Date"],
        "raw_expiry": raw["ExpiryDate"],
        "raw_volume_text": raw["VolumeInThousands"],
        "date_display": raw.get("DateDisplay"),
        "sltt": raw.get("sLTT"),
        "strike_price": raw.get("StrikePrice"),
        "option_type": raw.get("OptionType"),
    }


def _check_row_floor(futcom: list[dict], total: int, min_rows: int) -> None:
    if len(futcom) < min_rows:
        raise BhavcopyValidationError(
            "too_few_rows",
            f"{len(futcom)} FUTCOM rows of {total}; at least {min_rows} expected (truncated answer?)",
        )


def _check_columns(futcom: list[dict]) -> None:
    missing = sorted({c for r in futcom for c in REQUIRED_COLUMNS if c not in r})
    if missing:
        raise BhavcopyValidationError("missing_columns", "FUTCOM rows lack: " + ", ".join(missing))


def _build_rows(futcom: list[dict], trade_date: str) -> list[dict]:
    """Convert the FUTCOM rows and refuse a repeated (symbol, expiry)."""
    rows = [_contract_row(r, trade_date) for r in futcom]
    seen: set[tuple[str, str]] = set()
    for row in rows:
        key = (row["symbol"], row["expiry_date"])
        if key in seen:
            raise BhavcopyValidationError(
                "duplicate_contract", f"contract {key[0]} {key[1]} appears twice"
            )
        seen.add(key)
    return rows


def parse_page(body: bytes, *, today: date) -> BhavSnapshot:
    """Parse the bhavcopy page bytes; return a snapshot only if every gate check passes.

    today is the current India date, passed in so the checks are testable.
    """
    payload, page_date_text = _extract_rows(body)

    # Rows without InstrumentName cannot be classified: the format changed.
    if any("InstrumentName" not in r for r in payload):
        raise BhavcopyValidationError("missing_columns", "rows without InstrumentName")
    futcom = [r for r in payload if str(r["InstrumentName"]).strip() == INSTRUMENT]
    other_count = len(payload) - len(futcom)

    _check_row_floor(futcom, len(payload), MIN_FUTCOM_ROWS)
    _check_columns(futcom)

    # One session date for the whole page, month first, cross-checked against hdnUCDate day first.
    date_texts = {str(r["Date"]).strip() for r in futcom}
    if len(date_texts) != 1:
        raise BhavcopyValidationError(
            "mixed_dates", "FUTCOM rows carry several dates: " + ", ".join(sorted(date_texts)[:5])
        )
    row_date_text = next(iter(date_texts))
    try:
        trade_date = parse_bhavcopy_date(row_date_text)
    except ValueError as exc:
        raise BhavcopyValidationError("bad_value", f"unreadable row Date {row_date_text!r}") from exc
    if not page_date_text:
        raise BhavcopyValidationError("no_page_date", "the page has no hdnUCDate value to cross-check")
    try:
        page_date = datetime.strptime(page_date_text, "%d/%m/%Y").date().isoformat()
    except ValueError as exc:
        raise BhavcopyValidationError(
            "date_mismatch", f"row Date {row_date_text!r} but unreadable hdnUCDate {page_date_text!r}"
        ) from exc
    if page_date != trade_date:
        raise BhavcopyValidationError(
            "date_mismatch",
            f"row Date {row_date_text!r} (month first) is {trade_date}, but hdnUCDate "
            f"{page_date_text!r} (day first) is {page_date}",
        )
    trade = date.fromisoformat(trade_date)
    if trade > today:
        raise BhavcopyValidationError("future_date", f"trade date {trade_date} is after today {today}")
    if (today - trade).days > MAX_AGE_DAYS:
        raise BhavcopyValidationError(
            "stale_date", f"trade date {trade_date} is more than {MAX_AGE_DAYS} days before {today}"
        )

    rows = _build_rows(futcom, trade_date)

    warnings: list[str] = []
    if not any(row["symbol"] == "ALUMINIUM" for row in rows):
        warnings.append("no ALUMINIUM row in the page for " + trade_date)
    return BhavSnapshot(
        trade_date=trade_date,
        page_date_text=page_date_text,
        rows=rows,
        futcom_count=len(rows),
        other_count=other_count,
        warnings=warnings,
    )


def json_data_rows(obj: object) -> list | None:
    """The row list inside an MCX JSON envelope, or None when the shape is not recognised.

    Handles a bare list, {"Data": [...]} (the shape the 2026-11-30 answer had) and
    {"Data": {"Data": [...]}}. An envelope with no rows (Data null) gives [].
    """
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        data = obj.get("Data", obj.get("data"))
        if isinstance(data, dict):
            data = data.get("Data", data.get("data"))
        if isinstance(data, list):
            return data
        if "Data" in obj or "IsSuccess" in obj:
            return []
    return None


def _is_clean_empty_failure(obj: dict, message: str) -> bool:
    """A failed envelope that looks like an empty answer, not a server error (02-REVIEW WR-R1).

    True only for ``IsSuccess`` exactly ``false`` (not null or a string), a ``Data`` key that holds
    nothing (null, [] or {}), and a Message that is empty or exactly a known "no data" phrase
    (``_NO_DATA_MESSAGE_RE``, WR-F1). Anything else stays a ``bad_envelope`` (hard block).
    """
    if obj.get("IsSuccess") is not False:
        return False
    key = "Data" if "Data" in obj else "data" if "data" in obj else None
    if key is None:
        return False
    data = obj[key]
    if not (data is None or (isinstance(data, list | dict) and not data)):
        return False
    text = message.strip()
    return not text or _NO_DATA_MESSAGE_RE.fullmatch(text) is not None


def parse_past_response(
    body: bytes, *, requested: date, min_rows: int = MIN_FUTCOM_ROWS
) -> BhavSnapshot | None:
    """Parse the date-wise bhavcopy answer for one requested day.

    Returns None for a valid envelope with no rows (a holiday: no data that day). An envelope
    whose ``IsSuccess`` is present and not ``true`` raises ``bad_envelope`` (a server failure,
    never a holiday; 02-REVIEW CR-01), except the clean empty one (``IsSuccess`` false, no rows,
    Message empty or a known no-data phrase), which raises ``empty_failed_envelope`` (02-REVIEW WR-R1: retried a
    bounded number of times, never a block). An envelope with no ``IsSuccess`` key and no rows is
    still a holiday (security note A-11, left as is). Raises
    ``BhavcopyValidationError`` otherwise: ``html_instead_of_json`` and ``not_json`` say the
    server is not answering as expected, the ``PER_DATE_REASONS`` say this one day's rows cannot
    be used. Every FUTCOM row's Date (month first) must equal ``requested``, so a response for
    another day can never be stored under this one (T-02-39). The row names are the same as the
    page's (checked against the 2026-11-30 answer), so no field mapping is needed.
    """
    head = body.lstrip(b"\xef\xbb\xbf \t\r\n")[:15].lower()
    if head.startswith((b"<!doctype", b"<html")):
        raise BhavcopyValidationError(
            "html_instead_of_json", "an HTML page came back where JSON was expected"
        )
    try:
        obj = json.loads(body.decode("utf-8-sig"))
    except ValueError as exc:  # includes UnicodeDecodeError
        raise BhavcopyValidationError("not_json", f"the answer is not valid JSON ({exc})") from exc
    if isinstance(obj, dict) and "IsSuccess" in obj and obj["IsSuccess"] is not True:
        # a failed answer (error, throttling) is never a holiday: the date must stay askable
        message = str(obj.get("Message") or "")[:200]
        if _is_clean_empty_failure(obj, message):
            raise BhavcopyValidationError(
                EMPTY_FAILED_REASON,
                f"MCX answered IsSuccess=false with no rows and no error message (empty or a known no-data phrase): {message!r}",
            )
        raise BhavcopyValidationError(
            "bad_envelope", f"MCX answered IsSuccess={obj['IsSuccess']!r}: {message}"
        )
    payload = json_data_rows(obj)
    if payload is None or not all(isinstance(r, dict) for r in payload):
        raise BhavcopyValidationError("not_json", "the answer is not a recognised envelope of rows")
    if not payload:
        return None

    if any("InstrumentName" not in r for r in payload):
        raise BhavcopyValidationError("missing_columns", "rows without InstrumentName")
    futcom = [r for r in payload if str(r["InstrumentName"]).strip() == INSTRUMENT]
    other_count = len(payload) - len(futcom)
    _check_columns(futcom)

    wanted = requested.isoformat()
    for text in sorted({str(r["Date"]).strip() for r in futcom}):
        try:
            got = parse_bhavcopy_date(text)
        except ValueError:
            got = None
        if got != wanted:
            raise BhavcopyValidationError(
                "date_mismatch", f"asked for {wanted} but rows carry Date {text!r}"
            )
    _check_row_floor(futcom, len(payload), min_rows)

    rows = _build_rows(futcom, wanted)
    warnings: list[str] = []
    if not any(row["symbol"] == "ALUMINIUM" for row in rows):
        warnings.append("no ALUMINIUM row in the answer for " + wanted)
    return BhavSnapshot(
        trade_date=wanted,
        page_date_text="",
        rows=rows,
        futcom_count=len(rows),
        other_count=other_count,
        warnings=warnings,
    )
