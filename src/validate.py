"""Data quality checks for transformed datasets and the PostgreSQL warehouse."""

import logging
import os
from datetime import date
from pathlib import Path
from typing import Mapping

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from src.transform import VALID_STATUSES

LOGGER = logging.getLogger(__name__)
# Keep the expected schema and quality rules together so changes are easy to compare.
DATASET_COLUMNS = {
    "customers": {"customer_id", "customer_name", "email", "city", "registration_date"},
    "products": {"product_id", "product_name", "category", "price", "stock_quantity"},
    "orders": {
        "order_id",
        "customer_id",
        "product_id",
        "quantity",
        "order_date",
        "order_status",
    },
    "sales": {
        "order_id",
        "customer_id",
        "product_id",
        "quantity",
        "order_date",
        "order_status",
        "customer_name",
        "city",
        "product_name",
        "category",
        "unit_price",
        "total_amount",
    },
}
MANDATORY_COLUMNS = {
    "customers": ("customer_id", "customer_name", "email", "registration_date"),
    "products": ("product_id", "product_name", "category", "price", "stock_quantity"),
    "orders": ("order_id", "customer_id", "product_id", "quantity", "order_date", "order_status"),
    "sales": (
        "order_id",
        "customer_id",
        "product_id",
        "quantity",
        "order_date",
        "order_status",
        "customer_name",
        "city",
        "product_name",
        "category",
        "unit_price",
        "total_amount",
    ),
}
# Each table has a business key that must be present and unique.
PRIMARY_KEYS = {
    "customers": "customer_id",
    "products": "product_id",
    "orders": "order_id",
    "sales": "order_id",
}
NUMERIC_COLUMNS = {
    "customers": ("customer_id",),
    "products": ("product_id", "price", "stock_quantity"),
    "orders": ("order_id", "customer_id", "product_id", "quantity"),
    "sales": ("order_id", "customer_id", "product_id", "quantity", "unit_price", "total_amount"),
}
# Quantities and IDs must be whole numbers; prices and amounts may have decimals.
INTEGER_COLUMNS = {
    "customers": ("customer_id",),
    "products": ("product_id", "stock_quantity"),
    "orders": ("order_id", "customer_id", "product_id", "quantity"),
    "sales": ("order_id", "customer_id", "product_id", "quantity"),
}


class DataValidationError(ValueError):
    """Raised when one or more pipeline data quality checks fail."""


def validate_data(data: Mapping[str, pd.DataFrame]) -> bool:
    """Validate business keys, required values, relationships, and sales rules."""
    errors: list[str] = []
    # Check the shape first so later rules can safely access the expected columns.
    for name, required_columns in DATASET_COLUMNS.items():
        frame = data.get(name)
        if frame is None:
            errors.append(f"Missing {name} dataset.")
            continue
        missing = required_columns - set(frame.columns)
        if missing:
            errors.append(f"{name} is missing columns: {', '.join(sorted(missing))}.")

    if errors:
        _raise_validation_errors(errors)

    # Reject ambiguous keys before checking relationships or loading the tables.
    for name, frame in data.items():
        if name not in PRIMARY_KEYS:
            continue
        key = PRIMARY_KEYS[name]
        if frame[key].isna().any():
            errors.append(f"{name}.{key} contains missing primary keys.")
        if frame[key].duplicated().any():
            errors.append(f"{name}.{key} contains duplicate primary keys.")

    # Empty strings count as missing for required text fields, not just nulls.
    for name, columns in MANDATORY_COLUMNS.items():
        frame = data[name]
        for column in columns:
            missing_values = frame[column].isna()
            if pd.api.types.is_string_dtype(frame[column]):
                missing_values |= frame[column].astype("string").str.strip().eq("").fillna(False)
            if missing_values.any():
                errors.append(f"{name}.{column} contains {int(missing_values.sum())} missing mandatory values.")

    # Check numeric types before running comparisons such as price > 0.
    for name, columns in NUMERIC_COLUMNS.items():
        for column in columns:
            if not pd.api.types.is_numeric_dtype(data[name][column]):
                errors.append(f"{name}.{column} must be numeric.")
    for name, columns in INTEGER_COLUMNS.items():
        for column in columns:
            if not pd.api.types.is_integer_dtype(data[name][column]):
                errors.append(f"{name}.{column} must be an integer.")
    if errors:
        _raise_validation_errors(errors)

    customers = data["customers"]
    products = data["products"]
    orders = data["orders"]
    sales = data["sales"]
    # Check dimension references before trusting the denormalized sales rows.
    if not orders["customer_id"].isin(customers["customer_id"]).all():
        errors.append("orders.customer_id contains values absent from customers.")
    if not orders["product_id"].isin(products["product_id"]).all():
        errors.append("orders.product_id contains values absent from products.")
    if not sales["order_id"].isin(orders["order_id"]).all():
        errors.append("sales.order_id contains values absent from orders.")
    if not sales["customer_id"].isin(customers["customer_id"]).all():
        errors.append("sales.customer_id contains values absent from customers.")
    if not sales["product_id"].isin(products["product_id"]).all():
        errors.append("sales.product_id contains values absent from products.")
    if not sales.empty:
        # Sales repeats order fields for reporting, so make sure the copied values
        # still agree with the source order.
        order_columns = (
            "customer_id",
            "product_id",
            "quantity",
            "order_date",
            "order_status",
        )
        order_lookup = orders.set_index("order_id")[list(order_columns)]
        matching_orders = sales[["order_id", *order_columns]].join(
            order_lookup,
            on="order_id",
            rsuffix="_order",
        )
        if any(
            not matching_orders[column].eq(matching_orders[f"{column}_order"]).all()
            for column in order_columns
        ):
            errors.append("sales order attributes do not match their source orders.")
        expected_prices = sales["product_id"].map(products.set_index("product_id")["price"])
        if not expected_prices.eq(sales["unit_price"]).all():
            errors.append("sales.unit_price does not match the referenced product price.")

    # Enforce business limits after checking that the values have the right types.
    if (products["price"] <= 0).any():
        errors.append("products.price must be positive.")
    if (products["stock_quantity"] < 0).any():
        errors.append("products.stock_quantity cannot be negative.")
    if (sales["unit_price"] <= 0).any():
        errors.append("sales.unit_price must be positive.")
    if (orders["quantity"] <= 0).any() or (sales["quantity"] <= 0).any():
        errors.append("Order and sales quantities must be positive.")
    if (
        not _dates_are_valid(customers["registration_date"])
        or not _dates_are_valid(orders["order_date"])
        or not _dates_are_valid(sales["order_date"])
    ):
        errors.append("Customer registration and order/sales dates must be valid and cannot be in the future.")
    if not orders["order_status"].isin(VALID_STATUSES).all():
        errors.append("orders.order_status contains an unsupported status.")
    if not sales["order_status"].isin(VALID_STATUSES).all():
        errors.append("sales.order_status contains an unsupported status.")
    if (sales["total_amount"] < 0).any():
        errors.append("sales.total_amount cannot be negative.")
    if not sales.empty:
        expected_amounts = (sales["quantity"] * sales["unit_price"]).round(2)
        if not expected_amounts.eq(sales["total_amount"]).all():
            errors.append("sales.total_amount does not match quantity multiplied by unit_price.")

    if errors:
        _raise_validation_errors(errors)
    LOGGER.info("All transformed dataset quality checks passed.")
    return True


