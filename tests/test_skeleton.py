from mcx_research.config import load_settings, load_watchlist
from mcx_research.paths import DB_PATH, ROOT


def test_root_is_project_folder():
    assert (ROOT / "pyproject.toml").exists()
    assert DB_PATH == ROOT / "data" / "mcx_research.db"


def test_config_loads():
    assert load_settings()["model"]["train_end"] == "2025-12-31"
    assert load_watchlist()["instruments"]["mcx_aluminium"]["enabled"] is True
