"""Entry point for update.bat: `python -m mcx_research.pipeline.update`.

Placeholder until build phase 1; it only checks that config loads.
"""

from mcx_research.config import load_watchlist


def main() -> None:
    watchlist = load_watchlist()
    enabled = [k for k, v in watchlist.get("instruments", {}).items() if v.get("enabled")]
    print(f"Watchlist loaded ({len(enabled)} instruments enabled). Loaders not built yet.")


if __name__ == "__main__":
    main()
