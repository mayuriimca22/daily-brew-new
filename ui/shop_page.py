"""Premium Daily Brew storefront integrated into the support application."""

from __future__ import annotations

import html
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st

from chatbot.llm_provider import create_provider
from chatbot.optimized import answer as brew_buddy_answer

from services.cart_service import (
    add_item,
    get_cart,
    merge_carts,
    remove_item,
    set_quantity,
)
from services.checkout_service import (
    CheckoutValidationError,
    create_order,
    validate_checkout,
)
from services.auth_service import (
    AuthenticationError,
    AuthorizationError,
    clear_authentication,
    get_customer_phone,
    update_customer_phone,
)
from services.customer_service import (
    create_customer_support_ticket,
    get_customer_support_tickets,
    get_customer_order_confirmation,
    get_customer_orders,
)
from services.product_service import get_products
from ui.theme import inject_theme_css


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PRODUCTS_DIR = PROJECT_ROOT / "data" / "products"


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _load_products() -> list[dict[str, Any]]:
    return [
        _load_json(path)
        for path in sorted(PRODUCTS_DIR.glob("*.json"))
    ]


def _offer_is_active(config: dict[str, Any]) -> bool:
    if not config.get("enabled", False):
        return False
    now = datetime.now().astimezone()
    start = datetime.fromisoformat(str(config["startDate"]))
    end = datetime.fromisoformat(str(config["endDate"]))
    return start <= now <= end


def _session_id(
    current_user: dict[str, Any] | None = None,
    *,
    admin_preview: bool = False,
) -> str:
    session_id = str(st.query_params.get("session", "")).strip()
    if not session_id:
        session_id = uuid.uuid4().hex
        st.query_params["session"] = session_id
    st.session_state["daily_brew_session_id"] = session_id
    if admin_preview and current_user is not None:
        return f"admin-preview-{current_user['user_id']}"
    if current_user is not None and current_user.get("role") == "customer":
        return f"customer-{current_user['user_id']}"
    return session_id


def _active_session_id() -> str:
    return _session_id(
        st.session_state.get("authenticated_user"),
        admin_preview=bool(st.session_state.get("shop_admin_preview", False)),
    )


def _clear_store_search() -> None:
    st.session_state["store_search"] = ""


def _checkout_draft_fields() -> tuple[str, ...]:
    return (
        "checkout_full_name",
        "checkout_mobile",
        "checkout_address",
        "checkout_locality",
        "checkout_city",
        "checkout_state",
        "checkout_pincode",
        "checkout_payment",
    )


def _save_checkout_draft(field: str) -> None:
    draft_key = f"checkout_draft_{field[len('checkout_'):]}"
    st.session_state[draft_key] = st.session_state.get(field)


def _open_account_details(route_page: str) -> None:
    if route_page == "checkout":
        for field in _checkout_draft_fields():
            draft_key = f"checkout_draft_{field[len('checkout_'):]}"
            if field in st.session_state:
                st.session_state[draft_key] = st.session_state[field]
        st.query_params["return_to"] = "checkout"
    elif route_page == "cart":
        st.query_params["return_to"] = "cart"
    elif route_page == "customer-support":
        st.query_params["return_to"] = "customer-support"
    else:
        st.query_params["return_to"] = "shop"
    st.query_params["page"] = "account"
    st.rerun()


