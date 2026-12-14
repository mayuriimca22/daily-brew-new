"""Authentication, authorization, and customer order-isolation tests."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from database.connection import managed_connection
from database.schema import initialize_schema
from services.auth_service import (
    AuthenticationError,
    AuthorizationError,
    authenticate,
    ensure_demo_accounts,
    get_customer_phone,
    require_role,
    update_customer_phone,
)
from services.cart_service import add_item
from services.checkout_service import CheckoutValidationError, create_order
from services.customer_service import (
    create_customer_support_ticket,
    get_customer_order_confirmation,
    get_customer_orders,
    get_customer_support_tickets,
)
from services.product_service import get_products


@pytest.fixture
def auth_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "auth.sqlite"
    with managed_connection(db_path, create_if_missing=True) as conn:
        initialize_schema(conn)
    ensure_demo_accounts(db_path)
    return db_path


def _insert_second_customer(db_path: Path) -> int:
    salt = b"daily-brew-test!"
    digest = hashlib.pbkdf2_hmac(
        "sha256", b"Other@123", salt, 310_000
    ).hex()
    with managed_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO auth_users
                (email, password_hash, role, display_name, created_at)
            VALUES (?, ?, 'customer', 'Other Customer', '2026-12-14T00:00:00')
            """,
            (
                "other@dailybrew.demo",
                f"pbkdf2_sha256$310000${salt.hex()}${digest}",
            ),
        )
        return int(cursor.lastrowid)


def _checkout_form(email: str, mobile: str) -> dict[str, str]:
    return {
        "full_name": "Test Customer",
        "email": email,
        "mobile": mobile,
        "address_line": "12 Coffee Lane",
        "locality": "Central",
        "city": "Pune",
        "state": "Maharashtra",
        "pincode": "411001",
    }


def test_demo_accounts_are_hashed_and_roles_are_revalidated(auth_db: Path) -> None:
    customer = authenticate("CUSTOMER@DAILYBREW.DEMO", "Customer@123", auth_db)
    admin = authenticate("admin@dailybrew.demo", "Admin@123", auth_db)

    assert customer is not None
    assert customer["role"] == "customer"
    assert admin is not None
    assert admin["role"] == "admin"
    assert authenticate("admin@dailybrew.demo", "wrong", auth_db) is None

    with managed_connection(auth_db) as conn:
        password_hash = conn.execute(
            "SELECT password_hash FROM auth_users WHERE email = ?",
            ("customer@dailybrew.demo",),
        ).fetchone()["password_hash"]
    assert password_hash.startswith("pbkdf2_sha256$")
    assert "Customer@123" not in password_hash
    assert require_role(admin["user_id"], "admin", auth_db)["role"] == "admin"
    with pytest.raises(AuthorizationError):
        require_role(customer["user_id"], "admin", auth_db)


