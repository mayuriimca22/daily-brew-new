"""Reusable, XSS-safe SaaS UI components and SQLite-backed charts."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any, Callable

import pandas as pd
import streamlit as st

NAV_ITEMS = [
    "Dashboard",
    "Brew Buddy AI",
    "Order Search",
    "Open Tickets",
    "Delayed Shipments",
    "Multiple Open Tickets",
    "Orders & Tickets",
    "Shop Preview",
]

STATUS_BADGE_MAP = {
    "packed": "db-badge-warning",
    "shipped": "db-badge-info",
    "delivered": "db-badge-success",
    "returned": "db-badge-danger",
    "open": "db-badge-warning",
    "closed": "db-badge-success",
    "no_order_found": "db-badge-danger",
}


def render_status_badge(status: str) -> str:
    """Return an HTML status pill safely escaped."""
    clean = str(status or "").strip()
    css_cls = STATUS_BADGE_MAP.get(clean.lower(), "")
    label = clean.replace("_", " ") if clean else "unknown"
    return f"<span class='db-badge {css_cls}'>{html.escape(label)}</span>"


def render_sidebar(
    active_page: str,
    metrics: dict[str, int] | None = None,
    *,
    account_email: str = "",
    on_logout: Callable[[], None] | None = None,
) -> str:
    """Render branded Daily Brew sidebar navigation and return selected page name."""
    with st.sidebar:
        st.markdown(
            """
            <div class="db-sidebar-brand">
                <div class="db-brand-mark">☕</div>
                <div>
                    <div class="db-brand-name">Daily Brew</div>
                    <div class="db-brand-caption">Support workspace</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            "<div class='db-section-note' style='margin:0 0 12px;padding:0 8px;'>"
            "<strong>Administrator</strong><br>"
            f"{html.escape(account_email)}</div>",
            unsafe_allow_html=True,
        )

        idx = NAV_ITEMS.index(active_page) if active_page in NAV_ITEMS else 0
        selected = st.radio(
            "Workspace",
            options=NAV_ITEMS,
            index=idx,
            key="nav_radio",
        )

        if metrics is not None:
            st.markdown(
                f"""
                <div class="db-panel" style="padding:14px;margin-top:12px;box-shadow:none;">
                    <div class="db-eyebrow">Live queues</div>
                    <div style="margin-top:8px;font-size:12px;line-height:1.9;">
                        Open tickets <strong>{metrics.get('open_tickets', 0)}</strong><br>
                        Delayed (&gt;7 days) <strong>{metrics.get('delayed_shipments', 0)}</strong><br>
                        Repeat customers <strong>{metrics.get('multiple_open_ticket_customers', 0)}</strong>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        if on_logout is not None:
            st.button(
                "Log out",
                icon=":material/logout:",
                key="admin_logout",
                width="stretch",
                on_click=on_logout,
            )

        st.markdown(
            """
            <div class="db-sidebar-footer">
                <div><strong>Daily Brew</strong></div>
                <div>Thoughtful coffee. Thoughtful service.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    return selected


def render_top_header(title: str, description: str) -> None:
    """Render a consistent top SaaS header with page title, date, and Support Agent badge."""
    today_label = datetime.now().strftime("%d %b %Y")
    st.markdown(
        f"""
        <div class="db-top-header">
            <div>
            <div class="db-eyebrow">Daily Brew · Operations</div>
                <h1 class="db-page-title">{html.escape(title)}</h1>
                <p class="db-page-desc">{html.escape(description)}</p>
            </div>
        <div class="db-header-chip">{html.escape(today_label)} · Live workspace</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: int | str,
    icon: str,
    subtitle: str,
    tone: str = "default",
) -> None:
    """Render a clean KPI card without fake trend percentages."""
    tone_class = {
        "warn": "db-kpi-warning",
        "alert": "db-kpi-danger",
        "ok": "db-kpi-success",
    }.get(tone, "")
    st.markdown(
        f"""
        <div class="db-kpi-card {tone_class}">
            <div class="db-kpi-heading">
                <span class="db-kpi-label">{html.escape(label)}</span>
                <span class="db-badge">{html.escape(icon)}</span>
            </div>
            <div class="db-kpi-value">{html.escape(str(value))}</div>
            <div class="db-kpi-hint">{html.escape(subtitle)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_table(
    rows: list[dict[str, Any]],
    *,
    badge_columns: set[str] | None = None,
    raw_html_columns: set[str] | None = None,
    max_height_px: int = 420,
) -> None:
    """Render an escaped, responsive HTML table without pandas/numpy dependencies."""
    if not rows:
        return
    badge_cols = badge_columns or set()
    raw_cols = raw_html_columns or set()
    headers = list(rows[0].keys())

    head_html = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    body_rows: list[str] = []
    for row in rows:
        cells: list[str] = []
        for h in headers:
            val = row.get(h, "")
            if h in raw_cols:
                cell_content = str(val)
            elif h in badge_cols:
                cell_content = render_status_badge(str(val))
            else:
                cell_content = html.escape(str(val))
            cells.append(f"<td>{cell_content}</td>")
        body_rows.append(f"<tr>{''.join(cells)}</tr>")

    st.markdown(
        f"<div class='db-table-wrap' style='max-height:{max_height_px}px;'>"
        f"<table class='db-table'><thead><tr>{head_html}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody></table></div>",
        unsafe_allow_html=True,
    )


def render_orders_status_chart(status_counts: list[dict[str, Any]]) -> None:
    """Render an accessible responsive status chart from live SQLite data."""
    with st.container(border=True):
        st.markdown('<div class="db-panel-title">Orders by status</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="db-panel-note">Order records grouped by their current status.</div>',
            unsafe_allow_html=True,
        )
        if not status_counts:
            st.markdown(
                '<div class="db-empty-state"><strong>No order data yet</strong>'
                "Status counts will appear when orders are recorded.</div>",
                unsafe_allow_html=True,
            )
            return

        source = pd.DataFrame(status_counts)
        option = {
            "aria": {"enabled": True},
            "color": ["#A96545"],
            "dataset": {"source": source},
            "grid": {"left": 12, "right": 20, "top": 8, "bottom": 8, "containLabel": True},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "xAxis": {
                "type": "value",
                "axisLabel": {"color": "#81776D"},
                "splitLine": {"lineStyle": {"color": "#E9E0D3"}},
            },
            "yAxis": {
                "type": "category",
                "inverse": True,
                "axisLabel": {"color": "#3B2A20"},
                "axisLine": {"show": False},
                "axisTick": {"show": False},
            },
            "series": [{
                "type": "bar",
                "encode": {"x": "count", "y": "status"},
                "barMaxWidth": 28,
                "itemStyle": {"borderRadius": [0, 7, 7, 0]},
                "label": {"show": True, "position": "right", "color": "#5D4032"},
            }],
        }
        st.echarts_chart(option, height=270, key="orders_by_status_chart")


def render_tickets_status_chart(ticket_counts: list[dict[str, Any]]) -> None:
    """Render an accessible open-versus-closed ticket chart."""
    with st.container(border=True):
        st.markdown('<div class="db-panel-title">Support ticket status</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="db-panel-note">Open and closed tickets currently in the database.</div>',
            unsafe_allow_html=True,
        )
        if not ticket_counts:
            st.markdown(
                '<div class="db-empty-state"><strong>No ticket data yet</strong>'
                "Ticket status will appear here when a customer contacts support.</div>",
                unsafe_allow_html=True,
            )
            return

        source = pd.DataFrame(ticket_counts)
        option = {
            "aria": {"enabled": True},
            "color": ["#A96545", "#637965", "#C7865F"],
            "dataset": {"source": source},
            "tooltip": {"trigger": "item"},
            "legend": {"bottom": 0, "textStyle": {"color": "#5D4032"}},
            "series": [{
                "type": "pie",
                "radius": ["48%", "72%"],
                "center": ["50%", "44%"],
                "encode": {"itemName": "status", "value": "count"},
                "label": {"show": True, "formatter": "{b}: {c}"},
            }],
        }
        st.echarts_chart(option, height=270, key="tickets_by_status_chart")


def render_orders_over_time_chart(daily_counts: list[dict[str, Any]]) -> None:
    """Render daily order volume for the most recent 30 active dates."""
    with st.container(border=True):
        st.markdown('<div class="db-panel-title">Order volume over time</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="db-panel-note">Daily order counts across the latest 30 active dates.</div>',
            unsafe_allow_html=True,
        )
        if not daily_counts:
            st.markdown(
                '<div class="db-empty-state"><strong>No order dates yet</strong>'
                "Daily volume will appear when orders are recorded.</div>",
                unsafe_allow_html=True,
            )
            return

        source = pd.DataFrame(daily_counts[-30:])
        option = {
            "aria": {"enabled": True},
            "color": ["#A96545"],
            "dataset": {"source": source},
            "grid": {"left": 12, "right": 18, "top": 12, "bottom": 26, "containLabel": True},
            "tooltip": {"trigger": "axis"},
            "xAxis": {
                "type": "category",
                "axisLabel": {"color": "#81776D", "rotate": 30},
                "axisLine": {"lineStyle": {"color": "#E9E0D3"}},
            },
            "yAxis": {
                "type": "value",
                "minInterval": 1,
                "axisLabel": {"color": "#81776D"},
                "splitLine": {"lineStyle": {"color": "#E9E0D3"}},
            },
            "series": [{
                "type": "line",
                "encode": {"x": "order_date", "y": "count"},
                "smooth": True,
                "showSymbol": False,
                "lineStyle": {"width": 3},
                "areaStyle": {"opacity": 0.12},
            }],
        }
        st.echarts_chart(option, height=300, key="orders_over_time_chart")


def render_recorded_order_value_chart(daily_values: list[dict[str, Any]]) -> None:
    """Render stored order totals by creation date without implying settlement revenue."""
    with st.container(border=True):
        st.markdown(
            '<div class="db-panel-title">Recorded order value</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="db-panel-note">Sum of order totals by creation date; not payment-settlement revenue.</div>',
            unsafe_allow_html=True,
        )
        if not daily_values:
            st.markdown(
                '<div class="db-empty-state"><strong>No order value yet</strong>'
                "Recorded totals will appear when orders are placed.</div>",
                unsafe_allow_html=True,
            )
            return

        source = pd.DataFrame(daily_values[-30:])
        option = {
            "aria": {"enabled": True},
            "color": ["#637965"],
            "dataset": {"source": source},
            "grid": {"left": 18, "right": 20, "top": 12, "bottom": 26, "containLabel": True},
            "tooltip": {"trigger": "axis"},
            "xAxis": {
                "type": "category",
                "axisLabel": {"color": "#81776D", "rotate": 30},
                "axisLine": {"lineStyle": {"color": "#E9E0D3"}},
            },
            "yAxis": {
                "type": "value",
                "axisLabel": {"color": "#81776D", "formatter": "₹{value}"},
                "splitLine": {"lineStyle": {"color": "#E9E0D3"}},
            },
            "series": [{
                "type": "line",
                "encode": {"x": "order_date", "y": "amount"},
                "smooth": True,
                "showSymbol": False,
                "lineStyle": {"width": 3},
                "areaStyle": {"opacity": 0.12},
            }],
        }
        st.echarts_chart(option, height=300, key="recorded_order_value_chart")
