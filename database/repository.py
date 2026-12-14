"""Parameterized SQLite repository for orders, tickets, analytics, and operational flags."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from database.connection import DuplicateRecordError, managed_connection
from order_support.data_loader import normalize_phone, parse_datetime_safe
from order_support.flags import evaluate_delayed_order
from order_support.reply_generator import generate_suggested_reply


def _row_to_order(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite Row from orders into a normalized application dictionary."""
    data = dict(row)
    total_val = float(data.get("total") or 0)
    data["total"] = int(total_val) if total_val.is_integer() else round(total_val, 2)
    data["created_dt"] = parse_datetime_safe(data.get("created_at"))
    data["shipped_dt"] = parse_datetime_safe(data.get("shipped_at"))
    return data


def _row_to_ticket(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite Row from tickets into a normalized application dictionary."""
    data = dict(row)
    data["created_dt"] = parse_datetime_safe(data.get("created_at"))
    return data


def _detect_search_type(query: str) -> str:
    clean = query.strip()
    upper = clean.upper()
    if upper.startswith("DB") and upper[2:] and upper[2:].isalnum():
        return "order_id"
    digits = normalize_phone(clean)
    if len(digits) == 10 and digits.isdigit() and not any(ch.isalpha() for ch in clean):
        return "phone"
    return "awb"


def insert_order(order: dict[str, Any], db_path: str | Path | None = None) -> None:
    """Insert a single order using parameterized SQL; raises DuplicateRecordError on conflict."""
    sql = """
        INSERT INTO orders (
            order_id, customer_phone, customer_name, created_at, status,
            courier, awb, pincode, items, total, shipped_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    params = (
        str(order.get("order_id") or "").strip(),
        normalize_phone(order.get("customer_phone")),
        str(order.get("customer_name") or "").strip() or "Unknown Customer",
        str(order.get("created_at") or "").strip(),
        str(order.get("status") or "").strip().lower(),
        str(order.get("courier") or "").strip(),
        str(order.get("awb") or "").strip(),
        str(order.get("pincode") or "").strip(),
        str(order.get("items") or "").strip(),
        float(order.get("total") or 0),
        str(order.get("shipped_at") or "").strip(),
    )
    try:
        with managed_connection(db_path) as conn:
            conn.execute(sql, params)
    except sqlite3.IntegrityError as exc:
        raise DuplicateRecordError(f"Order insertion failed: {exc}") from exc


def insert_ticket(ticket: dict[str, Any], db_path: str | Path | None = None) -> None:
    """Insert a single ticket using parameterized SQL; raises DuplicateRecordError on conflict."""
    sql = """
        INSERT INTO tickets (
            ticket_id, customer_phone, created_at, channel, message, status
        ) VALUES (?, ?, ?, ?, ?, ?)
    """
    params = (
        str(ticket.get("ticket_id") or "").strip(),
        normalize_phone(ticket.get("customer_phone")),
        str(ticket.get("created_at") or "").strip(),
        str(ticket.get("channel") or "").strip().lower() or "unknown",
        str(ticket.get("message") or "").strip(),
        str(ticket.get("status") or "").strip().lower(),
    )
    try:
        with managed_connection(db_path) as conn:
            conn.execute(sql, params)
    except sqlite3.IntegrityError as exc:
        raise DuplicateRecordError(f"Ticket insertion failed: {exc}") from exc


def search_orders_by_phone(
    phone: str,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return all orders for a normalized 10-digit phone number, newest first."""
    target = normalize_phone(phone)
    if not target:
        return []
    sql = """
        SELECT order_id, customer_phone, customer_name, created_at, status,
               courier, awb, pincode, items, total, shipped_at
        FROM orders
        WHERE customer_phone = ?
        ORDER BY created_at DESC, order_id DESC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql, (target,)).fetchall()
    return [_row_to_order(r) for r in rows]


def search_order_by_id(
    order_id: str,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return matching order(s) by case-insensitive Order ID."""
    target = str(order_id or "").strip()
    if not target:
        return []
    sql = """
        SELECT order_id, customer_phone, customer_name, created_at, status,
               courier, awb, pincode, items, total, shipped_at
        FROM orders
        WHERE order_id = ? COLLATE NOCASE
        ORDER BY created_at DESC, order_id DESC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql, (target,)).fetchall()
    return [_row_to_order(r) for r in rows]


def search_order_by_awb(
    awb: str,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return matching order(s) by case-insensitive non-empty AWB number."""
    target = str(awb or "").strip()
    if not target:
        return []
    sql = """
        SELECT order_id, customer_phone, customer_name, created_at, status,
               courier, awb, pincode, items, total, shipped_at
        FROM orders
        WHERE awb = ? COLLATE NOCASE AND awb != ''
        ORDER BY created_at DESC, order_id DESC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql, (target,)).fetchall()
    return [_row_to_order(r) for r in rows]


def search_orders(
    query: str,
    search_type: str = "auto",
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Search orders in SQLite by phone, order_id, AWB, or auto-detect."""
    clean_query = str(query or "").strip()
    if not clean_query:
        return []

    mode = search_type.strip().lower()
    if mode == "auto":
        mode = _detect_search_type(clean_query)

    if mode == "phone":
        return search_orders_by_phone(clean_query, db_path=db_path)
    if mode == "order_id":
        return search_order_by_id(clean_query, db_path=db_path)
    if mode == "awb":
        return search_order_by_awb(clean_query, db_path=db_path)
    raise ValueError(f"Unsupported search_type '{search_type}'. Use auto, phone, order_id, or awb.")


def get_customer_order_history(
    phone: str,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return complete order history for a customer phone number, newest first."""
    return search_orders_by_phone(phone, db_path=db_path)


def get_latest_order_for_customer(
    phone: str,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Retrieve the single latest order for a customer phone using SQL sorting."""
    target = normalize_phone(phone)
    if not target:
        return None
    sql = """
        SELECT order_id, customer_phone, customer_name, created_at, status,
               courier, awb, pincode, items, total, shipped_at
        FROM orders
        WHERE customer_phone = ?
        ORDER BY created_at DESC, order_id DESC
        LIMIT 1
    """
    with managed_connection(db_path) as conn:
        row = conn.execute(sql, (target,)).fetchone()
    return _row_to_order(row) if row is not None else None


def get_open_tickets(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Retrieve all open tickets newest first."""
    sql = """
        SELECT ticket_id, customer_phone, created_at, channel, message, status
        FROM tickets
        WHERE status = 'open'
        ORDER BY created_at DESC, ticket_id DESC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql).fetchall()
    return [_row_to_ticket(r) for r in rows]


def get_tickets_by_customer(
    phone: str,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Retrieve all tickets (open and closed) for a customer phone, newest first."""
    target = normalize_phone(phone)
    if not target:
        return []
    sql = """
        SELECT ticket_id, customer_phone, created_at, channel, message, status
        FROM tickets
        WHERE customer_phone = ?
        ORDER BY created_at DESC, ticket_id DESC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql, (target,)).fetchall()
    return [_row_to_ticket(r) for r in rows]


def get_open_tickets_enriched(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Retrieve open tickets joined with each customer's latest order in a single SQL query."""
    sql = """
        WITH latest_orders AS (
            SELECT
                order_id, customer_phone, customer_name, created_at, status,
                courier, awb, pincode, items, total, shipped_at,
                ROW_NUMBER() OVER (
                    PARTITION BY customer_phone
                    ORDER BY created_at DESC, order_id DESC
                ) AS rn
            FROM orders
        ),
        order_counts AS (
            SELECT customer_phone, COUNT(*) AS total_orders
            FROM orders
            GROUP BY customer_phone
        )
        SELECT
            t.ticket_id,
            t.customer_phone,
            t.created_at AS ticket_created_at,
            t.channel,
            t.message,
            t.status AS ticket_status,
            lo.order_id,
            lo.customer_name,
            lo.created_at AS order_created_at,
            lo.status AS order_status,
            lo.courier,
            lo.awb,
            lo.pincode,
            lo.items,
            lo.total,
            lo.shipped_at,
            COALESCE(oc.total_orders, 0) AS total_customer_orders
        FROM tickets t
        LEFT JOIN latest_orders lo
            ON t.customer_phone = lo.customer_phone AND lo.rn = 1
        LEFT JOIN order_counts oc
            ON t.customer_phone = oc.customer_phone
        WHERE t.status = 'open'
        ORDER BY t.created_at DESC, t.ticket_id DESC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql).fetchall()

    enriched: list[dict[str, Any]] = []
    for row in rows:
        has_order = row["order_id"] is not None
        latest_order: dict[str, Any] | None = None
        if has_order:
            total_val = float(row["total"] or 0)
            latest_order = {
                "order_id": row["order_id"],
                "customer_phone": row["customer_phone"],
                "customer_name": row["customer_name"] or "Unknown Customer",
                "created_at": row["order_created_at"] or "",
                "created_dt": parse_datetime_safe(row["order_created_at"]),
                "status": row["order_status"] or "",
                "courier": row["courier"] or "",
                "awb": row["awb"] or "",
                "pincode": row["pincode"] or "",
                "items": row["items"] or "",
                "total": int(total_val) if total_val.is_integer() else round(total_val, 2),
                "shipped_at": row["shipped_at"] or "",
                "shipped_dt": parse_datetime_safe(row["shipped_at"]),
            }

        customer_name = (
            latest_order["customer_name"] if latest_order is not None else "Unknown Customer"
        )
        latest_status = (
            latest_order["status"] if latest_order is not None else "no_order_found"
        )
        ticket_dict = {
            "ticket_id": row["ticket_id"],
            "customer_phone": row["customer_phone"],
            "created_at": row["ticket_created_at"],
            "created_dt": parse_datetime_safe(row["ticket_created_at"]),
            "channel": row["channel"],
            "message": row["message"],
            "status": row["ticket_status"],
        }
        enriched.append(
            {
                "ticket": ticket_dict,
                "ticket_id": row["ticket_id"],
                "customer_phone": row["customer_phone"],
                "customer_name": customer_name,
                "created_at": row["ticket_created_at"],
                "channel": row["channel"],
                "message": row["message"],
                "latest_order": latest_order,
                "latest_order_id": latest_order["order_id"] if latest_order else "—",
                "latest_order_status": latest_status,
                "total_customer_orders": int(row["total_customer_orders"] or 0),
                "suggested_reply": generate_suggested_reply(
                    order=latest_order,
                    customer_name=customer_name,
                ),
            }
        )
    return enriched


def find_delayed_shipments_db(
    reference_dt: datetime | None = None,
    threshold_days: int = 7,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Query shipped orders via SQL and flag those strictly older than threshold_days (> 7)."""
    now_dt = reference_dt if reference_dt is not None else datetime.now()
    sql = """
        SELECT order_id, customer_phone, customer_name, created_at, status,
               courier, awb, shipped_at
        FROM orders
        WHERE status = 'shipped'
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql).fetchall()

    delayed: list[dict[str, Any]] = []
    for row in rows:
        record = evaluate_delayed_order(dict(row), now_dt=now_dt, threshold_days=threshold_days)
        if record is not None:
            delayed.append(record)

    delayed.sort(key=lambda r: (-r["days_since_shipment"], r["order_id"]))
    return delayed


def find_multiple_open_ticket_customers_db(
    min_open_tickets: int = 2,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Find unique customers with >= min_open_tickets open tickets via SQL aggregation."""
    agg_sql = """
        WITH flagged_phones AS (
            SELECT customer_phone, COUNT(*) AS open_count
            FROM tickets
            WHERE status = 'open' AND customer_phone != ''
            GROUP BY customer_phone
            HAVING COUNT(*) >= ?
        ),
        latest_names AS (
            SELECT
                customer_phone,
                customer_name,
                ROW_NUMBER() OVER (
                    PARTITION BY customer_phone
                    ORDER BY created_at DESC, order_id DESC
                ) AS rn
            FROM orders
        )
        SELECT
            fp.customer_phone,
            fp.open_count,
            COALESCE(ln.customer_name, 'Unknown Customer') AS customer_name,
            t.ticket_id,
            t.message,
            t.created_at
        FROM flagged_phones fp
        JOIN tickets t
            ON t.customer_phone = fp.customer_phone AND t.status = 'open'
        LEFT JOIN latest_names ln
            ON ln.customer_phone = fp.customer_phone AND ln.rn = 1
        ORDER BY fp.open_count DESC, fp.customer_phone ASC, t.created_at DESC, t.ticket_id DESC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(agg_sql, (min_open_tickets,)).fetchall()

    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        phone = row["customer_phone"]
        if phone not in grouped:
            grouped[phone] = {
                "customer_name": row["customer_name"],
                "customer_phone": phone,
                "open_ticket_count": int(row["open_count"]),
                "ticket_ids": [],
                "ticket_messages": [],
                "ticket_created_dates": [],
            }
        grouped[phone]["ticket_ids"].append(row["ticket_id"])
        grouped[phone]["ticket_messages"].append(row["message"])
        grouped[phone]["ticket_created_dates"].append(row["created_at"])

    result = list(grouped.values())
    result.sort(key=lambda c: (-c["open_ticket_count"], c["customer_phone"]))
    return result


def get_dashboard_metrics(
    reference_dt: datetime | None = None,
    db_path: str | Path | None = None,
) -> dict[str, int]:
    """Retrieve dynamic dashboard metrics directly from SQLite."""
    with managed_connection(db_path) as conn:
        total_orders = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
        open_tickets = int(
            conn.execute("SELECT COUNT(*) FROM tickets WHERE status = 'open'").fetchone()[0]
        )
        multi_open_row = conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT customer_phone
                FROM tickets
                WHERE status = 'open' AND customer_phone != ''
                GROUP BY customer_phone
                HAVING COUNT(*) >= 2
            )
            """
        ).fetchone()
        multi_open_customers = int(multi_open_row[0]) if multi_open_row else 0

    delayed_shipments = len(
        find_delayed_shipments_db(reference_dt=reference_dt, db_path=db_path)
    )
    return {
        "total_orders": total_orders,
        "open_tickets": open_tickets,
        "delayed_shipments": delayed_shipments,
        "multiple_open_ticket_customers": multi_open_customers,
    }


def get_dashboard_commerce_metrics(
    db_path: str | Path | None = None,
) -> dict[str, int | float]:
    """Return recorded order value and the count of orders awaiting dispatch."""
    sql = """
        SELECT
            COALESCE(SUM(total), 0) AS recorded_order_value,
            COALESCE(SUM(CASE WHEN status = 'packed' THEN 1 ELSE 0 END), 0)
                AS packed_orders
        FROM orders
    """
    with managed_connection(db_path) as conn:
        row = conn.execute(sql).fetchone()
    value = float(row["recorded_order_value"])
    return {
        "recorded_order_value": int(value) if value.is_integer() else round(value, 2),
        "packed_orders": int(row["packed_orders"]),
    }


def get_orders_by_status_counts(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Aggregate order counts by status from SQLite for dashboard visualization."""
    sql = """
        SELECT status, COUNT(*) AS count
        FROM orders
        GROUP BY status
        ORDER BY count DESC, status ASC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql).fetchall()
    return [{"status": r["status"], "count": int(r["count"])} for r in rows]


def get_tickets_by_status_counts(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Aggregate ticket counts by status (open vs closed) from SQLite."""
    sql = """
        SELECT status, COUNT(*) AS count
        FROM tickets
        GROUP BY status
        ORDER BY status DESC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql).fetchall()
    return [{"status": r["status"], "count": int(r["count"])} for r in rows]


def get_orders_over_time(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Aggregate daily order volume from SQLite using SUBSTR(created_at, 1, 10)."""
    sql = """
        SELECT SUBSTR(created_at, 1, 10) AS order_date, COUNT(*) AS count
        FROM orders
        WHERE LENGTH(created_at) >= 10
        GROUP BY order_date
        ORDER BY order_date ASC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql).fetchall()
    return [{"order_date": r["order_date"], "count": int(r["count"])} for r in rows]


def get_recorded_order_value_over_time(
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Aggregate stored order totals by creation date; this is not settlement revenue."""
    sql = """
        SELECT SUBSTR(created_at, 1, 10) AS order_date, SUM(total) AS amount
        FROM orders
        WHERE LENGTH(created_at) >= 10
        GROUP BY order_date
        ORDER BY order_date ASC
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql).fetchall()
    return [
        {
            "order_date": r["order_date"],
            "amount": int(float(r["amount"])) if float(r["amount"]).is_integer()
            else round(float(r["amount"]), 2),
        }
        for r in rows
    ]


def get_recent_orders(
    limit: int = 5,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Retrieve the most recent orders from SQLite ordered newest first."""
    sql = """
        SELECT order_id, customer_phone, customer_name, created_at, status,
               courier, awb, pincode, items, total, shipped_at
        FROM orders
        ORDER BY created_at DESC, order_id DESC
        LIMIT ?
    """
    with managed_connection(db_path) as conn:
        rows = conn.execute(sql, (max(1, int(limit)),)).fetchall()
    return [_row_to_order(r) for r in rows]
