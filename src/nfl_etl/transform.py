"""Transform stage: clean play-by-play records and summarize offense by team.

Steps, in order:
1. remove_duplicates   - keep one copy of each (game_id, play_id)
2. filter_scrimmage    - keep only pass and run plays
3. validate_records    - reject plays with a missing or non-numeric required value
4. convert_types       - cast numeric columns to numbers
5. add_derived_fields  - success and explosive-play flags
6. summarize_by_team   - one row of offensive efficiency stats per team
"""

import pandas as pd

KEY_COLUMNS = ["game_id", "play_id"]
SCRIMMAGE_PLAY_TYPES = {"pass", "run"}
# Values every kept play must have, and which of them must be numeric.
REQUIRED_VALUES = ["posteam", "defteam", "yards_gained", "epa"]
NUMERIC_COLUMNS = [
    "week", "down", "ydstogo", "yards_gained", "epa",
    "touchdown", "interception", "fumble_lost",
]
# Explosive-play thresholds (a common analytics convention).
EXPLOSIVE_PASS_YARDS = 20
EXPLOSIVE_RUN_YARDS = 10

SUMMARY_COLUMNS = [
    "team", "games", "plays", "pass_rate", "yards_per_play", "epa_per_play",
    "success_rate", "explosive_rate", "touchdowns", "turnovers",
]


def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the first copy of each play, identified by (game_id, play_id)."""
    return df.drop_duplicates(subset=KEY_COLUMNS, keep="first").reset_index(drop=True)


def filter_scrimmage(df: pd.DataFrame) -> pd.DataFrame:
    """Keep only offensive plays from scrimmage (pass or run).

    Kickoffs, punts, field goals, penalties with no play, kneels, spikes and
    administrative rows (timeouts, end of quarter) are dropped.
    """
    mask = df["play_type"].isin(SCRIMMAGE_PLAY_TYPES)
    return df[mask].reset_index(drop=True)


def validate_records(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split records into (valid, rejected).

    A record is rejected if a required value is blank ("missing <column>") or if
    a numeric column holds text that is not a number ("invalid <column>").
    The rejected frame keeps the original columns plus a ``reject_reason``.
    """
    reasons = pd.Series("", index=df.index, dtype=object)

    for col in REQUIRED_VALUES:
        missing = df[col].isna() & (reasons == "")
        reasons[missing] = f"missing {col}"

    for col in NUMERIC_COLUMNS:
        present = df[col].notna()
        invalid = present & pd.to_numeric(df[col], errors="coerce").isna() & (reasons == "")
        reasons[invalid] = f"invalid {col}"

    bad = reasons != ""
    rejected = df[bad].assign(reject_reason=reasons[bad]).reset_index(drop=True)
    valid = df[~bad].reset_index(drop=True)
    return valid, rejected


def convert_types(df: pd.DataFrame) -> pd.DataFrame:
    """Cast numeric columns to floats and play_id to int.

    Optional numeric fields that are blank (for example ``down`` on a
    two-point attempt, or the touchdown/turnover flags) become 0 for the
    0/1 flags and stay NaN otherwise.
    """
    out = df.copy()
    for col in NUMERIC_COLUMNS:
        out[col] = pd.to_numeric(out[col]).astype(float)
    for flag in ["touchdown", "interception", "fumble_lost"]:
        out[flag] = out[flag].fillna(0).astype(int)
    out["play_id"] = pd.to_numeric(out["play_id"]).astype(int)
    return out


def add_derived_fields(df: pd.DataFrame) -> pd.DataFrame:
    """Add per-play flags used by the summary.

    - is_pass:      1 for a pass play, 0 for a run
    - is_success:   1 if the play had positive expected points added (EPA > 0)
    - is_explosive: 1 for a pass of 20+ yards or a run of 10+ yards
    - is_turnover:  1 for an interception or a lost fumble
    """
    out = df.copy()
    out["is_pass"] = (out["play_type"] == "pass").astype(int)
    out["is_success"] = (out["epa"] > 0).astype(int)
    threshold = out["is_pass"].map({1: EXPLOSIVE_PASS_YARDS, 0: EXPLOSIVE_RUN_YARDS})
    out["is_explosive"] = (out["yards_gained"] >= threshold).astype(int)
    out["is_turnover"] = ((out["interception"] + out["fumble_lost"]) > 0).astype(int)
    return out


def summarize_by_team(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate plays into one row per offense, sorted by EPA per play (best first).

    Rates and averages are rounded to 3 decimals.
    """
    grouped = df.groupby("posteam")
    summary = pd.DataFrame({
        "games": grouped["game_id"].nunique(),
        "plays": grouped.size(),
        "pass_rate": grouped["is_pass"].mean(),
        "yards_per_play": grouped["yards_gained"].mean(),
        "epa_per_play": grouped["epa"].mean(),
        "success_rate": grouped["is_success"].mean(),
        "explosive_rate": grouped["is_explosive"].mean(),
        "touchdowns": grouped["touchdown"].sum(),
        "turnovers": grouped["is_turnover"].sum(),
    })
    summary = summary.rename_axis("team").reset_index()
    rate_cols = ["pass_rate", "yards_per_play", "epa_per_play", "success_rate", "explosive_rate"]
    summary[rate_cols] = summary[rate_cols].round(3)
    summary = summary.sort_values(["epa_per_play", "team"], ascending=[False, True])
    return summary[SUMMARY_COLUMNS].reset_index(drop=True)


def transform(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Run every transform step.

    Returns:
        (summary, rejected, counts) where counts records how many rows each
        step removed, for the run metrics.
    """
    deduped = remove_duplicates(df)
    scrimmage = filter_scrimmage(deduped)
    valid, rejected = validate_records(scrimmage)
    plays = add_derived_fields(convert_types(valid))
    summary = summarize_by_team(plays)
    counts = {
        "duplicates_removed": len(df) - len(deduped),
        "non_scrimmage_filtered": len(deduped) - len(scrimmage),
        "records_rejected": len(rejected),
        "plays_kept": len(plays),
    }
    return summary, rejected, counts
