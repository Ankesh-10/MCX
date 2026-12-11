"""Load settings and the watchlist from config/*.toml."""

import tomllib
from pathlib import Path

from mcx_research.paths import CONFIG_DIR


def _load(name: str, config_dir: Path = CONFIG_DIR) -> dict:
    with open(config_dir / name, "rb") as f:
        return tomllib.load(f)


def load_settings(config_dir: Path = CONFIG_DIR) -> dict:
    return _load("settings.toml", config_dir)


def load_watchlist(config_dir: Path = CONFIG_DIR) -> dict:
    return _load("watchlist.toml", config_dir)
