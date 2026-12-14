"""Session-persisted shopping cart backed by SQLite."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from database.connection import managed_connection
from services.product_service import get_product_by_slug, sync_products


def ensure_cart(session_id: str, db_path: str | Path | None = None) -> str:
    clean = (session_id or "").strip()
    if not clean:
        clean = uuid.uuid4().hex
    sync_products(db_path)
    from datetime import datetime
    now = datetime.now().astimezone().isoformat()
    with managed_connection(db_path, create_if_missing=True) as conn:
        cart_id = f"C-{clean[:24]}"
        conn.execute(
            """
            INSERT INTO ecommerce_carts (cart_id, customer_session, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(customer_session) DO UPDATE SET updated_at = excluded.updated_at
            """,
            (cart_id, clean, now, now),
        )
        row = conn.execute(
            "SELECT cart_id FROM ecommerce_carts WHERE customer_session = ?", (clean,)
        ).fetchone()
        return str(row["cart_id"])


def add_item(
    session_id: str,
    product_slug: str,
    quantity: int = 1,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    quantity = max(1, int(quantity))
    product = get_product_by_slug(product_slug, db_path)
    if not product:
        raise ValueError("Product is unavailable.")
    cart_id = ensure_cart(session_id, db_path)
    with managed_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO ecommerce_cart_items (cart_id, product_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(cart_id, product_id) DO UPDATE SET quantity = quantity + excluded.quantity
            """,
            (cart_id, product["product_id"], quantity),
        )
    return get_cart(session_id, db_path)


def set_quantity(
    session_id: str,
    product_slug: str,
    quantity: int,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    product = get_product_by_slug(product_slug, db_path)
    if not product:
        raise ValueError("Product is unavailable.")
    cart_id = ensure_cart(session_id, db_path)
    with managed_connection(db_path) as conn:
        if quantity <= 0:
            conn.execute(
                "DELETE FROM ecommerce_cart_items WHERE cart_id=? AND product_id=?",
                (cart_id, product["product_id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO ecommerce_cart_items (cart_id, product_id, quantity)
                VALUES (?, ?, ?)
                ON CONFLICT(cart_id, product_id) DO UPDATE SET quantity=excluded.quantity
                """,
                (cart_id, product["product_id"], min(int(quantity), 10)),
            )
    return get_cart(session_id, db_path)


def remove_item(session_id: str, product_slug: str, db_path: str | Path | None = None) -> dict[str, Any]:
    product = get_product_by_slug(product_slug, db_path)
    if not product:
        return get_cart(session_id, db_path)
    cart_id = ensure_cart(session_id, db_path)
    with managed_connection(db_path) as conn:
        conn.execute(
            "DELETE FROM ecommerce_cart_items WHERE cart_id=? AND product_id=?",
            (cart_id, product["product_id"]),
        )
    return get_cart(session_id, db_path)


def clear_cart(session_id: str, db_path: str | Path | None = None) -> None:
    cart_id = ensure_cart(session_id, db_path)
    with managed_connection(db_path) as conn:
        conn.execute("DELETE FROM ecommerce_cart_items WHERE cart_id=?", (cart_id,))


def merge_carts(
    source_session: str,
    target_session: str,
    db_path: str | Path | None = None,
) -> None:
    """Move a guest cart into an account cart without duplicating cart records."""
    source = (source_session or "").strip()
    target = (target_session or "").strip()
    if not source or not target or source == target:
        return

    target_cart_id = ensure_cart(target, db_path)
    with managed_connection(db_path) as conn:
        source_cart = conn.execute(
            "SELECT cart_id FROM ecommerce_carts WHERE customer_session = ?",
            (source,),
        ).fetchone()
        if source_cart is None:
            return
        source_cart_id = str(source_cart["cart_id"])
        rows = conn.execute(
            """
            SELECT product_id, quantity
            FROM ecommerce_cart_items
            WHERE cart_id = ?
            """,
            (source_cart_id,),
        ).fetchall()
        for row in rows:
            conn.execute(
                """
                INSERT INTO ecommerce_cart_items (cart_id, product_id, quantity)
                VALUES (?, ?, ?)
                ON CONFLICT(cart_id, product_id) DO UPDATE SET
                    quantity = MIN(10, ecommerce_cart_items.quantity + excluded.quantity)
                """,
                (target_cart_id, int(row["product_id"]), int(row["quantity"])),
            )
        conn.execute(
            "DELETE FROM ecommerce_carts WHERE cart_id = ?",
            (source_cart_id,),
        )


def get_cart(session_id: str, db_path: str | Path | None = None) -> dict[str, Any]:
    cart_id = ensure_cart(session_id, db_path)
    with managed_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT p.product_id, p.name, p.slug, p.category, p.description, p.price,
                   p.mrp, p.image_path, p.stock_quantity, ci.quantity
            FROM ecommerce_cart_items ci
            JOIN ecommerce_products p ON p.product_id = ci.product_id
            WHERE ci.cart_id = ?
            ORDER BY ci.cart_item_id
            """,
            (cart_id,),
        ).fetchall()
    items = [dict(row) for row in rows]
    subtotal = round(sum(float(item["price"]) * int(item["quantity"]) for item in items), 2)
    delivery_fee = 0.0 if subtotal >= 499.0 or subtotal == 0 else 60.0
    return {
        "cart_id": cart_id,
        "items": items,
        "subtotal": subtotal,
        "discount": 0.0,
        "delivery_fee": delivery_fee,
        "total": round(subtotal - 0.0 + delivery_fee, 2),
        "quantity": sum(int(item["quantity"]) for item in items),
    }
