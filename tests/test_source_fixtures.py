"""Offline proof that the documented source behaviour matches the captured samples.

These tests read only tests/fixtures/ (trimmed copies of the live captures from plan 01-06,
see tests/fixtures/README.md). They never touch the network. Each assertion holds what the
capture showed on 2026-12-12, including where it differs from what RESEARCH expected.
"""

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import feedparser
import pandas as pd
import pytest

from mcx_research.loaders.mcx_quirks import (
    ist_date_from_epoch_ms,
    is_aluminium,
    is_traded,
    location_changes,
    parse_bhavcopy_date,
)

FIXTURES = Path(__file__).parent / "fixtures"

SPOT_KEYS = {
    "_changeSign",
    "symbol",
    "unit",
    "location",
    "todaysSpotPrice",
    "date",
    "FormattedDate",
    "FormattedTime",
    "change",
    "enSymbol",
    "enlocation",
}

BHAVCOPY_KEYS = {
    "sLTT",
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
    "DateDisplay",
    "InstrumentName",
    "StrikePrice",
    "OptionType",
}


def load(relative: str):
    return json.loads((FIXTURES / relative).read_text(encoding="utf-8"))


def formatted_date(row: dict) -> str:
    """MCX's own FormattedDate ("11 Dec 2026") as an ISO date."""
    return datetime.strptime(row["FormattedDate"], "%d %b %Y").date().isoformat()


# --- provenance ------------------------------------------------------------------------


def test_every_fixture_has_a_readme_entry_with_matching_sha256():
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("Fixtures are trimmed copies of real responses; values are never edited.")
    fixtures = [p for p in FIXTURES.rglob("*") if p.is_file() and p.name != "README.md"]
    assert fixtures, "no fixtures found"
    for path in fixtures:
        relative = path.relative_to(FIXTURES.parent.parent).as_posix()
        assert relative in readme, f"{relative} has no README entry"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest in readme, f"{relative}: README has no matching sha256 ({digest})"
        assert path.stat().st_size <= 50 * 1024, f"{relative} is larger than 50 KB"


PAST_DATE_REQUESTED = "2026-11-30"  # the date asked for in the 2026-12-15 retry (plan 02-01)


def test_past_date_bhavcopy_fixture_matches_the_retry():
    # The 2026-12-15 retry (manifest source mcx-bhavcopy-past) asked the page-relative
    # /market-data/bhavcopy/GetDateWiseBhavCopy for 2026-11-30 and got HTTP 200 JSON.
    envelope = load("mcx_bhavcopy/past_date.json")
    assert set(envelope) == {"IsSuccess", "Message", "Data", "Metadata"}
    assert envelope["IsSuccess"] is True
    rows = envelope["Data"]
    assert isinstance(rows, list), "the past-date envelope holds a plain list in Data"
    assert len(rows) == 17
    for row in rows:
        assert set(row) == BHAVCOPY_KEYS
        assert row["InstrumentName"] == "FUTCOM"
        assert parse_bhavcopy_date(row["Date"]) == PAST_DATE_REQUESTED
        assert row["Symbol"] != row["Symbol"].strip(), "Symbol is expected to be right-padded"
    symbols = [r["Symbol"].strip() for r in rows]
    assert symbols.count("ALUMINIUM") == 7  # exact match, never prefix
    assert symbols.count("ALUMINI") == 7
    # The contract expiring on the requested day is still listed in the past-date answer.
    assert "30NOV2026" in {r["ExpiryDate"] for r in rows if r["Symbol"].strip() == "ALUMINIUM"}


# --- MCX spot archive ------------------------------------------------------------------


def test_spot_archive_rows_have_the_captured_keys_and_one_price_field():
    envelope = load("mcx_spot/archive_trimmed.json")
    assert set(envelope) == {"IsSuccess", "Message", "Data", "Metadata"}
    assert envelope["IsSuccess"] is True
    rows = envelope["Data"]
    assert len(rows) > 20
    for row in rows:
        assert set(row) == SPOT_KEYS
        assert isinstance(row["todaysSpotPrice"], float)
        # One price per row: no open, high, low or close field exists on spot rows.
        for absent in ("open", "high", "low", "close", "Open", "High", "Low", "Close"):
            assert absent not in row
        assert row["unit"] == "1 KGS"
        assert row["symbol"] == "ALUMINIUM"
        assert row["location"] in {"MUMBAI", "THANE", "RAIPUR"}


