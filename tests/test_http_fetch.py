"""Offline tests of loaders/http_fetch.py (WR-06 hard/soft MCX blocks, WR-10 redirect allowlist)."""

import pytest

from mcx_research.loaders.http_fetch import Fetched, fetch, is_mcx_url

MCX = "https://www.mcxindia.com/GetSpotMarketArchive"
RBI = "https://www.rbi.org.in/pressreleases_rss.xml"
OTHER = "https://example.org/x"


class R:
    def __init__(self, status=200, body=b"", ctype="application/json", location=None, url=None):
        self.status_code = status
        self.content = body if isinstance(body, bytes) else body.encode("utf-8")
        self.headers = {"content-type": ctype}
        if location is not None:
            self.headers["location"] = location
        self.url = url


class Fake:
    """Answers queued responses (or raises queued exceptions); records every call."""

    def __init__(self, *items):
        self.items = list(items)
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        self.calls.append({"url": url, "params": params, "allow_redirects": allow_redirects, "timeout": timeout})
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def rbi_only(url: str) -> bool:
    return url.startswith("https://www.rbi.org.in/")


def test_ok_json():
    sess = Fake(R(200, b'{"Data": []}'))
    out = fetch(sess, MCX, expect="json")
    assert isinstance(out, Fetched)
    assert out.outcome == "ok" and out.cooldown is None
    assert out.body == b'{"Data": []}' and out.status == 200 and out.hops == 0
    assert len(sess.calls) == 1


def test_empty_body_is_empty():
    assert fetch(Fake(R(200, b"")), OTHER, expect="any").outcome == "empty"


def test_redirect_to_allowed_host_is_followed():
    sess = Fake(R(302, location="https://www.rbi.org.in/x"), R(200, b"<rss/>", "application/xml"))
    calls = []
    out = fetch(sess, RBI, expect="any", allowed=rbi_only, before_request=lambda: calls.append(1))
    assert out.outcome == "ok"
    assert out.final_url == "https://www.rbi.org.in/x" or out.final_url.endswith("/x")
    assert out.hops == 1
    assert len(calls) == 2  # before_request ran for the hop as well
    assert [c["url"] for c in sess.calls] == [RBI, "https://www.rbi.org.in/x"]


def test_params_only_on_the_first_request():
    sess = Fake(R(302, location="https://www.rbi.org.in/x"), R(200, b"ok"))
    fetch(sess, RBI, params={"a": 1}, expect="any", allowed=rbi_only)
    assert sess.calls[0]["params"] == {"a": 1}
    assert sess.calls[1]["params"] is None


def test_redirect_to_other_host_is_refused():
    sess = Fake(R(301, b"<html>moved</html>", "text/html", location="https://evil.example/feed"))
    out = fetch(sess, RBI, expect="any", allowed=rbi_only)
    assert out.outcome == "disallowed_redirect"
    assert len(sess.calls) == 1
    assert out.body == b"" and out.bytes_total == 0
    assert "evil.example" in out.note


def test_redirect_to_plain_http_is_refused():
    sess = Fake(R(302, location="http://www.rbi.org.in/x"))
    out = fetch(sess, RBI, expect="any", allowed=rbi_only)
    assert out.outcome == "disallowed_redirect"
    assert len(sess.calls) == 1


def test_default_allowlist_is_same_host_https():
    ok = Fake(R(302, location="https://example.org/y"), R(200, b"fine"))
    assert fetch(ok, OTHER, expect="any").outcome == "ok"
    bad = Fake(R(302, location="https://other.example/y"))
    assert fetch(bad, OTHER, expect="any").outcome == "disallowed_redirect"


def test_redirect_loop_stops():
    hops = [R(302, location="https://www.rbi.org.in/a"), R(302, location="https://www.rbi.org.in/b")] * 3
    sess = Fake(*hops)
    out = fetch(sess, RBI, expect="any", allowed=rbi_only, max_hops=3)
    assert out.outcome == "too_many_redirects"
    assert len(sess.calls) == 4
    assert out.body == b""


