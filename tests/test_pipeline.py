"""Automated tests for the NFL ETL pipeline.

Most tests use tests/fixtures/plays_small.csv, a hand-made 10-row input:

    play  team  type   yards  epa    notes
    1     AAA   pass   10     0.5
    2     AAA   run    2      -0.3
    2     AAA   run    2      -0.3   exact duplicate of play 2 -> removed
    3     AAA   pass   25     2.0    touchdown, explosive pass
    4     AAA   punt   40     0.1    not a scrimmage play -> filtered
    5     BBB   run    12     1.0    explosive run
    6     BBB   pass   (blank) 0.2   missing yards_gained -> rejected
    7     BBB   pass   0      abc    invalid epa -> rejected
    8     BBB   pass   0      -2.5   interception
    9     (blank row, e.g. a timeout) -> filtered

Expected summary (worked out by hand):
    AAA: 3 plays, pass rate 2/3, 37 yards -> 12.333/play, EPA 2.2 -> 0.733/play,
         success 2/3, explosive 1/3, 1 TD, 0 turnovers
    BBB: 2 plays, pass rate 1/2, 12 yards -> 6.0/play, EPA -1.5 -> -0.75/play,
         success 1/2, explosive 1/2, 0 TD, 1 turnover
"""

import json
from pathlib import Path

import pandas as pd
import pytest

from nfl_etl.extract import REQUIRED_COLUMNS, extract
from nfl_etl.load import load
from nfl_etl.pipeline import run_pipeline
from nfl_etl.transform import (
    SUMMARY_COLUMNS,
    add_derived_fields,
    convert_types,
    remove_duplicates,
    transform,
    validate_records,
)

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "plays_small.csv"
SAMPLE = ROOT / "data" / "sample" / "pbp_sample.csv"
EXPECTED_SAMPLE_SUMMARY = ROOT / "data" / "expected" / "team_offense_summary.csv"


# 1. Extraction ---------------------------------------------------------------

def test_extract_reads_all_records_and_required_fields():
    """The 10-row fixture yields 10 records with exactly the required columns."""
    df = extract(FIXTURE)
    assert len(df) == 10
    assert list(df.columns) == REQUIRED_COLUMNS
    assert df.loc[0, "posteam"] == "AAA"
    assert df.loc[0, "yards_gained"] == "10.0"  # still text until transform


def test_extract_rejects_file_without_required_columns(tmp_path):
    """A CSV missing required columns raises a clear ValueError."""
    bad = tmp_path / "bad.csv"
    bad.write_text("game_id,play_id\nG1,1\n")
    with pytest.raises(ValueError, match="missing required columns"):
        extract(bad)


# 2. Transformation -----------------------------------------------------------

def test_remove_duplicates_keeps_one_copy_of_each_play():
    """Play 2 appears twice in the fixture; only one copy remains."""
    df = remove_duplicates(extract(FIXTURE))
    assert len(df) == 9
    assert (df["play_id"] == "2").sum() == 1


def test_derived_fields_have_correct_values():
    """Success, explosive and turnover flags follow the documented rules."""
    raw = pd.DataFrame({
        "game_id": ["G"] * 4, "play_id": ["1", "2", "3", "4"], "week": ["1"] * 4,
        "game_date": ["2025-09-07"] * 4, "posteam": ["AAA"] * 4, "defteam": ["BBB"] * 4,
        "play_type": ["pass", "pass", "run", "run"], "down": ["1"] * 4, "ydstogo": ["10"] * 4,
        "yards_gained": ["20", "19", "10", "9"], "epa": ["0.1", "0", "-1", "0.4"],
        "touchdown": ["0"] * 4, "interception": ["0", "1", "0", "0"],
        "fumble_lost": ["0", "0", "0", "1"],
    })
    out = add_derived_fields(convert_types(raw))
    assert out["is_explosive"].tolist() == [1, 0, 1, 0]  # pass >= 20, run >= 10
    assert out["is_success"].tolist() == [1, 0, 0, 1]    # EPA > 0 (0 is not a success)
    assert out["is_turnover"].tolist() == [0, 1, 0, 1]
    assert out["yards_gained"].dtype == float


def test_transform_produces_expected_team_summary():
    """The fixture summarizes to the hand-computed values for AAA and BBB."""
    summary, _, counts = transform(extract(FIXTURE))
    expected = pd.DataFrame({
        "team": ["AAA", "BBB"], "games": [1, 1], "plays": [3, 2],
        "pass_rate": [0.667, 0.5], "yards_per_play": [12.333, 6.0],
        "epa_per_play": [0.733, -0.75], "success_rate": [0.667, 0.5],
        "explosive_rate": [0.333, 0.5], "touchdowns": [1, 0], "turnovers": [0, 1],
    })
    pd.testing.assert_frame_equal(summary, expected, check_dtype=False)
    assert counts == {
        "duplicates_removed": 1, "non_scrimmage_filtered": 2,
        "records_rejected": 2, "plays_kept": 5,
    }


# 3. Invalid or missing data --------------------------------------------------

def test_missing_and_invalid_values_are_rejected_with_reason():
    """Play 6 (blank yards) and play 7 (epa = 'abc') are rejected, not guessed."""
    df = extract(FIXTURE)
    df = df[df["play_type"].isin(["pass", "run"])]
    valid, rejected = validate_records(remove_duplicates(df))
    assert rejected["play_id"].tolist() == ["6", "7"]
    assert rejected["reject_reason"].tolist() == ["missing yards_gained", "invalid epa"]
    assert "6" not in valid["play_id"].tolist() and "7" not in valid["play_id"].tolist()


def test_missing_input_file_raises_clear_error(tmp_path):
    """A path that does not exist raises FileNotFoundError naming the file."""
    with pytest.raises(FileNotFoundError, match="nope.csv"):
        extract(tmp_path / "nope.csv")


# 4. Loading ------------------------------------------------------------------

def test_load_writes_files_with_expected_fields_and_values(tmp_path):
    """Saved CSVs and JSON contain the same columns and values that were passed in."""
    summary, rejected, counts = transform(extract(FIXTURE))
    paths = load(summary, rejected, {"records_read": 10, **counts}, tmp_path / "out")

    saved = pd.read_csv(paths["summary"])
    assert list(saved.columns) == SUMMARY_COLUMNS
    assert saved.loc[saved["team"] == "AAA", "epa_per_play"].item() == 0.733

    saved_rejected = pd.read_csv(paths["rejected"])
    assert "reject_reason" in saved_rejected.columns
    assert len(saved_rejected) == 2

    metrics = json.loads(paths["metrics"].read_text())
    assert metrics["records_read"] == 10
    assert metrics["records_rejected"] == 2


# 5. Complete pipeline --------------------------------------------------------

def test_full_pipeline_on_sample_matches_expected_output(tmp_path):
    """Running the whole pipeline on the fixed sample reproduces data/expected/."""
    metrics = run_pipeline(SAMPLE, tmp_path)

    actual = pd.read_csv(tmp_path / "team_offense_summary.csv")
    expected = pd.read_csv(EXPECTED_SAMPLE_SUMMARY)
    pd.testing.assert_frame_equal(actual, expected)

    assert metrics["records_read"] == 673
    assert metrics["plays_kept"] == 468
    assert metrics["teams_written"] == 8
