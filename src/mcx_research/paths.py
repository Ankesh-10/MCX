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
# Shared rate-guard state: one file for every runner (nightly run, spike runner, app button).
RATE_STATE = DATA_DIR / "rate_state.json"
# Where the Phase 1 spike kept it; copied to RATE_STATE once, never deleted.
LEGACY_RATE_STATE = RAW_DIR / "spike" / "rate_state.json"
# Run lock for the update pipeline (single running update at a time).
UPDATE_LOCK = DATA_DIR / "update.lock"
# Raw MCX bhavcopy captures of the nightly run (distinct from the spike's raw/spike/mcx_bhavcopy).
RAW_BHAVCOPY_DIR = RAW_DIR / "mcx_bhavcopy"
