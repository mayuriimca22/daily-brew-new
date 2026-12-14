"""Comprehensive unit tests for Daily Brew Phase 2 – Order Support Tool."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

import pytest

from order_support.data_loader import DataLoadError, load_orders, load_tickets
from order_support.flags import (
    find_delayed_shipments,
    find_multiple_open_ticket_customers,
)
from order_support.reply_generator import generate_suggested_reply
from order_support.search import get_latest_order, search_orders
from order_support.ticket_manager import enrich_open_tickets, get_open_tickets


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


# 1 & 2. Loading orders.csv and tickets.csv (including original records & error handling)
def test_load_orders_csv_preserves_originals_and_has_approx_1000_rows() -> None:
    orders, warnings = load_orders()
    assert len(orders) == 1000
    assert warnings == []

    by_id = {o["order_id"]: o for o in orders}
    assert by_id["DB10231"]["customer_name"] == "Asha R"
    assert by_id["DB10231"]["status"] == "shipped"
    assert by_id["DB10231"]["awb"] == "DL883201"
    assert by_id["DB10232"]["status"] == "delivered"
    assert by_id["DB10233"]["status"] == "packed"
    assert by_id["DB10234"]["status"] == "returned"


def test_load_tickets_csv_preserves_originals() -> None:
    tickets, warnings = load_tickets()
    assert len(tickets) >= 100
    assert warnings == []

    by_id = {t["ticket_id"]: t for t in tickets}
    assert by_id["T501"]["customer_phone"] == "9876500011"
    assert by_id["T501"]["status"] == "open"
    assert by_id["T502"]["customer_phone"] == "9876500033"
    assert by_id["T502"]["status"] == "open"


def test_data_loader_handles_missing_and_malformed_rows(tmp_path: Path) -> None:
    with pytest.raises(DataLoadError):
        load_orders(tmp_path / "missing_orders.csv")
    with pytest.raises(DataLoadError):
        load_tickets(tmp_path / "missing_tickets.csv")

    bad_orders = _write_csv(
        tmp_path / "orders.csv",
        ["order_id", "customer_phone", "customer_name", "created_at", "status"],
        [
            {
                "order_id": "DB1",
                "customer_phone": "9876500011",
                "customer_name": "Asha R",
                "created_at": "not-a-date",
                "status": "shipped",
            },
            {
                "order_id": "DB1",
                "customer_phone": "9876500011",
                "customer_name": "Duplicate",
                "created_at": "2026-11-20T10:00:00",
                "status": "shipped",
            },
        ],
    )
    loaded, warnings = load_orders(bad_orders)
    assert len(loaded) == 1
    assert any("invalid created_at" in w for w in warnings)
    assert any("duplicate order_id" in w for w in warnings)


# 3, 4, 5, 6, 7, 8, 9. Order search scenarios
def test_search_by_phone_order_id_awb_and_newest_first() -> None:
    orders, _ = load_orders()

    # Search by phone (with spaces / +91 normalization) -> newest first
    phone_hits = search_orders(orders, " +91 9876500011 ", search_type="phone")
    assert [o["order_id"] for o in phone_hits] == ["DB10233", "DB10231"]

    # Search by Order ID (case-insensitive + whitespace)
    id_hits = search_orders(orders, "  db10232 ", search_type="order_id")
    assert len(id_hits) == 1
    assert id_hits[0]["customer_name"] == "Rohit K"

    # Search by AWB (case-insensitive)
    awb_hits = search_orders(orders, "dl883355", search_type="awb")
    assert len(awb_hits) == 1
    assert awb_hits[0]["order_id"] == "DB10234"
    assert awb_hits[0]["customer_name"] == "Meera S"


def test_search_handles_unknown_and_empty_queries() -> None:
    orders, _ = load_orders()

    assert search_orders(orders, "9999999999", search_type="phone") == []
    assert search_orders(orders, "DB999999", search_type="order_id") == []
    assert search_orders(orders, "XX000000", search_type="awb") == []
    assert search_orders(orders, "   ", search_type="auto") == []


# 10. Finding customer's latest order (including deterministic tie-breaker)
def test_get_latest_order_and_tie_breaker(tmp_path: Path) -> None:
    orders, _ = load_orders()
    latest_asha = get_latest_order(orders, "9876500011")
    assert latest_asha is not None
    assert latest_asha["order_id"] == "DB10233"

    # Deterministic tie-breaker when timestamps match
    tie_csv = _write_csv(
        tmp_path / "tie_orders.csv",
        ["order_id", "customer_phone", "customer_name", "created_at", "status"],
        [
            {
                "order_id": "DB2001",
                "customer_phone": "9000011111",
                "customer_name": "Test User",
                "created_at": "2026-12-01T10:00:00",
                "status": "packed",
            },
            {
                "order_id": "DB2002",
                "customer_phone": "9000011111",
                "customer_name": "Test User",
                "created_at": "2026-12-01T10:00:00",
                "status": "shipped",
            },
        ],
    )
    tie_orders, _ = load_orders(tie_csv)
    latest = get_latest_order(tie_orders, "9000011111")
    assert latest is not None
    assert latest["order_id"] == "DB2002"


# 11, 12, 13, 14, 15. Suggested reply generation for all statuses and missing AWB/courier
def test_generate_suggested_reply_all_statuses_and_missing_details() -> None:
    packed_reply = generate_suggested_reply(
        {"order_id": "DB10233", "customer_name": "Asha R", "status": "packed", "courier": "", "awb": ""}
    )
    assert "Asha R" in packed_reply
    assert "DB10233" in packed_reply
    assert "packed" in packed_reply.lower()
    assert "1–2 business days" in packed_reply

    shipped_reply = generate_suggested_reply(
        {
            "order_id": "DB10231",
            "customer_name": "Asha R",
            "status": "shipped",
            "courier": "Delhivery",
            "awb": "DL883201",
        }
    )
    assert "Delhivery" in shipped_reply
    assert "DL883201" in shipped_reply
    assert "3–7 business days" in shipped_reply

    delivered_reply = generate_suggested_reply(
        {
            "order_id": "DB10232",
            "customer_name": "Rohit K",
            "status": "delivered",
            "courier": "BlueDart",
            "awb": "BD772110",
        }
    )
    assert "DB10232" in delivered_reply
    assert "marked as delivered" in delivered_reply

    returned_reply = generate_suggested_reply(
        {
            "order_id": "DB10234",
            "customer_name": "Meera S",
            "status": "returned",
            "courier": "Delhivery",
            "awb": "DL883355",
        }
    )
    assert "DB10234" in returned_reply
    assert "marked as returned" in returned_reply

    # Missing AWB & courier on shipped order must not invent tracking number or leave blank placeholder
    missing_awb = generate_suggested_reply(
        {"order_id": "DB9901", "customer_name": "Karan P", "status": "shipped", "courier": "DTDC", "awb": ""}
    )
    assert "DTDC" in missing_awb
    assert "Your tracking number is ." not in missing_awb
    assert "not yet updated" in missing_awb.lower()

    missing_both = generate_suggested_reply(
        {"order_id": "DB9902", "customer_name": "Karan P", "status": "shipped", "courier": "", "awb": ""}
    )
    assert "shipped through ." not in missing_both
    assert "not yet available" in missing_both.lower()

    # No order found fallback
    no_order_reply = generate_suggested_reply(None)
    assert "share your Order ID" in no_order_reply


# 16, 17, 18. Delayed shipment flagging (> 7 days strictly, ignores exactly 7 days and non-shipped)
def test_delayed_shipment_flag_controlled_dates(tmp_path: Path) -> None:
    csv_path = _write_csv(
        tmp_path / "delay_orders.csv",
        ["order_id", "customer_phone", "customer_name", "created_at", "status", "courier", "awb", "shipped_at"],
        [
            # 8 days old -> FLAGGED
            {
                "order_id": "DB1",
                "customer_phone": "9800000001",
                "customer_name": "Eight Days",
                "created_at": "2026-12-03T10:00:00",
                "status": "shipped",
                "courier": "Delhivery",
                "awb": "DL1",
                "shipped_at": "2026-12-04T09:00:00",
            },
            # Exactly 7 days old -> NOT FLAGGED
            {
                "order_id": "DB2",
                "customer_phone": "9800000002",
                "customer_name": "Seven Days",
                "created_at": "2026-12-04T10:00:00",
                "status": "shipped",
                "courier": "BlueDart",
                "awb": "BD2",
                "shipped_at": "2026-12-05T09:00:00",
            },
            # Delivered 15 days ago -> NOT FLAGGED
            {
                "order_id": "DB3",
                "customer_phone": "9800000003",
                "customer_name": "Old Delivered",
                "created_at": "2026-11-25T10:00:00",
                "status": "delivered",
                "courier": "DTDC",
                "awb": "DT3",
                "shipped_at": "2026-11-26T10:00:00",
            },
            # Shipped without shipped_at, created 10 days ago (fallback to created_at) -> FLAGGED
            {
                "order_id": "DB4",
                "customer_phone": "9800000004",
                "customer_name": "Fallback Shipped",
                "created_at": "2026-12-02T10:00:00",
                "status": "shipped",
                "courier": "Delhivery",
                "awb": "DL4",
                "shipped_at": "",
            },
        ],
    )
    orders, _ = load_orders(csv_path)
    ref_dt = datetime(2026, 12, 12, 15, 0, 0)
    delayed = find_delayed_shipments(orders, reference_dt=ref_dt)

    delayed_ids = [d["order_id"] for d in delayed]
    assert "DB1" in delayed_ids
    assert "DB4" in delayed_ids
    assert "DB2" not in delayed_ids
    assert "DB3" not in delayed_ids

    by_id = {d["order_id"]: d for d in delayed}
    assert by_id["DB1"]["days_since_shipment"] == 8
    assert by_id["DB1"]["date_source"] == "shipped_at"
    assert by_id["DB4"]["days_since_shipment"] == 10
    assert by_id["DB4"]["date_source"] == "created_at_fallback"


# 19 & 20. Multiple open ticket flagging & ignoring closed tickets
def test_multiple_open_ticket_flag_ignores_closed_tickets(tmp_path: Path) -> None:
    orders_csv = _write_csv(
        tmp_path / "orders.csv",
        ["order_id", "customer_phone", "customer_name", "created_at", "status"],
        [
            {"order_id": "DB1", "customer_phone": "9111111111", "customer_name": "Multi Open", "created_at": "2026-12-01T10:00:00", "status": "shipped"},
            {"order_id": "DB2", "customer_phone": "9222222222", "customer_name": "One Open One Closed", "created_at": "2026-12-01T10:00:00", "status": "packed"},
        ],
    )
    tickets_csv = _write_csv(
        tmp_path / "tickets.csv",
        ["ticket_id", "customer_phone", "created_at", "channel", "message", "status"],
        [
            {"ticket_id": "T1", "customer_phone": "9111111111", "created_at": "2026-12-05T10:00:00", "channel": "whatsapp", "message": "First issue", "status": "open"},
            {"ticket_id": "T2", "customer_phone": "9111111111", "created_at": "2026-12-06T10:00:00", "channel": "email", "message": "Second issue", "status": "open"},
            {"ticket_id": "T3", "customer_phone": "9111111111", "created_at": "2026-12-04T10:00:00", "channel": "email", "message": "Old closed", "status": "closed"},
            {"ticket_id": "T4", "customer_phone": "9222222222", "created_at": "2026-12-05T10:00:00", "channel": "whatsapp", "message": "Only open", "status": "open"},
            {"ticket_id": "T5", "customer_phone": "9222222222", "created_at": "2026-12-03T10:00:00", "channel": "email", "message": "Closed one", "status": "closed"},
        ],
    )
    orders, _ = load_orders(orders_csv)
    tickets, _ = load_tickets(tickets_csv)

    open_only = get_open_tickets(tickets)
    assert len(open_only) == 3

    flagged = find_multiple_open_ticket_customers(tickets, orders)
    assert len(flagged) == 1
    assert flagged[0]["customer_phone"] == "9111111111"
    assert flagged[0]["customer_name"] == "Multi Open"
    assert flagged[0]["open_ticket_count"] == 2
    assert set(flagged[0]["ticket_ids"]) == {"T1", "T2"}

    enriched = enrich_open_tickets(tickets, orders)
    assert len(enriched) == 3
    assert all(item["suggested_reply"] for item in enriched)


def test_streamlit_app_renders_searches_and_preserves_edited_replies(login_to_app) -> None:
    streamlit_testing = pytest.importorskip("streamlit.testing.v1")
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    at = streamlit_testing.AppTest.from_file(app_path, default_timeout=15)
    at.query_params["page"] = "dashboard"
    at.run()
    login_to_app(at)
    assert not at.exception

    # Sidebar navigation covers Brew Buddy plus all 5 SaaS views
    nav_options = list(at.sidebar.radio[0].options)
    assert nav_options == [
        "Dashboard",
        "Brew Buddy AI",
        "Order Search",
        "Open Tickets",
        "Delayed Shipments",
        "Multiple Open Tickets",
        "Orders & Tickets",
        "Shop Preview",
    ]

    # Order Search page: search, empty-search warning, clear, and unknown handling
    at.sidebar.radio[0].set_value("Order Search").run()
    assert not at.exception
    at.text_input(key="search_input_box").set_value("9876500011")
    next(button for button in at.button if button.label == "Search").click().run()
    assert not at.exception
    assert "Found 2 matching order(s)" in at.success[0].value

    at.text_input(key="search_input_box").set_value("9999999999")
    next(button for button in at.button if button.label == "Search").click().run()
    assert "No matching orders found" in at.info[0].value

    # Open Tickets page: reply editing persistence across ticket switches
    at.sidebar.radio[0].set_value("Open Tickets").run()
    assert not at.exception
    opts = list(at.selectbox[1].options)
    original_reply = at.text_area[0].value
    at.text_area[0].set_value(original_reply + " [Edited]").run()
    at.selectbox[1].set_value(opts[1]).run()
    assert "[Edited]" not in at.text_area[0].value
    at.selectbox[1].set_value(opts[0]).run()
    assert "[Edited]" in at.text_area[0].value
    assert "[Edited]" in at.code[0].value

    # Delayed Shipments & Multiple Open Tickets pages
    at.sidebar.radio[0].set_value("Delayed Shipments").run()
    assert not at.exception
    at.sidebar.radio[0].set_value("Multiple Open Tickets").run()
    assert not at.exception


def test_streamlit_app_handles_missing_database_gracefully(monkeypatch, tmp_path: Path) -> None:
    streamlit_testing = pytest.importorskip("streamlit.testing.v1")
    import database.connection as db_conn

    monkeypatch.setattr(db_conn, "DEFAULT_DB_PATH", tmp_path / "missing.db")
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    at = streamlit_testing.AppTest.from_file(app_path, default_timeout=15)
    at.run()
    assert not at.exception
    assert any("SQLite database is unavailable" in err.value for err in at.error)
