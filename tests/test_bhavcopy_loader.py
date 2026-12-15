"""Bhavcopy page parser and its validation gate, offline, on the trimmed page fixture.

The fixture is whole rows cut from the 2026-12-12 capture (74 FUTCOM rows of 12 symbols,
3 OPTFUT, 2 FUTIDX). Gate failures are built by editing the fixture bytes in memory.
"""

import json
import re
from datetime import date
from pathlib import Path

import pytest

from mcx_research.loaders.mcx_bhavcopy import (
    BHAV_DIV_RE,
    MAX_AGE_DAYS,
    MIN_FUTCOM_ROWS,
    BhavcopyValidationError,
    parse_page,
)
from mcx_research.loaders.mcx_quirks import is_traded, parse_expiry, to_float, to_int

FIXTURE = Path(__file__).parent / "fixtures" / "mcx_bhavcopy" / "page_trimmed.html"
TODAY = date(2026, 12, 12)


@pytest.fixture
def page() -> bytes:
    return FIXTURE.read_bytes()


def _rows(body: bytes) -> list[dict]:
    match = BHAV_DIV_RE.search(body.decode("utf-8"))
    assert match is not None
    return json.loads(match.group(1))


def _with_rows(body: bytes, rows: list[dict]) -> bytes:
    text = body.decode("utf-8")
    match = BHAV_DIV_RE.search(text)
    assert match is not None
    new_json = json.dumps(rows, separators=(",", ":"))
    return (text[: match.start(1)] + new_json + text[match.end(1) :]).encode("utf-8")


def _reason(body: bytes, today: date = TODAY) -> str:
    with pytest.raises(BhavcopyValidationError) as caught:
        parse_page(body, today=today)
    return caught.value.reason


def test_constants():
    assert MIN_FUTCOM_ROWS == 50
    assert MAX_AGE_DAYS == 10


def test_parse_fixture(page):
    snap = parse_page(page, today=TODAY)
    assert snap.trade_date == "2026-12-11"
    assert snap.page_date_text == "11/12/2026"
    assert len(snap.rows) == 74
    assert snap.futcom_count == 74
    assert snap.other_count == 5
    assert snap.warnings == []
    for row in snap.rows:
        assert row["symbol"] == row["symbol"].strip()
        assert row["instrument_name"] == "FUTCOM"
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["expiry_date"])
        assert row["raw_date"] == "12/11/2026"
        assert row["trade_date"] == "2026-12-11"
        assert row["traded"] in (0, 1)
    padded = [r for r in snap.rows if r["symbol"] == "ALUMINIUM"][0]
    assert padded["raw_symbol"] == "ALUMINIUM    "
    assert padded["raw_expiry"] == "31DEC2026"


def test_aluminium_rows(page):
    rows = parse_page(page, today=TODAY).rows
    assert sum(r["symbol"] == "ALUMINIUM" for r in rows) == 6
    assert sum(r["symbol"] == "ALUMINI" for r in rows) == 6
    near = next(r for r in rows if r["symbol"] == "ALUMINIUM" and r["expiry_date"] == "2026-12-31")
    assert near["close"] == 297.9
    assert near["volume"] == 1392
    assert near["open_interest"] == 4199
    assert near["quantity_thousands"] == 6960.0
    assert near["raw_volume_text"] == "6960.000 KGS  "
    assert near["traded"] == 1


def test_untraded_far_contract_kept(page):
    rows = parse_page(page, today=TODAY).rows
    far = next(r for r in rows if r["symbol"] == "ALUMINIUM" and r["expiry_date"] == "2027-03-31")
    assert far["volume"] == 0
    assert far["traded"] == 0
    assert far["close"] == 294.7


def test_other_instruments_are_not_stored(page):
    rows = parse_page(page, today=TODAY).rows
    assert {r["instrument_name"] for r in rows} == {"FUTCOM"}


def test_gate_no_div(page):
    body = page.replace(b'id="bhavcopy-data"', b'id="something-else"')
    assert _reason(body) == "no_bhavcopy_div"


def test_gate_date_mismatch(page):
    body = page.replace(b'id="hdnUCDate" value="11/12/2026"', b'id="hdnUCDate" value="12/11/2026"')
    with pytest.raises(BhavcopyValidationError) as caught:
        parse_page(body, today=TODAY)
    assert caught.value.reason == "date_mismatch"
    assert "12/11/2026" in caught.value.message
    assert "2026-11-12" in caught.value.message


def test_gate_missing_page_date(page):
    body = page.replace(b'id="hdnUCDate"', b'id="other"')
    assert _reason(body) == "no_page_date"


