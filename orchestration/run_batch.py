"""Run-scoped ETL adapter. Existing extraction/transformation/DB APIs stay intact.

Every successful extraction publishes a manifest pointing at a fresh attempt.
Failed attempts are archived, but are never selected for transformation.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

PROJECT_ROOT = Path(os.environ.get("WEATHER_PROJECT_ROOT", Path(__file__).resolve().parents[1]))


def run_directory(data_dir: Path, run_id: str) -> Path:
    if not run_id:
        raise ValueError("WEATHER_RUN_ID must not be empty")
    return data_dir / "runs" / hashlib.sha256(run_id.encode()).hexdigest()


def publish_json(path: Path, payload: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temporary.replace(path)


def extract(batch: Path, reference: str) -> None:
    sys.path.insert(0, str(PROJECT_ROOT / "extraction"))
    import config
    from extract_weather import extract_all_cities, setup_logging

    batch.mkdir(parents=True, exist_ok=True)
    # Invalidate the previous successful attempt if the extraction task is cleared.
    (batch / "extraction.json").unlink(missing_ok=True)
    (batch / "transformation.json").unlink(missing_ok=True)
    attempt = Path(tempfile.mkdtemp(prefix="attempt-", dir=batch))
    config.RAW_DATA_DIR = attempt / "raw"
    setup_logging(log_to_file=False)  # Airflow persists task stdout/stderr.
    start, end = config.calculate_historical_date_range(datetime.fromisoformat(reference))
    result = extract_all_cities(start_date=start, end_date=end)
    publish_json(attempt / "extraction_report.json", result)
    expected = {city["display_name"] for city in config.CITIES.values()}
    if (not result["is_fully_successful"] or set(result["successful_cities"]) != expected
            or len(result["saved_files"]) != len(expected)):
        raise RuntimeError("Not all cities extracted successfully; no batch published")
    publish_json(batch / "extraction.json", {"attempt": attempt.name, "cities": sorted(config.CITIES)})


def selected_attempt(batch: Path) -> tuple[Path, dict]:
    manifest = json.loads((batch / "extraction.json").read_text(encoding="utf-8"))
    attempt = batch / manifest["attempt"]
    if attempt.parent != batch or not attempt.is_dir() or not attempt.name.startswith("attempt-"):
        raise ValueError("Invalid extraction attempt")
    return attempt, manifest


def transform(batch: Path) -> None:
    (batch / "transformation.json").unlink(missing_ok=True)
    attempt, manifest = selected_attempt(batch)
    sys.path.insert(0, str(PROJECT_ROOT / "transformation"))
    from pipeline import run

    # New output directory per transformation attempt; never load old CSVs.
    output = Path(tempfile.mkdtemp(prefix="processed-", dir=attempt))
    report = run(attempt / "raw", output)
    files = report["files"]
    expected = set(manifest["cities"])
    counts = report["rows_per_city"]
    if (files["failed"] or files["found"] != len(expected) or files["loaded"] != len(expected)
            or set(counts) != expected or any(n <= 0 for n in counts.values())):
        raise RuntimeError("Incomplete transformation; staging load blocked")
    csv_path = output / "weather_staging.csv"
    if not csv_path.is_file() or csv_path.stat().st_size == 0:
        raise RuntimeError("Missing staging CSV")
    publish_json(batch / "transformation.json", {"attempt": attempt.name, "output": output.name})
    print(json.dumps({"rows_per_city": counts, "csv": str(csv_path)}))


def staging_csv(batch: Path) -> Path:
    attempt, _ = selected_attempt(batch)
    manifest = json.loads((batch / "transformation.json").read_text(encoding="utf-8"))
    if manifest["attempt"] != attempt.name:
        raise RuntimeError("Transformation is from a different extraction attempt")
    output = attempt / manifest["output"]
    if output.parent != attempt or not output.name.startswith("processed-"):
        raise ValueError("Invalid processed directory")
    path = output / "weather_staging.csv"
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError("Missing staging CSV")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["extract", "transform", "load-staging"])
    args = parser.parse_args()
    batch = run_directory(PROJECT_ROOT / "data", os.environ["WEATHER_RUN_ID"])
    if args.stage == "extract":
        extract(batch, os.environ["WEATHER_REFERENCE_DATE"])
    elif args.stage == "transform":
        transform(batch)
    else:
        subprocess.run([sys.executable, "-m", "src.run_pipeline", "--stage", "load-staging",
                        "--csv", str(staging_csv(batch))], cwd=PROJECT_ROOT / "database", check=True)


if __name__ == "__main__":
    main()
