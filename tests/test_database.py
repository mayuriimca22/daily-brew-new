"""Comprehensive SQLite database, repository, index, and security tests."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from database.connection import (
    DatabaseNotFoundError,
    DuplicateRecordError,
    get_connection,
    managed_connection,
)
from database.repository import (
    find_delayed_shipments_db,
    find_multiple_open_ticket_customers_db,
    get_dashboard_metrics,
    get_latest_order_for_customer,
    get_open_tickets,
    get_open_tickets_enriched,
    get_tickets_by_customer,
    insert_order,
    insert_ticket,
    search_orders,
)
from database.schema import EXPECTED_INDEXES, initialize_schema
from database.seed import seed_database


def test_missing_database_raises_clear_error(tmp_path: Path) -> None:
    missing_db = tmp_path / "does_not_exist.db"
    with pytest.raises(DatabaseNotFoundError):
        get_connection(missing_db, create_if_missing=False)


def test_seed_initializes_schema_indexes_and_is_idempotent(tmp_path: Path) -> None:
    db_file = tmp_path / "test_daily_brew.db"
    first = seed_database(db_path=db_file)
    assert first["total_orders_in_db"] == 1000
    assert first["total_tickets_in_db"] == 120
    assert first["orders_inserted"] == 1000
    assert first["tickets_inserted"] == 120

    # Running again must not duplicate rows
    second = seed_database(db_path=db_file)
    assert second["orders_inserted"] == 0
    assert second["orders_skipped_existing"] == 1000
    assert second["tickets_inserted"] == 0
    assert second["tickets_skipped_existing"] == 120
    assert second["total_orders_in_db"] == 1000
    assert second["total_tickets_in_db"] == 120

    # Verify all expected tables and indexes exist + EXPLAIN QUERY PLAN uses index
    with managed_connection(db_file) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {"orders", "tickets"}.issubset(tables)

        indexes = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            ).fetchall()
        }
        for idx_name in EXPECTED_INDEXES:
            assert idx_name in indexes

        plan = " ".join(
            str(r["detail"])
            for r in conn.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM orders WHERE customer_phone = ?",
                ("9876500011",),
            ).fetchall()
        )
        assert "USING INDEX idx_orders_customer_phone" in plan

    # Verify reset creates backup before re-seeding
    reset_res = seed_database(db_path=db_file, reset=True)
    assert reset_res["backup_path"] is not None
    assert Path(reset_res["backup_path"]).exists()
    assert reset_res["total_orders_in_db"] == 1000


def test_insert_duplicate_rollback_and_connection_cleanup(tmp_path: Path) -> None:
    db_file = tmp_path / "ops.db"
    with managed_connection(db_file, create_if_missing=True) as conn:
        initialize_schema(conn)

    insert_order(
        {
            "order_id": "DB9001",
            "customer_phone": "9811111111",
            "customer_name": "Neha T",
            "created_at": "2026-12-01T10:00:00",
            "status": "packed",
            "total": 499,
        },
        db_path=db_file,
    )
    insert_ticket(
        {
            "ticket_id": "T9001",
            "customer_phone": "9811111111",
            "created_at": "2026-12-02T10:00:00",
            "channel": "whatsapp",
            "message": "Need order update",
            "status": "open",
        },
        db_path=db_file,
    )

    # Duplicate primary key must raise DuplicateRecordError
    with pytest.raises(DuplicateRecordError):
        insert_order(
            {
                "order_id": "db9001",
                "customer_phone": "9811111111",
                "customer_name": "Neha T",
                "created_at": "2026-12-01T10:00:00",
                "status": "packed",
                "total": 499,
            },
            db_path=db_file,
        )

    # Transaction rollback check
    with pytest.raises(RuntimeError):
        with managed_connection(db_file) as conn:
            conn.execute(
                "INSERT INTO orders (order_id, customer_phone, customer_name, created_at, status) "
                "VALUES (?, ?, ?, ?, ?)",
                ("DB9002", "9822222222", "Rollback Test", "2026-12-02T10:00:00", "packed"),
            )
            raise RuntimeError("Force rollback")

    assert search_orders("DB9002", search_type="order_id", db_path=db_file) == []
    # Persistence check via fresh connection (and verifies connection was cleanly closed)
    assert len(search_orders("DB9001", search_type="order_id", db_path=db_file)) == 1


def test_sqlite_order_search_and_sql_injection_safety(tmp_path: Path) -> None:
    db_file = tmp_path / "search.db"
    seed_database(db_path=db_file)

    # Phone search -> newest first
    asha_orders = search_orders("  +91 9876500011 ", search_type="phone", db_path=db_file)
    assert [o["order_id"] for o in asha_orders] == ["DB10233", "DB10231"]

    # Order ID & AWB (case-insensitive + whitespace)
    assert search_orders(" db10232 ", search_type="order_id", db_path=db_file)[0]["customer_name"] == "Rohit K"
    assert search_orders(" dl883355 ", search_type="awb", db_path=db_file)[0]["order_id"] == "DB10234"

    # Unknown values
    assert search_orders("9999999999", search_type="phone", db_path=db_file) == []
    assert search_orders("DB999999", search_type="order_id", db_path=db_file) == []
    assert search_orders("XX000000", search_type="awb", db_path=db_file) == []

    # SQL injection-style payloads must return [] and leave DB intact
    for payload in ("' OR '1'='1", "DB10231'; DROP TABLE orders; --", "1 OR 1=1"):
        assert search_orders(payload, search_type="order_id", db_path=db_file) == []
        assert search_orders(payload, search_type="awb", db_path=db_file) == []

    metrics = get_dashboard_metrics(db_path=db_file)
    assert metrics["total_orders"] == 1000


def test_sqlite_tickets_latest_order_and_flags(tmp_path: Path) -> None:
    db_file = tmp_path / "flags.db"
    with managed_connection(db_file, create_if_missing=True) as conn:
        initialize_schema(conn)

    sample_orders = [
        # Older & newer order for customer 1 (packed latest)
        {"order_id": "DB1", "customer_phone": "9111111111", "customer_name": "Cust One", "created_at": "2026-12-01T10:00:00", "status": "shipped", "courier": "Delhivery", "awb": "DL1", "shipped_at": "2026-12-02T10:00:00"},
        {"order_id": "DB2", "customer_phone": "9111111111", "customer_name": "Cust One", "created_at": "2026-12-10T10:00:00", "status": "packed"},
        # Shipped exactly 7 days old -> NOT delayed
        {"order_id": "DB3", "customer_phone": "9222222222", "customer_name": "Cust Two", "created_at": "2026-12-04T10:00:00", "status": "shipped", "courier": "BlueDart", "awb": "BD3", "shipped_at": "2026-12-05T08:00:00"},
        # Shipped 3 days old -> NOT delayed
        {"order_id": "DB4", "customer_phone": "9333333333", "customer_name": "Cust Three", "created_at": "2026-12-08T10:00:00", "status": "shipped", "courier": "DTDC", "awb": "DT4", "shipped_at": "2026-12-09T10:00:00"},
        # Delivered 20 days ago -> NOT delayed
        {"order_id": "DB5", "customer_phone": "9444444444", "customer_name": "Cust Four", "created_at": "2026-11-20T10:00:00", "status": "delivered", "courier": "BlueDart", "awb": "BD5", "shipped_at": "2026-11-21T10:00:00"},
        # Returned 20 days ago -> NOT delayed
        {"order_id": "DB6", "customer_phone": "9555555555", "customer_name": "Cust Five", "created_at": "2026-11-20T10:00:00", "status": "returned", "courier": "Delhivery", "awb": "DL6", "shipped_at": "2026-11-21T10:00:00"},
    ]
    for o in sample_orders:
        insert_order(o, db_path=db_file)

    sample_tickets = [
        {"ticket_id": "T1", "customer_phone": "9111111111", "created_at": "2026-12-11T09:00:00", "channel": "whatsapp", "message": "Where is my order?", "status": "open"},
        {"ticket_id": "T2", "customer_phone": "9111111111", "created_at": "2026-12-11T12:00:00", "channel": "email", "message": "Still waiting", "status": "open"},
        {"ticket_id": "T3", "customer_phone": "9111111111", "created_at": "2026-12-03T12:00:00", "channel": "email", "message": "Closed earlier", "status": "closed"},
        {"ticket_id": "T4", "customer_phone": "9222222222", "created_at": "2026-12-10T10:00:00", "channel": "whatsapp", "message": "One open", "status": "open"},
        {"ticket_id": "T5", "customer_phone": "9222222222", "created_at": "2026-12-08T10:00:00", "channel": "email", "message": "One closed", "status": "closed"},
    ]
    for t in sample_tickets:
        insert_ticket(t, db_path=db_file)

    latest = get_latest_order_for_customer("9111111111", db_path=db_file)
    assert latest is not None and latest["order_id"] == "DB2"

    open_t = get_open_tickets(db_path=db_file)
    assert [t["ticket_id"] for t in open_t] == ["T2", "T1", "T4"]

    all_c1_t = get_tickets_by_customer("9111111111", db_path=db_file)
    assert len(all_c1_t) == 3

    enriched = get_open_tickets_enriched(db_path=db_file)
    t1_enriched = next(e for e in enriched if e["ticket_id"] == "T1")
    assert t1_enriched["latest_order_id"] == "DB2"
    assert "packed" in t1_enriched["suggested_reply"].lower()

    ref_dt = datetime(2026, 12, 12, 16, 0, 0)
    delayed = find_delayed_shipments_db(reference_dt=ref_dt, db_path=db_file)
    assert [d["order_id"] for d in delayed] == ["DB1"]
    assert delayed[0]["days_since_shipment"] == 10

    multi = find_multiple_open_ticket_customers_db(db_path=db_file)
    assert len(multi) == 1
    assert multi[0]["customer_phone"] == "9111111111"
    assert multi[0]["open_ticket_count"] == 2
