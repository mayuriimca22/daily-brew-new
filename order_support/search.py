"""Order search and customer order-history lookup utilities."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from order_support.data_loader import normalize_phone


def _order_sort_key(order: dict[str, Any]) -> tuple[datetime, str]:
    """Deterministic sort key: newest created_dt first, then order_id descending."""
    dt = order.get("created_dt")
    safe_dt = dt if isinstance(dt, datetime) else datetime.min
    return (safe_dt, str(order.get("order_id") or "").upper())


def sort_orders_newest_first(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return a new list of orders sorted newest-first with deterministic tie-breaking."""
    return sorted(orders, key=_order_sort_key, reverse=True)


def get_customer_orders(orders: list[dict[str, Any]], phone: str) -> list[dict[str, Any]]:
    """Return all orders for a customer phone number, newest first."""
    target_phone = normalize_phone(phone)
    if not target_phone:
        return []
    matches = [
        o for o in orders if normalize_phone(o.get("customer_phone")) == target_phone
    ]
    return sort_orders_newest_first(matches)


def get_latest_order(orders: list[dict[str, Any]], phone: str) -> dict[str, Any] | None:
    """Return the customer's latest order by created_at (deterministic tie-breaker)."""
    customer_orders = get_customer_orders(orders, phone)
    return customer_orders[0] if customer_orders else None


def detect_search_type(query: str) -> str:
    """Infer whether a query looks like an order_id, phone number, or AWB."""
    clean = query.strip()
    upper = clean.upper()
    if upper.startswith("DB") and upper[2:].isdigit():
        return "order_id"
    digits = normalize_phone(clean)
    if len(digits) == 10 and digits.isdigit() and not any(ch.isalpha() for ch in clean):
        return "phone"
    return "awb"


def search_orders(
    orders: list[dict[str, Any]],
    query: str,
    search_type: str = "auto",
) -> list[dict[str, Any]]:
    """Search orders by phone, order_id, or AWB (case-insensitive, whitespace-trimmed).

    Returns matching orders sorted newest first.
    """
    clean_query = str(query or "").strip()
    if not clean_query:
        return []

    mode = search_type.strip().lower()
    if mode == "auto":
        mode = detect_search_type(clean_query)

    if mode == "phone":
        target_phone = normalize_phone(clean_query)
        if not target_phone:
            return []
        matches = [
            o for o in orders if normalize_phone(o.get("customer_phone")) == target_phone
        ]
    elif mode == "order_id":
        target_id = clean_query.upper()
        matches = [
            o for o in orders if str(o.get("order_id") or "").strip().upper() == target_id
        ]
    elif mode == "awb":
        target_awb = clean_query.upper()
        matches = [
            o
            for o in orders
            if str(o.get("awb") or "").strip().upper() == target_awb and target_awb != ""
        ]
    else:
        raise ValueError(f"Unsupported search_type '{search_type}'. Use auto, phone, order_id, or awb.")

    return sort_orders_newest_first(matches)
