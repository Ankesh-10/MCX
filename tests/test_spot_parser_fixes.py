"""WR-01 / WR-02: parse_archive keeps one row per session_ms and skips rows with NOT NULL gaps.

Research tool for personal use, not investment advice.
"""

from mcx_research.loaders.mcx_spot import parse_archive

MS = 1_700_000_000_000


def _raw(**over) -> dict:
    row = {
        "symbol": "ALUMINIUM",
        "date": f"/Date({MS})/",
        "todaysSpotPrice": 250.5,
        "location": "Mumbai",
        "unit": "Rs/Kg",
        "change": 1.0,
        "_changeSign": "+",
        "FormattedDate": None,
        "FormattedTime": "10:00",
    }
    row.update(over)
    return row


def _env(*rows) -> dict:
    return {"IsSuccess": True, "Message": "", "Data": list(rows), "Metadata": None}


def test_same_session_ms_keeps_last_row_and_warns():
    rows, warnings = parse_archive(
        _env(_raw(location="Mumbai", todaysSpotPrice=250.5), _raw(location="Delhi", todaysSpotPrice=251.0))
    )
    assert len(rows) == 1
    assert rows[0]["location"] == "DELHI" and rows[0]["price"] == 251.0
    assert any("session_ms" in w for w in warnings)


def test_same_session_ms_same_location_different_price_collapses():
    rows, warnings = parse_archive(_env(_raw(todaysSpotPrice=250.5), _raw(todaysSpotPrice=260.0)))
    assert [r["price"] for r in rows] == [260.0]
    assert warnings


def test_missing_unit_or_location_skipped_with_warning():
    for bad in (_raw(unit=None), _raw(unit="  "), _raw(location=None), _raw(location="")):
        rows, warnings = parse_archive(_env(bad))
        assert rows == []
        assert warnings


def test_non_numeric_or_non_finite_price_skipped():
    for bad in ("abc", float("nan"), float("inf"), [1]):
        rows, warnings = parse_archive(_env(_raw(todaysSpotPrice=bad)))
        assert rows == []
        assert warnings
