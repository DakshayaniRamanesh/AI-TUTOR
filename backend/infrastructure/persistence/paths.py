"""Persistence paths. Set configuration before importing storage modules."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def get_data_root() -> Path:
    """Keep the desktop default; resolve relative overrides against the project."""
    configured = os.environ.get("KESTREL_DATA_ROOT")
    if not configured:
        return PROJECT_ROOT / "storage_data"
    path = Path(configured).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()
