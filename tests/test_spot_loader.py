"""MCX spot archive parser (IST dating, ALUMINIUM only, duplicate collapse), offline on fixtures.

Research tool for personal use, not investment advice.
"""

import copy
import json
from pathlib import Path

import pytest

from mcx_research.loaders.mcx_spot import DUP_WINDOW_MS, SpotValidationError, parse_archive

FIXTURES = Path(__file__).parent / "fixtures" / "mcx_spot"

ROW_KEYS = {
    "product", "session_ms", "ist_date", "ist_time", "location", "unit", "price",
    "change_raw", "change_sign", "formatted_date", "formatted_time",
}


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def archive() -> dict:
    return _load("archive_trimmed.json")


@pytest.fixture
def pre2016() -> dict:
    return _load("pre2016_trimmed.json")


def test_row_keys_are_exactly_the_session_columns(archive):
    rows, _ = parse_archive(archive)
    assert rows
    for row in rows:
        assert set(row) == ROW_KEYS
        assert row["product"] == "ALUMINIUM"


def test_rows_are_dated_from_the_epoch_and_duplicate_publication_collapses(archive):
    rows, warnings = parse_archive(archive)
    assert warnings == []
    jan1 = [r for r in archive["Data"] if r["FormattedDate"] == "01 Jan 2016"]
    assert len(jan1) == 2  # the raw rows 10:30 and 10:31, 4.5 s apart, same 99.95 MUMBAI
    out = [r for r in rows if r["ist_date"] == "2016-01-01"]
    assert len(out) == 1
    assert out[0]["price"] == 99.95 and out[0]["location"] == "MUMBAI"
    assert rows == sorted(rows, key=lambda r: r["session_ms"])


def test_row_after_midnight_ist_is_dated_in_ist_not_utc(pre2016):
    rows, warnings = parse_archive(pre2016)
    assert warnings == []  # FormattedDate agrees with the epoch on every fixture row
    early = [r for r in rows if r["ist_date"] == "2006-02-01" and r["formatted_time"] == "00:20"]
    assert len(early) == 1
    assert early[0]["price"] == 109.95
    assert early[0]["ist_time"].startswith("00:20")
    # the UTC calendar date of that instant is the day before
    from datetime import datetime, timezone

    utc_day = datetime.fromtimestamp(early[0]["session_ms"] / 1000, timezone.utc).date().isoformat()
    assert utc_day == "2006-01-31"


def test_pair_303_ms_apart_collapses_but_other_sessions_of_the_day_stay(pre2016):
    rows, _ = parse_archive(pre2016)
    day = [r for r in rows if r["ist_date"] == "2009-12-22"]
    assert [r["formatted_time"] for r in day] == ["00:15", "11:08"]
    raw = [r for r in pre2016["Data"] if r["FormattedDate"] == "22 Dec 2009"]
    assert len(raw) == 4  # two pairs in; one row per pair out
    two = [r for r in rows if r["ist_date"] == "2006-02-01"]
    assert len(two) == 2  # different prices and times are separate sessions


def test_same_price_but_beyond_the_window_is_kept(archive):
    obj = copy.deepcopy(archive)
    a = next(r for r in obj["Data"] if r["FormattedDate"] == "01 Jan 2016")
    b = copy.deepcopy(a)
    shift = DUP_WINDOW_MS + 1
    a_ms = int(a["date"][6:-2])
    b["date"] = f"/Date({a_ms + shift})/"
    obj["Data"].append(b)
    rows, _ = parse_archive(obj)
    assert len([r for r in rows if r["ist_date"] == "2016-01-01"]) == 2


def test_other_location_or_price_inside_the_window_is_kept(archive):
    obj = copy.deepcopy(archive)
    a = next(r for r in obj["Data"] if r["FormattedDate"] == "01 Jan 2016")
    ms = int(a["date"][6:-2])
    other_place = copy.deepcopy(a)
    other_place["date"] = f"/Date({ms + 1})/"
    other_place["location"] = "THANE"
    other_price = copy.deepcopy(a)
    other_price["date"] = f"/Date({ms + 2})/"
    other_price["todaysSpotPrice"] = 100.0
    obj["Data"] += [other_place, other_price]
    rows, _ = parse_archive(obj)
    assert len([r for r in rows if r["ist_date"] == "2016-01-01"]) == 3


def test_alumini_rows_never_enter_the_series(archive):
    obj = copy.deepcopy(archive)
    mini = copy.deepcopy(obj["Data"][0])
    mini["symbol"] = "ALUMINI  "
    mini["todaysSpotPrice"] = 111.11
    obj["Data"].insert(0, mini)
    rows, _ = parse_archive(obj)
    assert all(r["product"] == "ALUMINIUM" for r in rows)
    assert all(r["price"] != 111.11 for r in rows)
    assert len(rows) == len(parse_archive(archive)[0])


@pytest.mark.parametrize(
    "bad",
    [
        {"IsSuccess": False, "Message": "x", "Data": []},
        {"IsSuccess": True, "Message": "ok", "Data": None},
        {"IsSuccess": True, "Message": "ok", "Data": {"Data": []}},
        {"Message": "no flag", "Data": []},
        [],
        None,
    ],
)
def test_bad_envelope_raises(bad):
    with pytest.raises(SpotValidationError) as info:
        parse_archive(bad)
    assert info.value.reason == "bad_envelope"


def test_unusable_rows_are_skipped_with_a_warning(archive):
    obj = copy.deepcopy(archive)
    zero = copy.deepcopy(obj["Data"][0])
    zero["todaysSpotPrice"] = 0
    blank = copy.deepcopy(obj["Data"][1])
    blank["todaysSpotPrice"] = ""
    no_date = copy.deepcopy(obj["Data"][2])
    no_date["date"] = "11 Dec 2026"
    obj["Data"] = [zero, blank, no_date, "junk"] + obj["Data"]
    rows, warnings = parse_archive(obj)
    assert len(warnings) == 4
    assert len(rows) == len(parse_archive(archive)[0])


def test_formatted_date_disagreement_is_a_warning_and_the_epoch_wins(archive):
    obj = copy.deepcopy(archive)
    row = obj["Data"][0]
    row["FormattedDate"] = "12 Dec 2026"
    rows, warnings = parse_archive(obj)
    assert any("FormattedDate" in w for w in warnings)
    assert rows[-1]["ist_date"] == "2026-12-11"


def test_saturday_bad_print_is_kept_for_the_flagger(pre2016):
    rows, _ = parse_archive(pre2016)
    sat = [r for r in rows if r["ist_date"] == "2005-11-12"]
    assert len(sat) == 1
    assert sat[0]["price"] == 287.0
    assert sat[0]["location"] == "MUMBAI"
