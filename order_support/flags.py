"""Operational alerting flags: Delayed Shipments (>7 days) and Multiple Open Tickets."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from order_support.data_loader import normalize_phone, parse_datetime_safe
from order_support.search import get_latest_order


def evaluate_delayed_order(
    order: dict[str, Any],
    now_dt: datetime,
    threshold_days: int = 7,
) -> dict[str, Any] | None:
    """Evaluate a single order against the delayed-shipment rule (> threshold_days).

    Returns a formatted delay record if the order is 'shipped' and strictly older than
    ``threshold_days``, otherwise returns ``None``.
    """
    status = str(order.get("status") or "").strip().lower()
    if status != "shipped":
        return None

    shipped_raw = str(order.get("shipped_at") or "").strip()
    shipped_dt = order.get("shipped_dt") or parse_datetime_safe(shipped_raw)
    if shipped_dt is not None:
        shipment_date_used = shipped_raw or shipped_dt.isoformat()
        date_source = "shipped_at"
    else:
        created_raw = str(order.get("created_at") or "").strip()
        created_dt = order.get("created_dt") or parse_datetime_safe(created_raw)
        if created_dt is None:
            return None
        shipped_dt = created_dt
        shipment_date_used = created_raw or created_dt.isoformat()
        date_source = "created_at_fallback"

    days_since = (now_dt.date() - shipped_dt.date()).days
    if days_since <= threshold_days:
        return None

    return {
        "order_id": order.get("order_id", ""),
        "customer_name": order.get("customer_name", "Unknown Customer"),
        "customer_phone": order.get("customer_phone", ""),
        "courier": order.get("courier", "") or "—",
        "awb": order.get("awb", "") or "—",
        "shipment_date_used": shipment_date_used,
        "date_source": date_source,
        "days_since_shipment": days_since,
        "flag": f"DELAYED (> {threshold_days} days)",
    }


def find_delayed_shipments(
    orders: list[dict[str, Any]],
    reference_dt: datetime | None = None,
    threshold_days: int = 7,
) -> list[dict[str, Any]]:
    """Identify orders with status 'shipped' whose shipment age exceeds threshold_days (> 7)."""
    now_dt = reference_dt if reference_dt is not None else datetime.now()
    delayed: list[dict[str, Any]] = []

    for order in orders:
        record = evaluate_delayed_order(order, now_dt=now_dt, threshold_days=threshold_days)
        if record is not None:
            delayed.append(record)

    delayed.sort(key=lambda r: (-r["days_since_shipment"], r["order_id"]))
    return delayed


def find_multiple_open_ticket_customers(
    tickets: list[dict[str, Any]],
    orders: list[dict[str, Any]],
    min_open_tickets: int = 2,
) -> list[dict[str, Any]]:
    """Identify unique customers (by phone) who have >= min_open_tickets with status 'open'."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for ticket in tickets:
        status = str(ticket.get("status") or "").strip().lower()
        if status != "open":
            continue
        phone = normalize_phone(ticket.get("customer_phone"))
        if not phone:
            continue
        grouped[phone].append(ticket)

    flagged: list[dict[str, Any]] = []
    for phone, open_list in grouped.items():
        if len(open_list) < min_open_tickets:
            continue

        open_sorted = sorted(
            open_list,
            key=lambda t: (
                t.get("created_dt") if isinstance(t.get("created_dt"), datetime) else datetime.min,
                str(t.get("ticket_id") or ""),
            ),
            reverse=True,
        )
        latest_order = get_latest_order(orders, phone)
        customer_name = (
            latest_order.get("customer_name")
            if latest_order is not None
            else "Unknown Customer"
        )

        flagged.append(
            {
                "customer_name": customer_name,
                "customer_phone": phone,
                "open_ticket_count": len(open_sorted),
                "ticket_ids": [t["ticket_id"] for t in open_sorted],
                "ticket_messages": [t["message"] for t in open_sorted],
                "ticket_created_dates": [t["created_at"] for t in open_sorted],
            }
        )

    flagged.sort(key=lambda c: (-c["open_ticket_count"], c["customer_phone"]))
    return flagged
