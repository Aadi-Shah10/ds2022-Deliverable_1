# NFL Offense ETL Pipeline

A containerized ETL pipeline that turns raw NFL play-by-play data into a per-team offensive
efficiency summary: how often each offense passes, how many yards and expected points it gains
per play, how often its plays succeed or go for big gains, and how many turnovers it commits.

DS 2022 · Data Project 1 · Fall 2026

## Architecture

![Architecture diagram](assets/architecture.svg)

| Stage | Code | What it does |
|---|---|---|
| Extract | [`src/nfl_etl/extract.py`](src/nfl_etl/extract.py) | Reads a play-by-play CSV (or `.csv.gz`), keeps the 14 required columns as text, and fails clearly if the file or a column is missing. |
| Transform | [`src/nfl_etl/transform.py`](src/nfl_etl/transform.py) | 1) removes duplicate plays, 2) keeps only pass and run plays, 3) rejects plays with a missing or non-numeric required value, 4) converts types, 5) adds success / explosive / turnover flags, 6) summarizes per team. |
| Load | [`src/nfl_etl/load.py`](src/nfl_etl/load.py) | Writes the summary, the rejected plays (with a reason), and run metrics to the output folder. |
| Pipeline | [`src/nfl_etl/pipeline.py`](src/nfl_etl/pipeline.py) | Runs the three stages in order and times the run. |

## Data source

