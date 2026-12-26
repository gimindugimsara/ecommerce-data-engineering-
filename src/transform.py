"""Clean source records and construct the order-level sales fact dataset."""

import logging
from typing import Mapping

import pandas as pd


LOGGER = logging.getLogger(__name__)
VALID_STATUSES = {"pending", "processing", "shipped", "delivered", "cancelled"}
REQUIRED_COLUMNS = {
    "customers": {
        "customer_id",
        "customer_name",
        "email",
        "city",
        "registration_date",
    },
    "products": {
        "product_id",
        "product_name",
        "category",
        "price",
        "stock_quantity",
    },
    "orders": {
        "order_id",
        "customer_id",
        "product_id",
        "quantity",
        "order_date",
        "order_status",
    },
}
SALES_COLUMNS = [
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
]


def _require_columns(name: str, frame: pd.DataFrame) -> None:
    # Raise a clear error when a source dataset is missing expected fields.
    missing = REQUIRED_COLUMNS[name] - set(frame.columns)
    if missing:
        raise ValueError(f"{name} dataset is missing required columns: {', '.join(sorted(missing))}")


def _normalize_ids(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    # Normalize a join key and drop missing, invalid, or fractional IDs.
    result = frame.copy()
    result[column] = pd.to_numeric(result[column], errors="coerce")
    result = result.dropna(subset=[column])
    result = result[result[column] % 1 == 0]
    result[column] = result[column].astype("int64")
    return result


def transform_data(data: Mapping[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Return cleaned dimensions, orders, and order-level sales without mutating input.

    Business rules: retain the first record per business key; replace a missing
    city with ``Unknown``, missing stock with zero, and missing status with
    ``pending``; discard invalid required fields, nonpositive prices/quantities,
    invalid dates/statuses, and orders whose customer or product is absent.
    """
    missing_datasets = set(REQUIRED_COLUMNS) - set(data)
    if missing_datasets:
        raise ValueError(f"Missing datasets: {', '.join(sorted(missing_datasets))}")
    for name in REQUIRED_COLUMNS:
        _require_columns(name, data[name])

    # Keeping the first row gives each business key one stable source record.
    customers = _normalize_ids(data["customers"], "customer_id")
    customers = customers.drop_duplicates("customer_id", keep="first").copy()
    # These fields are needed for customer records in the warehouse.
    for column in ("customer_name", "email"):
        customers[column] = customers[column].astype("string").str.strip()
        customers = customers[customers[column].notna() & customers[column].ne("")]
    # A customer with an unreadable registration date cannot meet the table's
    # required DATE field.
    customer_dates = pd.to_datetime(
        customers["registration_date"],
        errors="coerce",
        format="ISO8601",
    )
    customers = customers[customer_dates.notna()].copy()
    customers["registration_date"] = customer_dates[customer_dates.notna()].dt.date
    customers["city"] = customers["city"].astype("string").str.strip()
    # Keep the customer when location is unknown so sales still join correctly.
    customers["city"] = customers["city"].fillna("").replace("", "Unknown")
    customers["email"] = customers["email"].str.lower()

    # A missing stock count means the item is out of stock, not that the product
    # itself should be removed from the catalog.
    products = _normalize_ids(data["products"], "product_id")
    products = products.drop_duplicates("product_id", keep="first").copy()
    for column in ("product_name", "category"):
        products[column] = products[column].astype("string").str.strip()
        products = products[products[column].notna() & products[column].ne("")]
    # Save the original values so blank stock can be defaulted without treating
    # other nonnumeric values as missing stock.
    raw_stock = products["stock_quantity"].copy()
    products["price"] = pd.to_numeric(products["price"], errors="coerce")
    products["stock_quantity"] = pd.to_numeric(products["stock_quantity"], errors="coerce")
    missing_stock = raw_stock.isna() | raw_stock.astype("string").str.strip().eq("")
    products.loc[missing_stock, "stock_quantity"] = 0
    # Keep positive prices and nonnegative whole-number stock counts.
    products = products[
        products["price"].notna()
        & (products["price"] > 0)
        & products["stock_quantity"].notna()
        & (products["stock_quantity"] >= 0)
        & (products["stock_quantity"] % 1 == 0)
    ].copy()
    products["price"] = products["price"].round(2)
    products["stock_quantity"] = products["stock_quantity"].astype("int64")

    orders = _normalize_ids(data["orders"], "order_id")
    orders = _normalize_ids(orders, "customer_id")
    orders = _normalize_ids(orders, "product_id")
    orders = orders.drop_duplicates("order_id", keep="first").copy()
    # Parse source values before filtering; invalid numbers and dates become
    # missing values and are removed by the order rules below.
    orders["quantity"] = pd.to_numeric(orders["quantity"], errors="coerce")
    orders["order_date"] = pd.to_datetime(
        orders["order_date"],
        errors="coerce",
        format="ISO8601",
    )
    # Match statuses case-insensitively and use the agreed default when blank.
    orders["order_status"] = (
        orders["order_status"]
        .astype("string")
        .str.strip()
        .str.lower()
        .replace("", pd.NA)
        .fillna("pending")
    )
    # Orders with invalid values or missing dimension records cannot produce a
    # reliable sales row, so remove them before joining.
    orders = orders[
        orders["quantity"].notna()
        & (orders["quantity"] > 0)
        & (orders["quantity"] % 1 == 0)
        & orders["order_date"].notna()
        & orders["order_status"].isin(VALID_STATUSES)
        & orders["customer_id"].isin(customers["customer_id"])
        & orders["product_id"].isin(products["product_id"])
    ].copy()
    orders["quantity"] = orders["quantity"].astype("int64")
    orders["order_date"] = orders["order_date"].dt.date

    # Each order should match one customer and one product in the cleaned
    # dimensions; merge validation protects that grain.
    sales = orders.merge(
        customers[["customer_id", "customer_name", "city"]],
        on="customer_id",
        how="inner",
        validate="many_to_one",
    ).merge(
        products[["product_id", "product_name", "category", "price"]],
        on="product_id",
        how="inner",
        validate="many_to_one",
    )
    sales = sales.rename(columns={"price": "unit_price"})
    # Each valid order contributes one sales row, with its line value calculated
    # from the ordered quantity and the product price.
    sales["total_amount"] = (sales["quantity"] * sales["unit_price"]).round(2)
    sales = sales[SALES_COLUMNS].copy()

    result = {
        "customers": customers.reset_index(drop=True),
        "products": products.reset_index(drop=True),
        "orders": orders.reset_index(drop=True),
        "sales": sales.reset_index(drop=True),
    }
    LOGGER.info(
        "Transformed rows: customers=%s products=%s orders=%s sales=%s",
        *(len(result[name]) for name in ("customers", "products", "orders", "sales")),
    )
    return result
