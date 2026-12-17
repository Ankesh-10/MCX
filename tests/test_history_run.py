"""The tracer for plan 03-07: one update run with fakes writes MCX spot, six Yahoo series and the
review flags, and ``--steps`` selects a subset. Offline: a fake MCX session serves the spot fixture
bodies, a fake Yahoo fetch serves the committed frames, everything lives in tmp_path.

Research tool for personal use, not investment advice.
"""

import pytest
from test_update_isolation import World, ist

from mcx_research.pipeline import update
from mcx_research.pipeline.common import RunContext
from mcx_research.pipeline.flags import run_flags
from mcx_research.pipeline.spot import run_spot
from mcx_research.pipeline.update import EXIT_OK, Deps, run_update
from mcx_research.pipeline.yahoo import run_yahoo

STEP_NAMES = ["mcx_bhavcopy", "mcx_spot", "yahoo", "move_flags", "feeds", "google_news"]
SIX = ["INR=X", "HINDALCO.NS", "NATIONALUM.NS", "VEDL.NS", "^CNXMETAL", "^NSEI"]


def history_world(tmp_path) -> World:
    world = World.in_(tmp_path, moment=ist(2026, 12, 17, 19, 0))  # a weekday after 18:30 IST
    world.steps = ("mcx_spot", "yahoo", "move_flags")
    return world


def test_steps_names_and_functions():
    assert [name for name, _ in update.STEPS] == STEP_NAMES
    steps = dict(update.STEPS)
    assert steps["mcx_spot"] is run_spot
    assert steps["yahoo"] is run_yahoo
    assert steps["move_flags"] is run_flags


def test_tracer_run_writes_spot_yahoo_and_flags(tmp_path):
    world = history_world(tmp_path)

    assert world.run() == EXIT_OK

    log = world.rows("SELECT source, label, status FROM fetch_log ORDER BY log_id")
    sources = [r["source"] for r in log]
    assert sources.count("mcx_spot_backfill") == 2
    assert sorted(r["label"] for r in log if r["source"] == "yahoo") == sorted(SIX)
    assert sources.count("move_flags") == 1
    assert "feeds" not in sources and "mcx_bhavcopy" not in sources
    assert not any(s in ("rbi_press", "sebi", "pib_press", "google_news") for s in sources)
    assert {r["status"] for r in log} == {"ok"}
    # the three steps ran in STEPS order
    first = {s: sources.index(s) for s in ("mcx_spot_backfill", "yahoo", "move_flags")}
    assert first["mcx_spot_backfill"] < first["yahoo"] < first["move_flags"]

    assert world.rows("SELECT COUNT(*) AS n FROM mcx_spot_sessions")[0]["n"] > 0
    keys = {r["series_key"] for r in world.rows("SELECT DISTINCT series_key FROM series_daily")}
    assert keys == {f"yahoo:{s}" for s in SIX}
    assert world.rows("SELECT COUNT(*) AS n FROM history_backfill")[0]["n"] == 2
    assert world.rows("SELECT status FROM fetch_runs") == [{"status": "ok"}]
    # no network step ran: no feed or Google GET, and no bhavcopy request
    assert world.http.gets == []
    assert all(url.endswith("GetSpotMarketArchive") or "Spot" in url for s in world.mcx_sessions for url in s.gets)


def test_flagger_sees_the_stored_data(tmp_path):
    world = history_world(tmp_path)
    assert world.run() == EXIT_OK
    flags = {(r["series_key"], r["flag_date"]) for r in world.rows("SELECT series_key, flag_date FROM move_flags")}
    # the trimmed spot fixture jumps 184 -> 330 across its gap, so 2026-11-08 is flagged for review
    assert ("mcx_spot:ALUMINIUM", "2026-11-08") in flags
    # a seeded break is already blanked, so the VEDL 2026-04-30 fall is not flagged again
    assert ("yahoo:VEDL.NS", "2026-04-30") not in flags
    assert {r["status"] for r in world.rows("SELECT status FROM move_flags")} == {"open"}
    assert world.rows("SELECT message FROM fetch_log WHERE source = 'move_flags'") == [
        {"message": f"{len(flags)} new flag(s) need review"}
    ]


def test_run_without_steps_runs_every_step(tmp_path):
    world = history_world(tmp_path)
    world.steps = None
    run_update("cli", deps=world.deps())
    sources = {r["source"] for r in world.rows("SELECT source FROM fetch_log")}
    assert {"mcx_bhavcopy", "mcx_spot_backfill", "yahoo", "move_flags", "google_news", "rbi_press"} <= sources


def test_unknown_step_name_in_run_update_fails_before_opening_anything(tmp_path):
    world = history_world(tmp_path)
    with pytest.raises(ValueError):
        run_update("cli", deps=world.deps(), steps=["mcx_spot", "nonsense"])
    assert not world.db_path.exists()


def test_deps_yahoo_history_reaches_the_run_context(tmp_path, monkeypatch):
    seen = []

    def spy(ctx):
        seen.append(ctx)
        return []

    monkeypatch.setattr(update, "STEPS", [("yahoo", spy)])
    world = history_world(tmp_path)
    marker = object()
    deps = world.deps()
    deps.yahoo_history = marker
    run_update("cli", deps=deps, steps=["yahoo"])
    assert len(seen) == 1 and isinstance(seen[0], RunContext)
    assert seen[0].yahoo_history is marker


def test_deps_yahoo_history_defaults_to_none():
    assert Deps().yahoo_history is None


# --------------------------------------------------------------------------- #
# --steps on the command line
# --------------------------------------------------------------------------- #


def test_steps_argument_rejects_unknown_names_before_the_lock(tmp_path, capsys):
    lock = tmp_path / "update.lock"
    calls = []
    with pytest.raises(SystemExit) as raised:
        update.main(
            ["--steps", "mcx_spot,nonsense"], lock_path=lock, run=lambda *a, **k: calls.append(a) or 0
        )
    assert raised.value.code == 2
    assert calls == [] and not lock.exists()  # no lock was taken
    assert "nonsense" in capsys.readouterr().err


def test_steps_argument_rejects_an_empty_list(tmp_path):
    with pytest.raises(SystemExit) as raised:
        update.main(["--steps", ","], lock_path=tmp_path / "update.lock", run=lambda *a, **k: 0)
    assert raised.value.code == 2


def test_main_forwards_the_selection(tmp_path):
    calls = []

    def fake_run(started_by, steps=None):
        calls.append((started_by, steps))
        return 0

    code = update.main(
        ["--started-by", "cli", "--steps", "yahoo, mcx_spot"],
        lock_path=tmp_path / "update.lock", run=fake_run,
    )
    assert code == 0 and calls == [("cli", ["yahoo", "mcx_spot"])]


def test_main_without_steps_keeps_one_argument_runners_working(tmp_path):
    calls = []

    def one_arg(started_by):
        calls.append(started_by)
        return 0

    assert update.main([], lock_path=tmp_path / "update.lock", run=one_arg) == 0
    assert calls == ["cli"]


def test_default_run_passes_steps_to_run_update(monkeypatch):
    seen = []
    monkeypatch.setattr(update, "run_update", lambda started_by, **kw: seen.append((started_by, kw)) or 0)
    assert update._default_run("cli", ["yahoo"]) == 0
    assert update._default_run("cli") == 0
    assert seen == [("cli", {"steps": ["yahoo"]}), ("cli", {})]
