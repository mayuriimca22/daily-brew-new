"""Tests for dashboard aggregates over isolated SQLite data."""

from __future__ import annotations

from pathlib import Path

from database.connection import managed_connection
from database.repository import (
    get_dashboard_commerce_metrics,
    get_recorded_order_value_over_time,
    insert_order,
)
from database.schema import initialize_schema


def test_order_value_and_packed_counts_use_real_order_rows(tmp_path: Path) -> None:
    db_path = tmp_path / "dashboard.sqlite"
    with managed_connection(db_path, create_if_missing=True) as conn:
        initialize_schema(conn)

    orders = (
        ("DB90101", "2027-01-03T08:00:00", "delivered", 299),
        ("DB90102", "2027-01-03T11:00:00", "packed", 499),
        ("DB90103", "2027-01-04T09:00:00", "packed", 349),
    )
    for order_id, created_at, status, total in orders:
        insert_order(
            {
                "order_id": order_id,
                "customer_phone": "9876543210",
                "customer_name": "Test Customer",
                "created_at": created_at,
                "status": status,
                "items": "Coffee",
                "total": total,
            },
            db_path,
        )

    assert get_dashboard_commerce_metrics(db_path) == {
        "recorded_order_value": 1147,
        "packed_orders": 2,
    }
    assert get_recorded_order_value_over_time(db_path) == [
        {"order_date": "2027-01-03", "amount": 798},
        {"order_date": "2027-01-04", "amount": 349},
    ]
