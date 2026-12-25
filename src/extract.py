"""Read raw e-commerce CSV files into pandas DataFrames."""

import logging
from pathlib import Path

import pandas as pd

LOGGER = logging.getLogger(__name__)
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
SOURCE_FILES = ("customers", "products", "orders")


class DataExtractionError(RuntimeError):
    """Raised when a source CSV cannot be read as a usable dataset."""


def extract_data(data_dir: Path | str | None = None) -> dict[str, pd.DataFrame]:
    """Load all required CSV files from ``data_dir`` or the default raw folder."""
    source_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    missing = [name for name in SOURCE_FILES if not (source_dir / f"{name}.csv").is_file()]
    if missing:
        message = f"Missing source CSV files in {source_dir}: {', '.join(missing)}"
        LOGGER.error(message)
        raise FileNotFoundError(message)

    extracted: dict[str, pd.DataFrame] = {}
    for name in SOURCE_FILES:
        path = source_dir / f"{name}.csv"
        try:
            frame = pd.read_csv(path)
        except pd.errors.EmptyDataError as exc:
            message = f"Source CSV is empty or has no header: {path}"
            LOGGER.error(message)
            raise DataExtractionError(message) from exc
        except pd.errors.ParserError as exc:
            LOGGER.exception("Could not parse source CSV %s", path)
            raise DataExtractionError(f"Could not parse source CSV: {path}") from exc
        except OSError as exc:
            LOGGER.exception("Could not read source CSV %s", path)
            raise DataExtractionError(f"Could not read source CSV: {path}") from exc

        if frame.empty:
            message = f"Source CSV contains a header but no data rows: {path}"
            LOGGER.error(message)
            raise DataExtractionError(message)
        extracted[name] = frame
        LOGGER.info("Extracted %s rows from %s", len(frame), path)

    return extracted