def _shop_css(*, admin_preview: bool = False) -> None:
    sidebar_rule = "" if admin_preview else (
        "[data-testid=\"stSidebar\"], section[data-testid=\"stSidebar\"] "
        "{ display: none !important; }"
    )
    main_padding = "0 1rem 2rem" if admin_preview else "0"
    css = """
        <style>
        __SIDEBAR_RULE__
        [data-testid="stHeader"], header[data-testid="stHeader"] { display: none !important; }
        [data-testid="stAppViewContainer"] { background: #f8f1e5; }
        [data-testid="stMain"] { background: #f8f1e5; }
        [data-testid="stMainBlockContainer"] {
            width: 100%;
            max-width: none;
            padding: __MAIN_PADDING__;
        }
        [data-testid="block-container"] {
            width: 100%;
            max-width: none;
            padding-left: 0;
            padding-right: 0;
        }
        [data-testid="stMain"] > div {
            width: 100%;
            max-width: none;
        }
        [data-testid="stVerticalBlock"] {
            width: 100%;
        }
        .db-store-header {
            min-height: 58px;
            width: 100%;
            margin: 0;
            padding: 0 5%;
            background: #fffaf2;
            border-bottom: 1px solid #e4d4bd;
        }
        .db-store-header-row { min-height:58px; align-items:center; }
        .db-store-brand {
            font-family: Georgia, "Times New Roman", serif;
            color: #482411;
            font-size: 1.52rem;
            font-weight: 800;
            white-space: nowrap;
        }
        .db-store-nav {
            display: flex;
            justify-content: center;
            gap: 2.1rem;
            color: #482411;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 0.93rem;
        }
        .db-store-actions {
            display: flex;
            justify-content: flex-end;
            align-items: center;
            gap: 0.35rem;
            color: #482411;
        }
        .db-cart-badge {
            display: inline-grid;
            place-items: center;
            min-width: 19px;
            height: 19px;
            margin: 0;
            border-radius: 999px;
            background: #482411;
            color: #fff;
            font-size: 0.66rem;
        }
        .st-key-cart_wrapper {
            align-items: center;
            flex-shrink: 0;
            flex-wrap: nowrap;
            gap: 0.35rem;
            min-width: 72px;
        }
        .st-key-cart_wrapper .db-cart-badge {
            position: static;
            flex: 0 0 auto;
        }
        .db-hero {
            height: 250px;
            width: 100%;
            margin: 0;
            position: relative;
            overflow: hidden;
            background:
                linear-gradient(90deg, #fffaf2 0%, #fffaf2 42%, rgba(255,250,242,.15) 61%, rgba(255,250,242,0) 100%),
                url("/app/static/images/hero-coffee.jpg") center right / 62% 100% no-repeat,
                #f3e3cb;
        }
        .db-hero-copy {
            position: absolute;
            left: 7%;
            top: 12px;
            width: 430px;
        }
        .db-hero h1 {
            margin: 0;
            color: #482411;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 2.85rem;
            line-height: 0.92;
            letter-spacing: -0.035em;
        }
        .db-hero p {
            margin: 8px 0 10px 0;
            color: #482411;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 1.05rem;
            line-height: 1.35;
        }
        .db-hero-cta {
            display: inline-flex;
            align-items: center;
            min-height: 38px;
            margin-top: 8px;
            padding: 0 16px;
            background: #a75d2e;
            color: #fffaf2 !important;
            border: 1px solid #a75d2e;
            border-radius: 9px;
            text-decoration: none;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 0.82rem;
            font-weight: 700;
        }
        .db-collection-heading {
            height: 70px;
            width: 100%;
            margin: 0;
            display: flex;
            align-items: center;
            justify-content: center;
            background: #fffaf2;
            color: #482411;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 1.72rem;
            font-weight: 800;
        }
        .db-collection-heading:before,
        .db-collection-heading:after {
            content: "";
            width: 70px;
            height: 1px;
            margin: 0 13px;
            background: #b6a18a;
        }
        .db-catalog {
            background: #fffaf2;
            width: 100%;
            margin: 0;
            padding: 0 5% 18px 5%;
        }
        .db-catalog-card {
            min-height: 205px;
            display: grid;
            grid-template-columns: 43% 57%;
            border: 1px solid #e1d1bb;
            border-radius: 14px;
            background: #fff9f0;
            overflow: hidden;
        }
        .db-catalog-card img {
            width: 100%;
            height: 205px;
            object-fit: cover;
        }
        .db-catalog-copy {
            padding: 26px 20px 16px 20px;
            color: #482411;
            font-family: Georgia, "Times New Roman", serif;
        }
        .db-catalog-copy h3 {
            margin: 0 0 8px 0;
            font-size: 1.23rem;
            line-height: 1.05;
        }
        .db-catalog-copy p {
            min-height: 48px;
            margin: 0 0 7px 0;
            color: #72513b;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 0.84rem;
            line-height: 1.25;
        }
        .db-catalog-price {
            display: block;
            margin: 2px 0 12px 0;
            font-size: 1.12rem;
            font-weight: 800;
        }
        .db-benefits-bar {
            min-height: 96px;
            width: 100%;
            margin: 0;
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            align-items: center;
            background: #fffaf2;
            border-top: 1px solid #ede3d5;
        }
        .db-benefit {
            text-align: center;
            color: #482411;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 0.93rem;
            font-weight: 800;
            border-right: 1px solid #ddcbb0;
        }
        .db-benefit:last-child { border-right: 0; }
        .db-footer {
            width: 100%;
            background: #482411;
            color: #fff9f0;
            padding: 36px 5%;
            display: grid;
            grid-template-columns: 1.4fr 1fr 1fr 1fr;
            gap: 30px;
        }
        .db-footer h3 { color:#fff9f0; font-family:Georgia,serif; margin:0 0 12px 0; }
        .db-footer a { color:#f3e8d5; text-decoration:none; display:block; margin:7px 0; font-size:.86rem; }
        .db-chat-button {
            position: fixed; right: 22px; bottom: 22px; z-index: 9999;
        }
        .db-chat-button button {
            width: 56px; height: 56px; border-radius: 999px;
            background:#a65d30; color:#fff9f0; border:1px solid #874522;
            box-shadow:0 8px 24px rgba(72,36,17,.22);
        }
        .st-key-brew_buddy_widget {
            position: fixed;
            right: 22px;
            bottom: 22px;
            z-index: 9999;
        }
        .st-key-brew_buddy_widget button {
            width: 56px;
            height: 56px;
            border-radius: 999px;
            background: #a65d30;
            color: #fff9f0;
            border: 1px solid #874522;
        }
        [data-testid="stChatInput"] textarea,
        [data-testid="stChatInput"] input {
            background: #FFF9F0 !important;
            color: #482411 !important;
            caret-color: #482411 !important;
            border: 1px solid #E6D7C3 !important;
        }
        [data-testid="stChatInput"] textarea::placeholder,
        [data-testid="stChatInput"] input::placeholder {
            color: #927E6A !important;
            opacity: 1;
        }
        .st-key-customer_cart_page,
        .st-key-customer_checkout_page {
            box-sizing: border-box;
            width: 100%;
            max-width: 1120px;
            margin: 0 auto;
            padding: clamp(24px, 4vw, 48px) clamp(16px, 3vw, 32px);
            color: #1F1A17;
        }
        .st-key-customer_cart_page h1,
        .st-key-customer_checkout_page h1 {
            color: #482411;
            font-family: Georgia, "Times New Roman", serif;
            letter-spacing: -0.025em;
        }
        .st-key-customer_cart_page [class*="st-key-cart_item_"],
        .st-key-cart_summary_card,
        .st-key-checkout_delivery_card,
        .st-key-checkout_order_summary {
            border: 1px solid #E6D7C3;
            border-radius: 16px;
            background: #FFFAF2;
            box-shadow: 0 8px 24px rgba(72, 36, 17, 0.06);
        }
        .st-key-customer_cart_page [class*="st-key-cart_item_"] img,
        .st-key-checkout_order_summary img {
            border: 1px solid #E6D7C3;
            border-radius: 12px;
            object-fit: cover;
        }
        .st-key-checkout_order_summary [class*="st-key-checkout_item_"] {
            padding: 8px 0;
            border-bottom: 1px solid #EFE5D8;
        }
        .db-cart-quantity {
            display: inline-grid;
            width: 34px;
            height: 36px;
            place-items: center;
            border: 1px solid #E6D7C3;
            border-radius: 9px;
            background: #FFFFFF;
            color: #482411;
            font-weight: 700;
        }
        .db-cart-line-total {
            color: #482411;
            font-size: 0.98rem;
            font-weight: 700;
            white-space: nowrap;
        }
        .db-order-total-row,
        .db-order-grand-total {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            padding: 9px 0;
            color: #594637;
        }
        .db-order-total-row + .db-order-total-row {
            border-top: 1px solid #EFE5D8;
        }
        .db-order-grand-total {
            margin-top: 6px;
            padding-top: 15px;
            border-top: 1px solid #DCC8B0;
            color: #482411;
            font-size: 1.12rem;
            font-weight: 800;
        }
        .db-checkout-item-name {
            margin: 0;
            color: #482411;
            font-weight: 700;
            line-height: 1.35;
        }
        .db-checkout-item-price {
            color: #72513B;
            font-size: 0.88rem;
        }
        .st-key-checkout_order_summary {
            position: sticky;
            top: 1rem;
            align-self: flex-start;
        }
        .st-key-customer_cart_page button[kind="primary"],
        .st-key-customer_checkout_page button[kind="primary"] {
            min-height: 46px;
            border-radius: 10px;
            background: #A75D2E;
            border-color: #A75D2E;
            color: #FFFAF2;
            font-weight: 700;
        }
        @media (max-width: 760px) {
            [data-testid="stMainBlockContainer"] { width:100%; max-width:none; padding: 0; }
            .st-key-customer_cart_page,
            .st-key-customer_checkout_page {
                padding: 24px 14px 36px;
            }
            .st-key-checkout_order_summary {
                position: static;
            }
            .db-store-header {
                grid-template-columns: 1fr auto;
                margin: 0;
                padding: 0 16px;
                min-height: 64px;
            }
            .db-store-nav { display: none; }
            .db-store-actions { grid-column: 2; }
            .db-hero {
                height: 330px;
                margin: 0;
                background:
                    linear-gradient(0deg, #fffaf2 0%, rgba(255,250,242,.96) 38%, rgba(255,250,242,.15) 66%, transparent 100%),
                    url("app/static/images/daily-brew-hero.svg") 55% 0 / 100% 68% no-repeat,
                    #f3e3cb;
            }
            .db-hero-copy {
                left: 20px;
                top: 172px;
                width: calc(100% - 40px);
            }
            .db-hero h1 { font-size: 2.45rem; }
            .db-hero p { display: none; }
            .db-collection-heading { margin: 0; }
            .db-catalog { margin: 0; padding: 0 12px 12px 12px; }
            .db-catalog-card {
                grid-template-columns: 42% 58%;
                min-height: 160px;
            }
            .db-catalog-card img { height: 160px; }
            .db-catalog-copy { padding: 18px 12px 10px 12px; }
            .db-catalog-copy h3 { font-size: 1rem; }
            .db-catalog-copy p { font-size: 0.76rem; min-height: 38px; }
            .db-benefits-bar { margin: 0; }
            .db-footer { grid-template-columns: 1fr 1fr; padding:28px 18px; }
        }

        .st-key-store_header {
            box-sizing: border-box;
            width: 100%;
            position: relative;
            z-index: 3;
            min-height: 76px;
            padding: 0 clamp(16px, 5vw, 76px);
            background: rgba(33, 24, 19, 0.97);
            border-bottom: 1px solid rgba(197, 164, 109, 0.38);
            box-shadow: 0 8px 26px rgba(20, 14, 11, 0.12);
        }
        .st-key-store_header > div {
            align-items: center;
        }
        .db-store-brand {
            color: #F7F3EB;
            font-family: Georgia, "Times New Roman", serif;
            font-size: clamp(1.25rem, 2vw, 1.55rem);
            font-weight: 500;
            letter-spacing: 0.015em;
        }
        .db-brand-mark {
            display: inline-grid;
            width: 30px;
            height: 30px;
            margin-right: 0.45rem;
            place-items: center;
            border: 1px solid #C5A46D;
            border-radius: 50%;
            color: #C5A46D;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 0.9rem;
        }
        .st-key-store_header .db-brand-mark {
            flex: 0 0 30px;
            color: #C5A46D !important;
        }
        .st-key-store_header [data-testid="stMarkdownContainer"] p,
        .st-key-store_header [data-testid="stMarkdownContainer"] span {
            color: #F7F3EB;
        }
        .st-key-store_header .stButton > button {
            min-height: 42px;
            border-color: rgba(197, 164, 109, 0.45);
            border-radius: 999px;
            background: transparent;
            color: #F7F3EB;
        }
        .st-key-store_header .stButton > button:hover {
            border-color: #C5A46D;
            background: rgba(197, 164, 109, 0.12);
            color: #F7F3EB;
        }
        .st-key-store_header .st-key-store_navigation [role="radiogroup"] {
            gap: clamp(0.25rem, 1.25vw, 1.2rem);
            justify-content: center;
        }
        .st-key-store_header .st-key-store_navigation [role="radiogroup"] button[role="radio"] {
            padding: 0.42rem 0.35rem;
            border-radius: 0;
            border-bottom: 1px solid transparent;
            background: transparent !important;
            color: #E8DECE;
            font-size: 0.82rem;
            transition: color 160ms ease, border-color 160ms ease;
        }
        .st-key-store_header .st-key-store_navigation [role="radiogroup"] button[role="radio"] * {
            color: inherit;
        }
        .st-key-store_header .st-key-store_navigation [role="radiogroup"] button[role="radio"]:hover {
            color: #FFFFFF;
            border-bottom-color: #C5A46D;
        }
        .st-key-store_header .st-key-store_navigation [role="radiogroup"] button[role="radio"][aria-checked="true"] {
            color: #F0D8A7;
            border-bottom-color: #C5A46D;
            font-weight: 600;
        }
        .db-cart-badge {
            min-width: 21px;
            height: 21px;
            margin-left: -0.5rem;
            border: 1px solid #211813;
            background: #C5A46D;
            color: #211813;
            font-weight: 700;
        }
        .db-hero {
            height: clamp(400px, 46vw, 610px);
            min-height: 400px;
            border-bottom: 1px solid rgba(197, 164, 109, 0.3);
            background:
                linear-gradient(90deg, rgba(33, 24, 19, 0.98) 0%, rgba(33, 24, 19, 0.88) 35%, rgba(33, 24, 19, 0.28) 72%, rgba(33, 24, 19, 0.06) 100%),
                url("/app/static/images/hero-coffee.jpg") center 48% / cover no-repeat,
                #211813;
        }
        .db-hero-copy {
            left: clamp(24px, 8vw, 128px);
            top: 50%;
            width: min(52%, 650px);
            transform: translateY(-50%);
        }
        .db-hero h1 {
            color: #F7F3EB;
            font-family: Georgia, "Times New Roman", serif;
            font-size: clamp(2.8rem, 6vw, 5.25rem);
            font-weight: 500;
            letter-spacing: -0.045em;
            line-height: 0.98;
            text-wrap: balance;
        }
        .db-hero p {
            max-width: 410px;
            margin: 1.1rem 0 1.4rem;
            color: #E9DECE;
            font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            font-size: clamp(1rem, 1.5vw, 1.18rem);
            line-height: 1.65;
        }
        .db-hero-actions {
            display: flex;
            flex-wrap: wrap;
            gap: 0.7rem;
        }
        .db-hero-cta {
            min-height: 44px;
            padding: 0 1.2rem;
            border: 1px solid #C5A46D;
            border-radius: 999px;
            background: #C5A46D;
            color: #211813 !important;
            font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            font-size: 0.75rem;
            font-weight: 700;
            letter-spacing: 0.09em;
            text-decoration: none;
            transition: transform 160ms ease, background 160ms ease;
        }
        .db-hero-cta:hover {
            transform: translateY(-2px);
            background: #D7BD8B;
        }
        .db-hero-cta-secondary {
            background: transparent;
            color: #F7F3EB !important;
        }
        .db-hero-cta-secondary:hover {
            color: #211813 !important;
        }
        .db-collection-heading {
            height: auto;
            padding: clamp(2rem, 4vw, 3.2rem) 1rem 1.2rem;
            flex-direction: column;
            background: #F7F3EB;
            color: #211813;
            font-family: Georgia, "Times New Roman", serif;
            font-size: clamp(1.8rem, 3vw, 2.45rem);
            font-weight: 500;
            text-align: center;
        }
        .db-collection-heading::before,
        .db-collection-heading::after {
            display: none;
        }
        .db-collection-heading .db-eyebrow {
            display: block;
            margin-bottom: 0.45rem;
            font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            font-size: 0.68rem;
        }
        .st-key-shop_catalog {
            padding: 0 clamp(14px, 5vw, 76px) clamp(2rem, 5vw, 4rem);
            background: #F7F3EB;
        }
        .st-key-shop_catalog [class*="st-key-catalog_card_"] {
            box-sizing: border-box;
            min-height: 100%;
            padding: 1rem;
            height: 100%;
            border: 1px solid #DCD0BE;
            border-radius: 18px;
            background: #FFFFFF;
            box-shadow: 0 14px 34px rgba(33, 24, 19, 0.07);
            transition: transform 180ms ease, box-shadow 180ms ease, border-color 180ms ease;
        }
        .st-key-shop_catalog [class*="st-key-catalog_card_"]:hover {
            transform: translateY(-4px);
            border-color: #C5A46D;
            box-shadow: 0 20px 42px rgba(33, 24, 19, 0.12);
        }
        .st-key-shop_catalog [data-testid="stImage"] img {
            width: 100%;
            aspect-ratio: 1 / 1;
            object-fit: cover;
            border-radius: 12px;
            background: #EDE5D8;
        }
        .db-catalog-copy {
            padding: 0.75rem 0 0.25rem;
            color: #38251D;
            font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        }
        .db-catalog-copy h3 {
            min-height: 2.65rem;
            margin: 0;
            color: #211813;
            font-family: Georgia, "Times New Roman", serif;
            font-size: clamp(1.05rem, 1.4vw, 1.28rem);
            font-weight: 600;
            line-height: 1.2;
        }
        .db-catalog-copy p {
            min-height: 2.8rem;
            margin: 0.45rem 0 0.65rem;
            color: #76695C;
            font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            font-size: 0.86rem;
            line-height: 1.5;
        }
        .db-catalog-price {
            display: block;
            margin: 0.25rem 0 0.65rem;
            color: #38251D;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 1.3rem;
            font-weight: 600;
        }
        .st-key-shop_catalog .stButton > button {
            min-height: 44px;
            border-radius: 999px;
        }
        .db-benefits-bar {
            min-height: 104px;
            padding: 1.2rem clamp(12px, 5vw, 76px);
            background: #EDE5D8;
            border-top: 1px solid #DCD0BE;
            border-bottom: 1px solid #DCD0BE;
        }
        .db-benefit {
            color: #38251D;
            font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            font-size: 0.86rem;
            font-weight: 600;
            letter-spacing: 0.025em;
        }
        .db-footer {
            padding: clamp(2rem, 4vw, 3.5rem) clamp(18px, 5vw, 76px);
            background: #211813;
            color: #EDE5D8;
        }
        .db-footer h3 {
            color: #F7F3EB;
            font-family: Georgia, "Times New Roman", serif;
            font-weight: 500;
        }
        .db-footer a {
            color: #D9C9AF;
            transition: color 160ms ease;
        }
        .db-footer a:hover {
            color: #C5A46D;
        }
        .st-key-brew_buddy_widget {
            right: clamp(14px, 3vw, 28px);
            bottom: clamp(14px, 3vw, 28px);
        }
        .st-key-brew_buddy_widget button {
            width: 58px;
            height: 58px;
            border: 1px solid #211813;
            background: #C5A46D;
            color: #211813;
            box-shadow: 0 12px 30px rgba(33, 24, 19, 0.25);
        }
        [data-testid="stPopover"] > div[role="dialog"] {
            border: 1px solid #C5A46D;
            border-radius: 18px;
            background: #211813;
            color: #F7F3EB;
            box-shadow: 0 24px 60px rgba(20, 14, 11, 0.32);
        }
        [data-testid="stPopover"] > div[role="dialog"] h3,
        [data-testid="stPopover"] > div[role="dialog"] p {
            color: #F7F3EB;
        }
        .st-key-customer_cart_page,
        .st-key-customer_checkout_page {
            color: #38251D;
        }
        .st-key-customer_cart_page h1,
        .st-key-customer_checkout_page h1 {
            color: #211813;
            font-family: Georgia, "Times New Roman", serif;
            font-weight: 500;
        }
        .st-key-customer_cart_page [class*="st-key-cart_item_"],
        .st-key-cart_summary_card,
        .st-key-checkout_delivery_card,
        .st-key-checkout_order_summary {
            border-color: #DCD0BE;
            border-radius: 18px;
            background: #FFFFFF;
            box-shadow: 0 12px 28px rgba(33, 24, 19, 0.055);
        }
        .st-key-checkout_order_summary {
            top: 1.5rem;
        }
        .st-key-customer_cart_page button[kind="primary"],
        .st-key-customer_checkout_page button[kind="primary"] {
            min-height: 48px;
            border-radius: 999px;
            background: #C5A46D;
            border-color: #C5A46D;
            color: #211813;
        }
        .db-order-grand-total {
            border-top-color: #DCD0BE;
            color: #211813;
        }
        @media (max-width: 760px) {
            .st-key-store_header {
                min-height: auto;
                padding: 0.65rem 14px;
            }
            .st-key-store_header > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {
                display: flex !important;
                flex-wrap: wrap !important;
                gap: 0.2rem 0.5rem;
            }
            .st-key-store_header > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(1) {
                order: 1;
                flex: 0 0 38% !important;
                width: 38% !important;
            }
            .st-key-store_header > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(3) {
                order: 2;
                flex: 1 1 58% !important;
                width: 58% !important;
            }
            .st-key-store_header > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(2) {
                order: 3;
                flex: 0 0 100% !important;
                width: 100% !important;
            }
            .st-key-store_header [data-testid="stColumn"]:nth-child(3) [data-testid="stHorizontalBlock"] {
                display: flex !important;
                flex-wrap: nowrap !important;
            }
            .st-key-store_header [data-testid="stColumn"]:nth-child(3) [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
                flex: 1 1 0 !important;
                min-width: 0;
            }
            .st-key-store_header [data-testid="stColumn"]:nth-child(3) button {
                min-width: 40px;
                padding: 0 0.35rem;
            }
            .st-key-store_header .st-key-store_navigation [role="radiogroup"] {
                justify-content: flex-start;
                overflow-x: auto;
                scrollbar-width: none;
            }
            .st-key-store_header .st-key-store_navigation [role="radiogroup"]::-webkit-scrollbar {
                display: none;
            }
            .st-key-store_header .st-key-store_navigation [role="radiogroup"] button[role="radio"] {
                flex: 0 0 auto;
                padding: 0.4rem 0.55rem;
                font-size: 0.75rem;
            }
            .db-hero {
                height: 560px;
                min-height: 520px;
                background:
                    linear-gradient(0deg, rgba(33, 24, 19, 0.98) 0%, rgba(33, 24, 19, 0.9) 42%, rgba(33, 24, 19, 0.08) 100%),
                    url("/app/static/images/hero-coffee.jpg") 57% 18% / auto 70% no-repeat,
                    #211813;
            }
            .db-hero-copy {
                left: 22px;
                top: auto;
                bottom: 30px;
                width: calc(100% - 44px);
                transform: none;
            }
            .db-hero h1 {
                max-width: none;
                font-size: clamp(2.15rem, 10vw, 2.65rem);
                line-height: 0.98;
            }
            .db-hero p {
                display: block;
                max-width: 32ch;
                margin: 0.9rem 0 1rem;
                font-size: 0.98rem;
            }
            .db-hero-actions {
                gap: 0.55rem;
            }
            .db-hero-cta {
                min-height: 42px;
                padding: 0 0.9rem;
                font-size: 0.68rem;
            }
            .st-key-shop_catalog {
                padding: 0 14px 2rem;
            }
            .st-key-shop_catalog [class*="st-key-catalog_card_"] {
                padding: 1rem;
            }
            .st-key-shop_catalog [data-testid="stImage"] img {
                max-height: 260px;
            }
            .db-catalog-copy h3,
            .db-catalog-copy p {
                min-height: 0;
            }
            .db-benefits-bar {
                grid-template-columns: 1fr;
                gap: 0.85rem;
                padding: 1.2rem;
            }
            .db-benefit {
                border-right: 0;
            }
            .db-footer {
                grid-template-columns: 1fr 1fr;
                gap: 1.4rem;
            }
            .st-key-customer_cart_page [class*="st-key-cart_item_"] img,
            .st-key-checkout_order_summary img {
                max-width: 100%;
            }
        }
        @media (prefers-reduced-motion: reduce) {
            .db-hero-cta,
            .st-key-shop_catalog [data-testid="stVerticalBlockBorderWrapper"],
            .db-footer a {
                transition: none;
            }
        }
        </style>
        """
    st.html(
        css.replace("__SIDEBAR_RULE__", sidebar_rule).replace(
            "__MAIN_PADDING__", main_padding
        )
    )
    inject_theme_css()


