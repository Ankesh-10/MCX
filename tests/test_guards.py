"""Offline tests of the shared guard set and the one-time legacy state carry-over (WR-01). Never touches data/."""

import importlib.util
import json
import sys

from mcx_research.loaders import guards
from mcx_research.loaders.guards import (
    MCX_HARD_COOLDOWN_S,
    MCX_SOFT_COOLDOWN_S,
    carry_over_legacy_state,
    make_guards,
)
from mcx_research import paths
from mcx_research.paths import ROOT

NOW = 1_800_000_000.0  # fixed clock; its IST date is what the carried state is written for


def load_spike():
    spec = importlib.util.spec_from_file_location("source_spike_for_guards", ROOT / "scripts" / "source_spike.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def ist_date(now):
    from mcx_research.loaders.rate_guard import _ist_date

    return _ist_date(now)


def legacy_file(tmp_path, count=11):
    legacy = tmp_path / "legacy" / "rate_state.json"
    legacy.parent.mkdir()
    legacy.write_text(
        json.dumps({"mcx": {"ist_date": ist_date(NOW), "count": count, "last_request_at": NOW - 60,
                            "blocked_until": 0.0, "last_block_reason": None}}),
        encoding="utf-8",
    )
    return legacy


def test_make_guards_ignores_out_dir(tmp_path):
    ss = load_spike()
    a = ss.make_guards(tmp_path / "a", carry_over=False)
    b = ss.make_guards(tmp_path / "b", carry_over=False)
    for guard_set in (a, b):
        assert all(g.state_path == paths.RATE_STATE for g in guard_set.values())


def test_carry_over_copies_legacy_once(tmp_path):
    legacy = legacy_file(tmp_path)
    new = tmp_path / "data" / "rate_state.json"
    assert carry_over_legacy_state(new, legacy) is True
    assert new.read_bytes() == legacy.read_bytes()
    new.write_text('{"edited": true}', encoding="utf-8")
    assert carry_over_legacy_state(new, legacy) is False
    assert new.read_text(encoding="utf-8") == '{"edited": true}'
    assert legacy.exists()


def test_carry_over_without_legacy_is_a_noop(tmp_path):
    new = tmp_path / "data" / "rate_state.json"
    assert carry_over_legacy_state(new, tmp_path / "missing.json") is False
    assert not new.exists()


def test_carried_state_keeps_the_cap(tmp_path):
    legacy = legacy_file(tmp_path, count=11)
    new = tmp_path / "rate_state.json"
    assert carry_over_legacy_state(new, legacy)
    g = make_guards(new, clock=lambda: NOW, sleep=lambda s: None, carry_over=False)
    assert g["mcx"].remaining_today() == 1


def test_make_guards_carries_over_when_asked(tmp_path, monkeypatch):
    legacy = legacy_file(tmp_path, count=11)
    new = tmp_path / "rate_state.json"
    monkeypatch.setattr(guards, "LEGACY_RATE_STATE", legacy)
    g = make_guards(new, clock=lambda: NOW, sleep=lambda s: None, carry_over=True)
    assert new.read_bytes() == legacy.read_bytes()
    assert g["mcx"].remaining_today() == 1


def test_make_guards_without_carry_over_leaves_no_file(tmp_path):
    make_guards(tmp_path / "s.json", carry_over=False)
    assert not (tmp_path / "s.json").exists()


def test_make_guards_settings(tmp_path):
    g = make_guards(tmp_path / "s.json", carry_over=False)
    spec = {name: (x.min_interval_s, x.daily_cap, x.block_cooldown_s) for name, x in g.items()}
    assert spec == {
        "mcx": (10, 12, 600),
        "gnews": (8, None, 600),
        "rss": (3, None, 300),
        "yahoo": (2, None, 300),
    }
    assert MCX_SOFT_COOLDOWN_S == 120
    assert MCX_HARD_COOLDOWN_S == 600
    assert len({x.state_path for x in g.values()}) == 1
