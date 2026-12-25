"""Generate deterministic CSV source data for the e-commerce pipeline."""

import logging
import random
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
from faker import Faker

LOGGER = logging.getLogger(__name__)
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
REFERENCE_DATE = date(2025, 12, 31)
CITIES = (
    "New York",
    "Los Angeles",
    "Chicago",
    "Houston",
    "Phoenix",
    "Seattle",
    "Boston",
    "Denver",
    "Atlanta",
    "Miami",
)
CATEGORIES = ("Electronics", "Home", "Books", "Clothing", "Sports", "Beauty")
PRODUCT_NAMES = {
    "Electronics": ("Wireless Headphones", "Smart Watch", "Bluetooth Speaker", "USB-C Hub"),
    "Home": ("Ceramic Dinner Set", "Cotton Bedding Set", "Desk Lamp", "Storage Basket"),
    "Books": ("The Data Handbook", "Modern Fiction Collection", "Business Strategy Guide"),
    "Clothing": ("Classic Cotton T-Shirt", "Everyday Denim Jacket", "Running Jacket"),
    "Sports": ("Yoga Mat", "Insulated Water Bottle", "Training Resistance Bands"),
    "Beauty": ("Hydrating Face Cream", "Daily Skincare Set", "Botanical Shampoo"),
}


def generate_data(
    customers_count: int = 1_000,
    products_count: int = 100,
    orders_count: int = 5_000,
    data_dir: Path | str | None = None,
    seed: int = 42,
    inject_quality_issues: bool = True,
) -> dict[str, Path]:
    """Write reproducible customers, products, and orders CSV files.

    The optional quality issues are deliberate: nullable descriptive values,
    duplicate business keys, and a few invalid orders exercise downstream
    cleaning and validation rules.
    """
    # Later steps assume each dataset has at least one row.
    if min(customers_count, products_count, orders_count) < 1:
        raise ValueError("Customer, product, and order counts must all be positive.")

    output_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    faker = Faker("en_US")
    # Faker has its own random generator, so seed it alongside the choices below.
    faker.seed_instance(seed)
    rng = random.Random(seed)

    # Sequential IDs and unique emails give the customer data stable business keys.
    customers: list[dict[str, Any]] = []
    for customer_id in range(1, customers_count + 1):
        customers.append(
            {
                "customer_id": customer_id,
                "customer_name": faker.name(),
                "email": faker.unique.email(),
                "city": rng.choice(CITIES),
                "registration_date": faker.date_between_dates(
                    date_start=date(2023, 1, 1), date_end=REFERENCE_DATE
                ).isoformat(),
            }
        )

    # Prices and stock values follow the ranges expected by the warehouse schema.
    products: list[dict[str, Any]] = []
    for product_id in range(1, products_count + 1):
        category = rng.choice(CATEGORIES)
        products.append(
            {
                "product_id": product_id,
                "product_name": rng.choice(PRODUCT_NAMES[category]),
                "category": category,
                "price": round(rng.uniform(4.99, 499.99), 2),
                "stock_quantity": rng.randint(0, 500),
            }
        )

    statuses = ("pending", "processing", "shipped", "delivered", "cancelled")
    # Link orders to generated customers and products so the clean sample has
    # valid relationships before any deliberate issues are added.
    orders: list[dict[str, Any]] = []
    for order_id in range(1, orders_count + 1):
        orders.append(
            {
                "order_id": order_id,
                "customer_id": rng.randint(1, customers_count),
                "product_id": rng.randint(1, products_count),
                "quantity": rng.randint(1, 5),
                "order_date": faker.date_between_dates(
                    date_start=date(2025, 1, 1), date_end=REFERENCE_DATE
                ).isoformat(),
                "order_status": rng.choice(statuses),
            }
        )

    if inject_quality_issues:
        # These known defects give the cleaning and validation stages realistic
        # cases to handle.
        customers[0]["city"] = None
        products[0]["stock_quantity"] = None
        orders[0]["order_status"] = None
        if orders_count >= 2:
            orders[1]["quantity"] = -2
        if orders_count >= 3:
            orders[2]["customer_id"] = customers_count + 100
        if orders_count >= 4:
            orders[3]["order_date"] = "not-a-date"

    datasets = {
        "customers": customers,
        "products": products,
        "orders": orders,
    }
    paths: dict[str, Path] = {}
    for name, rows in datasets.items():
        if inject_quality_issues:
            # Duplicate the first business key to exercise downstream deduplication.
            rows = [*rows, rows[0].copy()]
        path = output_dir / f"{name}.csv"
        pd.DataFrame(rows).to_csv(path, index=False)
        paths[name] = path

    LOGGER.info(
        "Generated %s customers, %s products, and %s orders in %s",
        customers_count,
        products_count,
        orders_count,
        output_dir,
    )
    return paths


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    generate_data()
