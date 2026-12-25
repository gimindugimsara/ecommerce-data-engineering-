import pandas as pd
import pytest

from src.validate import DataValidationError, validate_data


def valid_data():
    # Use matching customer, product, order, and sales records for valid cases.
    customers = pd.DataFrame(
        [
            {
                "customer_id": 1,
                "customer_name": "Avery Smith",
                "email": "avery@example.com",
                "city": "Chicago",
                "registration_date": "2025-01-01",
            }
        ]
    )
    products = pd.DataFrame(
        [
            {
                "product_id": 10,
                "product_name": "Desk Lamp",
                "category": "Home",
                "price": 12.5,
                "stock_quantity": 4,
            }
        ]
    )
    orders = pd.DataFrame(
        [
            {
                "order_id": 100,
                "customer_id": 1,
                "product_id": 10,
                "quantity": 2,
                "order_date": "2025-03-01",
                "order_status": "delivered",
            }
        ]
    )
    sales = pd.DataFrame(
        [
            {
                "order_id": 100,
                "customer_id": 1,
                "product_id": 10,
                "quantity": 2,
                "order_date": "2025-03-01",
                "order_status": "delivered",
                "customer_name": "Avery Smith",
                "city": "Chicago",
                "product_name": "Desk Lamp",
                "category": "Home",
                "unit_price": 12.5,
                "total_amount": 25.0,
            }
        ]
    )
    return {"customers": customers, "products": products, "orders": orders, "sales": sales}


def test_valid_data_passes_all_checks():
    assert validate_data(valid_data()) is True


@pytest.mark.parametrize(
    ("dataset", "column", "value", "message"),
    [
        ("products", "price", -1, "price must be positive"),
        ("products", "price", "12.50", "must be numeric"),
        ("orders", "customer_id", 999, "absent from customers"),
        ("orders", "quantity", 0, "quantities must be positive"),
        ("orders", "order_status", "unknown", "unsupported status"),
        ("orders", "order_date", "not-a-date", "dates must be valid"),
        ("sales", "total_amount", -0.01, "cannot be negative"),
        ("sales", "total_amount", 20.0, "does not match quantity multiplied"),
    ],
)
def test_invalid_records_raise_useful_validation_errors(dataset, column, value, message):
    data = valid_data()
    if isinstance(value, str):
        # Store invalid text as an object so pandas accepts it in numeric columns.
        data[dataset][column] = data[dataset][column].astype("object")
    data[dataset].loc[0, column] = value

    with pytest.raises(DataValidationError, match=message):
        validate_data(data)


def test_sales_foreign_keys_must_match_the_source_order():
    data = valid_data()
    data["sales"].loc[0, "product_id"] = 99

    with pytest.raises(DataValidationError, match="absent from products"):
        validate_data(data)


def test_sales_order_values_must_match_the_order_record():
    data = valid_data()
    data["sales"].loc[0, "quantity"] = 3
    data["sales"].loc[0, "total_amount"] = 37.5

    with pytest.raises(DataValidationError, match="do not match their source orders"):
        validate_data(data)


def test_duplicate_primary_keys_are_rejected():
    data = valid_data()
    data["customers"] = pd.concat(
        [data["customers"], data["customers"]],
        ignore_index=True,
    )

    with pytest.raises(DataValidationError, match="duplicate primary keys"):
        validate_data(data)
