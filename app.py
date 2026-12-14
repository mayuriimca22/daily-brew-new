"""Daily Brew – Internal Customer Support & Order Operations Application (SQLite + Streamlit)."""

from __future__ import annotations

import html
import logging
from typing import Any

import streamlit as st
from ui.shop_page import render_shop_page

from database.connection import (
    DEFAULT_DB_PATH,
    DatabaseError,
    DatabaseNotFoundError,
    DatabaseSchemaError,
)
from chatbot.optimized import answer as brew_buddy_answer
from services.auth_service import (
    AuthenticationError,
    AuthorizationError,
    authenticate,
    clear_authentication,
    demo_accounts_enabled,
    ensure_demo_accounts,
    get_session_user,
    require_role,
)
from services.cart_service import merge_carts
from database.repository import (
    find_delayed_shipments_db,
    find_multiple_open_ticket_customers_db,
    get_dashboard_commerce_metrics,
    get_dashboard_metrics,
    get_open_tickets_enriched,
    get_orders_by_status_counts,
    get_orders_over_time,
    get_recorded_order_value_over_time,
    get_recent_orders,
    get_tickets_by_status_counts,
    search_orders,
)

logger = logging.getLogger(__name__)
from ui.components import (
    NAV_ITEMS,
    render_kpi_card,
    render_orders_over_time_chart,
    render_orders_status_chart,
    render_recorded_order_value_chart,
    render_sidebar,
    render_status_badge,
    render_table,
    render_tickets_status_chart,
    render_top_header,
)
from ui.theme import inject_admin_button_css, inject_theme_css

st.set_page_config(
    page_title="Daily Brew | Better coffee, everyday",
    page_icon="☕",
    layout="wide",
    initial_sidebar_state="expanded",
)

SEARCH_TYPE_LABELS = {
    "Auto-detect": "auto",
    "Phone Number": "phone",
    "Order ID": "order_id",
    "AWB Number": "awb",
}

PAGE_META = {
    "Shop": (
        "Shop",
        "Premium Daily Brew coffee, cold brew, and roasted beans.",
    ),
    "Shop Preview": (
        "Shop preview",
        "Customer storefront preview inside the authenticated admin workspace.",
    ),
    "Brew Buddy AI": (
        "Brew Buddy AI",
        "Daily Brew knowledge-base assistant for products, brewing, storage, safety, and support guidance.",
    ),
    "Dashboard": (
        "Operations overview",
        "A live view of orders, customer support queues, and recorded order value.",
    ),
    "Order Search": (
        "Order Search & Customer History",
        "Look up customer orders by 10-digit phone number, Order ID, or courier AWB.",
    ),
    "Open Tickets": (
        "Open Tickets & Reply Workspace",
        "Review incoming customer messages, inspect latest orders, and prepare draft replies.",
    ),
    "Delayed Shipments": (
        "Delayed Shipments Monitor",
        "Shipped orders in transit for strictly more than 7 days requiring courier follow-up.",
    ),
    "Multiple Open Tickets": (
        "Multiple Open Tickets Priority Queue",
        "Customers with 2 or more open support tickets requiring consolidated attention.",
    ),
    "Orders & Tickets": (
        "Orders & Tickets",
        "Internal order and customer support workspace.",
    ),
}


def _format_order_rows(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "Order ID": o.get("order_id", ""),
            "Customer Name": o.get("customer_name", ""),
            "Phone": o.get("customer_phone", ""),
            "Order Date": o.get("created_at", ""),
            "Status": o.get("status", ""),
            "Courier": o.get("courier", "") or "—",
            "AWB": o.get("awb", "") or "—",
            "Pincode": o.get("pincode", ""),
            "Items": o.get("items", ""),
            "Total (INR)": f"₹{o.get('total', 0)}",
        }
        for o in orders
    ]