def _header(
    cart_count: int,
    current_user: dict[str, Any] | None = None,
    *,
    admin_preview: bool = False,
) -> None:
    route_page = str(st.query_params.get("page", "shop")).lower()
    route_category = str(st.query_params.get("category", "")).lower()
    route_product = str(st.query_params.get("product", "")).lower()
    if route_page == "category" and route_category == "coffee-beans":
        nav_default = "Coffee Beans"
    elif route_page == "category" and route_category == "instant-coffee":
        nav_default = "Instant Coffee"
    elif route_page == "product" and route_product in {"classic", "classic-cold-brew", "hazelnut", "hazelnut-cold-brew"}:
        nav_default = "Cold Brew"
    elif route_page == "product" and route_product == "coffee-beans":
        nav_default = "Coffee Beans"
    elif route_page == "product" and route_product == "instant-coffee":
        nav_default = "Instant Coffee"
    elif route_page == "story":
        nav_default = "Our Story"
    else:
        nav_default = "Shop"
    with st.container(key="store_header"):
        brand_col, nav_col, actions_col = st.columns(
            [1.65, 4.7, 1.65], gap="small", vertical_alignment="center"
        )
        with brand_col:
            st.markdown(
                '<div class="db-store-logo">Daily Brew<span>.</span>'
                '<div class="db-store-tagline">Coffee for your everyday ritual</div></div>',
                unsafe_allow_html=True,
            )
        with nav_col:
            selected = st.pills(
                "Store navigation",
                options=["Shop", "Cold Brew", "Coffee Beans", "Instant Coffee", "Our Story"],
                default=nav_default,
                label_visibility="collapsed",
                key="store_navigation",
            )
            previous = st.session_state.setdefault("store_navigation_previous", nav_default)
            changed = selected != previous
            st.session_state["store_navigation_previous"] = selected
            if changed and selected == "Shop":
                st.query_params["page"] = "shop"
                st.query_params.pop("product", None)
                st.query_params.pop("category", None)
            elif changed and selected == "Cold Brew":
                st.query_params["page"] = "product"
                st.query_params["product"] = "classic-cold-brew"
                st.query_params.pop("category", None)
            elif changed and selected == "Coffee Beans":
                st.query_params["page"] = "product"
                st.query_params["product"] = "coffee-beans"
                st.query_params.pop("category", None)
            elif changed and selected == "Instant Coffee":
                st.query_params["page"] = "product"
                st.query_params["product"] = "instant-coffee"
                st.query_params.pop("category", None)
            elif changed and selected == "Our Story":
                st.query_params["page"] = "story"
        with actions_col:
            action_cols = st.columns([1, 1, 1.3], gap="small")
            with action_cols[0]:
                with st.popover("", icon=":material/search:", help="Search products"):
                    query = st.text_input(
                        "Search products",
                        key="store_search",
                        placeholder="Cold brew, coffee beans, instant coffee...",
                    )
                    col_clear, col_label = st.columns([1, 3])
                    with col_clear:
                        st.button(
                            "Clear",
                            key="store_search_clear",
                            width="stretch",
                            on_click=_clear_store_search,
                        )
                    with col_label:
                        st.caption("Search the Daily Brew catalogue")

                    if query:
                        needle = query.strip().lower()
                        matches = [
                            product for product in get_products()
                            if needle in " ".join((
                                str(product["name"]),
                                str(product["category"]),
                                str(product["description"]),
                                str(product["slug"]),
                            )).lower()
                        ]
                        if not matches:
                            st.info("No products found.")
                        for product in matches:
                            product_cols = st.columns([0.28, 0.72], vertical_alignment="center")
                            with product_cols[0]:
                                image_path = PROJECT_ROOT / str(product["image_path"])
                                if image_path.exists():
                                    st.image(str(image_path), width="stretch")
                            with product_cols[1]:
                                st.markdown(f"**{html.escape(product['name'])}**")
                                st.caption(f"₹{float(product['price']):,.0f}")
                                if st.button(
                                    "View",
                                    key=f"search_result_{product['slug']}",
                                    width="stretch",
                                ):
                                    st.query_params["page"] = "product"
                                    st.query_params["product"] = product["slug"]
                                    st.rerun()
            with action_cols[1]:
                with st.container(horizontal=True, key="cart_wrapper"):
                    if st.button("", icon=":material/shopping_cart:", key="store_cart", help="Open cart"):
                        st.query_params["page"] = "cart"
                    st.markdown(f'<span class="db-cart-badge">{cart_count}</span>', unsafe_allow_html=True)
            with action_cols[2]:
                if not admin_preview and current_user is None:
                    if st.button(
                        "Sign in",
                        icon=":material/person:",
                        key="store_sign_in",
                        help="Sign in to track orders and check out",
                    ):
                        st.query_params["page"] = "login"
                        st.rerun()
                elif not admin_preview and current_user is not None:
                    with st.popover("Profile", icon=":material/person:"):
                        st.caption(current_user["email"])
                        if st.button("Account details", key="profile_account_details", width="stretch"):
                            _open_account_details(route_page)
                        if st.button("Order tracking", key="profile_order_tracking", width="stretch"):
                            st.query_params["page"] = "order-tracking"
                            st.rerun()
                        if st.button("Customer support", key="profile_customer_support", width="stretch"):
                            st.query_params["page"] = "customer-support"
                            st.rerun()
                        if st.button("Log out", key="store_logout", width="stretch"):
                            clear_authentication(st.session_state)
                            st.query_params["page"] = "shop"
                            st.rerun()


