"""Build the small, fixed sample in data/sample/ from the full 2025 play-by-play file.

Run once (on the host) to regenerate the sample:
    python scripts/make_sample.py data/play_by_play_2025.csv.gz data/sample/pbp_sample.csv
"""

import sys

import pandas as pd

# Columns the pipeline needs; keeping only these keeps the sample small and readable.
COLUMNS = [
    "game_id", "play_id", "week", "game_date", "posteam", "defteam", "play_type",
    "down", "ydstogo", "yards_gained", "epa", "touchdown", "interception", "fumble_lost",
]
# Four Week 1 games -> eight teams.
GAMES = ["2025_01_DAL_PHI", "2025_01_KC_LAC", "2025_01_BAL_BUF", "2025_01_DET_GB"]


def main(src: str, dest: str) -> None:
    df = pd.read_csv(src, usecols=COLUMNS, low_memory=False)
    sample = df[df["game_id"].isin(GAMES)][COLUMNS]
    sample.to_csv(dest, index=False)
    print(f"wrote {len(sample)} rows to {dest}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