def _render_dashboard_page(metrics: dict[str, int]) -> None:
    commerce_metrics = get_dashboard_commerce_metrics()
    recorded_value = commerce_metrics["recorded_order_value"]
    st.markdown(
        '<div class="db-section-heading">At a glance</div>'
        '<div class="db-section-note">Live operational records from the Daily Brew database.</div>',
        unsafe_allow_html=True,
    )
    with st.grid("auto", min_column_width=190, gap="small"):
        render_kpi_card(
            "Total Orders",
            f"{metrics['total_orders']:,}",
            "ORD",
            "All order records",
            tone="default",
        )
        render_kpi_card(
            "Recorded Order Value",
            f"₹{recorded_value:,.0f}",
            "INR",
            "Sum of stored order totals; not settlement revenue",
        )
        render_kpi_card(
            "Packed for Dispatch",
            commerce_metrics["packed_orders"],
            "PKD",
            "Orders currently marked packed",
            tone="warn" if commerce_metrics["packed_orders"] > 0 else "ok",
        )
        render_kpi_card(
            "Open Tickets",
            metrics["open_tickets"],
            "TKT",
            "Customer inquiries awaiting reply",
            tone="warn" if metrics["open_tickets"] > 0 else "ok",
        )
        render_kpi_card(
            "Delayed Shipments",
            metrics["delayed_shipments"],
            "SHP",
            "Shipped more than 7 days ago",
            tone="alert" if metrics["delayed_shipments"] > 0 else "ok",
        )
        render_kpi_card(
            "Repeat Support Customers",
            metrics["multiple_open_ticket_customers"],
            "Q",
            "Customers with 2+ open tickets",
            tone="alert" if metrics["multiple_open_ticket_customers"] > 0 else "ok",
        )

    status_counts = get_orders_by_status_counts()
    ticket_counts = get_tickets_by_status_counts()
    daily_counts = get_orders_over_time()
    daily_value = get_recorded_order_value_over_time()

    st.markdown(
        '<div class="db-section-heading">Commerce and service pulse</div>'
        '<div class="db-section-note">Date series use recorded order dates and current ticket/order statuses.</div>',
        unsafe_allow_html=True,
    )
    with st.grid(2, min_column_width=420, gap="small"):
        render_recorded_order_value_chart(daily_value)
        render_orders_status_chart(status_counts)
        render_orders_over_time_chart(daily_counts)
        render_tickets_status_chart(ticket_counts)

    if metrics["total_orders"] == 0:
        st.info(
            "The SQLite database is initialized but currently empty. "
            "Run `.\\.venv\\Scripts\\python.exe -m database.seed` to import initial records."
        )
        return

    # Operational Alerts Summary
    if metrics["delayed_shipments"] > 0 or metrics["multiple_open_ticket_customers"] > 0:
        st.markdown(
            f"""
            <div class="db-panel" style="border-left:4px solid #C7865F;">
                <div class="db-panel-title" style="margin-bottom:0.3rem;">Follow-up priorities</div>
                <div style="font-size:14px;color:#3B2A20;">
                    <strong>{metrics['delayed_shipments']}</strong> shipped order(s) have exceeded 7 days in transit, and
                    <strong>{metrics['multiple_open_ticket_customers']}</strong> customer(s) have 2 or more open tickets.
                    Use the sidebar queues to prioritize follow-ups.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    recent_orders = get_recent_orders(limit=5)
    recent_open = get_open_tickets_enriched()[:5]

    st.markdown('<div class="db-section-heading">Recent activity</div>', unsafe_allow_html=True)
    with st.grid(2, min_column_width=420, gap="small"):
        st.markdown('<div class="db-panel-title">Recent orders</div>', unsafe_allow_html=True)
        if not recent_orders:
            st.info("No orders found in SQLite.")
        else:
            render_table(
                [
                    {
                        "Order ID": o["order_id"],
                        "Customer": o["customer_name"],
                        "Status": o["status"],
                        "Date": o["created_at"],
                        "Total": f"₹{o['total']}",
                    }
                    for o in recent_orders
                ],
                badge_columns={"Status"},
                max_height_px=260,
            )

        st.markdown('<div class="db-panel-title">Recent open tickets</div>', unsafe_allow_html=True)
        if not recent_open:
            st.info("No open tickets in queue.")
        else:
            render_table(
                [
                    {
                        "Ticket": t["ticket_id"],
                        "Customer": t["customer_name"],
                        "Latest Order": t["latest_order_id"],
                        "Order Status": t["latest_order_status"],
                        "Channel": t["channel"],
                    }
                    for t in recent_open
                ],
                badge_columns={"Order Status"},
                max_height_px=260,
            )


def _render_order_search_page() -> None:
    if "search_query_value" not in st.session_state:
        st.session_state["search_query_value"] = ""
    if "search_submitted" not in st.session_state:
        st.session_state["search_submitted"] = False

    def _clear_search() -> None:
        st.session_state["search_query_value"] = ""
        st.session_state["search_input_box"] = ""
        st.session_state["search_submitted"] = False

    st.markdown(
        "<div class='db-card'><div class='db-card-title'>Indexed SQLite Order Lookup</div>"
        "<span style='font-size:0.84rem;color:#6B625B;'>Examples: Phone <code>9876500011</code> · Order ID <code>DB10231</code> · AWB <code>DL883355</code></span>"
        "</div>",
        unsafe_allow_html=True,
    )

    with st.form("order_search_form", clear_on_submit=False):
        col_q, col_t, col_btn, col_clr = st.columns([3, 1.4, 0.9, 0.9])
        query_input = col_q.text_input(
            "Search Value",
            value=st.session_state["search_query_value"],
            placeholder="Enter 10-digit Phone, Order ID (DB10231), or AWB (DL883201)...",
            key="search_input_box",
        )
        search_label = col_t.selectbox(
            "Search By",
            options=list(SEARCH_TYPE_LABELS.keys()),
            index=0,
        )
        submitted = col_btn.form_submit_button("Search", width="stretch")
        cleared = col_clr.form_submit_button("Clear", width="stretch")

    if cleared:
        _clear_search()
        st.rerun()

    if submitted:
        st.session_state["search_query_value"] = query_input
        st.session_state["search_submitted"] = True

    if not st.session_state["search_submitted"]:
        st.info("Enter a phone number, Order ID, or AWB above and click **Search** to view matching orders.")
        return

    clean_q = st.session_state["search_query_value"].strip()
    if not clean_q:
        st.warning("Please enter a search value (phone number, Order ID, or AWB) before searching.")
        return

    mode = SEARCH_TYPE_LABELS[search_label]
    matches = search_orders(clean_q, search_type=mode)
    if not matches:
        st.info(f"No matching orders found for `{clean_q}` ({search_label}).")
        return

    latest = matches[0]
    st.success(f"Found {len(matches)} matching order(s) (sorted newest first).")
    st.markdown(
        f"""
        <div class="db-card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.75rem;">
                <div>
                    <div style="font-size:0.76rem;text-transform:uppercase;color:#6B625B;font-weight:600;">Customer Profile</div>
                    <div style="font-size:1.08rem;font-weight:700;color:#2D211B;">
                        {html.escape(latest['customer_name'])} · <code>{html.escape(latest['customer_phone'])}</code>
                    </div>
                </div>
                <div style="font-size:0.84rem;color:#38332F;">
                    Pincode: <strong>{html.escape(latest['pincode'] or '—')}</strong> ·
                    Latest Status: {render_status_badge(latest['status'])}
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    render_table(
        _format_order_rows(matches),
        badge_columns={"Status"},
        max_height_px=440,
    )


def _render_orders_tickets_page() -> None:
    st.markdown("## Orders & Tickets")
    st.caption("Internal support workspace · searches the same SQLite records used by checkout.")
    mode = st.segmented_control(
        "Support view",
        options=["Order search", "Open tickets", "Delayed shipments", "Multiple open tickets"],
        default="Order search",
        key="orders_tickets_mode",
    )
    if mode == "Order search":
        _render_order_search_page()
    elif mode == "Open tickets":
        _render_open_tickets_page()
    elif mode == "Delayed shipments":
        _render_delayed_shipments_page()
    else:
        _render_multiple_open_tickets_page()


def _render_open_tickets_page() -> None:
    open_tickets = get_open_tickets_enriched()
    if not open_tickets:
        st.info("All customer support tickets are currently resolved.")
        return

    if "saved_replies" not in st.session_state:
        st.session_state["saved_replies"] = {}

    f1, f2 = st.columns([2.2, 1])
    ticket_filter = f1.text_input(
        "Filter Open Tickets",
        placeholder="Search by Ticket ID (T501), customer name, phone, or message...",
    ).strip().lower()
    status_options = ["All"] + sorted({t["latest_order_status"] for t in open_tickets})
    status_filter = f2.selectbox("Latest Order Status", options=status_options)

    filtered = [
        t
        for t in open_tickets
        if (
            not ticket_filter
            or ticket_filter in t["ticket_id"].lower()
            or ticket_filter in t["customer_phone"].lower()
            or ticket_filter in t["customer_name"].lower()
            or ticket_filter in t["message"].lower()
        )
        and (status_filter == "All" or t["latest_order_status"] == status_filter)
    ]

    if not filtered:
        st.info("No open tickets match the selected filter criteria.")
        return

    table_rows = [
        {
            "Ticket ID": t["ticket_id"],
            "Customer": t["customer_name"],
            "Phone": t["customer_phone"],
            "Channel": t["channel"],
            "Created": t["created_at"],
            "Message": t["message"],
            "Latest Order": t["latest_order_id"],
            "Order Status": t["latest_order_status"],
        }
        for t in filtered
    ]
    render_table(table_rows, badge_columns={"Order Status"}, max_height_px=260)

    ticket_labels = {
        f"{t['ticket_id']} — {t['customer_name']} ({t['customer_phone']}) · Order {t['latest_order_id']} [{t['latest_order_status']}]": t
        for t in filtered
    }
    selected_label = st.selectbox(
        "Select Ticket to Review & Prepare Reply",
        options=list(ticket_labels.keys()),
    )
    selected = ticket_labels[selected_label]
    tid = selected["ticket_id"]
    widget_key = f"reply_textarea_{tid}"

    if tid not in st.session_state["saved_replies"]:
        st.session_state["saved_replies"][tid] = selected["suggested_reply"]
    if widget_key not in st.session_state:
        st.session_state[widget_key] = st.session_state["saved_replies"][tid]

    def _sync_reply(key: str = widget_key, ticket_id: str = tid) -> None:
        st.session_state["saved_replies"][ticket_id] = st.session_state[key]

    def _reset_reply(
        key: str = widget_key,
        ticket_id: str = tid,
        default_text: str = selected["suggested_reply"],
    ) -> None:
        st.session_state["saved_replies"][ticket_id] = default_text
        st.session_state[key] = default_text

    left, right = st.columns([1, 1.2])
    with left:
        latest = selected["latest_order"]
        order_html = (
            "<p style='font-size:0.86rem;color:#A63636;margin:0;'>No matching order found for this phone number.</p>"
            if latest is None
            else (
                f"<div style='font-size:0.85rem;line-height:1.65;color:#38332F;'>"
                f"<div><strong>Order ID:</strong> <code>{html.escape(latest['order_id'])}</code> &nbsp; {render_status_badge(latest['status'])}</div>"
                f"<div><strong>Order Date:</strong> {html.escape(latest['created_at'])}</div>"
                f"<div><strong>Courier / AWB:</strong> {html.escape(latest['courier'] or '—')} / <code>{html.escape(latest['awb'] or '—')}</code></div>"
                f"<div><strong>Items:</strong> {html.escape(latest['items'])} · <strong>₹{html.escape(str(latest['total']))}</strong></div>"
                f"</div>"
            )
        )
        st.markdown(
            f"""
            <div class="db-card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem;">
                    <span class="db-card-title" style="margin:0;">Ticket {html.escape(tid)}</span>
                    {render_status_badge("open")}
                </div>
                <div style="font-size:0.84rem;color:#6B625B;">
                    <strong>{html.escape(selected['customer_name'])}</strong> ·
                    <code>{html.escape(selected['customer_phone'])}</code> ·
                    Channel: <strong>{html.escape(selected['channel'])}</strong> ·
                    {html.escape(selected['created_at'])}
                </div>
                <div class="db-msg-customer">
                    <div class="db-msg-label">Original Customer Message</div>
                    {html.escape(selected['message'])}
                </div>
                <div class="db-card-title" style="font-size:0.88rem;margin-bottom:0.4rem;">Latest Customer Order</div>
                {order_html}
            </div>
            """,
            unsafe_allow_html=True,
        )

    with right:
        st.markdown(
            "<div class='db-card' style='margin-bottom:0.6rem;'>"
            "<div class='db-card-title' style='margin-bottom:0.2rem;'>Agent Reply Workspace</div>"
            "<div style='font-size:0.8rem;color:#6B625B;'>Edits are saved per ticket during this session. No message is automatically sent.</div>"
            "</div>",
            unsafe_allow_html=True,
        )
        edited_text = st.text_area(
            "Editable Suggested Reply",
            height=170,
            key=widget_key,
            on_change=_sync_reply,
        )
        b1, _ = st.columns([1, 2])
        b1.button(
            "Reset to Suggested",
            key=f"reset_{tid}",
            on_click=_reset_reply,
        )
        st.markdown("**Copy Final Response** (click the copy icon):")
        st.code(edited_text, language="text")


def _render_delayed_shipments_page() -> None:
    delayed = find_delayed_shipments_db()
    if not delayed:
        st.success("No delayed shipments found (> 7 days).")
        return

    c1, c2 = st.columns([1.4, 1])
    couriers = ["All"] + sorted({d["courier"] for d in delayed if d["courier"] != "—"})
    selected_courier = c1.selectbox("Filter by Courier", options=couriers)
    min_days = c2.slider("Minimum Days Since Shipment", min_value=8, max_value=30, value=8)

    filtered = [
        d
        for d in delayed
        if (selected_courier == "All" or d["courier"] == selected_courier)
        and d["days_since_shipment"] >= min_days
    ]

    st.caption(
        "Flags only orders with status `shipped` and shipment age strictly greater than 7 days "
        "(using `shipped_at`, falling back to `created_at` when `shipped_at` is blank)."
    )
    if not filtered:
        st.info("No delayed shipments match the selected filters.")
        return

    rows = [
        {
            "Order ID": d["order_id"],
            "Customer": d["customer_name"],
            "Phone": d["customer_phone"],
            "Courier": d["courier"],
            "AWB": d["awb"],
            "Shipment Date": d["shipment_date_used"],
            "Days Since Shipment": d["days_since_shipment"],
            "Status": f"<span class='db-badge badge-delayed'>{html.escape(d['flag'])}</span>",
        }
        for d in filtered
    ]
    render_table(rows, raw_html_columns={"Status"}, max_height_px=470)


def _render_multiple_open_tickets_page() -> None:
    flagged = find_multiple_open_ticket_customers_db()
    st.caption(
        "Counts only tickets with status `open` grouped by customer phone number (closed tickets are excluded)."
    )
    if not flagged:
        st.info("No customers currently have two or more open tickets.")
        return

    rows = [
        {
            "Priority": (
                "<span class='db-badge badge-priority-high'>HIGH (3+ OPEN)</span>"
                if c["open_ticket_count"] >= 3
                else "<span class='db-badge badge-priority-med'>PRIORITY (2 OPEN)</span>"
            ),
            "Customer": c["customer_name"],
            "Phone": c["customer_phone"],
            "Open Tickets": c["open_ticket_count"],
            "Ticket IDs": ", ".join(c["ticket_ids"]),
            "Latest Ticket Date": c["ticket_created_dates"][0] if c["ticket_created_dates"] else "—",
            "Messages": " | ".join(c["ticket_messages"]),
        }
        for c in flagged
    ]
    render_table(rows, raw_html_columns={"Priority"}, max_height_px=470)


def _render_brew_buddy_page() -> None:
    with st.container(key="brew_buddy_workspace"):
        st.markdown(
            "<p class='db-eyebrow'>Your personal coffee concierge</p>"
            "<h2 style='margin:0;font-family:Georgia,serif;color:#F7F3EB;'>Brew Buddy</h2>",
            unsafe_allow_html=True,
        )
        st.session_state.setdefault("brew_buddy_messages", [])
        st.session_state.setdefault("brew_buddy_conversation_id", 1)

        if not st.session_state["brew_buddy_messages"]:
            st.markdown(
                """
                <div class="db-brew-welcome">
                    <span class="eyebrow">Daily Brew · Coffee concierge</span>
                    <h2>Welcome to Brew Buddy.</h2>
                    <p>Your personal guide to discovering better coffee.</p>
                    <p style="margin-top:.7rem;font-size:.88rem;">
                        Ask about our coffee, brewing, storage, caffeine, delivery, or support.
                        Answers are grounded in the Daily Brew knowledge base.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

        for message in st.session_state["brew_buddy_messages"]:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        controls = st.container(
            horizontal=True,
            horizontal_alignment="right",
            key="brew_buddy_actions",
        )
        with controls:
            if st.button("Clear chat", icon=":material/delete:", key="brew_buddy_clear"):
                st.session_state["brew_buddy_messages"] = []
                st.session_state["brew_buddy_conversation_id"] += 1
                st.rerun()
            if st.button("New conversation", icon=":material/add_comment:", key="brew_buddy_new"):
                st.session_state["brew_buddy_messages"] = []
                st.session_state["brew_buddy_conversation_id"] += 1
                st.rerun()

        prompt = st.chat_input("Ask Brew Buddy about coffee or support")
        if prompt:
            clean_prompt = prompt.strip()
            if not clean_prompt:
                st.warning("Please enter a question.")
                return
            if len(clean_prompt) > 2000:
                st.warning("Please keep your question under 2,000 characters.")
                return

            st.session_state["brew_buddy_messages"].append({"role": "user", "content": clean_prompt})
            with st.chat_message("user"):
                st.markdown(clean_prompt)

            with st.chat_message("assistant"):
                with st.spinner("Checking the Daily Brew knowledge base..."):
                    try:
                        result = brew_buddy_answer(
                            clean_prompt,
                            provider=None,
                            history=st.session_state["brew_buddy_messages"][:-1],
                        )
                        answer_text = result["answer"]
                        topic = ""
                        if result["kb_entries_used"]:
                            entries = result.get("retrieval_scores", [])
                            if entries:
                                topic = str(entries[0].get("topic", ""))
                    except Exception:
                        logger.exception("Brew Buddy failed to generate a response")
                        answer_text = "I couldn't process that question right now. Please try again or contact Daily Brew support."
                        topic = ""
                st.markdown(answer_text)

            st.session_state["brew_buddy_messages"].append(
                {"role": "assistant", "content": answer_text, "topic": topic}
            )


ADMIN_ROUTE_PAGES = {
    "dashboard": "Dashboard",
    "brew-buddy": "Brew Buddy AI",
    "order-search": "Order Search",
    "open-tickets": "Open Tickets",
    "delayed-shipments": "Delayed Shipments",
    "multiple-open-tickets": "Multiple Open Tickets",
    "orders-tickets": "Orders & Tickets",
    "shop-preview": "Shop Preview",
}

STORE_ROUTES = {
    "shop",
    "cart",
    "category",
    "product",
    "story",
    "checkout",
    "account",
    "confirmation",
    "order-tracking",
    "customer-support",
    "privacy",
    "terms",
}

LOGIN_REQUIRED_STORE_ROUTES = {"checkout", "account", "confirmation", "order-tracking"}


def _logout() -> None:
    clear_authentication(st.session_state)
    st.query_params["page"] = "shop"


def _login_destination(role: str, requested_page: str) -> str:
    destination = requested_page.strip().lower()
    if role == "admin":
        if destination in ADMIN_ROUTE_PAGES:
            return destination
        if destination == "shop-preview":
            return "shop-preview"
        return "dashboard"
    if destination in STORE_ROUTES:
        return destination
    return "shop"


def _render_login_page(next_route: str, *, access_denied: bool = False) -> None:
    st.html(
        """
        <style>
        [data-testid="stSidebar"] { display:none !important; }
        [data-testid="stMainBlockContainer"] { max-width:1100px; padding-top:2rem; }
        </style>
        """
    )
    _, center, _ = st.columns([1, 1.15, 1])
    with center:
        with st.container(border=True, key="login_card"):
            st.markdown("<p class='db-login-eyebrow'>DAILY BREW · COFFEE & CARE</p>", unsafe_allow_html=True)
            st.markdown("## Welcome back")
            st.markdown("### Sign in to your account")
            st.caption("Use your customer account to shop, or your admin account to open operations.")
            if access_denied:
                st.warning("This page is restricted. Sign in with an admin account to continue.")

            st.text_input("Email", key="login_email", max_chars=254)
            st.text_input("Password", type="password", key="login_password", max_chars=256)
            if st.button("Sign in", key="login_submit", type="primary", width="stretch"):
                account = authenticate(
                    st.session_state.get("login_email", ""),
                    st.session_state.get("login_password", ""),
                )
                if account is None:
                    st.error("We couldn't sign you in with those credentials.")
                else:
                    target = _login_destination(
                        account["role"], st.session_state.get("login_next_route", next_route)
                    )
                    if account["role"] == "customer":
                        guest_session = str(st.query_params.get("session", "")).strip()
                        if guest_session:
                            merge_carts(guest_session, f"customer-{account['user_id']}")
                    st.session_state["authenticated_user_id"] = int(account["user_id"])
                    st.session_state["authenticated_user"] = account
                    st.session_state.pop("login_next_route", None)
                    st.query_params["page"] = target
                    st.rerun()
            if demo_accounts_enabled():
                st.info(
                    "Local demo accounts (development only):\n\n"
                    "Customer: customer@dailybrew.demo / Customer@123\n\n"
                    "Admin: admin@dailybrew.demo / Admin@123"
                )
            if st.button("Continue browsing as guest", key="guest_continue", width="stretch"):
                st.query_params["page"] = "shop"
                st.rerun()


def _render_admin_app(
    current_user: dict[str, Any],
    route_page: str,
    metrics: dict[str, int],
) -> None:
    admin_user = require_role(int(current_user["user_id"]), "admin")

    active_page = ADMIN_ROUTE_PAGES.get(route_page)
    if active_page is None and route_page in STORE_ROUTES:
        active_page = "Shop Preview"
    if active_page is None:
        active_page = st.session_state.get("active_page", "Dashboard")
        if active_page not in NAV_ITEMS:
            active_page = "Dashboard"
    selected_page = render_sidebar(
        active_page,
        metrics=metrics,
        account_email=admin_user["email"],
        on_logout=_logout,
    )
    if selected_page not in NAV_ITEMS:
        st.error("The selected admin page is not available.")
        st.stop()
    inject_admin_button_css(include_workspace_buttons=selected_page != "Shop Preview")
    st.session_state["active_page"] = selected_page
    selected_slug = {
        "Dashboard": "dashboard",
        "Brew Buddy AI": "brew-buddy",
        "Order Search": "order-search",
        "Open Tickets": "open-tickets",
        "Delayed Shipments": "delayed-shipments",
        "Multiple Open Tickets": "multiple-open-tickets",
        "Orders & Tickets": "orders-tickets",
        "Shop Preview": "shop-preview",
    }[selected_page]
    st.query_params["page"] = selected_slug

    page_title, page_desc = PAGE_META[selected_page]
    with st.container(key="admin_workspace"):
        render_top_header(page_title, page_desc)
        try:
            require_role(int(admin_user["user_id"]), "admin")
            if selected_page == "Shop Preview":
                render_shop_page(admin_user, admin_preview=True)
            elif selected_page == "Brew Buddy AI":
                _render_brew_buddy_page()
            elif selected_page == "Dashboard":
                _render_dashboard_page(metrics)
            elif selected_page == "Order Search":
                _render_order_search_page()
            elif selected_page == "Open Tickets":
                _render_open_tickets_page()
            elif selected_page == "Delayed Shipments":
                _render_delayed_shipments_page()
            elif selected_page == "Multiple Open Tickets":
                _render_multiple_open_tickets_page()
            elif selected_page == "Orders & Tickets":
                _render_orders_tickets_page()
        except AuthorizationError as exc:
            st.error(str(exc))
        except DatabaseError as exc:
            logger.exception("Database error while rendering admin page '%s'", selected_page)
            st.error(f"Database operation failed: {exc}")
        except Exception:
            logger.exception("Unexpected error while rendering admin page '%s'", selected_page)
            st.error("An unexpected error occurred while rendering this page.")


def main() -> None:
    inject_theme_css()
    route_page = str(st.query_params.get("page", "")).strip().lower()
    try:
        if not st.session_state.get("auth_schema_initialized"):
            ensure_demo_accounts()
            st.session_state["auth_schema_initialized"] = True
        metrics = get_dashboard_metrics()
        user_id = st.session_state.get("authenticated_user_id")
        current_user = get_session_user(user_id) if user_id is not None else None
    except DatabaseNotFoundError as exc:
        st.error(f"SQLite database is unavailable: {exc}")
        st.code(".\\.venv\\Scripts\\python.exe -m database.seed", language="powershell")
        return
    except DatabaseSchemaError as exc:
        st.error(f"Schema validation failed: {exc}")
        st.code(".\\.venv\\Scripts\\python.exe -m database.seed", language="powershell")
        return
    except AuthenticationError as exc:
        logger.exception("Authentication configuration error")
        st.error(f"Authentication setup failed: {exc}")
        return
    except DatabaseError as exc:
        logger.exception("Database error during authentication setup")
        st.error(f"SQLite database is unavailable: {exc}")
        return
    except Exception:
        logger.exception("Unexpected error during application initialization")
        st.error("An unexpected application error occurred. Check the server logs for details.")
        return

    if current_user is None and user_id is not None:
        clear_authentication(st.session_state)
    if current_user is not None:
        st.session_state["authenticated_user"] = current_user
        if current_user["role"] == "admin":
            _render_admin_app(current_user, route_page, metrics)
            return
        if route_page in ADMIN_ROUTE_PAGES:
            st.error("Admin pages are available only to an authorized admin account.")
            st.query_params["page"] = "shop"
            route_page = "shop"
        elif route_page == "login":
            st.query_params["page"] = "shop"
            route_page = "shop"
        render_shop_page(current_user)
        return

    if route_page in ADMIN_ROUTE_PAGES:
        st.session_state["login_next_route"] = route_page
        _render_login_page(route_page, access_denied=True)
        return
    if route_page == "login":
        next_route = str(st.query_params.get("next", "shop"))
        st.session_state["login_next_route"] = next_route
        _render_login_page(next_route)
        return
    if route_page in LOGIN_REQUIRED_STORE_ROUTES:
        st.session_state["login_next_route"] = route_page
        _render_login_page(route_page)
        return
    st.session_state["authenticated_user"] = None
    render_shop_page()


if __name__ == "__main__":
    main()