[nflverse-data](https://github.com/nflverse/nflverse-data/releases/tag/pbp) play-by-play for the
2025 NFL season (regular season and playoffs), released under
[CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/). Each row is one play.

| File | Contents |
|---|---|
| `data/sample/pbp_sample.csv` | **Fixed sample used by default:** 673 plays from four Week 1 games (DAL–PHI, KC–LAC, BAL–BUF, DET–GB), 14 columns. Built with [`scripts/make_sample.py`](scripts/make_sample.py). |
| `data/play_by_play_2025.csv.gz` | Full 2025 season (48,771 plays, 372 columns, 19 MB). Optional. |
| `tests/fixtures/plays_small.csv` | 10 hand-made rows with a duplicate, a punt, a blank value and a non-numeric value, for the tests. |

Key columns: `posteam` (offense), `play_type`, `yards_gained`, `epa` (expected points added: how
much the play changed the offense's expected score), `touchdown`, `interception`, `fumble_lost`.

### Output fields (`team_offense_summary.csv`)

| Field | Meaning |
|---|---|
| `team` | Offense |
| `games`, `plays` | Games played and pass + run plays kept |
| `pass_rate` | Share of plays that were passes |
| `yards_per_play` | Mean yards gained |
| `epa_per_play` | Mean EPA (the summary is sorted by this, best first) |
| `success_rate` | Share of plays with EPA > 0 |
| `explosive_rate` | Share of passes of 20+ yards or runs of 10+ yards |
| `touchdowns`, `turnovers` | Offensive touchdowns; interceptions + lost fumbles |

## How to run

Requires only [Docker](https://docs.docker.com/get-docker/) (or Rancher Desktop). Run every
command from the repository root.

**1. Build the image**

```bash
docker build -t nfl-etl .
```

**2. Run the pipeline on the sample data**

```bash
docker run --rm -v "$(pwd)/output:/app/output" nfl-etl
```

The results are written to `./output/` on your machine and stay there after the container exits.

**3. Run the tests inside the container**

```bash
docker run --rm nfl-etl pytest
```

`pytest` prints PASSED/FAILED for every test and exits with a non-zero status if any test fails.

**Optional: run on the full 2025 season**

```bash
docker run --rm -v "$(pwd)/data:/app/data" -v "$(pwd)/output:/app/output" nfl-etl python -m nfl_etl.pipeline --input data/play_by_play_2025.csv.gz
```

## Configuration

None is required. The pipeline takes two optional settings, as command-line flags or
environment variables:

| Flag | Environment variable | Default |
|---|---|---|
| `--input` | `INPUT_PATH` | `data/sample/pbp_sample.csv` |
| `--output-dir` | `OUTPUT_DIR` | `output` (`/app/output` in the container) |

## Output

Location: `./output/` on the host (mounted at `/app/output` inside the container).

| File | Contents |
|---|---|
| `team_offense_summary.csv` | One row per team, sorted by EPA per play |
| `rejected_plays.csv` | Plays that failed validation, with a `reject_reason` column (empty for the clean sample) |
| `run_metrics.json` | Records read, duplicates removed, non-scrimmage plays filtered, records rejected, plays kept, teams written, elapsed seconds |

### Expected result for the sample

The committed copy is [`data/expected/team_offense_summary.csv`](data/expected/team_offense_summary.csv),
and the complete-pipeline test compares against it.

| team | games | plays | pass_rate | yards_per_play | epa_per_play | success_rate | explosive_rate | touchdowns | turnovers |
|---|---|---|---|---|---|---|---|---|---|
| BAL | 1 | 50 | 0.42 | 8.64 | 0.338 | 0.52 | 0.3 | 5 | 1 |
| LAC | 1 | 59 | 0.627 | 6.746 | 0.272 | 0.576 | 0.102 | 3 | 0 |
| BUF | 1 | 77 | 0.636 | 6.519 | 0.198 | 0.506 | 0.117 | 5 | 0 |
| KC | 1 | 58 | 0.707 | 5.983 | 0.173 | 0.483 | 0.138 | 2 | 0 |
| GB | 1 | 46 | 0.478 | 5.804 | 0.15 | 0.435 | 0.109 | 3 | 0 |
| PHI | 1 | 59 | 0.407 | 5.169 | 0.147 | 0.542 | 0.102 | 3 | 0 |
| DAL | 1 | 55 | 0.6 | 5.582 | 0.029 | 0.473 | 0.073 | 2 | 1 |
| DET | 1 | 64 | 0.672 | 3.859 | -0.059 | 0.406 | 0.031 | 1 | 1 |

Run metrics for the sample (`run_metrics.json`, elapsed time varies):

```json
{
  "input": "data/sample/pbp_sample.csv",
  "records_read": 673,
  "duplicates_removed": 0,
  "non_scrimmage_filtered": 205,
  "records_rejected": 0,
  "plays_kept": 468,
  "teams_written": 8,
  "elapsed_seconds": 0.05
}
```

## Tests

[`tests/test_pipeline.py`](tests/test_pipeline.py) has 9 tests covering the five required cases:

| Required case | Tests |
|---|---|
| Extraction | `test_extract_reads_all_records_and_required_fields`, `test_extract_rejects_file_without_required_columns` |
| Transformation | `test_remove_duplicates_keeps_one_copy_of_each_play`, `test_derived_fields_have_correct_values`, `test_transform_produces_expected_team_summary` |
| Invalid or missing data | `test_missing_and_invalid_values_are_rejected_with_reason`, `test_missing_input_file_raises_clear_error` |
| Loading | `test_load_writes_files_with_expected_fields_and_values` |
| Complete pipeline | `test_full_pipeline_on_sample_matches_expected_output` |

## Repository layout

```
├── Dockerfile, .dockerignore
├── pyproject.toml, uv.lock        dependencies (pandas; pytest for tests)
├── src/nfl_etl/                   extract.py, transform.py, load.py, pipeline.py
├── tests/                         test_pipeline.py, fixtures/plays_small.csv
├── data/sample/                   fixed sample input
├── data/expected/                 expected output for the sample
├── output/                        pipeline output (mounted from the host)
├── scripts/make_sample.py         rebuilds the sample from the full season file
└── assets/architecture.svg        architecture diagram
```

## Credits and license

- Data: [nflverse](https://github.com/nflverse/nflverse-data) play-by-play, CC-BY 4.0.
- Code: MIT License, see [LICENSE](LICENSE).
- Built with [pandas](https://pandas.pydata.org/), [pytest](https://pytest.org/), and
  [uv](https://docs.astral.sh/uv/).