def test_gate_too_few_rows(page):
    rows = _rows(page)
    kept, futcom = [], 0
    for row in rows:
        if row["InstrumentName"].strip() == "FUTCOM":
            futcom += 1
            if futcom > 10:
                continue
        kept.append(row)
    assert _reason(_with_rows(page, kept)) == "too_few_rows"


def test_gate_empty_list(page):
    assert _reason(_with_rows(page, [])) == "too_few_rows"


def test_gate_future_and_stale(page):
    assert _reason(page, today=date(2026, 12, 10)) == "future_date"
    assert _reason(page, today=date(2026, 12, 30)) == "stale_date"
    # The boundary day itself is still accepted.
    parse_page(page, today=date(2026, 12, 21))


def test_gate_duplicate_contract(page):
    rows = _rows(page)
    first_futcom = next(r for r in rows if r["InstrumentName"].strip() == "FUTCOM")
    assert _reason(_with_rows(page, [*rows, dict(first_futcom)])) == "duplicate_contract"


def test_gate_not_json(page):
    text = page.decode("utf-8")
    match = BHAV_DIV_RE.search(text)
    body = (text[: match.start(1)] + "not json" + text[match.end(1) :]).encode("utf-8")
    assert _reason(body) == "not_json"


def test_gate_json_not_a_list(page):
    text = page.decode("utf-8")
    match = BHAV_DIV_RE.search(text)
    body = (text[: match.start(1)] + '{"a": 1}' + text[match.end(1) :]).encode("utf-8")
    assert _reason(body) == "not_json"


def test_gate_missing_column(page):
    rows = _rows(page)
    for row in rows:
        row.pop("OpenInterest", None)
    assert _reason(_with_rows(page, rows)) == "missing_columns"


def test_gate_mixed_dates(page):
    rows = _rows(page)
    for row in rows[:3]:
        row["Date"] = "12/10/2026"
    assert _reason(_with_rows(page, rows)) == "mixed_dates"


def test_gate_bad_expiry(page):
    rows = _rows(page)
    rows[0]["ExpiryDate"] = "31XYZ2026"
    assert _reason(_with_rows(page, rows)) == "bad_value"


def test_no_aluminium_is_a_warning(page):
    rows = [r for r in _rows(page) if r["Symbol"].strip() != "ALUMINIUM"]
    snap = parse_page(_with_rows(page, rows), today=TODAY)
    assert any("no ALUMINIUM row" in w for w in snap.warnings)
    assert sum(r["symbol"] == "ALUMINI" for r in snap.rows) == 6  # exact match, not prefix


def test_text_numbers_in_rows_do_not_crash(page):
    rows = _rows(page)
    target = next(r for r in rows if r["Symbol"].strip() == "ALUMINIUM" and r["ExpiryDate"] == "31DEC2026")
    target["Volume"] = "1,392"
    target["OpenInterest"] = " 4199 "
    other = next(r for r in rows if r["Symbol"].strip() == "COPPER" and r["InstrumentName"] == "FUTCOM")
    other["Volume"] = "-"
    other["Close"] = ""
    snap = parse_page(_with_rows(page, rows), today=TODAY)
    row = next(r for r in snap.rows if r["symbol"] == "ALUMINIUM" and r["expiry_date"] == "2026-12-31")
    assert (row["volume"], row["open_interest"], row["traded"]) == (1392, 4199, 1)
    copper = next(r for r in snap.rows if r["raw_symbol"] == other["Symbol"] and r["raw_expiry"] == other["ExpiryDate"])
    assert copper["volume"] is None and copper["close"] is None and copper["traded"] == 0


def test_parse_expiry():
    assert parse_expiry("31DEC2026") == "2026-12-31"
    assert parse_expiry("05AUG2027") == "2027-08-05"
    assert parse_expiry(" 29jan2027 ") == "2027-01-29"
    with pytest.raises(ValueError):
        parse_expiry("31XYZ2026")
    with pytest.raises(ValueError):
        parse_expiry("30FEB2027")
    with pytest.raises(ValueError):
        parse_expiry("2026-12-31")


def test_tolerant_numbers():
    assert to_float("1,234") == 1234.0
    assert to_float("") is None
    assert to_float("-") is None
    assert to_float(None) is None
    assert to_float("abc") is None
    assert to_float(float("nan")) is None
    assert to_float(5) == 5.0
    assert to_int(" 3519 ") == 3519
    assert to_int("1,234") == 1234
    assert to_int("") is None
    assert to_int("3.5") is None
    assert to_int(7.0) == 7
    assert is_traded({"Volume": "1,234"}) is True
    assert is_traded({"Volume": ""}) is False
    assert is_traded({"Volume": "-"}) is False
    assert is_traded({}) is False
    assert is_traded({"Volume": None}) is False
