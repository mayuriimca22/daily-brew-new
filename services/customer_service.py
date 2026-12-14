"""Customer-scoped access to storefront orders and confirmations."""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from database.connection import managed_connection
from database.repository import get_tickets_by_customer, insert_ticket
from services.auth_service import get_customer_phone, require_role
from services.checkout_service import get_order_confirmation


def get_customer_orders(
    user_id: int,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return only the signed-in customer's public order-tracking fields."""
    user = require_role(user_id, "customer", db_path)
    customer_id = user.get("customer_id")
    if customer_id is None:
        return []
    with managed_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT order_id, created_at, status, courier, awb, items, total
            FROM orders
            WHERE customer_id = ?
            ORDER BY created_at DESC, order_id DESC
            """,
            (customer_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_customer_order_confirmation(
    user_id: int,
    order_id: str,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Return a confirmation only when it belongs to the authenticated customer."""
    user = require_role(user_id, "customer", db_path)
    customer_id = user.get("customer_id")
    if customer_id is None:
        raise KeyError("Order not found.")
    with managed_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT order_id
            FROM orders
            WHERE order_id = ? COLLATE NOCASE AND customer_id = ?
            """,
            (str(order_id or "").strip(), customer_id),
        ).fetchone()
    if row is None:
        raise KeyError("Order not found.")
    return get_order_confirmation(str(row["order_id"]), db_path)


def get_customer_support_tickets(
    user_id: int,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return support tickets associated with the signed-in customer's registered phone."""
    phone = get_customer_phone(user_id, db_path)
    if phone is None:
        return []
    return get_tickets_by_customer(phone, db_path)


def create_customer_support_ticket(
    user_id: int,
    message: str,
    db_path: str | Path | None = None,
) -> dict[str, str]:
    """Create an open support ticket linked to the signed-in customer's registered phone."""
    clean_message = str(message or "").strip()
    if not clean_message:
        raise ValueError("Enter a message before submitting your support request.")
    if len(clean_message) > 2000:
        raise ValueError("Support messages must be 2,000 characters or fewer.")

    phone = get_customer_phone(user_id, db_path)
    if phone is None:
        raise ValueError(
            "Add a registered phone number to your account before creating a support request."
        )

    created_at = datetime.now().astimezone().isoformat(timespec="seconds")
    ticket_id = f"CS-{uuid.uuid4().hex[:12].upper()}"
    insert_ticket(
        {
            "ticket_id": ticket_id,
            "customer_phone": phone,
            "created_at": created_at,
            "channel": "web",
            "message": clean_message,
            "status": "open",
        },
        db_path,
    )
    return {"ticket_id": ticket_id, "created_at": created_at, "status": "open"}
