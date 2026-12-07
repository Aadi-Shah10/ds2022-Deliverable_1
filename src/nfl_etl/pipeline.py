"""Run the full ETL pipeline: extract -> transform -> load.

Usage:
    python -m nfl_etl.pipeline [--input PATH] [--output-dir DIR]

Defaults can also be set with the INPUT_PATH and OUTPUT_DIR environment variables.
"""

import argparse
import os
import time
from pathlib import Path

from nfl_etl.extract import extract
from nfl_etl.load import load
from nfl_etl.transform import transform

DEFAULT_INPUT = "data/sample/pbp_sample.csv"
DEFAULT_OUTPUT_DIR = "output"


def run_pipeline(input_path: str | Path, output_dir: str | Path) -> dict:
    """Extract, transform and load one input file. Returns the run metrics."""
    start = time.perf_counter()

    records = extract(input_path)
    summary, rejected, counts = transform(records)

    metrics = {
        "input": str(input_path),
        "records_read": len(records),
        **counts,
        "teams_written": len(summary),
        "elapsed_seconds": None,  # filled in just before saving
    }
    metrics["elapsed_seconds"] = round(time.perf_counter() - start, 3)
    load(summary, rejected, metrics, output_dir)
    return metrics


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="NFL play-by-play ETL pipeline")
    parser.add_argument("--input", default=os.environ.get("INPUT_PATH", DEFAULT_INPUT),
                        help="play-by-play CSV or CSV.GZ (default: %(default)s)")
    parser.add_argument("--output-dir", default=os.environ.get("OUTPUT_DIR", DEFAULT_OUTPUT_DIR),
                        help="directory for the results (default: %(default)s)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    metrics = run_pipeline(args.input, args.output_dir)
    print(f"Pipeline finished. Results saved in {Path(args.output_dir).resolve()}")
    for key, value in metrics.items():
        print(f"  {key:<24}{value}")


if __name__ == "__main__":
    main()
