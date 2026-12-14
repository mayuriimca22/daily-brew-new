"""Ticket filtering and enrichment with latest customer order & suggested reply."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from order_support.reply_generator import generate_suggested_reply
from order_support.search import get_customer_orders


def _ticket_sort_key(ticket: dict[str, Any]) -> tuple[datetime, str]:
    dt = ticket.get("created_dt")
    safe_dt = dt if isinstance(dt, datetime) else datetime.min
    return (safe_dt, str(ticket.get("ticket_id") or "").upper())


def get_open_tickets(tickets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return only tickets with status 'open', sorted newest first."""
    open_list = [
        t for t in tickets if str(t.get("status") or "").strip().lower() == "open"
    ]
    return sorted(open_list, key=_ticket_sort_key, reverse=True)


def enrich_open_tickets(
    tickets: list[dict[str, Any]],
    orders: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Pair each open ticket with the customer's latest order and suggested reply."""
    enriched: list[dict[str, Any]] = []
    for ticket in get_open_tickets(tickets):
        phone = str(ticket.get("customer_phone") or "")
        customer_orders = get_customer_orders(orders, phone)
        latest_order = customer_orders[0] if customer_orders else None

        customer_name = (
            latest_order.get("customer_name")
            if latest_order is not None
            else "Unknown Customer"
        )
        latest_status = (
            latest_order.get("status")
            if latest_order is not None
            else "no_order_found"
        )
        suggested_reply = generate_suggested_reply(
            order=latest_order,
            customer_name=customer_name,
        )

        enriched.append(
            {
                "ticket": ticket,
                "ticket_id": ticket["ticket_id"],
                "customer_phone": phone,
                "customer_name": customer_name,
                "created_at": ticket.get("created_at", ""),
                "channel": ticket.get("channel", ""),
                "message": ticket.get("message", ""),
                "latest_order": latest_order,
                "latest_order_id": latest_order["order_id"] if latest_order else "—",
                "latest_order_status": latest_status,
                "total_customer_orders": len(customer_orders),
                "suggested_reply": suggested_reply,
            }
        )
    return enriched