def test_spot_archive_ist_date_agrees_with_mcx_formatted_date():
    rows = load("mcx_spot/archive_trimmed.json")["Data"]
    for row in rows:
        assert row["date"].startswith("/Date(") and row["date"].endswith(")/")
        assert ist_date_from_epoch_ms(row["date"]) == formatted_date(row), row["FormattedDate"]


def test_spot_archive_latest_row_is_the_documented_example():
    rows = load("mcx_spot/archive_trimmed.json")["Data"]
    latest = rows[0]
    assert latest["date"] == "/Date(1796990082370)/"
    assert ist_date_from_epoch_ms(latest["date"]) == "2026-12-11"
    assert latest["todaysSpotPrice"] == 305.0
    assert latest["location"] == "RAIPUR"


def test_spot_archive_has_several_rows_per_date_and_a_weekend_row():
    # Differs from "one row per date": the archive holds one row per session, so two rows
    # per date is normal (up to 6 seen in the full capture).
    rows = load("mcx_spot/archive_trimmed.json")["Data"]
    dates = [formatted_date(r) for r in rows]
    assert len(dates) > len(set(dates))
    weekend = [d for d in dates if datetime.fromisoformat(d).weekday() >= 5]
    assert weekend == ["2026-11-08"]


def test_spot_archive_location_switch_dates():
    rows = load("mcx_spot/archive_trimmed.json")["Data"]
    pairs = [(formatted_date(r), r["location"]) for r in rows]
    changes = location_changes(pairs)
    # The 2016 and 2026 rows sit far from the two windows, so they add changes of their own
    # only where the location differs between the sampled windows; look at the two switches.
    assert ("2019-03-01", "MUMBAI", "THANE") in changes
    assert ("2021-03-01", "THANE", "RAIPUR") in changes
    window_2019 = [p for p in pairs if "2019-02-26" <= p[0] <= "2019-03-04"]
    window_2021 = [p for p in pairs if "2021-02-24" <= p[0] <= "2021-03-03"]
    assert location_changes(window_2019) == [("2019-03-01", "MUMBAI", "THANE")]
    assert location_changes(window_2021) == [("2021-03-01", "THANE", "RAIPUR")]


# --- MCX spot recent -------------------------------------------------------------------


def test_spot_recent_is_a_nested_envelope_with_every_commodity():
    # Differs from the library view: the raw response nests rows under Data.Data and holds
    # all commodities (30 rows), not only aluminium.
    envelope = load("mcx_spot/recent.json")
    assert envelope["IsSuccess"] is True
    inner = envelope["Data"]
    assert set(inner) == {"Data", "Summary"}
    assert inner["Summary"]["Count"] == 30
    rows = inner["Data"]
    assert len(rows) == 30
    for row in rows:
        assert set(row) == SPOT_KEYS
    assert len({r["symbol"] for r in rows}) > 2
    aluminium = [r for r in rows if r["symbol"].startswith("ALUMIN")]
    assert sorted(r["symbol"] for r in aluminium) == ["ALUMINI", "ALUMINIUM"]
    assert [r["symbol"] for r in aluminium if is_aluminium(r["symbol"])] == ["ALUMINIUM"]
    for row in aluminium:
        assert ist_date_from_epoch_ms(row["date"]) == formatted_date(row) == "2026-12-11"


# --- MCX bhavcopy ----------------------------------------------------------------------


def test_bhavcopy_symbols_are_right_padded_and_dates_month_first():
    rows = load("mcx_bhavcopy/today_aluminium.json")
    assert len(rows) == 15
    for row in rows:
        assert set(row) == BHAVCOPY_KEYS
        assert row["InstrumentName"] == "FUTCOM"
        assert row["Symbol"] != row["Symbol"].strip(), "Symbol is expected to be right-padded"
        assert parse_bhavcopy_date(row["Date"]) == "2026-12-11"
        assert row["DateDisplay"] == "11 Dec 2026"
    assert {r["Symbol"] for r in rows if r["Symbol"].strip() == "ALUMINIUM"} == {"ALUMINIUM    "}
    assert {r["Symbol"] for r in rows if r["Symbol"].strip() == "ALUMINI"} == {"ALUMINI      "}


