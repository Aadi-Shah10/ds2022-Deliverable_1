"""Run the full ETL pipeline: extract -> transform -> load.

Usage:
    python -m nfl_etl.pipeline [--input PATH] [--output-dir DIR]

Defaults can also be set with the INPUT_PATH and OUTPUT_DIR environment variables.
If the MONGODB_ATLAS_* variables are set, the summary is also loaded into
MongoDB Atlas (see nfl_etl.database and .env.example).
"""

import argparse
import os
import sys
import time
from pathlib import Path

from pymongo.errors import PyMongoError

from nfl_etl.database import get_atlas_settings, load_to_mongodb
from nfl_etl.extract import extract
from nfl_etl.load import load
from nfl_etl.transform import transform

DEFAULT_INPUT = "data/sample/pbp_sample.csv"
DEFAULT_OUTPUT_DIR = "output"


def run_pipeline(input_path: str | Path, output_dir: str | Path,
                 db_settings: dict | None = None) -> dict:
    """Extract, transform and load one input file. Returns the run metrics.

    The output files are always written. If ``db_settings`` is given, the
    summary is also loaded into MongoDB; a database error is recorded in the
    metrics as ``mongodb_error`` instead of stopping the file output.
    """
    start = time.perf_counter()

    records = extract(input_path)
    summary, rejected, counts = transform(records)

    metrics = {
        "input": str(input_path),
        "records_read": len(records),
        **counts,
        "teams_written": len(summary),
    }

    if db_settings is None:
        metrics["mongodb_documents_written"] = "skipped (MONGODB_ATLAS_URL not set)"
    else:
        try:
            metrics["mongodb_documents_written"] = load_to_mongodb(
                summary, Path(input_path).name, db_settings)
            metrics["mongodb_collection"] = f"{db_settings['database']}.{db_settings['collection']}"
        except PyMongoError as e:
            metrics["mongodb_error"] = str(e).split(",")[0]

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
    metrics = run_pipeline(args.input, args.output_dir, get_atlas_settings())
    print(f"Pipeline finished. Results saved in {Path(args.output_dir).resolve()}")
    for key, value in metrics.items():
        print(f"  {key:<27}{value}")
    if "mongodb_error" in metrics:
        print("MongoDB load failed; the files above were still written.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
