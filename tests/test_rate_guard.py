"""Offline tests of the persistent rate guard: cap, interval, cooldown, IST day rollover."""

import os
from datetime import datetime, timezone

import pytest

from mcx_research.loaders import rate_guard
from mcx_research.loaders.rate_guard import GuardRefused, RateGuard


class FakeTime:
    """A fake clock plus a sleep that records its argument and advances the clock."""

    def __init__(self, start: float = 1_800_000_000.0):
        self.now = start
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make(tmp_path, ft, name="mcx", **kw):
    kw.setdefault("min_interval_s", 10)
    kw.setdefault("block_cooldown_s", 600)
    return RateGuard(tmp_path / "state.json", name, clock=ft.clock, sleep=ft.sleep, **kw)


def utc(y, mo, d, h, mi, s) -> float:
    return datetime(y, mo, d, h, mi, s, tzinfo=timezone.utc).timestamp()


def test_cap_allows_exactly_cap_then_refuses(tmp_path):
    ft = FakeTime()
    g = make(tmp_path, ft, daily_cap=12)
    assert g.remaining_today() == 12
    for _ in range(12):
        g.acquire()
        ft.advance(11)
    assert g.remaining_today() == 0
    with pytest.raises(GuardRefused, match="daily cap"):
        g.acquire()


def test_min_interval_sleeps_the_difference(tmp_path):
    ft = FakeTime()
    g = make(tmp_path, ft, min_interval_s=10)
    g.acquire()
    ft.advance(3)
    g.acquire()
    assert ft.sleeps == [7.0]
    ft.advance(10)
    g.acquire()
    assert ft.sleeps == [7.0]  # 10 s had passed, so no sleep


def test_block_cooldown_refuses_then_expires(tmp_path):
    ft = FakeTime()
    g = make(tmp_path, ft, block_cooldown_s=600)
    g.acquire()
    g.record_block("HTTP 403")
    ft.advance(100)
    with pytest.raises(GuardRefused) as exc:
        g.acquire()
    assert "HTTP 403" in str(exc.value)
    assert "500" in str(exc.value)  # seconds left
    ft.advance(500)
    g.acquire()  # cooldown over


def test_state_persists_across_instances(tmp_path):
    ft = FakeTime()
    first = make(tmp_path, ft, daily_cap=3, block_cooldown_s=600)
    first.acquire()
    ft.advance(11)
    first.acquire()
    first.record_block("HTTP 404")
    second = make(tmp_path, ft, daily_cap=3, block_cooldown_s=600)
    assert second.remaining_today() == 1
    with pytest.raises(GuardRefused, match="HTTP 404"):
        second.acquire()


def test_ist_day_rollover(tmp_path):
    ft = FakeTime(utc(2026, 12, 11, 18, 29, 59))
    g = make(tmp_path, ft, min_interval_s=0, daily_cap=1)
    g.acquire()
    with pytest.raises(GuardRefused, match="daily cap"):
        g.acquire()
    ft.now = utc(2026, 12, 11, 18, 30, 0)  # 00:00 IST on 12 Dec: new IST day
    assert g.remaining_today() == 1
    g.acquire()
    assert g.remaining_today() == 0
    with pytest.raises(GuardRefused, match="daily cap"):
        g.acquire()


def test_corrupt_state_fails_closed(tmp_path):
    ft = FakeTime()
    (tmp_path / "state.json").write_text("{not json", encoding="utf-8")
    g = make(tmp_path, ft)
    with pytest.raises(GuardRefused, match="state.json"):
        g.acquire()


def test_names_are_independent(tmp_path):
    ft = FakeTime()
    mcx = make(tmp_path, ft, "mcx", daily_cap=2)
    gnews = make(tmp_path, ft, "gnews", daily_cap=2)
    mcx.acquire()
    ft.advance(11)
    mcx.acquire()
    assert mcx.remaining_today() == 0
    assert gnews.remaining_today() == 2
    gnews.acquire()
    assert gnews.remaining_today() == 1


def test_state_write_is_atomic(tmp_path, monkeypatch):
    ft = FakeTime()
    g = make(tmp_path, ft)
    calls = []
    real_replace = os.replace

    def spy(src, dst):
        calls.append((os.fspath(src), os.fspath(dst)))
        # the temp file must hold complete JSON at the moment it is swapped in
        import json

        json.loads(open(src, encoding="utf-8").read())
        return real_replace(src, dst)

    monkeypatch.setattr(rate_guard.os, "replace", spy)
    g.acquire()
    assert len(calls) == 1
    src, dst = calls[0]
    assert os.path.dirname(src) == os.path.dirname(dst) == str(tmp_path)
    assert src != dst
    # no temp file left; the sidecar lock file is expected and never deleted
    assert sorted(p.name for p in tmp_path.iterdir()) == ["state.json", "state.json.lock"]


def test_clock_step_back_sleeps_at_most_min_interval(tmp_path):
    ft = FakeTime()
    g = make(tmp_path, ft, min_interval_s=10)
    g.acquire()
    ft.now -= 3600  # the clock stepped back an hour
    g.acquire()
    assert ft.sleeps and max(ft.sleeps) <= 10


def test_block_cooldown_is_required(tmp_path):
    with pytest.raises(TypeError):
        RateGuard(tmp_path / "state.json", "mcx", min_interval_s=10)


def test_record_block_custom_cooldown(tmp_path):
    ft = FakeTime()
    g = make(tmp_path, ft, min_interval_s=0)
    g.record_block("HTTP 429", cooldown_s=120)
    ft.advance(119)
    with pytest.raises(GuardRefused, match="HTTP 429"):
        g.acquire()
    ft.advance(2)
    g.acquire()  # 120 s are over


def test_shorter_cooldown_never_shortens_a_longer_one(tmp_path):
    ft = FakeTime()
    g = make(tmp_path, ft, min_interval_s=0)
    g.record_block("HTTP 403")  # 600 s
    until = ft.now + 600
    g.record_block("HTTP 429", cooldown_s=120)
    ft.advance(300)
    with pytest.raises(GuardRefused, match="HTTP 403"):
        g.acquire()
    import json

    state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert state["mcx"]["blocked_until"] == until
    assert state["mcx"]["last_block_reason"] == "HTTP 403"
