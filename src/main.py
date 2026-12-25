"""Coordinate the local ETL workflow and expose individual Airflow task functions."""

import logging
from pathlib import Path

import pandas as pd

from src.extract import DEFAULT_DATA_DIR, extract_data
from src.generate_data import generate_data
from src.load import load_data
from src.transform import transform_data
from src.validate import validate_data, validate_loaded_data

LOGGER = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DATA_DIR = DEFAULT_DATA_DIR
PROCESSED_DATA_DIR = PROJECT_ROOT / "data" / "processed"
PROCESSED_DATASETS = ("customers", "products", "orders", "sales")
DATE_COLUMNS = {
    "customers": ("registration_date",),
    "orders": ("order_date",),
    "sales": ("order_date",),
}


def generate_source_data() -> dict[str, str]:
    """Generate the deterministic raw CSV sources."""
    paths = generate_data(data_dir=RAW_DATA_DIR)
    return {name: str(path) for name, path in paths.items()}


def extract_source_data() -> dict[str, int]:
    """Read raw CSV sources and report extracted row counts."""
    extracted = extract_data(RAW_DATA_DIR)
    return {name: len(frame) for name, frame in extracted.items()}


def transform_source_data() -> dict[str, int]:
    """Transform raw sources and persist clean datasets for later pipeline tasks."""
    extracted = extract_data(RAW_DATA_DIR)
    transformed = transform_data(extracted)
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    for name, frame in transformed.items():
        frame.to_csv(PROCESSED_DATA_DIR / f"{name}.csv", index=False)
    counts = {name: len(frame) for name, frame in transformed.items()}
    LOGGER.info("Wrote transformed CSV datasets to %s: %s", PROCESSED_DATA_DIR, counts)
    return counts


def read_processed_data(data_dir: Path | str | None = None) -> dict[str, pd.DataFrame]:
    """Read all persisted transformed datasets with their intended date types."""
    source_dir = Path(data_dir) if data_dir is not None else PROCESSED_DATA_DIR
    frames: dict[str, pd.DataFrame] = {}
    for name in PROCESSED_DATASETS:
        path = source_dir / f"{name}.csv"
        if not path.is_file():
            raise FileNotFoundError(f"Processed dataset does not exist: {path}")
        frame = pd.read_csv(path)
        for column in DATE_COLUMNS.get(name, ()):
            frame[column] = pd.to_datetime(frame[column], errors="raise").dt.date
        frames[name] = frame
    return frames


def validate_processed_data() -> bool:
    """Validate the persisted transformed datasets before database loading."""
    return validate_data(read_processed_data())


def load_processed_data(database_url: str | None = None) -> dict[str, int]:
    """Load the validated processed CSV datasets into PostgreSQL."""
    return load_data(read_processed_data(), database_url=database_url)


def run_post_load_quality_checks(database_url: str | None = None) -> dict[str, int]:
    """Run referential-integrity and negative-revenue checks on the warehouse."""
    return validate_loaded_data(database_url=database_url)


def run_pipeline(
    database_url: str | None = None,
    generate_source: bool = True,
) -> dict[str, int]:
    """Execute the complete ETL flow and return the resulting warehouse counts."""
    if generate_source:
        generate_source_data()
    extract_source_data()
    transform_source_data()
    validate_processed_data()
    loaded_counts = load_processed_data(database_url=database_url)
    run_post_load_quality_checks(database_url=database_url)
    LOGGER.info("E-commerce pipeline completed: %s", loaded_counts)
    return loaded_counts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    run_pipeline()