def test_relative_location_is_resolved():
    sess = Fake(R(302, location="/rss.xml"), R(200, b"<rss/>"))
    out = fetch(sess, "https://www.rbi.org.in/dir/page", expect="any", allowed=rbi_only)
    assert out.outcome == "ok"
    assert sess.calls[1]["url"] == "https://www.rbi.org.in/rss.xml"

    off = Fake(R(302, location="//evil.example/rss.xml"))
    assert fetch(off, "https://www.rbi.org.in/dir/page", expect="any", allowed=rbi_only).outcome == "disallowed_redirect"


def test_zero_hops_makes_any_redirect_too_many():
    sess = Fake(R(302, location="https://www.mcxindia.com/elsewhere"))
    out = fetch(sess, MCX, max_hops=0)
    assert out.outcome == "too_many_redirects" and out.cooldown == "soft"
    assert len(sess.calls) == 1


@pytest.mark.parametrize(
    "resp",
    [
        R(403, b"denied", "text/html"),
        R(404, b"nope", "text/html"),
        R(200, b"<html>challenge</html>", "text/html"),
        R(200, b"\xef\xbb\xbf  <!DOCTYPE html><html>", "application/json"),
    ],
)
def test_mcx_hard_blocks(resp):
    out = fetch(Fake(resp), MCX, expect="json")
    assert (out.outcome, out.cooldown) == ("blocked", "hard")


@pytest.mark.parametrize(
    "item,outcome",
    [
        (R(429, b"slow", "text/html"), "http_error"),
        (R(503, b"down", "text/html"), "http_error"),
        (R(500, b"oops"), "http_error"),
        (TimeoutError("timed out"), "timeout"),
        (ConnectionResetError("reset"), "http_error"),
    ],
)
def test_mcx_soft_blocks(item, outcome):
    out = fetch(Fake(item), MCX, expect="json")
    assert (out.outcome, out.cooldown) == (outcome, "soft")


def test_mcx_html_for_html_expected_is_fine():
    out = fetch(Fake(R(200, b"<html>page</html>", "text/html")), MCX, expect="html")
    assert (out.outcome, out.cooldown) == ("ok", None)


def test_other_host_statuses():
    out = fetch(Fake(R(403, b"denied", "text/html")), OTHER, expect="json")
    assert (out.outcome, out.cooldown, out.status) == ("http_error", None, 403)
    out = fetch(Fake(R(429, b"slow", "text/html")), OTHER, expect="json")
    assert (out.outcome, out.cooldown, out.status) == ("http_error", None, 429)
    out = fetch(Fake(TimeoutError("t")), OTHER, expect="json")
    assert (out.outcome, out.cooldown) == ("timeout", None)
    out = fetch(Fake(R(200, b"<html>x</html>", "text/html")), OTHER, expect="json")
    assert out.outcome == "ok"  # parsing belongs to the caller; only MCX HTML is a block


def test_oversized():
    out = fetch(Fake(R(200, b"x" * 50)), OTHER, expect="any", max_bytes=10)
    assert out.outcome == "oversized"
    assert out.body == b"x" * 10 and out.bytes_total == 50


def test_every_get_disables_auto_redirects():
    sess = Fake(R(302, location="https://www.rbi.org.in/a"), R(200, b"ok"))
    fetch(sess, RBI, expect="any", allowed=rbi_only, timeout=7)
    assert [c["allow_redirects"] for c in sess.calls] == [False, False]
    assert all(c["timeout"] == 7 for c in sess.calls)


def test_no_retry_after_failure():
    for item in (TimeoutError("t"), R(503), R(429), R(500)):
        sess = Fake(item, R(200, b"{}"))
        fetch(sess, MCX)
        assert len(sess.calls) == 1


def test_is_mcx_url():
    assert is_mcx_url(MCX)
    assert not is_mcx_url("https://www.mcxindia.com.evil.example/x")
    assert not is_mcx_url(OTHER)
