import os
from pathlib import Path

# Repo root. The built UI and .env are found from here, so they
# don't depend on the directory the app is started from.
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def data_dir() -> Path:
    """Where the app writes files (the price cache, debug dumps): PF_DATA_DIR, else the repo root."""
    return Path(os.environ.get("PF_DATA_DIR") or PROJECT_ROOT)
