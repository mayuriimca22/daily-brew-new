"""Transactional SQLite checkout and order confirmation."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from database.connection import managed_connection
from services.cart_service import clear_cart, get_cart
from services.auth_service import AuthorizationError, require_role


class CheckoutValidationError(ValueError):
    pass


def validate_checkout(form: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    required = (
        ("full_name", "Full name"),
        ("email", "Email"),
        ("mobile", "Mobile number"),
        ("address_line", "House/building details"),
        ("city", "City"),
        ("state", "State"),
        ("pincode", "Pincode"),
    )
    for key, label in required:
        if not str(form.get(key, "")).strip():
            errors[key] = f"{label} is required."
    email = str(form.get("email", "")).strip()
    if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        errors["email"] = "Enter a valid email address."
    mobile = re.sub(r"\D", "", str(form.get("mobile", "")))
    if mobile and not re.fullmatch(r"[6-9]\d{9}", mobile):
        errors["mobile"] = "Enter a valid 10-digit Indian mobile number."
    pincode = re.sub(r"\D", "", str(form.get("pincode", "")))
    if pincode and not re.fullmatch(r"[1-9]\d{5}", pincode):
        errors["pincode"] = "Enter a valid 6-digit Indian pincode."
    return errors


def create_order(
    session_id: str,
    form: dict[str, Any],
    payment_method: str,
    db_path: str | Path | None = None,
    idempotency_key: str | None = None,
    *,
    authenticated_user_id: int,
) -> dict[str, Any]:
    authenticated_customer = require_role(
        authenticated_user_id, "customer", db_path
    )
    if str(form.get("email", "")).strip().casefold() != authenticated_customer["email"].casefold():
        raise AuthorizationError("Checkout email must match the signed-in customer account.")

    errors = validate_checkout(form)
    if errors:
        raise CheckoutValidationError("; ".join(errors.values()))

    key = (idempotency_key or "").strip() or uuid.uuid4().hex
    with managed_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT order_id FROM ecommerce_checkouts WHERE idempotency_key = ?", (key,)
        ).fetchone()
    if existing:
        order = get_order_confirmation(str(existing["order_id"]), db_path)
        if order.get("customer_id") != authenticated_customer.get("customer_id"):
            raise AuthorizationError("This checkout does not belong to the signed-in customer.")
        return order

    cart = get_cart(session_id, db_path)
    if not cart["items"]:
        raise CheckoutValidationError("Your cart is empty.")

    now = datetime.now().astimezone()

    with managed_connection(db_path, create_if_missing=True) as conn:
        existing = conn.execute(
            """
            SELECT c.order_id, o.customer_id
            FROM ecommerce_checkouts c
            JOIN orders o ON o.order_id = c.order_id
            WHERE c.idempotency_key = ?
            """,
            (key,),
        ).fetchone()
        if existing:
            if existing["customer_id"] != authenticated_customer.get("customer_id"):
                raise AuthorizationError("This checkout does not belong to the signed-in customer.")
            order_id = str(existing["order_id"])
            return get_order_confirmation(order_id, db_path)

        phone = re.sub(r"\D", "", str(form["mobile"]))
        pincode = re.sub(r"\D", "", str(form["pincode"]))
        account_customer_id = authenticated_customer.get("customer_id")
        if account_customer_id is not None:
            linked_customer = conn.execute(
                "SELECT phone, email FROM customers WHERE customer_id = ?",
                (account_customer_id,),
            ).fetchone()
            if (
                linked_customer is None
                or str(linked_customer["email"]).casefold()
                != authenticated_customer["email"].casefold()
            ):
                raise AuthorizationError(
                    "This customer account is linked to an invalid customer record."
                )
            if str(linked_customer["phone"]) != phone:
                raise CheckoutValidationError(
                    "Use the phone number registered to your account. "
                    "To change it, open Profile > Account details."
                )
        else:
            existing_customer = conn.execute(
                "SELECT email FROM customers WHERE phone = ?",
                (phone,),
            ).fetchone()
            if (
                existing_customer is not None
                and str(existing_customer["email"]).casefold()
                != authenticated_customer["email"].casefold()
            ):
                raise CheckoutValidationError(
                    "That phone number is already associated with another account."
                )

        conn.execute(
            """
            INSERT INTO customers (full_name, email, phone, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(phone) DO UPDATE SET
                full_name=excluded.full_name,
                email=excluded.email
            """,
            (str(form["full_name"]).strip(), str(form["email"]).strip(), phone, now.isoformat()),
        )
        customer = conn.execute(
            "SELECT customer_id FROM customers WHERE phone=?", (phone,)
        ).fetchone()
        customer_id = int(customer["customer_id"])
        conn.execute(
            """
            UPDATE auth_users
            SET customer_id = COALESCE(customer_id, ?)
            WHERE user_id = ?
            """,
            (customer_id, authenticated_user_id),
        )
        linked_account = conn.execute(
            "SELECT customer_id FROM auth_users WHERE user_id = ?",
            (authenticated_user_id,),
        ).fetchone()
        if linked_account is None or int(linked_account["customer_id"] or 0) != customer_id:
            raise AuthorizationError(
                "The customer account is already linked to a different customer record."
            )

        cursor = conn.execute(
            """
            INSERT INTO addresses
                (customer_id, address_line, locality, city, state, pincode)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                str(form["address_line"]).strip(),
                str(form.get("locality", "")).strip(),
                str(form["city"]).strip(),
                str(form["state"]).strip(),
                pincode,
            ),
        )
        address_id = int(cursor.lastrowid)

        subtotal = 0.0
        order_items: list[tuple[int, int, float, float]] = []
        item_names: list[str] = []
        for cart_item in cart["items"]:
            product = conn.execute(
                """
                SELECT product_id, name, price, stock_quantity, is_active
                FROM ecommerce_products
                WHERE product_id=? 
                """,
                (cart_item["product_id"],),
            ).fetchone()
            if not product or not product["is_active"]:
                raise CheckoutValidationError(f"{cart_item['name']} is no longer available.")
            quantity = int(cart_item["quantity"])
            if quantity > int(product["stock_quantity"]):
                raise CheckoutValidationError(
                    f"Only {product['stock_quantity']} unit(s) of {product['name']} are available."
                )
            unit_price = float(product["price"])
            line_subtotal = round(unit_price * quantity, 2)
            subtotal += line_subtotal
            item_names.append(f"{product['name']} x{quantity}")
            order_items.append((int(product["product_id"]), quantity, unit_price, line_subtotal))

        subtotal = round(subtotal, 2)
        delivery_fee = 0.0 if subtotal >= 499.0 else 60.0
        discount = 0.0
        total = round(subtotal - discount + delivery_fee, 2)

        stamp = now.strftime("%Y%m%d%H%M%S")
        suffix = uuid.uuid4().hex[:6].upper()
        order_id = f"DB{stamp}{suffix}"
        normalized_payment = "Demo Online Payment" if payment_method == "demo" else "Cash on Delivery"
        payment_status = "simulation_only" if payment_method == "demo" else "pending"

        conn.execute(
            """
            INSERT INTO orders (
                order_id, customer_phone, customer_name, created_at, status,
                courier, awb, pincode, items, total, shipped_at,
                customer_id, subtotal, discount, delivery_fee,
                payment_method, payment_status, shipping_address_id, idempotency_key
            ) VALUES (?, ?, ?, ?, 'packed', '', '', ?, ?, ?, '',
                      ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                phone,
                str(form["full_name"]).strip(),
                now.isoformat(),
                pincode,
                "; ".join(item_names),
                total,
                customer_id,
                subtotal,
                discount,
                delivery_fee,
                normalized_payment,
                payment_status,
                address_id,
                key,
            ),
        )

        for product_id, quantity, unit_price, line_subtotal in order_items:
            conn.execute(
                """
                INSERT INTO ecommerce_order_items
                    (order_id, product_id, quantity, unit_price, subtotal)
                VALUES (?, ?, ?, ?, ?)
                """,
                (order_id, product_id, quantity, unit_price, line_subtotal),
            )
            conn.execute(
                "UPDATE ecommerce_products SET stock_quantity=stock_quantity-? WHERE product_id=?",
                (quantity, product_id),
            )

        conn.execute(
            "INSERT INTO ecommerce_checkouts (idempotency_key, order_id, created_at) VALUES (?, ?, ?)",
            (key, order_id, now.isoformat()),
        )

    clear_cart(session_id, db_path)
    return get_order_confirmation(order_id, db_path)


def get_order_confirmation(order_id: str, db_path: str | Path | None = None) -> dict[str, Any]:
    with managed_connection(db_path) as conn:
        order = conn.execute(
            """
            SELECT o.*, c.full_name, c.email, c.phone,
                   a.address_line, a.locality, a.city, a.state, a.pincode AS address_pincode
            FROM orders o
            LEFT JOIN customers c ON c.customer_id=o.customer_id
            LEFT JOIN addresses a ON a.address_id=o.shipping_address_id
            WHERE o.order_id=?
            """,
            (order_id,),
        ).fetchone()
        if not order:
            raise KeyError("Order not found.")
        items = conn.execute(
            """
            SELECT oi.quantity, oi.unit_price, oi.subtotal, p.name, p.slug, p.image_path
            FROM ecommerce_order_items oi
            JOIN ecommerce_products p ON p.product_id=oi.product_id
            WHERE oi.order_id=?
            ORDER BY oi.item_id
            """,
            (order_id,),
        ).fetchall()

    data = dict(order)
    data["items_detail"] = [dict(row) for row in items]
    data["estimated_delivery"] = "Packed and awaiting dispatch. Estimated delivery is 3–7 business days."
    data["created_dt"] = datetime.fromisoformat(str(data["created_at"]))
    return data
