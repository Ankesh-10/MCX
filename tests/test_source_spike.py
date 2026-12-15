"""Offline tests of scripts/source_spike.py: outcomes, append-only manifest, stop-on-block. No network."""

import importlib.util
import json
import socket
import sys
from pathlib import Path

import pytest

from mcx_research.loaders.rate_guard import RateGuard
from mcx_research.paths import ROOT

SCRIPT = ROOT / "scripts" / "source_spike.py"


def load_module():
    spec = importlib.util.spec_from_file_location("source_spike_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def ss():
    return load_module()


class Resp:
    def __init__(self, status=200, body=b"", ctype="application/json", url=None, location=None):
        self.status_code = status
        self.content = body if isinstance(body, bytes) else body.encode("utf-8")
        self.headers = {"content-type": ctype}
        if location is not None:
            self.headers["location"] = location
        self.url = url


class FakeSession:
    """Answers queued responses in order; records every request."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.calls.append((url, params))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        if item.url is None:
            item.url = url
        return item


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now

    def sleep(self, s):
        self.now += s


def make_guards(ss, out_dir, clock):
    return ss.make_guards(
        out_dir, clock=clock, sleep=clock.sleep, state_path=Path(out_dir) / "rate_state.json", carry_over=False
    )


def spot_json(n=2):
    rows = [
        {"symbol": "ALUMINIUM", "location": "RAIPUR", "date": "/Date(1796990082370)/", "todaysSpotPrice": "305.00"}
        for _ in range(n)
    ]
    return json.dumps({"IsSuccess": True, "Data": rows})


def test_import_opens_no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network connection attempted")

    monkeypatch.setattr(socket.socket, "connect", boom)
    mod = load_module()
    assert mod.build_parser() is not None


def test_help_lists_all_subcommands(ss):
    text = ss.build_parser().format_help()
    for name in ("mcx-spot", "mcx-bhavcopy", "mcx-asset", "mcx-bhavcopy-past", "yahoo", "gnews", "rss", "status"):
        assert name in text


def test_fetch_once_classifies_outcomes(ss, tmp_path):
    mcx = "https://www.mcxindia.com/GetSpotMarketArchive"
    other = "https://example.org/x"
    cases = [
        (mcx, Resp(200, spot_json()), "json", "ok"),
        (mcx, Resp(403, b"denied", "text/html"), "json", "blocked"),
        (mcx, Resp(404, b"nope", "text/html"), "json", "blocked"),
        (mcx, Resp(200, b"<html>challenge</html>", "text/html"), "json", "blocked"),
        (mcx, Resp(200, b'{"IsSuccess": true, "Data": []}'), "json", "empty"),
        (mcx, Resp(500, b"oops"), "json", "http_error"),
        (mcx, Resp(200, b"{not json"), "json", "parse_error"),
        (other, Resp(403, b"denied", "text/html"), "json", "http_error"),  # only MCX 403 is "blocked"
        (mcx, TimeoutError("timed out"), "json", "timeout"),
    ]
    for i, (url, resp, expect, want) in enumerate(cases):
        sess = FakeSession([resp])
        raw = tmp_path / "raw" / f"c{i}.bin"
        entry = ss.fetch_once(sess, url, expect=expect, raw_path=raw, source="s", subcommand="c", out_dir=tmp_path)
        assert entry["outcome"] == want, (i, entry)
        assert len(sess.calls) == 1  # exactly one request, no retry
        if not isinstance(resp, Exception):
            assert raw.read_bytes() == resp.content  # raw saved before/regardless of parsing
            assert entry["sha256"] and entry["bytes"] == len(resp.content)
            assert entry["raw_file"] == f"raw/c{i}.bin"
    big = FakeSession([Resp(200, b"x" * 50)])
    entry = ss.fetch_once(big, other, expect="any", max_bytes=10, raw_path=tmp_path / "big.bin")
    assert entry["outcome"] == "oversized" and entry["bytes"] == 50
    assert (tmp_path / "big.bin").exists()
    ok = ss.fetch_once(FakeSession([Resp(200, spot_json(3))]), mcx, raw_path=tmp_path / "r.json")
    assert ok["rows"] == 3


def test_manifest_is_append_only(ss, tmp_path):
    e1 = {"source": "a", "url": "u1", "outcome": "ok", "rows": 1}
    e2 = {"source": "b", "url": "u2", "outcome": "blocked", "rows": None}
    ss.append_manifest(tmp_path, e1)
    first_text = (tmp_path / "manifest.json").read_text(encoding="utf-8")
    ss.append_manifest(tmp_path, e2)
    text = (tmp_path / "manifest.json").read_text(encoding="utf-8")
    assert json.loads(text) == [e1, e2]
    first_item = first_text.rstrip()[:-1].rstrip()  # "[" + entry 1, without the closing bracket
    assert text.startswith(first_item)  # earlier entry preserved byte for byte
    assert sorted(p.name for p in tmp_path.iterdir()) == ["manifest.json"]  # temp file replaced, none left


def test_mcx_stops_after_first_block(ss, tmp_path):
    clock = Clock()
    sess = FakeSession([Resp(403, b"denied", "text/html")])
    code = ss.main(
        ["--out-dir", str(tmp_path), "mcx-spot"], mcx_session_factory=lambda: sess,
        guards=make_guards(ss, tmp_path, clock), clock=clock,
    )
    assert code == 2
    assert len(sess.calls) == 1  # the archive request only; no further MCX request in this run
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert [e["outcome"] for e in manifest] == ["warmup", "blocked"]

    never = FakeSession([])
    called = []
    code2 = ss.main(
        ["--out-dir", str(tmp_path), "mcx-bhavcopy"],
        mcx_session_factory=lambda: called.append(1) or never,
        guards=make_guards(ss, tmp_path, clock), clock=clock,
    )
    assert code2 != 0
    assert called == [] and never.calls == []  # refused before the session (warm-up) was even built


def test_gnews_stops_on_429(ss, tmp_path):
    clock = Clock()
    feed = b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title><item><title>a - b</title></item></channel></rss>'
    sess = FakeSession([Resp(200, feed, "application/xml"), Resp(429, b"slow down", "text/html")])
    code = ss.main(
        ["--out-dir", str(tmp_path), "gnews", "--query", "q one", "q two", "q three"],
        http_session=sess, guards=make_guards(ss, tmp_path, clock), clock=clock,
    )
    assert code == 2
    assert len(sess.calls) == 2  # third query never requested
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert [e["outcome"] for e in manifest] == ["ok", "http_error"]
    assert manifest[0]["rows"] == 1 and "q one" in manifest[0]["note"]


def test_raw_files_never_overwrite(ss, tmp_path):
    paths = {ss.new_raw_path(tmp_path, "yahoo", "INR=X", "csv") for _ in range(20)}
    assert len(paths) == 20
    p = ss.new_raw_path(tmp_path, "yahoo", "INR=X", "csv")
    p.write_bytes(b"1")
    assert ss.new_raw_path(tmp_path, "yahoo", "INR=X", "csv") != p


def test_status_require_all(ss, tmp_path, capsys):
    clock = Clock()
    guards = make_guards(ss, tmp_path, clock)

    def run():
        capsys.readouterr()
        code = ss.main(["--out-dir", str(tmp_path), "status", "--require-all"], guards=guards, clock=clock)
        return code, capsys.readouterr().out

    code, out = run()
    assert code == 1
    missing = [l for l in out.splitlines() if l.startswith("missing:")]
    assert len(missing) == 1
    for name in ("mcx-spot", "mcx-bhavcopy", "yahoo", "gnews", "rss", "mcx-bhavcopy-past"):
        assert name in missing[0]
    nxt = [l for l in out.splitlines() if l.startswith("mcx next allowed:")]
    assert len(nxt) == 1 and nxt[0].endswith("IST")

    def add(source, outcome="ok", url="u", params=None):
        ss.append_manifest(tmp_path, {"source": source, "subcommand": "x", "url": url, "params": params or {},
                                      "fetched_at_utc": "2026-12-12T00:00:00Z", "outcome": outcome, "rows": 1})

    add("mcx-spot-archive")
    add("mcx-bhavcopy")
    for t in ss.YAHOO_DEFAULT:
        add("yahoo", params={"ticker": t})
    add("gnews")
    for u in ss.RSS_DEFAULT[:3]:
        add("rss", url=u)
    add("rss-extra", url=ss.RSS_DEFAULT[3])  # an extra probe never satisfies a default feed
    code, out = run()
    assert code == 1
    line = [l for l in out.splitlines() if l.startswith("missing:")][0]
    assert line == "missing: rss, mcx-bhavcopy-past"

    add("rss", url=ss.RSS_DEFAULT[3])
    add("mcx-bhavcopy-past", outcome="blocked")  # a past-date attempt counts whatever its outcome
    code, out = run()
    assert code == 0 and "missing:" not in out

    # cap used up: next allowed is 00:00 IST of the next IST date
    for _ in range(12):
        guards["mcx"].acquire()
    add("rss", outcome="http_error", url=ss.RSS_DEFAULT[0])  # a later failure does not undo an earlier ok
    code, out = run()
    assert code == 0
    guards["mcx"].record_block("HTTP 403")
    assert guards["mcx"].next_allowed_at() > clock.now


def test_rss_url_override(ss, tmp_path):
    clock = Clock()
    feed = b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title><item><title>x</title></item></channel></rss>'
    a = "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3&reg=3"
    b = "https://pib.gov.in/RssMain.aspx?ModId=9"
    sess = FakeSession([Resp(200, feed, "application/xml", url=a + "&x=1"), Resp(200, b"<html>no feed</html>", "text/html")])
    code = ss.main(
        ["--out-dir", str(tmp_path), "rss", "--url", a, "--url", b],
        http_session=sess, guards=make_guards(ss, tmp_path, clock), clock=clock,
    )
    assert [c[0] for c in sess.calls] == [a, b]  # exactly these two, none of the four defaults
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert [e["source"] for e in manifest] == ["rss-extra", "rss-extra"]
    assert manifest[0]["final_url"] == a + "&x=1"
    assert manifest[0]["rows"] == 1
    assert code in (0, 1)

    bad = FakeSession([])
    for url in ("http://www.pib.gov.in/x", "https://evil.example.com/x", "https://www.pib.gov.in.evil.com/x"):
        c = ss.main(["--out-dir", str(tmp_path / "bad"), "rss", "--url", url], http_session=bad,
                    guards=make_guards(ss, tmp_path / "bad", clock), clock=clock)
        assert c == 2
    assert bad.calls == []


def test_two_out_dirs_share_the_cap(ss, tmp_path):
    """WR-01: the state path does not depend on --out-dir, so a block in one run refuses the other."""
    clock = Clock()
    shared = tmp_path / "shared_state.json"
    run_a = ss.make_guards(tmp_path / "a", clock=clock, sleep=clock.sleep, state_path=shared, carry_over=False)
    run_b = ss.make_guards(tmp_path / "b", clock=clock, sleep=clock.sleep, state_path=shared, carry_over=False)
    run_a["mcx"].record_block("HTTP 403")
    from mcx_research.loaders.rate_guard import GuardRefused

    with pytest.raises(GuardRefused, match="blocked"):
        run_b["mcx"].acquire()


# ---- WR-06 (MCX soft blocks) and WR-10 (redirect allowlist) through the shared fetcher


def _mcx_run(ss, tmp_path, clock, item, cmd="mcx-spot"):
    sess = FakeSession([item])
    code = ss.main(
        ["--out-dir", str(tmp_path), cmd], mcx_session_factory=lambda: sess,
        guards=make_guards(ss, tmp_path, clock), clock=clock,
    )
    return code, sess


def test_mcx_429_leaves_guard_in_cooldown(ss, tmp_path):
    clock = Clock()
    code, sess = _mcx_run(ss, tmp_path, clock, Resp(429, b"slow down", "text/html"))
    assert code == 1  # a failure, not a hard block
    assert len(sess.calls) == 1
    guard = make_guards(ss, tmp_path, clock)["mcx"]
    assert guard.next_allowed_at() == pytest.approx(clock.now + 120, abs=1)

    never = FakeSession([])
    built = []
    code2 = ss.main(
        ["--out-dir", str(tmp_path), "mcx-spot"], mcx_session_factory=lambda: built.append(1) or never,
        guards=make_guards(ss, tmp_path, clock), clock=clock,
    )
    assert code2 == 3 and built == [] and never.calls == []  # refused, no GET


def test_mcx_5xx_is_soft_block(ss, tmp_path):
    clock = Clock()
    _mcx_run(ss, tmp_path, clock, Resp(503, b"down", "text/html"))
    assert make_guards(ss, tmp_path, clock)["mcx"].next_allowed_at() == pytest.approx(clock.now + 120, abs=1)


def test_mcx_timeout_is_soft_block(ss, tmp_path):
    clock = Clock()
    code, sess = _mcx_run(ss, tmp_path, clock, TimeoutError("timed out"))
    assert code == 1 and len(sess.calls) == 1
    assert make_guards(ss, tmp_path, clock)["mcx"].next_allowed_at() == pytest.approx(clock.now + 120, abs=1)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest[-1]["outcome"] == "timeout" and manifest[-1]["cooldown"] == "soft"


def test_mcx_403_still_hard_block(ss, tmp_path):
    clock = Clock()
    code, _ = _mcx_run(ss, tmp_path, clock, Resp(403, b"denied", "text/html"))
    assert code == 2
    assert make_guards(ss, tmp_path, clock)["mcx"].next_allowed_at() == pytest.approx(clock.now + 600, abs=1)


def test_soft_block_never_shortens_a_hard_one(ss, tmp_path):
    clock = Clock()
    guard = make_guards(ss, tmp_path, clock)["mcx"]
    guard.record_block("HTTP 403")
    until = guard.next_allowed_at()
    guard.record_block("HTTP 429", cooldown_s=120)
    assert guard.next_allowed_at() == until


def test_mcx_redirect_is_not_followed(ss, tmp_path):
    clock = Clock()
    code, sess = _mcx_run(ss, tmp_path, clock, Resp(302, b"", "text/html", location="https://www.mcxindia.com/x"))
    assert len(sess.calls) == 1
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest[-1]["outcome"] == "too_many_redirects" and manifest[-1]["cooldown"] == "soft"
    assert manifest[-1]["raw_file"] is None


def test_rss_redirect_off_allowlist_not_parsed(ss, tmp_path):
    clock = Clock()
    url = "https://www.rbi.org.in/pressreleases_rss.xml"
    sess = FakeSession([Resp(302, b"<html>moved</html>", "text/html", location="https://evil.example/x")])
    code = ss.main(
        ["--out-dir", str(tmp_path), "rss", "--url", url], http_session=sess,
        guards=make_guards(ss, tmp_path, clock), clock=clock,
    )
    assert code == 2
    assert [c[0] for c in sess.calls] == [url]  # the evil host was never requested
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest[-1]["outcome"] == "disallowed_redirect"
    assert manifest[-1]["raw_file"] is None and manifest[-1]["rows"] is None
    assert "entries=" not in manifest[-1]["note"]
    assert list((tmp_path / "rss").iterdir()) == []  # no raw file written


def test_rss_redirect_to_allowed_host_is_followed_and_rate_limited(ss, tmp_path):
    clock = Clock()
    feed = b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title><item><title>x</title></item></channel></rss>'
    first = "https://rbi.org.in/pressreleases_rss.xml"
    second = "https://www.rbi.org.in/pressreleases_rss.xml"
    sess = FakeSession([Resp(301, b"", "text/html", location=second), Resp(200, feed, "application/xml")])
    start = clock.now
    code = ss.main(
        ["--out-dir", str(tmp_path), "rss", "--url", first], http_session=sess,
        guards=make_guards(ss, tmp_path, clock), clock=clock,
    )
    assert code == 0
    assert [c[0] for c in sess.calls] == [first, second]
    assert clock.now - start >= 3  # the second GET waited the rss guard's interval
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest[-1]["hops"] == 1 and manifest[-1]["rows"] == 1


def test_gnews_redirect_to_other_host_refused(ss, tmp_path):
    clock = Clock()
    sess = FakeSession([Resp(302, b"", "text/html", location="https://evil.example/rss")])
    code = ss.main(
        ["--out-dir", str(tmp_path), "gnews", "--query", "q one", "q two"], http_session=sess,
        guards=make_guards(ss, tmp_path, clock), clock=clock,
    )
    assert code == 2
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest[0]["outcome"] == "disallowed_redirect"
    assert all("evil.example" not in c[0] for c in sess.calls)


def test_get_never_auto_follows_redirects(ss, tmp_path):
    seen = []

    class Spy(FakeSession):
        def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
            seen.append(allow_redirects)
            return super().get(url, params=params, headers=headers, timeout=timeout, allow_redirects=allow_redirects)

    ss.fetch_once(Spy([Resp(200, spot_json())]), "https://www.mcxindia.com/x", raw_path=tmp_path / "r.json")
    assert seen == [False]
