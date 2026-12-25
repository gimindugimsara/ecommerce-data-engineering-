"""Transactionally upsert validated datasets into PostgreSQL."""

import logging
from pathlib import Path
from typing import Mapping

import pandas as pd
from sqlalchemy import MetaData, Table, create_engine
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import SQLAlchemyError

from src.validate import _database_url_from_environment

LOGGER = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = PROJECT_ROOT / "sql" / "create_tables.sql"
PRIMARY_KEYS = {
    "customers": "customer_id",
    "products": "product_id",
    "orders": "order_id",
    "sales": "order_id",
}
LOAD_ORDER = ("customers", "products", "orders", "sales")
UPSERT_BATCH_SIZE = 500


def load_data(
    data: Mapping[str, pd.DataFrame],
    database_url: str | None = None,
) -> dict[str, int]:
    """Create missing schema objects and upsert rows without deleting warehouse data."""
    url = database_url or _database_url_from_environment()
    parsed_url: URL = make_url(url)
    if parsed_url.get_backend_name() != "postgresql":
        raise ValueError("The warehouse loader requires a PostgreSQL SQLAlchemy URL.")

    missing_datasets = set(LOAD_ORDER) - set(data)
    if missing_datasets:
        raise ValueError(f"Missing datasets to load: {', '.join(sorted(missing_datasets))}")

    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.begin() as connection:
            schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
            for statement in schema_sql.split(";"):
                if statement.strip():
                    connection.exec_driver_sql(statement)

            metadata = MetaData()
            loaded_counts: dict[str, int] = {}
            for name in LOAD_ORDER:
                frame = data[name]
                if frame.empty:
                    loaded_counts[name] = 0
                    LOGGER.info("No %s rows to load", name)
                    continue

                table = Table(name, metadata, autoload_with=connection)
                records = frame.astype(object).where(pd.notna(frame), None).to_dict(orient="records")
                key = PRIMARY_KEYS[name]
                for offset in range(0, len(records), UPSERT_BATCH_SIZE):
                    batch = records[offset : offset + UPSERT_BATCH_SIZE]
                    statement = insert(table).values(batch)
                    updates = {
                        column.name: statement.excluded[column.name]
                        for column in table.columns
                        if column.name != key
                    }
                    connection.execute(
                        statement.on_conflict_do_update(
                            index_elements=[table.c[key]],
                            set_=updates,
                        )
                    )
                loaded_counts[name] = len(records)
                LOGGER.info("Upserted %s rows into %s", len(records), name)
        return loaded_counts
    except SQLAlchemyError:
        LOGGER.exception("PostgreSQL load failed; the transaction was rolled back")
        raise
    finally:
        engine.dispose()
