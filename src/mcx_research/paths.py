"""Project paths, resolved from the repository root so scripts work from any folder."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
EXPORTS_DIR = DATA_DIR / "exports"
LOGS_DIR = ROOT / "logs"
DB_PATH = DATA_DIR / "mcx_research.db"
EVENTS_SEED = DATA_DIR / "events_seed.csv"
