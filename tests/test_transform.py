from datetime import date

import pandas as pd

from src.transform import transform_data


def sample_sources():
    # Include duplicate keys and invalid values to exercise the cleaning rules.
    return {
        "customers": pd.DataFrame(
            [
                {
                    "customer_id": "1",
                    "customer_name": "Avery Smith",
                    "email": "AVERY@example.com",
                    "city": None,
                    "registration_date": "2025-01-01",
                },
                {
                    "customer_id": "1",
                    "customer_name": "Duplicate Customer",
                    "email": "duplicate@example.com",
                    "city": "Boston",
                    "registration_date": "2025-01-02",
                },
                {
                    "customer_id": "2",
                    "customer_name": "Morgan Lee",
                    "email": "morgan@example.com",
                    "city": "Seattle",
                    "registration_date": "2025-02-01",
                },
            ]
        ),
        "products": pd.DataFrame(
            [
                {
                    "product_id": "10",
                    "product_name": "Desk Lamp",
                    "category": "Home",
                    "price": "12.50",
                    "stock_quantity": None,
                },
                {
                    "product_id": "10",
                    "product_name": "Duplicate Product",
                    "category": "Home",
                    "price": "20.00",
                    "stock_quantity": "2",
                },
                {
                    "product_id": "11",
                    "product_name": "Notebook",
                    "category": "Books",
                    "price": "3.00",
                    "stock_quantity": "8",
                },
            ]
        ),
        "orders": pd.DataFrame(
            [
                {
                    "order_id": "100",
                    "customer_id": "1",
                    "product_id": "10",
                    "quantity": "2",
                    "order_date": "2025-03-01",
                    "order_status": None,
                },
                {
                    "order_id": "100",
                    "customer_id": "1",
                    "product_id": "10",
                    "quantity": "9",
                    "order_date": "2025-03-02",
                    "order_status": "delivered",
                },
                {
                    "order_id": "101",
                    "customer_id": "999",
                    "product_id": "10",
                    "quantity": "1",
                    "order_date": "2025-03-01",
                    "order_status": "delivered",
                },
                {
                    "order_id": "102",
                    "customer_id": "2",
                    "product_id": "11",
                    "quantity": "-1",
                    "order_date": "2025-03-01",
                    "order_status": "shipped",
                },
            ]
        ),
    }


def test_transform_deduplicates_cleans_types_and_calculates_sales():
    source = sample_sources()
    # The transform should produce cleaned frames without changing its inputs.
    before = {name: frame.copy(deep=True) for name, frame in source.items()}

    result = transform_data(source)

    assert len(result["customers"]) == 2
    assert len(result["products"]) == 2
    assert len(result["orders"]) == 1
    assert result["customers"].loc[0, "city"] == "Unknown"
    assert result["customers"].loc[0, "email"] == "avery@example.com"
    assert result["products"].loc[0, "stock_quantity"] == 0
    assert result["orders"].loc[0, "quantity"] == 2
    assert pd.api.types.is_integer_dtype(result["orders"]["quantity"])
    assert isinstance(result["orders"].loc[0, "order_date"], date)
    assert result["orders"].loc[0, "order_status"] == "pending"
    assert result["sales"].loc[0, "total_amount"] == 25.0
    assert result["sales"].loc[0, "order_date"] == pd.Timestamp("2025-03-01").date()

    for name, frame in source.items():
        pd.testing.assert_frame_equal(frame, before[name])


def test_transform_drops_bad_dates_and_invalid_products():
    source = sample_sources()
    source["orders"].loc[0, "order_date"] = "not-a-date"

    result = transform_data(source)

    assert result["orders"].empty
    assert result["sales"].empty
