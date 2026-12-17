"""A malformed feed URL is one item's error, not a crashed feeds step (02 security re-audit F-2).
Offline.

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import pytest

from mcx_research.pipeline.feeds import _host_of
from test_update_isolation import FEED_BODIES, FEED_URLS, FakeResponse, World

pytestmark = pytest.mark.usefixtures("feeds_only_steps")

MALFORMED = ["https://[::1", "https://[", "https://exa mple.org:99999999999/x"]


@pytest.mark.parametrize("url", MALFORMED + ["", "not a url"])
def test_host_of_never_raises(url):
    assert isinstance(_host_of(url), str)


def test_unparseable_url_gives_an_empty_host():
    assert _host_of("https://[::1") == ""
    assert _host_of("https://www.sebi.gov.in/sebirss.xml") == "www.sebi.gov.in"


@pytest.mark.parametrize("bad_url", MALFORMED)
def test_malformed_url_is_that_items_error_and_other_feeds_run(tmp_path, bad_url):
    watchlist = {
        "feeds": {
            "broken": {"publisher": "RBI", "url": bad_url, "enabled": True},
            "sebi": {"publisher": "SEBI", "url": FEED_URLS["sebi"], "enabled": True},
        }
    }
    world = World.in_(tmp_path, watchlist=watchlist)
    world.steps = None  # STEPS is already limited to the feeds step by feeds_only_steps
    world.http.routes[FEED_URLS["sebi"]] = FakeResponse(200, FEED_BODIES["sebi"], "text/xml")

    world.run()  # must not raise

    log = {
        r["source"]: (r["status"], r["reason"])
        for r in world.rows("SELECT source, status, reason FROM fetch_log")
    }
    assert log["broken"] == ("error", "disallowed_url")
    assert log["sebi"] == ("ok", None)
    assert "step_crashed" not in {r["reason"] for r in world.rows("SELECT reason FROM fetch_log")}
    assert world.http.gets == [FEED_URLS["sebi"]]  # the bad URL was never requested
