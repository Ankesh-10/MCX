"""Known MCX spot dates land correctly, offline, from whole real fixture rows.

Research tool for personal use, not investment advice.
"""

import json
from pathlib import Path

import pytest

from mcx_research.loaders.mcx_spot import parse_archive

FIXTURES = Path(__file__).parent / "fixtures" / "mcx_spot"


def _rows(name: str) -> list[dict]:
    rows, _ = parse_archive(json.loads((FIXTURES / name).read_text(encoding="utf-8")))
    return rows


@pytest.fixture(scope="module")
def known() -> list[dict]:
    return _rows("known_dates_trimmed.json")


def _last(rows: list[dict], day: str) -> dict:
    """The last session of an IST date (what the daily view will later pick)."""
    return max((r for r in rows if r["ist_date"] == day), key=lambda r: r["session_ms"])


@pytest.mark.parametrize(
    ("day", "location", "price"),
    [
        ("2019-02-28", "MUMBAI", 134.75),
        ("2019-03-01", "THANE", 152.30),
        ("2021-03-01", "RAIPUR", 175.10),
    ],
)
def test_known_date_last_session(known, day, location, price):
    row = _last(known, day)
    assert row["location"] == location
    assert row["price"] == price


def test_sunday_2026_11_08_is_present(known):
    sunday = [r for r in known if r["ist_date"] == "2026-11-08"]
    assert len(sunday) == 1
    assert sunday[0]["price"] == 330.15
    assert sunday[0]["location"] == "RAIPUR"


def test_2019_03_04_is_absent_but_its_neighbours_are_there(known):
    days = {r["ist_date"] for r in known}
    assert "2019-03-04" not in days
    assert {"2019-03-01", "2019-03-05"} <= days


def test_2006_02_01_early_session_is_dated_2006_02_01():
    rows = _rows("pre2016_trimmed.json")
    early = [r for r in rows if r["formatted_time"] == "00:20" and r["price"] == 109.95]
    assert [r["ist_date"] for r in early] == ["2006-02-01"]
    assert not any(r["ist_date"] == "2006-01-31" for r in rows)


def test_location_follows_the_known_switches(known):
    by_day = {d: _last(known, d)["location"] for d in {r["ist_date"] for r in known}}
    assert by_day["2019-02-28"] == "MUMBAI"
    assert by_day["2019-03-01"] == "THANE"
    assert by_day["2021-03-01"] == "RAIPUR"