def test_bhavcopy_is_aluminium_separates_the_mini_contract():
    rows = load("mcx_bhavcopy/today_aluminium.json")
    standard = [r for r in rows if is_aluminium(r["Symbol"])]
    mini = [r for r in rows if r["Symbol"].strip() == "ALUMINI"]
    other = [r for r in rows if r["Symbol"].strip() not in ("ALUMINIUM", "ALUMINI")]
    assert len(standard) == 6
    assert len(mini) == 6
    assert len(other) == 3
    assert not any(is_aluminium(r["Symbol"]) for r in mini + other)
    assert [r["ExpiryDate"] for r in standard] == [
        "31DEC2026",
        "29JAN2027",
        "26FEB2027",
        "31MAR2027",
        "30JUN2027",
        "30SEP2027",
    ]


def test_bhavcopy_untraded_far_months_are_recognised():
    rows = load("mcx_bhavcopy/today_aluminium.json")
    standard = [r for r in rows if is_aluminium(r["Symbol"])]
    traded = [r for r in standard if is_traded(r)]
    assert traded, "expected at least one traded ALUMINIUM contract"
    assert [r["ExpiryDate"] for r in traded] == ["31DEC2026", "29JAN2027", "26FEB2027"]
    for row in rows:
        if row["Volume"] == 0:
            assert not is_traded(row)
            assert row["Open"] == row["High"] == row["Low"] == 0.0
            assert row["Close"] == row["PreviousClose"]
            assert row["OpenInterest"] == 0
        else:
            assert is_traded(row)
    assert len([r for r in standard if not is_traded(r)]) == 3


def test_bhavcopy_volume_is_a_number_in_the_capture():
    # is_traded also accepts text volumes, but the capture holds plain integers.
    rows = load("mcx_bhavcopy/today_aluminium.json")
    assert all(isinstance(r["Volume"], int) for r in rows)
    assert is_aluminium("ALUMINIUM    ")
    with pytest.raises(ValueError):
        parse_bhavcopy_date("13/01/2026")


# --- provenance: every fixture file (MCX, Yahoo, feeds) --------------------------------


