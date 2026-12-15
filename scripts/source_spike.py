"""Throttled live capture of each India-only v1 source into data/raw/spike.

Research tool for personal use, not investment advice.

Throttled: MCX blocks bursts (RESEARCH Pitfall 1). Every MCX, Google News and official-feed
request goes through a persistent RateGuard (state in data/rate_state.json, shared with every runner). MCX gets
10 s between requests, at most 12 per IST calendar day (the library warm-up counts), one
request per attempt (no retries), a 600 s refusal after the first 403 / 404 / HTML-for-JSON, and a
120 s refusal after a 429, 5xx, timeout or connection error. Redirects are never followed
automatically: each Location must pass the caller's https allowlist (WR-10).

Every response is saved as raw bytes BEFORE any parsing; manifest.json is append-only.
Importing this module opens no network connection (network libraries are imported inside
the functions that use them).

Run: python -X utf8 scripts/source_spike.py [--out-dir DIR] SUBCOMMAND [options]
Exit codes: 0 ok, 1 status incomplete / a non-block failure, 2 blocked, disallowed URL or refused redirect, 3 refused.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import textwrap
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, urlparse
from zoneinfo import ZoneInfo

from mcx_research import FRAMING_LINE
from mcx_research.loaders import http_fetch
from mcx_research.loaders.guards import MCX_HARD_COOLDOWN_S, MCX_SOFT_COOLDOWN_S
from mcx_research.loaders.guards import make_guards as _make_shared_guards
from mcx_research.loaders.rate_guard import GuardRefused
from mcx_research.paths import RATE_STATE, RAW_DIR

IST = ZoneInfo("Asia/Kolkata")

MCX_HOST = http_fetch.MCX_HOST
MCX_BASE = f"https://{MCX_HOST}"
MCX_SPOT_PAGE = f"{MCX_BASE}/market-data/spot-market-price"
MCX_JSON_HEADERS = {
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": MCX_SPOT_PAGE,
}
MCX_BHAV_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Referer": f"{MCX_BASE}/market-data/bhavcopy",
}
BHAV_DIV_RE = re.compile(r'<div[^>]+id=["\']bhavcopy-data["\'][^>]*>(.*?)</div>', re.DOTALL)

MAX_MCX_PER_DAY = 12
MCX_COOLDOWN_S = MCX_HARD_COOLDOWN_S  # kept for the printed hard-block message

YAHOO_DEFAULT = ["INR=X", "HINDALCO.NS", "NATIONALUM.NS", "VEDL.NS", "^CNXMETAL", "^NSEI"]
GNEWS_DEFAULT = ["MCX aluminium", "aluminium price India", "India aluminium import duty"]
RSS_DEFAULT = [
    "https://rbi.org.in/pressreleases_rss.xml",
    "https://rbi.org.in/notifications_rss.xml",
    "https://www.sebi.gov.in/sebirss.xml",
    "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3",
]
RSS_ALLOWED_HOSTS = {"pib.gov.in", "www.pib.gov.in", "rbi.org.in", "www.rbi.org.in", "www.sebi.gov.in"}

PAST_ENDPOINTS = ["/GetDateWiseBhavCopy", "/market-data/bhavcopy/GetDateWiseBhavCopy"]
DATE_FORMATS = {
    "ddmmyyyy": "%d%m%Y",
    "dd/mm/yyyy": "%d/%m/%Y",
    "mm/dd/yyyy": "%m/%d/%Y",
    "yyyymmdd": "%Y%m%d",
    "yyyy-mm-dd": "%Y-%m-%d",
}

SUBDIRS = ["mcx_spot", "mcx_bhavcopy", "yahoo", "gnews", "rss"]
OK_OUTCOMES = {"ok", "empty"}


# --------------------------------------------------------------------------- helpers


def _utc_iso(now: float | None = None) -> str:
    dt = datetime.now(timezone.utc) if now is None else datetime.fromtimestamp(now, timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _ist_text(ts: float) -> str:
    return datetime.fromtimestamp(ts, IST).strftime("%Y-%m-%d %H:%M")


def new_raw_path(out_dir: Path, subdir: str, source: str, ext: str) -> Path:
    """A raw-file path that never exists yet: <source>_<UTC yyyymmddTHHMMSS>_<6 hex>.<ext>."""
    folder = Path(out_dir) / subdir
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", source)
    while True:
        path = folder / f"{safe}_{stamp}_{secrets.token_hex(3)}.{ext}"
        if not path.exists():
            return path


def _json_data_rows(obj) -> list | None:
    """The row list inside an MCX envelope ({"Data": [...]} or {"Data": {"Data": [...]}}), else None."""
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        data = obj.get("Data", obj.get("data"))
        if isinstance(data, dict):
            data = data.get("Data", data.get("data"))
        if isinstance(data, list):
            return data
        if "Data" in obj or "IsSuccess" in obj:
            return []  # envelope with no rows (IsSuccess false, Data null)
    return None


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def append_manifest(out_dir: Path, entry: dict) -> None:
    """Append one entry to manifest.json (a JSON list). Existing text is never rewritten or dropped."""
    path = Path(out_dir) / "manifest.json"
    item = textwrap.indent(json.dumps(entry, indent=2, ensure_ascii=False), "  ")
    if not path.exists():
        _atomic_write_text(path, "[\n" + item + "\n]\n")
        return
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    existing = json.loads(text)  # raises on a corrupt manifest: never overwrite what we cannot read
    if not isinstance(existing, list):
        raise ValueError(f"{path} is not a JSON list")
    body = text.rstrip()
    if not body.endswith("]"):
        raise ValueError(f"{path} does not end with ']'")
    body = body[:-1].rstrip()
    sep = "\n" if not existing else ",\n"
    _atomic_write_text(path, body + sep + item + "\n]\n")


def read_manifest(out_dir: Path) -> list[dict]:
    path = Path(out_dir) / "manifest.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def fetch_once(
    session,
    url: str,
    *,
    params: dict | None = None,
    headers: dict | None = None,
    expect: str = "json",
    timeout: float = 30,
    max_bytes: int = 20_000_000,
    raw_path: Path,
    source: str = "",
    subcommand: str = "",
    out_dir: Path | None = None,
    allowed=None,
    max_hops: int = 0,
    before_request=None,
) -> dict:
    """One request per hop through http_fetch.fetch, no retry. Raw bytes are written BEFORE any parsing.

    Returns the manifest fields. outcome is one of ok, empty, http_error, blocked, oversized,
    parse_error, timeout, disallowed_redirect, too_many_redirects. For www.mcxindia.com, 403, 404
    and HTML where JSON was expected count as blocked (cooldown "hard"); 429, 5xx, timeouts and
    connection errors carry cooldown "soft". max_hops=0 (the default) follows no redirect.
    """
    entry = {
        "source": source,
        "subcommand": subcommand,
        "url": url,
        "params": params or {},
        "fetched_at_utc": _utc_iso(),
        "http_status": None,
        "bytes": 0,
        "sha256": None,
        "raw_file": None,
        "outcome": None,
        "rows": None,
        "note": "",
        "cooldown": None,
        "hops": 0,
    }
    got = http_fetch.fetch(
        session, url, params=params, headers=headers, expect=expect, timeout=timeout,
        max_bytes=max_bytes, allowed=allowed, max_hops=max_hops, before_request=before_request,
    )
    entry["outcome"] = got.outcome
    entry["note"] = got.note
    entry["cooldown"] = got.cooldown
    entry["hops"] = got.hops
    if got.status is None:  # an exception: nothing was received, nothing to save
        return entry
    entry["http_status"] = got.status
    entry["content_type"] = got.content_type
    entry["final_url"] = got.final_url
    if got.outcome in ("disallowed_redirect", "too_many_redirects"):
        return entry  # no body was read, so no raw file

    body = got.body
    raw_path = Path(raw_path)
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_bytes(body)  # raw first, before any parsing
    entry["bytes"] = got.bytes_total
    entry["sha256"] = hashlib.sha256(body).hexdigest()
    base = Path(out_dir) if out_dir is not None else raw_path.parent
    try:
        entry["raw_file"] = raw_path.relative_to(base).as_posix()
    except ValueError:
        entry["raw_file"] = raw_path.name

    if got.outcome == "ok" or got.outcome == "empty":
        if expect == "json":
            try:
                obj = json.loads(body.decode("utf-8-sig"))
            except (ValueError, UnicodeDecodeError) as exc:
                entry["outcome"] = "parse_error"
                entry["note"] = f"not JSON: {exc}"[:300]
                return entry
            rows = _json_data_rows(obj)
            entry["rows"] = None if rows is None else len(rows)
            entry["outcome"] = "empty" if rows is not None and len(rows) == 0 else "ok"
    return entry


def _ms_to_ist_date(value) -> str | None:
    m = re.search(r"/Date\((-?\d+)\)/", str(value))
    if not m:
        return None
    return datetime.fromtimestamp(int(m.group(1)) / 1000, IST).date().isoformat()


def _spot_note(raw_path: Path, entry: dict) -> None:
    obj = json.loads(Path(raw_path).read_bytes().decode("utf-8-sig"))
    rows = _json_data_rows(obj) or []
    dates = sorted({d for d in (_ms_to_ist_date(r.get("date")) for r in rows if isinstance(r, dict)) if d})
    locs = sorted({str(r.get("location")) for r in rows if isinstance(r, dict) and r.get("location")})
    entry["rows"] = len(rows)
    entry["note"] = (
        f"rows={len(rows)}; earliest={dates[0] if dates else None}; latest={dates[-1] if dates else None}; "
        f"distinct_dates={len(dates)}; locations={locs}"
    )


def _feed_note(body: bytes, entry: dict) -> None:
    import feedparser

    feed = feedparser.parse(body)
    entries = feed.entries
    entry["rows"] = len(entries)
    first = entries[0] if entries else {}
    raw_date = first.get("published") or first.get("updated")
    title = (first.get("title") or "")[:120]
    entry["first_title"] = title
    entry["note"] = (
        f"entries={len(entries)}; first_date_raw={raw_date!r}; "
        f"published_parsed_none={first.get('published_parsed') is None if entries else None}; "
        f"final_url={entry.get('final_url')}; content_type={entry.get('content_type')}; first_title={title!r}"
    )
    if not entries and entry["outcome"] == "ok":
        entry["outcome"] = "empty"


# --------------------------------------------------------------------------- runner


class Runner:
    """Holds the out-dir, guards and sessions; every network request goes through here."""

    def __init__(self, out_dir, guards, *, mcx_session_factory=None, http_session=None, clock=time.time,
                 yahoo_download=None):
        self.out_dir = Path(out_dir)
        self.guards = guards
        self._mcx_factory = mcx_session_factory or _real_mcx_session
        self._http = http_session
        self.clock = clock
        self._yahoo_download = yahoo_download
        self._mcx_session = None
        self.mcx_stopped = False
        for sub in SUBDIRS:
            (self.out_dir / sub).mkdir(parents=True, exist_ok=True)

    # -- manifest + console
    def record(self, entry: dict) -> dict:
        append_manifest(self.out_dir, entry)
        print(
            f"  [{entry['outcome']}] {entry['source']} HTTP={entry['http_status']} rows={entry['rows']} "
            f"bytes={entry['bytes']} -> {entry['raw_file']}"
        )
        return entry

    def http(self):
        if self._http is None:
            import requests

            self._http = requests.Session()
            self._http.headers.update({"User-Agent": "mcx-research-spike/0.1 (personal research tool)"})
        return self._http

    # -- MCX
    def mcx_session(self):
        """Warm-up counts as one MCX request: acquire() first, then get_session() performs it."""
        if self._mcx_session is None:
            self.guards["mcx"].acquire()
            self._mcx_session = self._mcx_factory()
            self.record(
                {
                    "source": "mcx-warmup", "subcommand": "mcx", "url": MCX_SPOT_PAGE, "params": {},
                    "fetched_at_utc": _utc_iso(), "http_status": None, "bytes": 0, "sha256": None,
                    "raw_file": None, "outcome": "warmup", "rows": None,
                    "note": "one GET performed inside mcxdata.session.get_session(); response not visible",
                }
            )
        return self._mcx_session

    def mcx_fetch(self, *, subcommand, source, path, params, headers, expect, subdir, ext, enrich=None):
        """One guarded MCX request. Returns the recorded entry. Sets mcx_stopped on any non-ok outcome."""
        session = self.mcx_session()
        self.guards["mcx"].acquire()
        raw_path = new_raw_path(self.out_dir, subdir, source, ext)
        url = MCX_BASE + path
        entry = fetch_once(
            session, url, params=params, headers=headers, expect=expect, raw_path=raw_path,
            source=source, subcommand=subcommand, out_dir=self.out_dir, max_hops=0,  # MCX never needs a redirect
        )
        block_anyway = False
        if enrich is not None and entry["outcome"] in OK_OUTCOMES:
            try:
                block_anyway = bool(enrich(raw_path, entry))
            except Exception as exc:  # parse trouble must never lose the saved raw file
                entry["outcome"] = "parse_error"
                entry["note"] = f"{type(exc).__name__}: {exc}"[:300]
        self.record(entry)
        if entry["outcome"] == "blocked" or block_anyway:
            reason = f"{entry['http_status'] or entry['outcome']} from {url}"
            self.guards["mcx"].record_block(reason)
            print(f"MCX blocked ({entry['http_status']}): stopping MCX for {MCX_COOLDOWN_S} s")
            self.mcx_stopped = True
            entry["_blocked"] = True
        elif entry.get("cooldown") == "soft":
            reason = f"{entry['http_status'] or entry['outcome']} from {url}"
            self.guards["mcx"].record_block(reason, cooldown_s=MCX_SOFT_COOLDOWN_S)
            print(f"MCX soft block ({entry['http_status'] or entry['outcome']}): stopping MCX for {MCX_SOFT_COOLDOWN_S} s")
            self.mcx_stopped = True
        elif entry["outcome"] not in OK_OUTCOMES:
            self.mcx_stopped = True  # oversized / other failure: do not push further
        return entry

    # -- non-MCX
    def http_fetch(self, *, guard, subcommand, source, url, params, headers, expect, subdir, ext, enrich=None,
                   note_prefix="", allowed=None, max_hops=0):
        raw_path = new_raw_path(self.out_dir, subdir, re.sub(r"\W+", "-", source), ext)
        entry = fetch_once(
            self.http(), url, params=params, headers=headers, expect=expect, raw_path=raw_path,
            source=source, subcommand=subcommand, out_dir=self.out_dir, allowed=allowed, max_hops=max_hops,
            before_request=self.guards[guard].acquire,  # every hop is rate-limited too
        )
        if enrich is not None and entry["outcome"] in OK_OUTCOMES:
            try:
                enrich(raw_path.read_bytes(), entry)
            except Exception as exc:
                entry["outcome"] = "parse_error"
                entry["note"] = f"{type(exc).__name__}: {exc}"[:300]
        if note_prefix:
            entry["note"] = note_prefix + entry["note"]
        return self.record(entry)


def _real_mcx_session():
    from mcxdata.session import get_session

    session, _kind = get_session()
    return session


def make_guards(out_dir: Path, clock=time.time, sleep=time.sleep, *, state_path=None, carry_over=None) -> dict:
    """The shared guard set. out_dir does not decide the state path (WR-01): every runner uses data/rate_state.json."""
    return _make_shared_guards(state_path or RATE_STATE, clock=clock, sleep=sleep, carry_over=carry_over)


# --------------------------------------------------------------------------- sub-commands


def _exit_for(entries: list[dict]) -> int:
    if any(e.get("_blocked") or e["outcome"] == "disallowed_redirect" for e in entries):
        return 2
    return 0 if all(e["outcome"] in OK_OUTCOMES for e in entries) else 1


def cmd_mcx_spot(r: Runner, args) -> int:
    today = datetime.fromtimestamp(r.clock(), IST).strftime("%d/%m/%Y")
    plan = [
        ("mcx-spot-archive", "/GetSpotMarketArchive",
         {"Product": "ALUMINIUM", "Location": "ALL", "fromDate": "01/01/2016", "toDate": today,
          "Session": "0", "culture": "en"}),
        ("mcx-spot-pre2016", "/GetSpotMarketArchive",
         {"Product": "ALUMINIUM", "Location": "ALL", "fromDate": "01/01/2005", "toDate": "31/12/2015",
          "Session": "0", "culture": "en"}),
        ("mcx-spot-recent", "/GetSpotMarketPrice", {"culture": "en"}),
    ]
    done: list[dict] = []
    for source, path, params in plan:
        entry = r.mcx_fetch(
            subcommand="mcx-spot", source=source, path=path, params=params, headers=MCX_JSON_HEADERS,
            expect="json", subdir="mcx_spot", ext="json", enrich=_spot_note,
        )
        done.append(entry)
        if r.mcx_stopped:
            break
    return _exit_for(done)


def _bhav_enrich(raw_path: Path, entry: dict) -> bool:
    html = Path(raw_path).read_bytes().decode("utf-8", errors="replace")
    m = BHAV_DIV_RE.search(html)
    if not m:
        entry["outcome"] = "parse_error"
        entry["note"] = "page has no #bhavcopy-data div (possible challenge page or layout change)"
        return True  # treat like a soft block: start the cooldown
    payload = m.group(1).strip()
    json_path = Path(raw_path).with_suffix(".json")
    json_path.write_text(payload, encoding="utf-8")
    if not payload or payload == "null":
        entry["outcome"] = "empty"
        entry["rows"] = 0
        entry["note"] = "bhavcopy-data div is empty"
        return False
    rows = json.loads(payload)
    alu = [
        x for x in rows
        if isinstance(x, dict) and str(x.get("InstrumentName", "")).strip() == "FUTCOM"
        and str(x.get("Symbol", "")).strip() in ("ALUMINIUM", "ALUMINI")
    ]
    entry["rows"] = len(rows)
    entry["note"] = f"total_rows={len(rows)}; futcom_aluminium_rows={len(alu)}; json_file={json_path.name}"
    return False


def cmd_mcx_bhavcopy(r: Runner, args) -> int:
    entry = r.mcx_fetch(
        subcommand="mcx-bhavcopy", source="mcx-bhavcopy", path="/market-data/bhavcopy", params=None,
        headers=MCX_BHAV_HEADERS, expect="html", subdir="mcx_bhavcopy", ext="html", enrich=_bhav_enrich,
    )
    return _exit_for([entry])


def valid_asset_path(path: str) -> bool:
    return (
        path.startswith("/assets/") and ".." not in path and "//" not in path
        and "?" not in path and "#" not in path and "\\" not in path and ":" not in path
    )


def cmd_mcx_asset(r: Runner, args) -> int:
    """Fetch one or more /assets/ files (--path is repeatable so one warm-up serves them all)."""
    for path in args.path:
        if not valid_asset_path(path):
            print(f"refused path (only /assets/... on {MCX_HOST} is allowed): {path}", file=sys.stderr)
            return 2
    done: list[dict] = []
    for path in args.path:
        ext = Path(path).suffix.lstrip(".") or "bin"
        entry = r.mcx_fetch(
            subcommand="mcx-asset", source="mcx-asset", path=path, params=None,
            headers={"Accept": "*/*", "Referer": f"{MCX_BASE}/market-data/bhavcopy"}, expect="any",
            subdir="mcx_bhavcopy", ext=ext,
        )
        done.append(entry)
        if r.mcx_stopped:
            break
    return _exit_for(done)


def _past_enrich(raw_path: Path, entry: dict) -> bool:
    obj = json.loads(Path(raw_path).read_bytes().decode("utf-8-sig"))
    rows = _json_data_rows(obj) or []
    alu = [x for x in rows if isinstance(x, dict) and str(x.get("Symbol", "")).strip() in ("ALUMINIUM", "ALUMINI")]
    dates = sorted({str(x.get("Date")) for x in rows if isinstance(x, dict) and x.get("Date")})
    entry["rows"] = len(rows)
    entry["note"] = f"rows={len(rows)}; aluminium_rows={len(alu)}; distinct_Date_values={dates[:5]}"
    return False


def cmd_mcx_bhavcopy_past(r: Runner, args) -> int:
    day = datetime.strptime(args.date, "%Y-%m-%d")
    rendered = day.strftime(DATE_FORMATS[args.date_format])
    entry = r.mcx_fetch(
        subcommand="mcx-bhavcopy-past", source="mcx-bhavcopy-past", path=args.endpoint,
        params={"InstrumentName": args.instrument, "fromDate": rendered},
        headers={"Accept": MCX_JSON_HEADERS["Accept"], "X-Requested-With": "XMLHttpRequest",
                 "Referer": MCX_BHAV_HEADERS["Referer"]},
        expect="json", subdir="mcx_bhavcopy", ext="json", enrich=_past_enrich,
    )
    return _exit_for([entry])


def cmd_yahoo(r: Runner, args) -> int:
    import pandas as pd

    download = r._yahoo_download
    if download is None:
        import yfinance

        download = yfinance.download
    done: list[dict] = []
    for ticker in args.tickers:
        r.guards["yahoo"].acquire()
        source = f"yahoo:{ticker}"
        params = {"period": "max", "interval": "1d", "auto_adjust": False, "multi_level_index": False}
        entry = {
            "source": "yahoo", "subcommand": "yahoo", "url": f"yfinance.download({ticker})",
            "params": {"ticker": ticker, **params}, "fetched_at_utc": _utc_iso(), "http_status": None,
            "bytes": 0, "sha256": None, "raw_file": None, "outcome": None, "rows": None, "note": "",
        }
        try:
            df = download(ticker, progress=False, timeout=30, **params)
        except Exception as exc:
            entry["outcome"] = "timeout" if "timeout" in type(exc).__name__.lower() else "http_error"
            entry["note"] = f"{type(exc).__name__}: {exc}"[:300]
            done.append(r.record(entry))
            continue
        raw_path = new_raw_path(r.out_dir, "yahoo", re.sub(r"\W+", "-", ticker), "csv")
        df.to_csv(raw_path)  # the frame as-is, index included, before computing anything
        data = raw_path.read_bytes()
        entry["bytes"] = len(data)
        entry["sha256"] = hashlib.sha256(data).hexdigest()
        entry["raw_file"] = raw_path.relative_to(r.out_dir).as_posix()
        entry["rows"] = int(len(df))
        if len(df) == 0:
            entry["outcome"] = "empty"
            entry["note"] = "no rows returned"
        else:
            idx = pd.to_datetime(df.index)
            nan_close = int(df["Close"].isna().sum()) if "Close" in df else None
            zero_vol = int((df["Volume"] == 0).sum()) if "Volume" in df else None
            entry["outcome"] = "ok"
            entry["note"] = (
                f"first={idx.min().date()}; last={idx.max().date()}; nan_close_rows={nan_close}; "
                f"zero_volume_rows={zero_vol}; columns={list(df.columns)}"
            )
        done.append(r.record(entry))
    return _exit_for(done)


def check_gnews_url(url: str) -> bool:
    p = urlparse(url)
    return p.scheme == "https" and (p.hostname or "").lower() == "news.google.com" and not p.username


def cmd_gnews(r: Runner, args) -> int:
    done: list[dict] = []
    for query in args.query:
        url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
        entry = r.http_fetch(
            guard="gnews", subcommand="gnews", source="gnews", url=url, params=None, headers=None,
            expect="xml", subdir="gnews", ext="xml", enrich=_feed_note, note_prefix=f"query={query!r}; ",
            allowed=check_gnews_url, max_hops=3,
        )
        done.append(entry)
        if entry["http_status"] == 429:
            r.guards["gnews"].record_block("HTTP 429 from news.google.com")
            print("Google News answered 429: skipping the remaining queries")
            entry["_blocked"] = True
            break
    return _exit_for(done)


def check_rss_url(url: str) -> bool:
    p = urlparse(url)
    return p.scheme == "https" and (p.hostname or "").lower() in RSS_ALLOWED_HOSTS and not p.username


def cmd_rss(r: Runner, args) -> int:
    extra = bool(args.url)
    urls = args.url if extra else RSS_DEFAULT
    for url in urls:
        if not check_rss_url(url):
            print(f"refused URL (https on pib.gov.in, rbi.org.in or www.sebi.gov.in only): {url}", file=sys.stderr)
            return 2
    done = [
        r.http_fetch(
            guard="rss", subcommand="rss", source="rss-extra" if extra else "rss", url=url, params=None,
            headers=None, expect="any" if extra else "xml", subdir="rss", ext="xml", enrich=_feed_note,
            allowed=check_rss_url, max_hops=3,
        )
        for url in urls
    ]
    return _exit_for(done)


# --------------------------------------------------------------------------- status


def _latest_by(entries: list[dict], key) -> dict:
    out = {}
    for e in entries:
        k = key(e)
        if k is not None:
            out[k] = e  # manifest order is chronological: the last one wins
    return out


def cmd_status(r: Runner, args) -> int:
    entries = read_manifest(r.out_dir)
    latest = _latest_by(entries, lambda e: (e["source"], e["url"] if e["source"] in ("rss", "rss-extra", "gnews", "yahoo", "mcx-asset") else ""))
    for (source, url), e in sorted(latest.items(), key=lambda kv: kv[0]):
        label = source if not url else f"{source} {url}"
        print(f"{label}: {e['outcome']} rows={e['rows']} at {e['fetched_at_utc']}")
    if not entries:
        print("manifest is empty")

    def ok(source, pred=lambda e: True):
        return any(e["source"] == source and e["outcome"] == "ok" and pred(e) for e in entries)

    missing: list[str] = []
    if not ok("mcx-spot-archive"):
        missing.append("mcx-spot")
    if not ok("mcx-bhavcopy"):
        missing.append("mcx-bhavcopy")
    if not all(ok("yahoo", lambda e, t=t: e["params"].get("ticker") == t) for t in YAHOO_DEFAULT):
        missing.append("yahoo")
    if not ok("gnews"):
        missing.append("gnews")
    if not all(ok("rss", lambda e, u=u: e["url"] == u) for u in RSS_DEFAULT):
        missing.append("rss")
    if not any(e["source"] == "mcx-bhavcopy-past" for e in entries):
        missing.append("mcx-bhavcopy-past")

    if not missing:
        print("status: all required sources captured")
        return 0
    print("missing: " + ", ".join(missing))
    try:
        nxt = _ist_text(r.guards["mcx"].next_allowed_at())
    except GuardRefused:
        nxt = "unknown (rate_state.json unreadable)"
    print(f"mcx next allowed: {nxt} IST")
    return 1


# --------------------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="source_spike.py",
        description=f"Throttled live capture of each v1 source into data/raw/spike. {FRAMING_LINE}",
    )
    p.add_argument("--out-dir", type=Path, default=RAW_DIR / "spike", help="default: data/raw/spike")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("mcx-spot", help="MCX spot archive 2016-today, pre-2016 depth probe, recent spot (3 requests + warm-up)")
    sub.add_parser("mcx-bhavcopy", help="today's MCX bhavcopy page (1 request + warm-up)")
    a = sub.add_parser("mcx-asset", help="save one /assets/ file from www.mcxindia.com (to read page JS)")
    a.add_argument("--path", required=True, action="append", help="repeatable; must start with /assets/")
    b = sub.add_parser("mcx-bhavcopy-past", help="one GET /GetDateWiseBhavCopy probe")
    b.add_argument("--date", required=True, help="YYYY-MM-DD")
    b.add_argument("--date-format", required=True, choices=sorted(DATE_FORMATS))
    b.add_argument("--instrument", default="FUTCOM")
    b.add_argument(
        "--endpoint", default=PAST_ENDPOINTS[1], choices=PAST_ENDPOINTS,
        help="BhavCopy.js builds the URL as location.pathname + '/GetDateWiseBhavCopy' (page-relative, default); "
             "the first live probe used the root-relative form and got MCX's own 404 page",
    )
    y = sub.add_parser("yahoo", help="Yahoo daily prices, one yfinance.download call per ticker")
    y.add_argument("--tickers", nargs="+", default=YAHOO_DEFAULT)
    g = sub.add_parser("gnews", help="Google News RSS queries, 8 s apart, stop on 429")
    g.add_argument("--query", nargs="+", default=GNEWS_DEFAULT)
    s = sub.add_parser("rss", help="RBI, SEBI and PIB feeds (or only the given --url values)")
    s.add_argument("--url", action="append", default=[], help="repeatable; fetched as source rss-extra")
    st = sub.add_parser("status", help="latest outcome per source; --require-all exits 1 if anything is missing")
    st.add_argument("--require-all", action="store_true")
    return p


COMMANDS = {
    "mcx-spot": cmd_mcx_spot,
    "mcx-bhavcopy": cmd_mcx_bhavcopy,
    "mcx-asset": cmd_mcx_asset,
    "mcx-bhavcopy-past": cmd_mcx_bhavcopy_past,
    "yahoo": cmd_yahoo,
    "gnews": cmd_gnews,
    "rss": cmd_rss,
    "status": cmd_status,
}


def main(argv=None, *, mcx_session_factory=None, http_session=None, guards=None, clock=time.time,
         yahoo_download=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    print(FRAMING_LINE)
    args = build_parser().parse_args(argv)
    out_dir = Path(args.out_dir)
    runner = Runner(
        out_dir, guards or make_guards(out_dir, clock=clock), mcx_session_factory=mcx_session_factory,
        http_session=http_session, clock=clock, yahoo_download=yahoo_download,
    )
    try:
        code = COMMANDS[args.cmd](runner, args)
    except GuardRefused as exc:
        print(f"refused: {exc}")
        return 3
    if args.cmd == "status" and not args.require_all:
        return 0
    return code


if __name__ == "__main__":
    sys.exit(main())
