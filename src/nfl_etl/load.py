"""Load stage: write the summary, rejected records and run metrics to disk."""

import json
from pathlib import Path

import pandas as pd

SUMMARY_FILE = "team_offense_summary.csv"
REJECTED_FILE = "rejected_plays.csv"
METRICS_FILE = "run_metrics.json"


def load(summary: pd.DataFrame, rejected: pd.DataFrame, metrics: dict,
         output_dir: str | Path) -> dict[str, Path]:
    """Save the pipeline results to ``output_dir`` (created if needed).

    Writes:
        team_offense_summary.csv - one row per team
        rejected_plays.csv       - plays that failed validation, with reject_reason
        run_metrics.json         - counts and elapsed time for the run

    Returns a mapping of output name -> written path.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "summary": output_dir / SUMMARY_FILE,
        "rejected": output_dir / REJECTED_FILE,
        "metrics": output_dir / METRICS_FILE,
    }
    summary.to_csv(paths["summary"], index=False)
    rejected.to_csv(paths["rejected"], index=False)
    paths["metrics"].write_text(json.dumps(metrics, indent=2) + "\n")
    return paths
