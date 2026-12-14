"""CSV data loading, validation, and normalization utilities for Daily Brew Order Support."""

from __future__ import annotations

import csv
import re
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ORDERS_PATH = PROJECT_ROOT / "data" / "orders.csv"
DEFAULT_TICKETS_PATH = PROJECT_ROOT / "data" / "tickets.csv"

VALID_ORDER_STATUSES = {"packed", "shipped", "delivered", "returned"}
VALID_TICKET_STATUSES = {"open", "closed"}


class DataLoadError(Exception):
    """Raised when an essential CSV file cannot be found or read."""


def normalize_phone(phone: Any) -> str:
    """Normalize a phone input to a 10-digit Indian phone string where possible."""
    raw = str(phone or "").strip()
    if not raw:
        return ""
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


def parse_datetime_safe(value: Any) -> datetime | None:
    """Parse an ISO-like datetime string safely without raising on malformed values."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
    return None


def _parse_total_safe(value: Any) -> float | int | str:
    text = str(value or "").strip()
    if not text:
        return 0
    try:
        num = float(text)
        return int(num) if num.is_integer() else round(num, 2)
    except ValueError:
        return 0


def load_orders(path: str | Path | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load and validate orders from CSV, returning (orders, warnings)."""
    csv_path = Path(path) if path is not None else DEFAULT_ORDERS_PATH
    if not csv_path.exists():
        raise DataLoadError(f"Orders CSV file not found: {csv_path}")

    warnings: list[str] = []
    orders: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    try:
        with csv_path.open("r", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None:
                raise DataLoadError(f"Orders CSV is empty or missing headers: {csv_path}")

            required_cols = {"order_id", "customer_phone", "customer_name", "created_at", "status"}
            missing_cols = required_cols - set(reader.fieldnames)
            if missing_cols:
                raise DataLoadError(
                    f"Orders CSV missing required columns: {sorted(missing_cols)}"
                )

            for row_num, row in enumerate(reader, start=2):
                order_id = str(row.get("order_id") or "").strip()
                if not order_id:
                    warnings.append(f"orders.csv row {row_num}: skipped row with missing order_id.")
                    continue
                order_key = order_id.upper()
                if order_key in seen_ids:
                    warnings.append(
                        f"orders.csv row {row_num}: skipped duplicate order_id '{order_id}'."
                    )
                    continue
                seen_ids.add(order_key)

                phone = normalize_phone(row.get("customer_phone"))
                if not phone:
                    warnings.append(
                        f"orders.csv row {row_num} ({order_id}): missing customer_phone."
                    )

                created_raw = str(row.get("created_at") or "").strip()
                created_dt = parse_datetime_safe(created_raw)
                if created_raw and created_dt is None:
                    warnings.append(
                        f"orders.csv row {row_num} ({order_id}): invalid created_at '{created_raw}'."
                    )

                shipped_raw = str(row.get("shipped_at") or "").strip()
                shipped_dt = parse_datetime_safe(shipped_raw) if shipped_raw else None
                if shipped_raw and shipped_dt is None:
                    warnings.append(
                        f"orders.csv row {row_num} ({order_id}): invalid shipped_at '{shipped_raw}'."
                    )

                status = str(row.get("status") or "").strip().lower()
                if status not in VALID_ORDER_STATUSES:
                    warnings.append(
                        f"orders.csv row {row_num} ({order_id}): unexpected status '{status}'."
                    )

                orders.append(
                    {
                        "order_id": order_id,
                        "customer_phone": phone,
                        "customer_name": str(row.get("customer_name") or "").strip() or "Unknown Customer",
                        "created_at": created_raw,
                        "created_dt": created_dt,
                        "status": status,
                        "courier": str(row.get("courier") or "").strip(),
                        "awb": str(row.get("awb") or "").strip(),
                        "pincode": str(row.get("pincode") or "").strip(),
                        "items": str(row.get("items") or "").strip(),
                        "total": _parse_total_safe(row.get("total")),
                        "shipped_at": shipped_raw,
                        "shipped_dt": shipped_dt,
                    }
                )
    except OSError as exc:
        raise DataLoadError(f"Failed to read orders CSV {csv_path}: {exc}") from exc

    return orders, warnings


def load_tickets(path: str | Path | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load and validate support tickets from CSV, returning (tickets, warnings)."""
    csv_path = Path(path) if path is not None else DEFAULT_TICKETS_PATH
    if not csv_path.exists():
        raise DataLoadError(f"Tickets CSV file not found: {csv_path}")

    warnings: list[str] = []
    tickets: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    try:
        with csv_path.open("r", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None:
                raise DataLoadError(f"Tickets CSV is empty or missing headers: {csv_path}")

            required_cols = {"ticket_id", "customer_phone", "created_at", "channel", "message", "status"}
            missing_cols = required_cols - set(reader.fieldnames)
            if missing_cols:
                raise DataLoadError(
                    f"Tickets CSV missing required columns: {sorted(missing_cols)}"
                )

            for row_num, row in enumerate(reader, start=2):
                ticket_id = str(row.get("ticket_id") or "").strip()
                if not ticket_id:
                    warnings.append(f"tickets.csv row {row_num}: skipped row with missing ticket_id.")
                    continue
                ticket_key = ticket_id.upper()
                if ticket_key in seen_ids:
                    warnings.append(
                        f"tickets.csv row {row_num}: skipped duplicate ticket_id '{ticket_id}'."
                    )
                    continue
                seen_ids.add(ticket_key)

                phone = normalize_phone(row.get("customer_phone"))
                if not phone:
                    warnings.append(
                        f"tickets.csv row {row_num} ({ticket_id}): missing customer_phone."
                    )

                created_raw = str(row.get("created_at") or "").strip()
                created_dt = parse_datetime_safe(created_raw)
                if created_raw and created_dt is None:
                    warnings.append(
                        f"tickets.csv row {row_num} ({ticket_id}): invalid created_at '{created_raw}'."
                    )

                status = str(row.get("status") or "").strip().lower()
                if status not in VALID_TICKET_STATUSES:
                    warnings.append(
                        f"tickets.csv row {row_num} ({ticket_id}): unexpected status '{status}'."
                    )

                tickets.append(
                    {
                        "ticket_id": ticket_id,
                        "customer_phone": phone,
                        "created_at": created_raw,
                        "created_dt": created_dt,
                        "channel": str(row.get("channel") or "").strip().lower() or "unknown",
                        "message": str(row.get("message") or "").strip(),
                        "status": status,
                    }
                )
    except OSError as exc:
        raise DataLoadError(f"Failed to read tickets CSV {csv_path}: {exc}") from exc

    return tickets, warnings