def _hero() -> None:
    with st.container(key="store_hero"):
        copy, visual = st.columns([0.92, 1.08], gap="medium", vertical_alignment="center")
        with copy:
            st.markdown(
                """
                <div class="db-hero-copy">
                    <span class="db-eyebrow">Coffee, considered</span>
                    <h1>A better brew for the everyday.</h1>
                    <p>Thoughtfully crafted coffee for slow mornings, busy afternoons, and every pause in between.</p>
                    <a class="db-hero-link" href="#shop-brews">Explore the collection <span>→</span></a>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with visual:
            with st.container(key="store_hero_image"):
                st.image(
                    str(PROJECT_ROOT / "static" / "images" / "hero-coffee.jpg"),
                    alt="A freshly prepared cup of coffee in warm natural light",
                    width="stretch",
                )


def _catalog_card(product: dict[str, Any], key: str) -> None:
    slug = str(product["slug"])
    card_key = f"catalog_card_{slug}"
    with st.container(border=True, key=card_key):
        st.image(
            str(PROJECT_ROOT / product["images"][0]),
            caption=None,
            width="stretch",
            alt=f"{product['name']} product photo",
        )
        st.markdown(
            f"<div class='db-product-title' style='font-size:23px;margin-top:12px;'>"
            f"{html.escape(product['name'])}</div>"
            f"<div class='db-product-subtitle'>{html.escape(product['pack'])}"
            f" · {html.escape(product['category'])}</div>"
            f"<div class='db-product-price' style='font-size:20px;margin-top:8px;'>"
            f"₹{int(product['price']):,}</div>",
            unsafe_allow_html=True,
        )
        if st.button(
            "View details",
            icon=":material/arrow_forward:",
            key=key,
            width="stretch",
        ):
            st.query_params["page"] = "product"
            st.query_params["product"] = slug
            st.rerun()
        if not st.session_state.get("shop_admin_preview", False):
            if st.button(
                "Add to cart",
                icon=":material/add_shopping_cart:",
                key=f"add_{slug}",
                width="stretch",
            ):
                cart = add_item(_active_session_id(), slug, 1)
                st.session_state["shop_cart_count"] = cart["quantity"]
                st.toast(f"{product['name']} added to cart.")
                st.rerun()


def _catalog() -> None:
    with st.container(key="shop_catalog"):
        st.markdown(
            '<div class="db-eyebrow">The Daily Brew selection</div>'
            '<h2 id="shop-brews" class="db-collection-title">Find your everyday favourite.</h2>'
            '<p class="db-collection-copy">Three considered ways to make the day a little better.</p>',
            unsafe_allow_html=True,
        )
        products_by_slug = {product["slug"]: product for product in _load_products()}
        featured = (
            ("classic-cold-brew", "catalog_classic"),
            ("coffee-beans", "catalog_beans"),
            ("instant-coffee", "catalog_instant"),
        )
        with st.grid(3, min_column_width=250, gap="medium"):
            for slug, button_key in featured:
                _catalog_card(products_by_slug[slug], button_key)


def _benefits() -> None:
    benefits = (
        ("A brew for every ritual", "Cold brew, coffee beans, and instant coffee."),
        ("Clear product details", "Ingredients, preparation suggestions, and FAQs in one place."),
        ("Support when you need it", "Track an order or send a message to the support team."),
    )
    with st.grid(3, min_column_width=220, gap="small"):
        for title, description in benefits:
            st.markdown(
                f'<div class="db-story-block"><h3>{html.escape(title)}</h3>'
                f'<p>{html.escape(description)}</p></div>',
                unsafe_allow_html=True,
            )


def _offer_banner() -> None:
    st.markdown(
        '<div class="db-promo-band"><strong>Thoughtful coffee, made for every day.</strong>'
        '<br><span>Find your next favourite in the Daily Brew collection.</span></div>',
        unsafe_allow_html=True,
    )


def _detail_page(product_slug: str) -> None:
    products = _load_products()
    slug_aliases = {
        "classic": "classic-cold-brew",
        "hazelnut": "hazelnut-cold-brew",
    }
    resolved_slug = slug_aliases.get(product_slug, product_slug)
    product = next((item for item in products if item["slug"] == resolved_slug), products[0])
    if resolved_slug in {"classic-cold-brew", "hazelnut-cold-brew"}:
        cold_brew_products = [
            item for item in products
            if item["slug"] in {"classic-cold-brew", "hazelnut-cold-brew"}
        ]
        selected_variant = st.pills(
            "Cold brew variant",
            options=[item["name"] for item in cold_brew_products],
            default=product["name"],
            selection_mode="single",
            key="shop_detail_variant",
        )
        selected_product = next(
            (item for item in cold_brew_products if item["name"] == selected_variant),
            product,
        )
        selected_slug = selected_product["slug"]
        if selected_slug != resolved_slug:
            st.session_state["shop_view"] = selected_slug
            st.query_params["product"] = selected_slug
            st.rerun()
    if st.button("Back to shop", icon=":material/arrow_back:", key="back_to_shop"):
        st.session_state["shop_view"] = "catalog"
        st.query_params["page"] = "shop"
        st.query_params.pop("product", None)
        st.rerun()

    gallery, info = st.columns([1.05, 0.95], gap="large", vertical_alignment="center")
    with gallery:
        image = product["images"][0]
        with st.container(key="product_detail_gallery"):
            st.image(
                str(PROJECT_ROOT / image),
                caption=f"{product['name']} · {product['pack']}",
                width="stretch",
                alt=f"{product['name']} product photo",
            )
    with info:
        st.markdown(
            f'<div class="db-eyebrow">{html.escape(product["category"])}</div>'
            f'<h1 class="db-product-title">{html.escape(product["name"])}</h1>'
            f'<p class="db-section-note">{html.escape(product["description"])}</p>'
            f'<div class="db-product-price">₹{int(product["price"]):,}</div>'
            f'<div class="db-product-subtitle">{html.escape(product["pack"])}'
            + (
                f' · MRP ₹{int(product["mrp"]):,}'
                if int(product["mrp"]) > int(product["price"])
                else ""
            )
            + "</div>",
            unsafe_allow_html=True,
        )
        quantity = st.number_input("Quantity", 1, 10, 1, key=f"quantity_{product_slug}")
        actions = st.columns(2)
        with actions[0]:
            if st.button("Add to cart", icon=":material/add_shopping_cart:", key=f"add_{product_slug}", width="stretch"):
                cart = add_item(_active_session_id(), resolved_slug, quantity)
                st.session_state["shop_cart_count"] = cart["quantity"]
                st.toast(f"Added {quantity} item(s) to your cart.")
                st.rerun()
        with actions[1]:
            if st.button("Buy now", icon=":material/bolt:", key=f"buy_{product_slug}", width="stretch"):
                cart = add_item(_active_session_id(), resolved_slug, quantity)
                st.session_state["shop_cart_count"] = cart["quantity"]
                st.query_params["page"] = "checkout"
                st.rerun()

    st.markdown('<div class="db-section-heading">A little more about this brew</div>', unsafe_allow_html=True)
    with st.grid("auto", min_column_width=190, gap="small"):
        for benefit in product["benefits"]:
            st.markdown(
                f'<div class="db-story-block"><p>{html.escape(benefit)}</p></div>',
                unsafe_allow_html=True,
            )

    details, serving = st.columns(2, gap="medium")
    with details:
        st.markdown('<div class="db-section-heading">Ingredients</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="db-story-block"><p>{html.escape(product["ingredients"])}</p></div>',
            unsafe_allow_html=True,
        )
    with serving:
        st.markdown('<div class="db-section-heading">How to serve</div>', unsafe_allow_html=True)
        suggestions = "".join(
            f"<li>{html.escape(suggestion)}</li>"
            for suggestion in product["servingSuggestions"]
        )
        st.markdown(f'<ul class="db-benefit-list">{suggestions}</ul>', unsafe_allow_html=True)

    st.markdown('<div class="db-section-heading">Frequently asked questions</div>', unsafe_allow_html=True)
    for faq in product["faqs"]:
        with st.expander(faq["question"], expanded=False):
            st.write(faq["answer"])
    st.markdown('<div class="db-section-heading">Customer reviews</div>', unsafe_allow_html=True)
    st.caption("Demo reviews - not verified customer testimonials.")
    for review in product["reviews"]:
        with st.container(border=True):
            st.write(f"**{review['name']}** · {'★' * review['rating']}")
            st.caption(review["date"])
            st.write(review["text"])


def _cart_page() -> None:
    with st.container(key="customer_cart_page"):
        if st.button("Continue shopping", icon=":material/arrow_back:", key="cart_back"):
            st.query_params["page"] = "shop"
            st.rerun()

        st.markdown("# Your cart")
        cart = get_cart(_active_session_id())
        if not cart["items"]:
            with st.container(border=True, key="empty_cart_state"):
                st.markdown("### Your next favourite brew is waiting.")
                st.caption("Browse the Daily Brew collection and add something you love.")
                if st.button(
                    "Continue shopping",
                    type="primary",
                    key="cart_continue_empty",
                    width="stretch",
                ):
                    st.query_params["page"] = "shop"
                    st.rerun()
            return

        st.caption(
            f"{cart['quantity']} item(s) in your cart. "
            "Adjust quantities or remove products before checkout."
        )
        items_column, summary_column = st.columns([1.7, 1], gap="large")
        with items_column:
            for item in cart["items"]:
                item_key = str(item["slug"]).replace("-", "_")
                quantity = int(item["quantity"])
                with st.container(
                    border=True,
                    key=f"cart_item_{item_key}",
                ):
                    image_column, details_column = st.columns(
                        [0.8, 3.2],
                        gap="medium",
                        vertical_alignment="center",
                    )
                    with image_column:
                        st.image(
                            str(PROJECT_ROOT / str(item["image_path"])),
                            width=92,
                            alt=f"{item['name']} product thumbnail",
                        )
                    with details_column:
                        st.markdown(f"### {html.escape(str(item['name']))}")
                        st.caption(f"₹{float(item['price']):,.0f} each")
                        with st.container(
                            horizontal=True,
                            vertical_alignment="center",
                            key=f"cart_actions_{item_key}",
                        ):
                            if st.button(
                                "",
                                icon=":material/remove:",
                                key=f"cart_quantity_minus_{item_key}",
                                help="Decrease quantity",
                                disabled=quantity <= 1,
                            ):
                                cart = set_quantity(
                                    _active_session_id(),
                                    str(item["slug"]),
                                    quantity - 1,
                                )
                                st.session_state["shop_cart_count"] = cart["quantity"]
                                st.rerun()
                            st.markdown(
                                f'<span class="db-cart-quantity">{quantity}</span>',
                                unsafe_allow_html=True,
                            )
                            if st.button(
                                "",
                                icon=":material/add:",
                                key=f"cart_quantity_plus_{item_key}",
                                help="Increase quantity",
                                disabled=quantity >= 10,
                            ):
                                cart = set_quantity(
                                    _active_session_id(),
                                    str(item["slug"]),
                                    quantity + 1,
                                )
                                st.session_state["shop_cart_count"] = cart["quantity"]
                                st.rerun()
                            st.markdown(
                                (
                                    '<span class="db-cart-line-total">'
                                    f"₹{float(item['price']) * quantity:,.0f}"
                                    "</span>"
                                ),
                                unsafe_allow_html=True,
                            )
                            if st.button(
                                "Remove",
                                icon=":material/delete_outline:",
                                key=f"remove_{item_key}",
                                help=f"Remove {item['name']} from your cart",
                            ):
                                cart = remove_item(
                                    _active_session_id(),
                                    str(item["slug"]),
                                )
                                st.session_state["shop_cart_count"] = cart["quantity"]
                                st.rerun()

        with summary_column:
            with st.container(border=True, key="cart_summary_card"):
                st.markdown("### Order summary")
                _render_order_totals(cart)
                st.caption("Delivery is calculated from your order total.")
                if st.button(
                    "Proceed to Checkout",
                    type="primary",
                    width="stretch",
                    key="proceed_checkout",
                ):
                    st.query_params["page"] = "checkout"
                    st.rerun()


def _render_order_totals(cart: dict[str, Any]) -> None:
    rows = (
        ("Subtotal", cart["subtotal"]),
        ("Discount", cart["discount"]),
        ("Delivery", cart["delivery_fee"]),
    )
    markup = "".join(
        (
            '<div class="db-order-total-row">'
            f"<span>{label}</span><strong>₹{float(amount):,.0f}</strong></div>"
        )
        for label, amount in rows
    )
    markup += (
        '<div class="db-order-grand-total">'
        f"<span>Total</span><strong>₹{float(cart['total']):,.0f}</strong></div>"
    )
    st.markdown(markup, unsafe_allow_html=True)


def _category_page(category: str) -> None:
    if category not in {"coffee-beans", "instant-coffee"}:
        st.warning("That collection is not available.")
        return
    _detail_page(category)


def _story_page() -> None:
    if st.button("Back to shop", icon=":material/arrow_back:", key="story_back"):
        st.query_params["page"] = "shop"
        st.rerun()
    st.markdown(
        '<div class="db-eyebrow">Our story</div>'
        '<h1 class="db-collection-title">Every great day deserves a better brew.</h1>',
        unsafe_allow_html=True,
    )
    copy, image = st.columns([1, 1], gap="large", vertical_alignment="center")
    with copy:
        st.markdown(
            '<div class="db-story-block"><h3>Good coffee belongs in the everyday.</h3>'
            '<p>Daily Brew brings together cold brew, coffee beans, and instant coffee '
            'for the small rituals that make a day feel like your own.</p></div>',
            unsafe_allow_html=True,
        )
    with image:
        st.image(
            str(PROJECT_ROOT / "static" / "images" / "hero-coffee.jpg"),
            alt="Coffee served in a calm, sunlit setting",
            width="stretch",
        )
    st.markdown('<div class="db-section-heading">A considered collection</div>', unsafe_allow_html=True)
    _benefits()
    actions = st.grid(3, min_column_width=200, gap="small")
    with actions:
        if st.button("Explore our coffee", key="story_explore", width="stretch"):
            st.query_params["page"] = "shop"
            st.rerun()
        if st.button("Shop cold brew", key="story_cold_brew", width="stretch"):
            st.query_params["page"] = "product"
            st.query_params["product"] = "classic-cold-brew"
            st.rerun()
        if st.button("Contact us", key="story_contact", width="stretch"):
            st.query_params["page"] = "customer-support"
            st.rerun()


def _save_customer_phone(user_id: int, return_to: str) -> None:
    st.session_state.pop("account_phone_update_error", None)
    st.session_state.pop("account_phone_update_success", None)
    try:
        phone = update_customer_phone(
            user_id,
            str(st.session_state.get("account_current_password", "")),
            str(st.session_state.get("account_new_phone", "")),
        )
    except (AuthenticationError, AuthorizationError, ValueError) as exc:
        st.session_state["account_phone_update_error"] = str(exc)
    else:
        st.session_state["account_new_phone"] = ""
        st.session_state["checkout_mobile"] = phone
        if return_to == "checkout":
            st.session_state["account_phone_update_notice"] = (
                "Your registered phone was updated. Checkout is ready to use the new number."
            )
            st.query_params["page"] = "checkout"
            st.query_params.pop("return_to", None)
        else:
            st.session_state["account_phone_update_success"] = phone
    finally:
        st.session_state["account_current_password"] = ""


def _account_page(current_user: dict[str, Any] | None) -> None:
    if current_user is None or current_user.get("role") != "customer":
        st.error("Sign in with a customer account to manage account details.")
        return

    return_to = str(st.query_params.get("return_to", "shop")).lower()
    if return_to not in {"checkout", "cart", "customer-support"}:
        return_to = "shop"
    return_label = {
        "checkout": "Return to checkout",
        "cart": "Back to cart",
        "customer-support": "Return to support",
        "shop": "Back to shop",
    }[return_to]
    if st.button(return_label, icon=":material/arrow_back:", key="account_back"):
        st.query_params["page"] = return_to
        st.query_params.pop("return_to", None)
        st.rerun()

    st.markdown("# Account details")
    st.caption("Manage the registered phone number for your Daily Brew customer account.")
    if "account_phone_update_error" in st.session_state:
        st.error(st.session_state.pop("account_phone_update_error"))
    if "account_phone_update_success" in st.session_state:
        st.success(
            "Registered phone updated to "
            f"{st.session_state.pop('account_phone_update_success')}."
        )

    phone = get_customer_phone(int(current_user["user_id"]))
    if phone is None:
        st.info(
            "Your registered checkout phone is created with your first order. "
            "After that, you can update it here."
        )
        return

    with st.container(border=True, key="account_registered_phone_card"):
        st.markdown("### Registered phone")
        st.write(phone)
        st.info(
            "Checkout uses this registered number; the current database does not store "
            "a separate delivery phone. Changing it affects future checkouts only. "
            "Existing order and ticket contact records are not rewritten."
        )
        with st.form("account_phone_update_form"):
            st.text_input(
                "New registered phone number",
                key="account_new_phone",
                max_chars=16,
                placeholder="10-digit mobile number",
            )
            st.text_input(
                "Current password",
                type="password",
                key="account_current_password",
                max_chars=256,
            )
            st.form_submit_button(
                "Update registered phone",
                type="primary",
                key="account_phone_update_submit",
                on_click=_save_customer_phone,
                args=(int(current_user["user_id"]), return_to),
            )


def _checkout_page(
    current_user: dict[str, Any] | None,
    *,
    admin_preview: bool = False,
) -> None:
    if st.button("Back to cart", icon=":material/arrow_back:", key="checkout_back"):
        st.query_params["page"] = "cart"
        st.rerun()

    if admin_preview:
        st.info("Preview only: sign in with a customer account to place an order.")
        return
    if current_user is None or current_user.get("role") != "customer":
        st.error("Sign in with a customer account before checking out.")
        return

    phone_update_notice = st.session_state.pop("account_phone_update_notice", None)
    if phone_update_notice:
        st.success(phone_update_notice)

    st.session_state.setdefault("checkout_full_name", current_user["display_name"])
    st.session_state.setdefault("checkout_email", current_user["email"])
    for field in _checkout_draft_fields():
        draft_key = f"checkout_draft_{field[len('checkout_'):]}"
        if field not in st.session_state and draft_key in st.session_state:
            st.session_state[field] = st.session_state[draft_key]
    cart = get_cart(_active_session_id())
    if not cart["items"]:
        st.info("Your cart is empty.")
        if st.button("Continue shopping", key="checkout_empty", width="content"):
            st.query_params["page"] = "shop"
            st.rerun()
        return

    with st.container(key="customer_checkout_page"):
        st.markdown("# Checkout")
        form_column, summary_column = st.columns([1.3, 0.9], gap="large")
        with form_column:
            with st.container(border=True, key="checkout_delivery_card"):
                st.markdown("### Delivery details")
                st.caption("Where should we send your Daily Brew order?")
                name_column, email_column = st.columns(2, gap="medium")
                with name_column:
                    full_name = st.text_input(
                        "Full name",
                        key="checkout_full_name",
                        max_chars=100,
                        on_change=_save_checkout_draft,
                        args=("checkout_full_name",),
                    )
                with email_column:
                    email = st.text_input(
                        "Email",
                        key="checkout_email",
                        disabled=True,
                    )
                mobile = st.text_input(
                    "Registered mobile number",
                    key="checkout_mobile",
                    max_chars=16,
                    placeholder="10-digit mobile number",
                    on_change=_save_checkout_draft,
                    args=("checkout_mobile",),
                )
                st.caption(
                    "To change this number, use Profile > Account details."
                )
                address_line = st.text_input(
                    "House / building details",
                    key="checkout_address",
                    max_chars=160,
                    on_change=_save_checkout_draft,
                    args=("checkout_address",),
                )
                locality = st.text_input(
                    "Street / locality (optional)",
                    key="checkout_locality",
                    max_chars=120,
                    on_change=_save_checkout_draft,
                    args=("checkout_locality",),
                )
                city_column, state_column, pincode_column = st.columns(
                    [1, 1, 0.8],
                    gap="medium",
                )
                with city_column:
                    city = st.text_input(
                        "City",
                        key="checkout_city",
                        max_chars=80,
                        on_change=_save_checkout_draft,
                        args=("checkout_city",),
                    )
                with state_column:
                    state = st.text_input(
                        "State",
                        key="checkout_state",
                        max_chars=80,
                        on_change=_save_checkout_draft,
                        args=("checkout_state",),
                    )
                with pincode_column:
                    pincode = st.text_input(
                        "Pincode",
                        key="checkout_pincode",
                        max_chars=6,
                        placeholder="6 digits",
                        on_change=_save_checkout_draft,
                        args=("checkout_pincode",),
                    )
                payment_method = st.radio(
                    "Payment method",
                    options=["Cash on Delivery", "Demo Online Payment"],
                    key="checkout_payment",
                    on_change=_save_checkout_draft,
                    args=("checkout_payment",),
                )
                if payment_method == "Demo Online Payment":
                    st.caption("Simulated payment only. No real payment will be processed.")
                place_order = st.button(
                    "Place Order",
                    type="primary",
                    key="place_demo_order",
                    width="stretch",
                )

        with summary_column:
            with st.container(
                border=True,
                key="checkout_order_summary",
            ):
                st.markdown("### Order summary")
                for item in cart["items"]:
                    item_key = str(item["slug"]).replace("-", "_")
                    with st.container(key=f"checkout_item_{item_key}"):
                        image_column, details_column = st.columns(
                            [0.65, 2.35],
                            gap="small",
                            vertical_alignment="center",
                        )
                        with image_column:
                            st.image(
                                str(PROJECT_ROOT / str(item["image_path"])),
                                width=64,
                                alt=f"{item['name']} product thumbnail",
                            )
                        with details_column:
                            st.markdown(
                                (
                                    '<p class="db-checkout-item-name">'
                                    f"{html.escape(str(item['name']))} "
                                    f"× {int(item['quantity'])}</p>"
                                ),
                                unsafe_allow_html=True,
                            )
                            st.markdown(
                                (
                                    '<span class="db-checkout-item-price">'
                                    f"₹{float(item['price']):,.0f} each"
                                    "</span>"
                                ),
                                unsafe_allow_html=True,
                            )
                            st.caption(
                                f"Line total: "
                                f"₹{float(item['price']) * int(item['quantity']):,.0f}"
                            )
                _render_order_totals(cart)

        if place_order:
            form_data = {
                "full_name": full_name,
                "email": email,
                "mobile": mobile,
                "address_line": address_line,
                "locality": locality,
                "city": city,
                "state": state,
                "pincode": pincode,
            }
            validation_errors = validate_checkout(form_data)
            if validation_errors:
                for error in validation_errors.values():
                    st.error(error)
                return
            try:
                idempotency_key = str(st.session_state.setdefault(
                    "checkout_idempotency_key",
                    uuid.uuid4().hex,
                ))
                confirmation = create_order(
                    _active_session_id(),
                    form_data,
                    "demo" if payment_method == "Demo Online Payment" else "cod",
                    idempotency_key=idempotency_key,
                    authenticated_user_id=int(current_user["user_id"]),
                )
                st.query_params["page"] = "confirmation"
                st.query_params["order"] = str(confirmation["order_id"])
                st.session_state["checkout_idempotency_key"] = None
                for key in list(st.session_state.keys()):
                    if key.startswith("checkout_draft_"):
                        st.session_state.pop(key, None)
                st.rerun()
            except CheckoutValidationError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"We could not create the order: {exc}")


def _confirmation_page(
    order_id: str,
    current_user: dict[str, Any] | None,
) -> None:
    if current_user is None or current_user.get("role") != "customer":
        st.error("Sign in with the customer account that placed this order.")
        return
    try:
        confirmation = get_customer_order_confirmation(
            int(current_user["user_id"]), order_id
        )
    except KeyError:
        st.error("The order confirmation could not be found.")
        if st.button("Continue shopping", key="confirmation_missing"):
            st.query_params["page"] = "shop"
            st.rerun()
        return
    except AuthorizationError:
        st.error("You are not allowed to view this order.")
        return
    st.markdown("# Thank you for your order!")
    st.success(f"Order {confirmation['order_id']} has been created.")
    st.markdown(f"**Customer:** {confirmation.get('full_name', '')}")
    st.markdown(f"**Payment:** {confirmation.get('payment_method', '')}")
    st.markdown(f"**Status:** {confirmation.get('status', 'packed')}")
    st.markdown(f"**Order date:** {confirmation.get('created_at', '')}")
    st.markdown("## Purchased items")
    for item in confirmation["items_detail"]:
        st.markdown(f"- {item['name']} × {item['quantity']} — ₹{item['subtotal']:,.0f}")
    st.markdown(f"# Total: ₹{float(confirmation['total']):,.0f}")
    st.write(confirmation["estimated_delivery"])
    if st.button("Continue shopping", key="confirmation_continue", width="stretch"):
        st.query_params["page"] = "shop"
        st.query_params.pop("order", None)
        st.rerun()


def _order_tracking_page(current_user: dict[str, Any] | None) -> None:
    if st.button("Back to shop", icon=":material/arrow_back:", key="tracking_back"):
        st.query_params["page"] = "shop"
        st.rerun()
    st.markdown("# Track your order")
    if current_user is None or current_user.get("role") != "customer":
        st.error("Sign in to see orders placed by your account.")
        return

    orders = get_customer_orders(int(current_user["user_id"]))
    if not orders:
        st.info("No orders are linked to this customer account yet.")
        return

    order_labels = {
        f"{order['order_id']} · {str(order['status']).title()} · {order['created_at']}": order
        for order in orders
    }
    selected_label = st.selectbox(
        "Your orders",
        options=list(order_labels.keys()),
        key="customer_order_selection",
    )
    selected = order_labels[selected_label]
    with st.container(border=True):
        st.markdown(f"### {selected['order_id']}")
        st.markdown(f"Status: **{str(selected['status']).title()}**")
        st.markdown(f"Items: {selected['items']}")
        st.markdown(f"Total: ₹{float(selected['total']):,.0f}")
        if selected.get("awb"):
            st.markdown(f"Courier: {selected['courier']} · AWB: {selected['awb']}")


def _footer() -> None:
    st.markdown(
        """
        <footer class="db-footer">
            <div><h3>Daily Brew</h3><p style="font-size:.86rem;color:#81776D">Coffee for your everyday ritual.</p></div>
            <div><h3>Shop</h3><a href="?page=product&product=classic-cold-brew">Cold Brew</a><a href="?page=category&category=coffee-beans">Coffee Beans</a><a href="?page=category&category=instant-coffee">Instant Coffee</a></div>
            <div><h3>Customer support</h3><a href="?page=cart">Cart</a><a href="?page=order-tracking">Track an order</a><a href="?page=customer-support">Contact support</a><a href="?page=story">Our story</a></div>
            <div><h3>Legal</h3><a href="?page=privacy">Privacy policy</a><a href="?page=terms">Terms and conditions</a><p style="font-size:.78rem">Demo contact: support@dailybrew.example</p></div>
        </footer>
        """,
        unsafe_allow_html=True,
    )


def _customer_support_page(
    current_user: dict[str, Any] | None = None,
    *,
    admin_preview: bool = False,
) -> None:
    with st.container(key="customer_support_page"):
        st.markdown('<div class="db-eyebrow">Here when you need us</div>', unsafe_allow_html=True)
        st.markdown('<h1 class="db-product-title">Customer support</h1>', unsafe_allow_html=True)
        st.markdown(
            '<p class="db-section-note">Ask us about an order or send a message to the Daily Brew support team. '
            'Brew Buddy can help with product and brewing questions, but it does not access live courier tracking.</p>',
            unsafe_allow_html=True,
        )
        actions = st.columns(2)
        with actions[0]:
            if st.button("Track an order", icon=":material/local_shipping:", key="support_track_order"):
                st.query_params["page"] = "order-tracking"
                st.rerun()
        with actions[1]:
            st.info("For product and brewing guidance, open the Brew Buddy button.")

        if admin_preview:
            st.info("Customer support requests are available from the signed-in customer storefront.")
            return
        if current_user is None:
            st.info("Sign in to create a support request and view your ticket history.")
            if st.button("Sign in to continue", icon=":material/person:", key="support_sign_in"):
                st.query_params["page"] = "login"
                st.query_params["next"] = "customer-support"
                st.rerun()
            return

        user_id = int(current_user["user_id"])
        phone = get_customer_phone(user_id)
        if phone is None:
            st.info(
                "A registered phone number is needed to securely link your request to your account. "
                "Add one from Account details first."
            )
            if st.button("Open account details", key="support_account_details"):
                _open_account_details("customer-support")
            return

        st.markdown('<div class="db-section-heading">Send a message</div>', unsafe_allow_html=True)
        with st.form("customer_support_request_form", clear_on_submit=True):
            message = st.text_area(
                "How can we help?",
                max_chars=2000,
                placeholder="Tell us what happened. Please do not include payment card details.",
                key="customer_support_message",
            )
            submitted = st.form_submit_button(
                "Send to support",
                icon=":material/send:",
                width="stretch",
                key="customer_support_submit",
            )
        if submitted:
            try:
                ticket = create_customer_support_ticket(user_id, message)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.success(
                    f"Your request is open. Reference: {ticket['ticket_id']}. "
                    "A support teammate can review it in the operations workspace."
                )

        tickets = get_customer_support_tickets(user_id)
        st.markdown('<div class="db-section-heading">Your support requests</div>', unsafe_allow_html=True)
        if not tickets:
            st.markdown(
                '<div class="db-empty-state"><strong>No support requests yet</strong>'
                "When you contact us, your request will appear here.</div>",
                unsafe_allow_html=True,
            )
            return
        for ticket in tickets:
            with st.container(border=True):
                st.markdown(
                    f'<div class="db-order-heading"><strong>{html.escape(ticket["ticket_id"])}</strong>'
                    f'<span class="db-badge {("db-badge-warning" if ticket["status"] == "open" else "db-badge-success")}">'
                    f'{html.escape(ticket["status"].title())}</span></div>'
                    f'<div class="db-order-meta">{html.escape(ticket["created_at"])} · '
                    f'{html.escape(ticket["channel"].title())}</div>',
                    unsafe_allow_html=True,
                )
                st.write(ticket["message"])


def _floating_brew_buddy() -> None:
    st.session_state.setdefault("brew_buddy_storefront_messages", [])
    with st.popover(
        "",
        icon=":material/coffee:",
        help="Open Brew Buddy",
        key="brew_buddy_widget",
    ):
        st.markdown("### Welcome to Brew Buddy.")
        st.markdown("Your personal guide to discovering better coffee.")
        st.caption("Daily Brew assistant · offline mock mode")
        for message in st.session_state["brew_buddy_storefront_messages"][-8:]:
            with st.chat_message(message["role"]):
                st.write(message["content"])
        prompt = st.chat_input("Ask Brew Buddy", key="storefront_chat_input")
        if prompt and prompt.strip():
            clean = prompt.strip()
            st.session_state["brew_buddy_storefront_messages"].append(
                {"role": "user", "content": clean}
            )
            try:
                provider = create_provider(provider_name="mock")
                result = brew_buddy_answer(
                    clean,
                    provider=provider,
                    history=st.session_state["brew_buddy_storefront_messages"][:-1],
                )
                answer = result["answer"]
            except Exception:
                answer = "I couldn't process that question right now. Please contact Daily Brew support."
            st.session_state["brew_buddy_storefront_messages"].append(
                {"role": "assistant", "content": answer, "topic": ""}
            )
            st.rerun()


def render_shop_page(
    current_user: dict[str, Any] | None = None,
    *,
    admin_preview: bool = False,
) -> None:
    """Render the shared storefront in customer mode or inside the admin shell."""
    st.session_state["shop_admin_preview"] = admin_preview
    st.session_state["authenticated_user"] = current_user
    _shop_css(admin_preview=admin_preview)
    st.session_state.setdefault("shop_cart_count", 0)
    st.session_state.setdefault("shop_view", "catalog")
    if admin_preview:
        st.markdown(
            "<div style='margin:0 0 .75rem;padding:.55rem .8rem;border:1px solid #d6b69b;"
            "border-radius:8px;background:#fff9f0;color:#482411;font-weight:700;"
            "letter-spacing:.04em;'>ADMIN PREVIEW — CUSTOMER STOREFRONT</div>",
            unsafe_allow_html=True,
        )
    session_id = _session_id(current_user, admin_preview=admin_preview)
    cart = get_cart(session_id)
    st.session_state["shop_cart_count"] = cart["quantity"]
    _header(cart["quantity"], current_user, admin_preview=admin_preview)

    route_page = str(st.query_params.get("page", "")).lower()
    route_product = str(st.query_params.get("product", "")).lower()
    route_category = str(st.query_params.get("category", "")).lower()

    if route_page == "product" and route_product in {
        "classic", "classic-cold-brew", "hazelnut", "hazelnut-cold-brew",
        "coffee-beans", "instant-coffee"
    }:
        st.session_state["shop_view"] = (
            "hazelnut"
            if route_product in {"hazelnut", "hazelnut-cold-brew"}
            else "classic"
            if route_product in {"classic", "classic-cold-brew"}
            else route_product
        )
        _detail_page(st.session_state["shop_view"])
    elif route_page == "cart":
        st.session_state["shop_view"] = "cart"
        _cart_page()
    elif route_page == "category":
        st.session_state["shop_view"] = "category"
        _category_page(route_category)
    elif route_page == "story":
        st.session_state["shop_view"] = "story"
        _story_page()
    elif route_page == "checkout":
        _checkout_page(current_user, admin_preview=admin_preview)
    elif route_page == "account":
        _account_page(current_user)
    elif route_page == "confirmation":
        order_id = str(st.query_params.get("order", "")).strip()
        if admin_preview:
            st.info("Order confirmations are available only to the customer who placed the order.")
        else:
            _confirmation_page(order_id, current_user)
    elif route_page == "order-tracking":
        if admin_preview:
            st.info("Customer order tracking is not available in the admin storefront preview.")
        else:
            _order_tracking_page(current_user)
    elif route_page == "customer-support":
        _customer_support_page(current_user, admin_preview=admin_preview)
    elif route_page in {"privacy", "terms"}:
        st.markdown("# Privacy policy" if route_page == "privacy" else "# Terms and conditions")
        st.write("This is a demo Daily Brew e-commerce experience. No real payments are processed.")
        if st.button("Back to shop", key=f"{route_page}_back"):
            st.query_params["page"] = "shop"
            st.rerun()
    else:
        st.session_state["shop_view"] = "catalog"
        _hero()
        _offer_banner()
        _catalog()
        _benefits()

    if route_page not in {"checkout", "confirmation"}:
        _footer()
    if route_page not in {"cart", "checkout"}:
        _floating_brew_buddy()