def _dates_are_valid(values: pd.Series) -> bool:
    # Dates must parse successfully and cannot be in the future.
    parsed = pd.to_datetime(values, errors="coerce", format="ISO8601")
    return bool(parsed.notna().all() and (parsed.dt.date <= date.today()).all())


def _raise_validation_errors(errors: list[str]) -> None:
    # Log all discovered quality issues together before stopping the pipeline.
    message = "Data quality validation failed:\n- " + "\n- ".join(errors)
    LOGGER.error(message)
    raise DataValidationError(message)


def validate_loaded_data(database_url: str | None = None) -> dict[str, int]:
    """Check key warehouse invariants after loading and return table row counts."""
    url = database_url or _database_url_from_environment()
    engine = create_engine(url, pool_pre_ping=True)
    # The in-memory checks cannot catch issues introduced while writing to the
    # warehouse, so verify key relationships and revenue after the load.
    checks = {
        "sales_negative_amounts": "SELECT COUNT(*) FROM sales WHERE total_amount < 0",
        "sales_missing_orders": """
            SELECT COUNT(*) FROM sales s
            LEFT JOIN orders o ON o.order_id = s.order_id
            WHERE o.order_id IS NULL
        """,
        "sales_missing_customers": """
            SELECT COUNT(*) FROM sales s
            LEFT JOIN customers c ON c.customer_id = s.customer_id
            WHERE c.customer_id IS NULL
        """,
        "sales_missing_products": """
            SELECT COUNT(*) FROM sales s
            LEFT JOIN products p ON p.product_id = s.product_id
            WHERE p.product_id IS NULL
        """,
        "sales_incorrect_amounts": """
            SELECT COUNT(*) FROM sales
            WHERE total_amount <> quantity * unit_price
        """,
        "orders_missing_customers": """
            SELECT COUNT(*) FROM orders o
            LEFT JOIN customers c ON c.customer_id = o.customer_id
            WHERE c.customer_id IS NULL
        """,
        "orders_missing_products": """
            SELECT COUNT(*) FROM orders o
            LEFT JOIN products p ON p.product_id = o.product_id
            WHERE p.product_id IS NULL
        """,
    }
    try:
        with engine.connect() as connection:
            # Return row counts with the check results so task logs show what was
            # in the warehouse when these checks ran.
            counts = {
                table: int(connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())
                for table in ("customers", "products", "orders", "sales")
            }
            failures = {
                name: int(connection.execute(text(query)).scalar_one())
                for name, query in checks.items()
            }
    except SQLAlchemyError:
        LOGGER.exception("Post-load warehouse quality checks could not complete")
        raise
    finally:
        engine.dispose()

    failed_checks = {name: count for name, count in failures.items() if count}
    if failed_checks:
        message = f"Warehouse quality checks failed: {failed_checks}"
        LOGGER.error(message)
        raise DataValidationError(message)
    LOGGER.info("Post-load quality checks passed: %s", counts)
    return counts


def _database_url_from_environment() -> str:
    """Build a SQLAlchemy PostgreSQL URL from environment variables."""
    from dotenv import load_dotenv
    from sqlalchemy.engine import URL

    project_root = Path(__file__).resolve().parents[1]
    # Keep values already supplied by the process environment unchanged.
    load_dotenv(project_root / ".env", override=False)
    required = ("DB_USER", "DB_PASSWORD")
    # Fail early rather than trying to connect with incomplete credentials.
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise RuntimeError(f"Missing database environment variables: {', '.join(missing)}")

    return URL.create(
        drivername="postgresql+psycopg2",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("DB_NAME", "ecommerce_db"),
    ).render_as_string(hide_password=False)
