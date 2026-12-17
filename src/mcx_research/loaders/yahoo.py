"""Yahoo daily prices through yfinance: one request per symbol, frame to bars and actions.

Rules (03-CONTEXT D-05, 03-RESEARCH Pattern 4):

- The call is ``Ticker.history(interval="1d", auto_adjust=False, actions=True, repair=False,
  keepna=False)``. The stored price is the raw ``Close``; ``Adj Close`` is never read, stored
  or returned. Dividends and splits come from the ``Dividends`` and ``Stock Splits`` columns of
  that same frame, so no second request is made.
- yfinance's timezone cache is pre-seeded, so the library never falls back to the ``info``
  property (a full extra request that risks a spam-block). ``info``, ``Ticker.dividends``,
  ``Ticker.splits`` and ``Ticker.actions`` are never touched.
- Dates are exchange-local calendar dates: the index time zone is dropped, not converted, so a
  bar is never moved to its UTC day. Rows with a NaN or non-positive Close give no price bar (their
  dividends and splits are kept); no date after today (India) is returned.
- yfinance is imported inside the functions, so importing this module never touches the network.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from datetime import date, datetime

import pandas as pd

SYMBOL_RE = re.compile(r"^[A-Z0-9^=.\-]{1,20}$")


class YahooFetchError(Exception):
    """A Yahoo fetch gave nothing usable; reason is a short machine code."""

    reason = "fetch_failed"

    def __init__(self, message: str, reason: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if reason is not None:
            self.reason = reason


class YahooRateLimited(YahooFetchError):
    """Yahoo refused the request because of its rate limit."""

    reason = "rate_limited"


class YahooNoData(YahooFetchError):
    """Yahoo returned no prices for the symbol (unknown symbol, delisted, or an empty window)."""

    reason = "no_data"


def validate_symbol(symbol: str) -> str:
    """The symbol when it is a plain Yahoo ticker; ValueError otherwise (no injection into the library)."""
    if not isinstance(symbol, str) or SYMBOL_RE.fullmatch(symbol) is None:
        raise ValueError(f"not a valid Yahoo symbol: {symbol!r}")
    return symbol


def _class_names(exc: BaseException) -> set[str]:
    return {cls.__name__ for cls in type(exc).__mro__}


def fetch_daily(
    symbol: str,
    exchange_tz: str,
    *,
    start: date | str | None = None,
    timeout: int = 30,
    ticker_factory: Callable[[str], object] | None = None,
    tz_cache: object | None = None,
) -> pd.DataFrame:
    """One daily history frame (tz-naive local dates as the index) for one symbol.

    ``start`` None asks for the whole history (period="max"); a date asks from that day on.
    ``ticker_factory`` and ``tz_cache`` are injectable so tests never touch the network or the
    real cache folder.
    """
    validate_symbol(symbol)
    import yfinance  # lazy: importing this module must not touch the library

    # a rate limit must raise instead of coming back as an empty frame
    yfinance.config.debug.hide_exceptions = False

    cache = tz_cache if tz_cache is not None else yfinance.cache.get_tz_cache()
    if cache.lookup(symbol) is None:
        # known timezone: closes the fallback that would read the info property
        cache.store(symbol, exchange_tz)

    factory = ticker_factory if ticker_factory is not None else yfinance.Ticker
    kwargs: dict[str, object] = {
        "interval": "1d",
        "auto_adjust": False,
        "actions": True,
        "repair": False,
        "keepna": False,
        "timeout": timeout,
    }
    if start is None:
        kwargs["period"] = "max"
    else:
        kwargs["start"] = start
    try:
        frame = factory(symbol).history(**kwargs)
    except YahooFetchError:
        raise
    except Exception as exc:  # the library's own classes are matched by name
        names = _class_names(exc)
        if "YFRateLimitError" in names:
            raise YahooRateLimited(f"{symbol}: Yahoo rate limit ({exc})") from exc
        if "YFPricesMissingError" in names:
            raise YahooNoData(f"{symbol}: Yahoo has no prices ({exc})") from exc
        raise YahooFetchError(f"{symbol}: Yahoo fetch failed ({type(exc).__name__}: {exc})") from exc
    if frame is None or len(frame) == 0:
        raise YahooNoData(f"{symbol}: Yahoo returned an empty frame")
    frame = frame.copy()
    index = pd.DatetimeIndex(frame.index)
    if index.tz is not None:
        index = index.tz_localize(None)  # drop the zone, keep the exchange-local wall clock
    frame.index = index
    return frame


def _number(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _price(value: object) -> float | None:
    number = _number(value)
    return None if number is None else round(number, 4)


def _as_date(value: date | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def frame_to_rows(
    df: pd.DataFrame, series_key: str, today_ist: date | str
) -> tuple[list[dict], list[dict], list[str]]:
    """(bars, actions, warnings) from one history frame.

    Bar keys: series_key, trade_date, open, high, low, close, volume. Action keys: series_key,
    action_date, kind ("dividend" or "split"), value. Adj Close is ignored.
    """
    today = _as_date(today_ist)
    warnings: list[str] = []
    bars: list[dict] = []
    actions: list[dict] = []
    seen: set[str] = set()
    future = 0
    no_close = 0
    for stamp, row in df.sort_index().iterrows():
        day = pd.Timestamp(stamp).date()
        if day > today:
            future += 1
            continue
        iso = day.isoformat()
        if iso in seen:
            warnings.append(f"{series_key}: repeated date {iso}; the later row replaced the earlier")
            bars[:] = [b for b in bars if b["trade_date"] != iso]
            actions[:] = [a for a in actions if a["action_date"] != iso]
        seen.add(iso)

        close = _price(row.get("Close"))
        if close is not None and close > 0:
            volume = _number(row.get("Volume"))
            bars.append(
                {
                    "series_key": series_key,
                    "trade_date": iso,
                    "open": _price(row.get("Open")),
                    "high": _price(row.get("High")),
                    "low": _price(row.get("Low")),
                    "close": close,
                    "volume": int(volume) if volume is not None else None,
                }
            )
        else:
            no_close += 1

        dividend = _number(row.get("Dividends"))
        if dividend:
            actions.append({"series_key": series_key, "action_date": iso, "kind": "dividend", "value": dividend})
        split = _number(row.get("Stock Splits"))
        if split:
            actions.append({"series_key": series_key, "action_date": iso, "kind": "split", "value": split})
    if future:
        warnings.append(f"{series_key}: dropped {future} row(s) dated after today ({today.isoformat()})")
    if no_close:
        warnings.append(f"{series_key}: {no_close} row(s) without a positive Close gave no price bar")
    return bars, actions, warnings