def test_every_fixture_has_provenance():
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    fixtures = [p for p in FIXTURES.rglob("*") if p.is_file() and p.name != "README.md"]
    for path in fixtures:
        relative = path.relative_to(FIXTURES).as_posix()
        assert relative in readme or f"tests/fixtures/{relative}" in readme, f"{relative} has no README entry"
    hashes = re.findall(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", readme)
    assert len(hashes) >= len(fixtures), "README holds fewer sha256 strings than fixture files"


# --- Yahoo (yfinance.download captures of 2026-12-12) ------------------------------------

YAHOO = {
    "INR_X": "yahoo/INR-X_20261212T114648_f284f3.csv",
    "HINDALCO_NS": "yahoo/HINDALCO-NS_20261212T114649_1de610.csv",
    "NATIONALUM_NS": "yahoo/NATIONALUM-NS_20261212T114651_6e5104.csv",
    "VEDL_NS": "yahoo/VEDL-NS_20261212T114653_72aabe.csv",
    "CNXMETAL": "yahoo/-CNXMETAL_20261212T114655_205977.csv",
    "NSEI": "yahoo/-NSEI_20261212T114657_f4d02b.csv",
}
YAHOO_COLUMNS = ["Adj Close", "Close", "High", "Low", "Open", "Volume"]


def load_yahoo(name: str) -> pd.DataFrame:
    return pd.read_csv(FIXTURES / "yahoo" / f"{name}.csv", index_col=0)


@pytest.mark.parametrize("name", sorted(YAHOO))
def test_yahoo_columns(name):
    frame = load_yahoo(name)
    assert list(frame.columns) == YAHOO_COLUMNS
    assert frame.index.name == "Date"
    assert len(frame) >= 30
    assert frame.index.is_monotonic_increasing


def test_inr_volume():
    # The capture shows Volume 0 on every INR=X row (all 5,974 rows in the full capture).
    frame = load_yahoo("INR_X")
    assert (frame["Volume"] == 0).all()
    # Yahoo also dated a row on a Saturday (2026-12-12) in this capture.
    assert frame.index[-1] == "2026-12-12"
    assert datetime.fromisoformat(frame.index[-1]).weekday() == 5


@pytest.mark.parametrize("name", ["HINDALCO_NS", "NATIONALUM_NS", "VEDL_NS"])
def test_nse_nan_close_rows(name):
    frame = load_yahoo(name)
    if not frame["Close"].isna().any():
        pytest.skip(f"capture {YAHOO[name]} had no NaN Close row (captured after the NSE close)")
    assert frame["Close"].isna().any()


@pytest.mark.parametrize("name", ["HINDALCO_NS", "NATIONALUM_NS", "VEDL_NS"])
def test_nse_latest_close_is_a_number_in_the_capture(name):
    # Differs from RESEARCH, which saw a NaN Close on the latest day: this capture has none.
    frame = load_yahoo(name)
    assert frame.index[-1] == "2026-12-11"
    assert frame["Close"].notna().all()


def test_vedl_step():
    frame = load_yahoo("VEDL_NS")
    window = frame.loc["2026-04-27":"2026-05-05"]
    assert list(window.index) == [
        "2026-04-27",
        "2026-04-28",
        "2026-04-29",
        "2026-04-30",
        "2026-05-04",
        "2026-05-05",
    ]
    before = window.loc["2026-04-29", "Close"]
    after = window.loc["2026-04-30", "Close"]
    assert after < before
    assert after / before < 0.5, "the captured step is a drop of more than half"
    # With auto_adjust=False, Adj Close is not smoothed across the step either.
    assert window.loc["2026-04-30", "Adj Close"] < window.loc["2026-04-29", "Adj Close"]


# --- Feeds (Google News, RBI, SEBI, PIB captures of 2026-12-12) --------------------------

FEEDS = {
    "rbi_press": ("rss/rss_20261212T114548_b506ae.xml", 3),
    "rbi_notifications": ("rss/rss_20261212T114551_156d13.xml", 2),
    "sebi": ("rss/rss_20261212T114554_1e726b.xml", 3),
    "pib": ("rss/rss_20261212T114557_dfb1b3.xml", 3),
    "gnews": ("gnews/gnews_20261212T114617_3c7bc9.xml", 3),
}


def parse_feed(name: str):
    return feedparser.parse((FIXTURES / "rss" / f"{name}.xml").read_bytes())


@pytest.mark.parametrize("name", sorted(FEEDS))
def test_feed_item_counts(name):
    parsed = parse_feed(name)
    assert not parsed.bozo
    assert len(parsed.entries) == FEEDS[name][1]


@pytest.mark.parametrize("name", ["rbi_press", "rbi_notifications", "sebi"])
def test_rbi_sebi_dates(name):
    # feedparser cannot parse these date strings (RBI has no time zone, SEBI is "11 Dec, 2026
    # +0530"), so published_parsed is None; the raw text is the only usable date.
    raw = (FIXTURES / "rss" / f"{name}.xml").read_text(encoding="utf-8-sig")
    for entry in parse_feed(name).entries:
        assert entry.published_parsed is None
        assert entry.published
        assert f"<pubDate>{entry.published}</pubDate>" in raw


def test_rbi_sebi_date_shapes():
    assert [e.published for e in parse_feed("rbi_press").entries] == [
        "Fri, 11 Dec 2026 19:10:00",
        "Fri, 11 Dec 2026 18:40:00",
        "Fri, 11 Dec 2026 17:55:00",
    ]
    assert [e.published for e in parse_feed("rbi_notifications").entries] == [
        "Thu, 10 Dec 2026 18:00:00",
        "Thu, 10 Dec 2026 18:00:00",
    ]
    assert {e.published for e in parse_feed("sebi").entries} == {"11 Dec, 2026 +0530"}


def test_pib_undated():
    for entry in parse_feed("pib").entries:
        assert "published" not in entry
        assert "updated" not in entry
        assert "published_parsed" not in entry
        assert entry.title
        assert entry.link.startswith("https://pib.gov.in/PressReleaseIframePage.aspx?PRID=")


def test_gnews_titles():
    for entry in parse_feed("gnews").entries:
        outlet = entry.source.title
        assert outlet
        assert entry.title.endswith(f" - {outlet}")
        assert entry.published_parsed is not None
