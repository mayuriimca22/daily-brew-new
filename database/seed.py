"""Idempotent CSV-to-SQLite migration and seeding CLI for Daily Brew."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from database.connection import (
    DEFAULT_DB_PATH,
    backup_database,
    managed_connection,
    resolve_db_path,
)
from database.schema import initialize_schema
from order_support.data_loader import (
    DEFAULT_ORDERS_PATH,
    DEFAULT_TICKETS_PATH,
    load_orders,
    load_tickets,
)
from services.product_service import sync_products


def seed_database(
    db_path: str | Path | None = None,
    orders_csv: str | Path | None = None,
    tickets_csv: str | Path | None = None,
    *,
    reset: bool = False,
) -> dict[str, Any]:
    """Initialize SQLite schema and import CSV records idempotently.

    When ``reset=False`` (default), existing rows are preserved via ``INSERT OR IGNORE``.
    When ``reset=True`` and a database file already exists, a timestamped backup is
    created automatically before clearing and re-importing.
    """
    target_db = resolve_db_path(db_path)
    orders_path = Path(orders_csv) if orders_csv is not None else DEFAULT_ORDERS_PATH
    tickets_path = Path(tickets_csv) if tickets_csv is not None else DEFAULT_TICKETS_PATH

    orders, order_warnings = load_orders(orders_path)
    tickets, ticket_warnings = load_tickets(tickets_path)

    backup_path: Path | None = None
    if reset and target_db.exists():
        backup_path = backup_database(target_db)

    order_sql = """
        INSERT OR IGNORE INTO orders (
            order_id, customer_phone, customer_name, created_at, status,
            courier, awb, pincode, items, total, shipped_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    ticket_sql = """
        INSERT OR IGNORE INTO tickets (
            ticket_id, customer_phone, created_at, channel, message, status
        ) VALUES (?, ?, ?, ?, ?, ?)
    """

    with managed_connection(target_db, create_if_missing=True) as conn:
        initialize_schema(conn)

        if reset:
            conn.execute("DELETE FROM tickets;")
            conn.execute("DELETE FROM orders;")

        before_orders = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
        before_tickets = int(conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0])

        order_rows = [
            (
                o["order_id"],
                o["customer_phone"],
                o["customer_name"],
                o["created_at"],
                o["status"],
                o["courier"],
                o["awb"],
                o["pincode"],
                o["items"],
                float(o["total"] or 0),
                o["shipped_at"],
            )
            for o in orders
        ]
        ticket_rows = [
            (
                t["ticket_id"],
                t["customer_phone"],
                t["created_at"],
                t["channel"],
                t["message"],
                t["status"],
            )
            for t in tickets
        ]

        conn.executemany(order_sql, order_rows)
        conn.executemany(ticket_sql, ticket_rows)

        after_orders = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
        after_tickets = int(conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0])

    sync_products(target_db)

    orders_inserted = after_orders - before_orders
    tickets_inserted = after_tickets - before_tickets

    return {
        "db_path": str(target_db),
        "backup_path": str(backup_path) if backup_path else None,
        "csv_orders_read": len(orders),
        "csv_tickets_read": len(tickets),
        "orders_inserted": orders_inserted,
        "orders_skipped_existing": len(orders) - orders_inserted,
        "tickets_inserted": tickets_inserted,
        "tickets_skipped_existing": len(tickets) - tickets_inserted,
        "total_orders_in_db": after_orders,
        "total_tickets_in_db": after_tickets,
        "warnings": order_warnings + ticket_warnings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Initialize Daily Brew SQLite database and migrate CSV datasets idempotently."
    )
    parser.add_argument(
        "--db-path",
        default=str(DEFAULT_DB_PATH),
        help="Target SQLite database file path.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Backup existing DB, clear tables, and re-import from CSV.",
    )
    args = parser.parse_args()

    summary = seed_database(db_path=args.db_path, reset=args.reset)
    print("=== Daily Brew SQLite Migration Summary ===")
    print(f"Database: {summary['db_path']}")
    if summary["backup_path"]:
        print(f"Backup created: {summary['backup_path']}")
    print(
        f"Orders  -> CSV: {summary['csv_orders_read']} | Inserted: {summary['orders_inserted']} "
        f"| Skipped (existing): {summary['orders_skipped_existing']} | Total in DB: {summary['total_orders_in_db']}"
    )
    print(
        f"Tickets -> CSV: {summary['csv_tickets_read']} | Inserted: {summary['tickets_inserted']} "
        f"| Skipped (existing): {summary['tickets_skipped_existing']} | Total in DB: {summary['total_tickets_in_db']}"
    )
    if summary["warnings"]:
        print(f"Warnings ({len(summary['warnings'])}):")
        for w in summary["warnings"]:
            print(f"  - {w}")


if __name__ == "__main__":
    main()
