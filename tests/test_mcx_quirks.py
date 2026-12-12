"""Offline tests of the MCX quirk helpers (UTC times, MM/DD/YYYY dates, padded symbols)."""

import pytest

from mcx_research.loaders.mcx_quirks import (
    clean_symbol,
    ist_date_from_epoch_ms,
    ist_date_from_mcx_utc,
    is_aluminium,
    is_traded,
    location_changes,
    parse_bhavcopy_date,
)

# 2026-12-11T19:00:00Z and 2026-12-11T18:29:59Z in milliseconds since the epoch.
MS_1900Z = 1797015600000
MS_182959Z = 1797013799000


def test_epoch_ms_to_ist_date():
    assert ist_date_from_epoch_ms("/Date(1796990082370)/") == "2026-12-11"
    assert ist_date_from_epoch_ms(1796990082370) == "2026-12-11"
    assert ist_date_from_epoch_ms(MS_1900Z) == "2026-12-12"
    assert ist_date_from_epoch_ms(MS_182959Z) == "2026-12-11"


def test_library_utc_text_to_ist_date():
    assert ist_date_from_mcx_utc("2026-12-11 11:54:42") == "2026-12-11"
    assert ist_date_from_mcx_utc("2026-12-11 19:00:00") == "2026-12-12"
    with pytest.raises(ValueError):
        ist_date_from_mcx_utc("11/12/2026 11:54")
    with pytest.raises(ValueError):
        ist_date_from_mcx_utc("not a date")


def test_bhavcopy_date_is_month_first():
    assert parse_bhavcopy_date("12/11/2026") == "2026-12-11"
    assert parse_bhavcopy_date("01/02/2026") == "2026-01-02"
    with pytest.raises(ValueError):
        parse_bhavcopy_date("13/01/2026")


def test_symbols():
    assert clean_symbol("ALUMINIUM      ") == "ALUMINIUM"
    assert is_aluminium("ALUMINIUM      ") is True
    assert is_aluminium("ALUMINI") is False
    assert is_aluminium("ALUMINI      ") is False
    assert is_aluminium("aluminium") is True


def test_is_traded():
    assert is_traded({"Volume": 1392, "Open": 297.15}) is True
    assert is_traded({"Volume": 0, "Open": 0.0, "High": 0.0, "Low": 0.0}) is False
    assert is_traded({"Volume": "0", "Open": 0.0}) is False
    assert is_traded({"Volume": "373"}) is True


def test_location_changes():
    rows = [
        ("2019-02-28", "MUMBAI"),
        ("2019-03-01", "THANE"),
        ("2021-02-26", "THANE"),
        ("2021-03-01", "RAIPUR"),
    ]
    expected = [("2019-03-01", "MUMBAI", "THANE"), ("2021-03-01", "THANE", "RAIPUR")]
    assert location_changes(rows) == expected
    assert location_changes([]) == []
    assert location_changes([("2019-02-28", "MUMBAI")]) == []
    assert location_changes(list(reversed(rows))) == expected