def test_production_mode_does_not_seed_static_demo_credentials(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "production.sqlite"
    monkeypatch.setenv("DAILY_BREW_ENV", "development")
    with managed_connection(db_path, create_if_missing=True) as conn:
        initialize_schema(conn)
    ensure_demo_accounts(db_path)
    monkeypatch.setenv("DAILY_BREW_ENV", "production")

    ensure_demo_accounts(db_path)

    with managed_connection(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM auth_users").fetchone()[0] == 2
    assert authenticate("admin@dailybrew.demo", "Admin@123", db_path) is None


def test_customer_orders_and_confirmations_are_account_scoped(auth_db: Path) -> None:
    products = get_products(auth_db)
    customer = authenticate("customer@dailybrew.demo", "Customer@123", auth_db)
    assert customer is not None
    other_user_id = _insert_second_customer(auth_db)

    add_item("customer-checkout-one", products[0]["slug"], 1, auth_db)
    first = create_order(
        "customer-checkout-one",
        _checkout_form("customer@dailybrew.demo", "9876543210"),
        "cod",
        auth_db,
        "customer-order-one",
        authenticated_user_id=customer["user_id"],
    )
    add_item("customer-checkout-two", products[1]["slug"], 1, auth_db)
    second = create_order(
        "customer-checkout-two",
        _checkout_form("other@dailybrew.demo", "9876543211"),
        "cod",
        auth_db,
        "customer-order-two",
        authenticated_user_id=other_user_id,
    )

    own_orders = get_customer_orders(customer["user_id"], auth_db)
    assert [order["order_id"] for order in own_orders] == [first["order_id"]]
    assert get_customer_order_confirmation(
        customer["user_id"], first["order_id"], auth_db
    )["order_id"] == first["order_id"]
    with pytest.raises(KeyError):
        get_customer_order_confirmation(
            customer["user_id"], second["order_id"], auth_db
        )
    with pytest.raises(AuthorizationError):
        get_customer_orders(
            authenticate("admin@dailybrew.demo", "Admin@123", auth_db)["user_id"],
            auth_db,
        )


def test_authenticated_checkout_cannot_claim_an_existing_phone(auth_db: Path) -> None:
    customer = authenticate("customer@dailybrew.demo", "Customer@123", auth_db)
    assert customer is not None
    with managed_connection(auth_db) as conn:
        conn.execute(
            """
            INSERT INTO customers (full_name, email, phone, created_at)
            VALUES ('Existing Customer', 'someone@example.com', '9876543210', '2026-12-14')
            """
        )
    get_products(auth_db)
    add_item("phone-claim", "classic-cold-brew", 1, auth_db)

    with pytest.raises(ValueError, match="already associated"):
        create_order(
            "phone-claim",
            _checkout_form("customer@dailybrew.demo", "9876543210"),
            "cod",
            auth_db,
            authenticated_user_id=customer["user_id"],
        )


def test_customer_can_update_registered_phone_without_rewriting_history(
    auth_db: Path,
) -> None:
    products = get_products(auth_db)
    customer = authenticate("customer@dailybrew.demo", "Customer@123", auth_db)
    assert customer is not None
    add_item("phone-update-first", products[0]["slug"], 1, auth_db)
    first_order = create_order(
        "phone-update-first",
        _checkout_form("customer@dailybrew.demo", "9876543210"),
        "cod",
        auth_db,
        "phone-update-first-order",
        authenticated_user_id=customer["user_id"],
    )
    with managed_connection(auth_db) as conn:
        conn.execute(
            """
            INSERT INTO tickets
                (ticket_id, customer_phone, created_at, channel, message, status)
            VALUES ('T-PHONE-UPDATE', '9876543210', '2027-01-01', 'email', 'Historical ticket', 'open')
            """
        )
        conn.execute(
            """
            INSERT INTO customers (full_name, email, phone, created_at)
            VALUES ('Another Customer', 'another@example.com', '9876543212', '2027-01-01')
            """
        )

    add_item("phone-update-second", products[1]["slug"], 1, auth_db)
    with pytest.raises(CheckoutValidationError, match="registered to your account"):
        create_order(
            "phone-update-second",
            _checkout_form("customer@dailybrew.demo", "9876543211"),
            "cod",
            auth_db,
            "phone-update-second-order",
            authenticated_user_id=customer["user_id"],
        )
    with pytest.raises(AuthenticationError, match="current password"):
        update_customer_phone(
            customer["user_id"], "Incorrect@123", "9876543211", auth_db
        )
    with pytest.raises(ValueError, match="already registered"):
        update_customer_phone(
            customer["user_id"], "Customer@123", "9876543212", auth_db
        )
    assert get_customer_phone(customer["user_id"], auth_db) == "9876543210"

    assert update_customer_phone(
        customer["user_id"], "Customer@123", "9876543211", auth_db
    ) == "9876543211"
    second_order = create_order(
        "phone-update-second",
        _checkout_form("customer@dailybrew.demo", "9876543211"),
        "cod",
        auth_db,
        "phone-update-second-order",
        authenticated_user_id=customer["user_id"],
    )

    with managed_connection(auth_db) as conn:
        order_phones = {
            row["order_id"]: row["customer_phone"]
            for row in conn.execute(
                "SELECT order_id, customer_phone FROM orders WHERE order_id IN (?, ?)",
                (first_order["order_id"], second_order["order_id"]),
            )
        }
        historical_ticket = conn.execute(
            "SELECT customer_phone, message FROM tickets WHERE ticket_id = ?",
            ("T-PHONE-UPDATE",),
        ).fetchone()
    assert order_phones == {
        first_order["order_id"]: "9876543210",
        second_order["order_id"]: "9876543211",
    }
    assert dict(historical_ticket) == {
        "customer_phone": "9876543210",
        "message": "Historical ticket",
    }
    assert len(get_customer_orders(customer["user_id"], auth_db)) == 2


def test_customer_support_tickets_require_registered_phone_and_are_role_scoped(
    auth_db: Path,
) -> None:
    customer = authenticate("customer@dailybrew.demo", "Customer@123", auth_db)
    admin = authenticate("admin@dailybrew.demo", "Admin@123", auth_db)
    assert customer is not None
    assert admin is not None
    with pytest.raises(ValueError, match="registered phone"):
        create_customer_support_ticket(customer["user_id"], "Order question", auth_db)
    with pytest.raises(ValueError, match="Enter a message"):
        create_customer_support_ticket(customer["user_id"], "  ", auth_db)

    products = get_products(auth_db)
    add_item("support-ticket-order", products[0]["slug"], 1, auth_db)
    create_order(
        "support-ticket-order",
        _checkout_form("customer@dailybrew.demo", "9876543210"),
        "cod",
        auth_db,
        "support-ticket-order-key",
        authenticated_user_id=customer["user_id"],
    )
    ticket = create_customer_support_ticket(
        customer["user_id"],
        "Please help me with my order.",
        auth_db,
    )

    assert ticket["status"] == "open"
    assert ticket["ticket_id"].startswith("CS-")
    tickets = get_customer_support_tickets(customer["user_id"], auth_db)
    assert len(tickets) == 1
    assert tickets[0]["ticket_id"] == ticket["ticket_id"]
    assert tickets[0]["message"] == "Please help me with my order."
    with pytest.raises(AuthorizationError):
        get_customer_support_tickets(admin["user_id"], auth_db)


def test_customer_cannot_open_admin_route_and_logout_clears_session(login_to_app) -> None:
    streamlit_testing = pytest.importorskip("streamlit.testing.v1")
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    at = streamlit_testing.AppTest.from_file(app_path, default_timeout=20)
    at.query_params["page"] = "orders-tickets"
    at.run()

    assert not at.exception
    assert len(at.sidebar.radio) == 0
    login_to_app(
        at,
        email="customer@dailybrew.demo",
        password="Customer@123",
    )

    assert not at.exception
    assert at.session_state["authenticated_user"]["role"] == "customer"
    assert len(at.sidebar.radio) == 0
    assert at.query_params["page"] == "shop"
    at.button(key="store_logout").click().run()
    assert "authenticated_user_id" not in at.session_state
