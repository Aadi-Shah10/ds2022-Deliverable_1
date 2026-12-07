"""Extract stage: read play-by-play records from a CSV (plain or gzipped)."""

from pathlib import Path

import pandas as pd

# Every column the later stages rely on. Extra columns in the source are ignored.
REQUIRED_COLUMNS = [
    "game_id", "play_id", "week", "game_date", "posteam", "defteam", "play_type",
    "down", "ydstogo", "yards_gained", "epa", "touchdown", "interception", "fumble_lost",
]


def extract(path: str | Path) -> pd.DataFrame:
    """Read the required columns from a play-by-play CSV.

    All values are read as strings so that the transform stage controls type
    conversion and can tell a missing value apart from an invalid one.
    Blank cells become NaN.

    Raises:
        FileNotFoundError: if ``path`` does not exist.
        ValueError: if any required column is missing from the file.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    header = pd.read_csv(path, nrows=0).columns
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise ValueError(f"Input is missing required columns: {missing}")

    return pd.read_csv(path, usecols=REQUIRED_COLUMNS, dtype=str)[REQUIRED_COLUMNS]
