"""SQLite cart, checkout, and Part C integration tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from database.connection import managed_connection
from database.repository import search_orders
from database.schema import initialize_schema
from services.auth_service import authenticate, ensure_demo_accounts
from services.cart_service import (
    add_item,
    clear_cart,
    get_cart,
    merge_carts,
    remove_item,
    set_quantity,
)
from services.checkout_service import CheckoutValidationError, create_order
from services.product_service import get_products


@pytest.fixture
def ecommerce_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "ecommerce.db"
    with managed_connection(db_path, create_if_missing=True) as conn:
        initialize_schema(conn)
    ensure_demo_accounts(db_path)
    return db_path


def _customer_user_id(db_path: Path) -> int:
    user = authenticate("customer@dailybrew.demo", "Customer@123", db_path)
    assert user is not None
    return int(user["user_id"])


def test_cart_add_duplicate_quantity_remove_and_totals(ecommerce_db: Path) -> None:
    get_products(ecommerce_db)
    cart = add_item("session-cart", "classic-cold-brew", 1, ecommerce_db)
    cart = add_item("session-cart", "classic-cold-brew", 2, ecommerce_db)
    assert cart["quantity"] == 3
    assert cart["subtotal"] == 897

    cart = set_quantity("session-cart", "classic-cold-brew", 1, ecommerce_db)
    assert cart["quantity"] == 1
    assert cart["subtotal"] == 299

    cart = remove_item("session-cart", "classic-cold-brew", ecommerce_db)
    assert cart["items"] == []

    add_item("session-cart", "classic-cold-brew", 1, ecommerce_db)
    clear_cart("session-cart", ecommerce_db)
    cart = get_cart("session-cart", ecommerce_db)
    assert cart["items"] == []
    assert cart["total"] == 0


def test_checkout_validation_and_demo_order_reaches_support(ecommerce_db: Path) -> None:
    get_products(ecommerce_db)
    add_item("session-checkout", "classic-cold-brew", 2, ecommerce_db)
    add_item("session-checkout", "coffee-beans", 1, ecommerce_db)

    invalid = {
        "full_name": "",
        "email": "customer@dailybrew.demo",
        "mobile": "123",
        "address_line": "",
        "locality": "",
        "city": "",
        "state": "",
        "pincode": "123",
    }
    with pytest.raises(CheckoutValidationError):
        create_order(
            "session-checkout",
            invalid,
            "cod",
            ecommerce_db,
            authenticated_user_id=_customer_user_id(ecommerce_db),
        )

    valid = {
        "full_name": "Test Customer",
        "email": "customer@dailybrew.demo",
        "mobile": "9876543210",
        "address_line": "12 Coffee Lane",
        "locality": "Central",
        "city": "Pune",
        "state": "Maharashtra",
        "pincode": "411001",
    }
    confirmation = create_order(
        "session-checkout",
        valid,
        "demo",
        ecommerce_db,
        idempotency_key="test-checkout-key",
        authenticated_user_id=_customer_user_id(ecommerce_db),
    )
    duplicate = create_order(
        "session-checkout",
        valid,
        "demo",
        ecommerce_db,
        idempotency_key="test-checkout-key",
        authenticated_user_id=_customer_user_id(ecommerce_db),
    )
    assert duplicate["order_id"] == confirmation["order_id"]

    support_orders = search_orders("9876543210", "phone", ecommerce_db)
    assert len(support_orders) == 1
    assert support_orders[0]["order_id"] == confirmation["order_id"]
    assert (
        search_orders(confirmation["order_id"], db_path=ecommerce_db)[0]["order_id"]
        == confirmation["order_id"]
    )
    assert "Velvet Noir Cold Brew" in support_orders[0]["items"]
    assert "Coffee Beans" in support_orders[0]["items"]
    assert get_cart("session-checkout", ecommerce_db)["items"] == []


def test_duplicate_checkout_key_does_not_create_second_order(ecommerce_db: Path) -> None:
    get_products(ecommerce_db)
    add_item("session-duplicate", "instant-coffee", 1, ecommerce_db)
    form = {
        "full_name": "Repeat Customer",
        "email": "customer@dailybrew.demo",
        "mobile": "9123456789",
        "address_line": "1 Tea Road",
        "locality": "Market",
        "city": "Mumbai",
        "state": "Maharashtra",
        "pincode": "400001",
    }
    first = create_order(
        "session-duplicate",
        form,
        "cod",
        ecommerce_db,
        "repeat-key",
        authenticated_user_id=_customer_user_id(ecommerce_db),
    )
    second = create_order(
        "session-duplicate",
        form,
        "cod",
        ecommerce_db,
        "repeat-key",
        authenticated_user_id=_customer_user_id(ecommerce_db),
    )
    assert first["order_id"] == second["order_id"]


def test_guest_cart_moves_to_customer_account_without_losing_items(ecommerce_db: Path) -> None:
    get_products(ecommerce_db)
    add_item("guest-session", "classic-cold-brew", 2, ecommerce_db)
    add_item("customer-42", "classic-cold-brew", 1, ecommerce_db)

    merge_carts("guest-session", "customer-42", ecommerce_db)

    customer_cart = get_cart("customer-42", ecommerce_db)
    guest_cart = get_cart("guest-session", ecommerce_db)
    assert customer_cart["quantity"] == 3
    assert guest_cart["items"] == []
