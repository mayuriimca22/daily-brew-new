from __future__ import annotations

import streamlit as st


PALETTE = {
    "espresso": "#241912",
    "roast": "#3B2A20",
    "cocoa": "#5D4032",
    "clay": "#A96545",
    "copper": "#C7865F",
    "cream": "#F8F5EF",
    "paper": "#FFFEFB",
    "sand": "#E9E0D3",
    "muted": "#81776D",
    "sage": "#637965",
    "danger": "#A34438",
}


def inject_theme_css() -> None:
    st.html(
        """
        <style>
        :root {
            --db-espresso: #241912;
            --db-roast: #3b2a20;
            --db-cocoa: #5d4032;
            --db-clay: #a96545;
            --db-copper: #c7865f;
            --db-cream: #f8f5ef;
            --db-paper: #fffefb;
            --db-sand: #e9e0d3;
            --db-muted: #81776d;
            --db-sage: #637965;
            --db-danger: #a34438;
            --db-radius: 18px;
            --db-shadow: 0 12px 34px rgba(48, 34, 24, 0.07);
        }

        .stApp {
            background: var(--db-cream);
            color: var(--db-espresso);
            font-family: "Inter", "Segoe UI", sans-serif;
        }
        [data-testid="stAppViewContainer"], [data-testid="stMain"] {
            background: var(--db-cream);
        }
        [data-testid="stHeader"] { background: transparent; }
        h1, h2, h3, h4 {
            color: var(--db-espresso);
            letter-spacing: -0.035em;
        }
        h1, h2 { font-family: Georgia, "Times New Roman", serif; }
        p, label, li, [data-testid="stCaptionContainer"] {
            color: var(--db-roast);
        }
        a { color: var(--db-clay); }
        hr { border-color: var(--db-sand); }

        [data-testid="stSidebar"] {
            background: var(--db-paper);
            border-right: 1px solid var(--db-sand);
        }
        [data-testid="stSidebar"] > div:first-child {
            padding-top: 1.25rem;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] label {
            border-radius: 10px;
            padding: 0.28rem 0.45rem;
        }
        [data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
            background: var(--db-cream);
        }

        .db-sidebar-brand {
            display: flex;
            align-items: center;
            gap: 12px;
            padding: 10px 8px 22px;
        }
        .db-brand-mark {
            display: grid;
            width: 42px;
            height: 42px;
            place-items: center;
            border-radius: 14px;
            background: var(--db-roast);
            color: #fff9f0;
            font-size: 19px;
        }
        .db-brand-name {
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 20px;
            font-weight: 700;
            line-height: 1.05;
        }
        .db-brand-caption, .db-eyebrow {
            color: var(--db-muted);
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.13em;
            text-transform: uppercase;
        }
        .db-nav-heading {
            margin: 14px 0 6px;
            color: var(--db-muted);
            font-size: 10px;
            font-weight: 800;
            letter-spacing: 0.14em;
            text-transform: uppercase;
        }
        .db-top-header {
            display: flex;
            align-items: flex-end;
            justify-content: space-between;
            gap: 20px;
            margin: 0 0 24px;
            padding: 4px 0 18px;
            border-bottom: 1px solid var(--db-sand);
        }
        .db-top-header h1 {
            margin: 4px 0 0;
            font-size: clamp(28px, 3.2vw, 40px);
            line-height: 1.08;
        }
        .db-top-header p {
            max-width: 700px;
            margin: 8px 0 0;
            color: var(--db-muted);
            font-size: 14px;
        }
        .db-header-chip {
            padding: 8px 12px;
            border: 1px solid var(--db-sand);
            border-radius: 999px;
            background: var(--db-paper);
            color: var(--db-cocoa);
            font-size: 12px;
            font-weight: 700;
            white-space: nowrap;
        }
        .db-section-heading {
            margin: 22px 0 12px;
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 22px;
            font-weight: 700;
            letter-spacing: -0.025em;
        }
        .db-section-note {
            margin: -5px 0 14px;
            color: var(--db-muted);
            font-size: 13px;
        }

        .db-kpi-card, .db-panel, .db-order-card, .db-ticket-card {
            height: 100%;
            padding: 18px 20px;
            border: 1px solid var(--db-sand);
            border-radius: var(--db-radius);
            background: var(--db-paper);
            box-shadow: var(--db-shadow);
        }
        .db-kpi-heading {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
        }
        .db-kpi-warning { border-left: 3px solid #C7865F; }
        .db-kpi-danger { border-left: 3px solid #A34438; }
        .db-kpi-success { border-left: 3px solid #637965; }
        .db-kpi-label {
            color: var(--db-muted);
            font-size: 12px;
            font-weight: 700;
            letter-spacing: 0.04em;
        }
        .db-kpi-value {
            margin-top: 9px;
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: clamp(25px, 2.4vw, 34px);
            font-weight: 700;
            line-height: 1.05;
        }
        .db-kpi-hint {
            margin-top: 8px;
            color: var(--db-muted);
            font-size: 12px;
            line-height: 1.45;
        }
        .db-panel-title {
            margin: 0 0 4px;
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 19px;
            font-weight: 700;
        }
        .db-panel-note {
            margin: 0 0 14px;
            color: var(--db-muted);
            font-size: 12px;
        }
        .db-badge {
            display: inline-flex;
            align-items: center;
            min-height: 25px;
            padding: 4px 9px;
            border-radius: 999px;
            background: #f0e9df;
            color: var(--db-cocoa);
            font-size: 11px;
            font-weight: 750;
            white-space: nowrap;
        }
        .db-badge-success { background: #e5eee4; color: #395c3e; }
        .db-badge-warning { background: #fff0d6; color: #7a5415; }
        .db-badge-danger { background: #f8e6e2; color: #8d3028; }
        .db-badge-info { background: #e6edf2; color: #34566d; }

        .db-table-wrap {
            overflow-x: auto;
            border: 1px solid var(--db-sand);
            border-radius: 14px;
            background: var(--db-paper);
        }
        .db-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }
        .db-table th {
            padding: 12px 14px;
            background: #f4efe7;
            color: var(--db-cocoa);
            font-size: 10px;
            font-weight: 800;
            letter-spacing: 0.1em;
            text-align: left;
            text-transform: uppercase;
            white-space: nowrap;
        }
        .db-table td {
            padding: 12px 14px;
            border-top: 1px solid #eee8df;
            color: var(--db-roast);
            vertical-align: middle;
        }
        .db-table tr:hover td { background: #fcfaf6; }
        .db-empty-state {
            padding: 22px;
            border: 1px dashed #d8caba;
            border-radius: 14px;
            background: var(--db-paper);
            color: var(--db-muted);
            text-align: center;
        }
        .db-empty-state strong {
            display: block;
            margin-bottom: 5px;
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 18px;
        }

        .db-store-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 16px;
            margin-bottom: 16px;
            padding: 14px 0 18px;
            border-bottom: 1px solid var(--db-sand);
        }
        .st-key-store_header {
            box-sizing: border-box;
            position: relative;
            z-index: 3;
            min-height: 76px;
            margin-bottom: 20px;
            padding: 10px clamp(16px, 5vw, 76px) 15px;
            border: 0;
            border-bottom: 1px solid var(--db-sand);
            background: var(--db-paper) !important;
            box-shadow: none !important;
        }
        .st-key-store_header [data-testid="stMarkdownContainer"] p,
        .st-key-store_header [data-testid="stMarkdownContainer"] span {
            color: inherit !important;
        }
        .st-key-store_header .db-store-logo {
            color: var(--db-espresso) !important;
        }
        .st-key-store_header .db-store-logo span {
            color: var(--db-clay) !important;
        }
        .st-key-store_header .db-store-tagline {
            color: var(--db-muted) !important;
            font-size: 9px;
            letter-spacing: 0.08em;
            white-space: nowrap;
        }
        .st-key-store_header .stButton > button {
            border-color: var(--db-sand);
            background: var(--db-paper);
            color: var(--db-roast);
        }
        .st-key-store_header .stButton > button:hover {
            border-color: var(--db-clay);
            background: #f4ede3;
            color: var(--db-espresso);
        }
        .st-key-store_header .st-key-store_sign_in button {
            min-width: 92px;
            white-space: nowrap;
        }
        .st-key-store_header .st-key-store_navigation [role="radiogroup"] button[role="radio"] {
            border: 0 !important;
            border-bottom: 1px solid transparent !important;
            color: var(--db-roast) !important;
        }
        .st-key-store_header .st-key-store_navigation [role="radiogroup"] button[role="radio"] * {
            color: inherit !important;
        }
        .st-key-store_header .st-key-store_navigation [role="radiogroup"] button[role="radio"]:hover,
        .st-key-store_header .st-key-store_navigation [role="radiogroup"] button[role="radio"][aria-checked="true"] {
            border-bottom-color: var(--db-clay) !important;
            color: var(--db-clay) !important;
        }
        .st-key-store_header .db-cart-badge {
            border-color: var(--db-paper);
            background: var(--db-clay);
            color: #fff;
        }
        .db-store-logo {
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 24px;
            font-weight: 700;
            letter-spacing: -0.04em;
        }
        .db-store-logo span { color: var(--db-clay); }
        .db-store-tagline {
            margin-top: 2px;
            color: var(--db-muted);
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 0.14em;
            text-transform: uppercase;
        }
        .db-hero-link {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            margin-top: 12px;
            color: var(--db-clay);
            font-size: 13px;
            font-weight: 800;
            text-decoration: none;
        }
        .db-hero-link:hover { color: var(--db-espresso); }
        .db-hero-copy {
            position: relative;
            inset: auto;
            width: auto;
            transform: none !important;
            padding: clamp(22px, 4vw, 52px);
            border-radius: var(--db-radius);
            background: #efe7db;
        }
        .db-hero-copy h1 { color: var(--db-espresso) !important; }
        .db-hero-copy h1 {
            max-width: 580px;
            margin: 10px 0 14px;
            font-size: clamp(35px, 5vw, 62px);
            line-height: 0.99;
        }
        .db-hero-copy p {
            max-width: 475px;
            color: #5f5146;
            font-size: 16px;
            line-height: 1.7;
        }
        .db-hero-image {
            overflow: hidden;
            min-height: 380px;
            border-radius: var(--db-radius);
            background: var(--db-sand);
        }
        .db-hero-image img {
            width: 100%;
            height: 100%;
            min-height: 380px;
            object-fit: cover;
        }
        .st-key-store_hero_image img {
            width: 100%;
            height: 100%;
            min-height: 360px;
            border-radius: var(--db-radius);
            object-fit: cover;
        }
        [class*="st-key-catalog_card_"] img {
            width: 100%;
            height: 220px;
            aspect-ratio: 4 / 3;
            border-radius: 14px;
            object-fit: cover;
        }
        .db-promo-band {
            padding: 15px 20px;
            border-radius: 14px;
            background: var(--db-roast);
            color: #fff9f0;
            text-align: center;
        }
        .db-promo-band strong {
            color: #fff9f0;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 18px;
        }
        .db-promo-band span { color: #e4d3c1; font-size: 13px; }
        .db-collection-title {
            margin: 0;
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: clamp(27px, 3vw, 36px);
            letter-spacing: -0.04em;
        }
        .db-collection-copy {
            margin: 6px 0 18px;
            color: var(--db-muted);
            font-size: 14px;
        }
        .db-product-visual {
            overflow: hidden;
            border-radius: 16px;
            background: #efe8de;
        }
        .db-product-visual img {
            width: 100%;
            height: auto;
            max-height: 520px;
            object-fit: cover;
        }
        .db-product-title {
            margin: 4px 0 8px;
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: clamp(27px, 3vw, 38px);
            line-height: 1.08;
        }
        .db-product-price {
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 25px;
            font-weight: 700;
        }
        .db-product-subtitle {
            color: var(--db-muted);
            font-size: 13px;
        }
        .db-benefit-list {
            margin: 16px 0;
            padding: 0;
            list-style: none;
        }
        .db-benefit-list li {
            padding: 9px 0;
            border-bottom: 1px solid var(--db-sand);
            color: var(--db-roast);
            font-size: 14px;
        }
        .db-benefit-list li::before {
            content: "•";
            margin-right: 10px;
            color: var(--db-clay);
            font-weight: 900;
        }
        .db-story-block {
            padding: 22px 24px;
            border: 1px solid var(--db-sand);
            border-radius: var(--db-radius);
            background: var(--db-paper);
        }
        .db-story-block h3 {
            margin: 0 0 8px;
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 22px;
        }
        .db-story-block p {
            margin: 0;
            color: var(--db-muted);
            font-size: 14px;
            line-height: 1.65;
        }
        .db-benefits-bar {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 12px;
            margin: 22px 0;
        }
        .db-benefit {
            padding: 16px 18px;
            border: 1px solid var(--db-sand);
            border-radius: 14px;
            background: var(--db-paper);
            color: var(--db-roast);
            font-size: 13px;
            font-weight: 700;
        }
        .db-footer {
            display: grid;
            grid-template-columns: 1.5fr repeat(3, 1fr);
            gap: 22px;
            margin-top: 38px;
            padding: 28px 0 12px;
            border-top: 1px solid var(--db-sand);
        }
        .db-footer h3 {
            margin: 0 0 10px;
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 17px;
        }
        .db-footer a {
            display: block;
            margin: 6px 0;
            color: var(--db-muted);
            font-size: 12px;
            text-decoration: none;
        }
        .db-footer a:hover { color: var(--db-clay); }
        .st-key-product_detail_gallery img {
            width: 100%;
            max-height: 620px;
            border-radius: var(--db-radius);
            object-fit: cover;
        }
        .db-order-card, .db-ticket-card { margin-bottom: 12px; }
        .db-order-heading {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 12px;
        }
        .db-order-heading strong {
            color: var(--db-espresso);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 17px;
        }
        .db-order-meta {
            margin-top: 8px;
            color: var(--db-muted);
            font-size: 12px;
            line-height: 1.6;
        }
        .db-chat-bubble {
            max-width: 82%;
            margin: 8px 0;
            padding: 12px 15px;
            border-radius: 16px;
            background: var(--db-paper);
            color: var(--db-roast);
            box-shadow: 0 4px 16px rgba(48, 34, 24, 0.05);
            line-height: 1.55;
        }
        .db-chat-bubble-user {
            margin-left: auto;
            background: #e8dccb;
        }
        .db-login-card {
            padding: clamp(20px, 4vw, 34px);
            border: 1px solid var(--db-sand);
            border-radius: var(--db-radius);
            background: var(--db-paper);
            box-shadow: var(--db-shadow);
        }

        .stButton > button, .stFormSubmitButton > button {
            min-height: 42px;
            border: 1px solid var(--db-roast);
            border-radius: 999px;
            background: var(--db-roast);
            color: #fff9f0;
            font-weight: 700;
            transition: background-color 140ms ease, transform 140ms ease;
        }
        .stButton > button:hover, .stFormSubmitButton > button:hover {
            border-color: var(--db-clay);
            background: var(--db-clay);
            color: #fff;
            transform: translateY(-1px);
        }
        .stButton > button:focus-visible, .stFormSubmitButton > button:focus-visible {
            outline: 3px solid #d5a78b;
            outline-offset: 2px;
        }
        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stNumberInput"] input {
            border-color: #d9cdbd;
            border-radius: 12px;
            background: var(--db-paper);
        }
        [data-testid="stTextInput"] input:focus,
        [data-testid="stTextArea"] textarea:focus {
            border-color: var(--db-clay);
            box-shadow: 0 0 0 2px rgba(169, 101, 69, 0.16);
        }
        [data-testid="stMetric"] {
            padding: 12px 14px;
            border: 1px solid var(--db-sand);
            border-radius: 14px;
            background: var(--db-paper);
        }
        [data-testid="stMetricLabel"] { color: var(--db-muted); }
        [data-testid="stMetricValue"] { color: var(--db-espresso); }
        [data-testid="stDataFrame"] { border-radius: 14px; }

        @media (max-width: 760px) {
            .db-top-header { align-items: flex-start; flex-direction: column; gap: 10px; }
            .db-header-chip { white-space: normal; }
            .db-store-header { align-items: flex-start; }
            .st-key-store_header {
                min-height: auto;
                margin-bottom: 14px;
                padding: 8px 14px 12px;
            }
            .st-key-store_header .db-store-tagline { display: none; }
            .db-hero-image, .db-hero-image img { min-height: 250px; }
            .db-chat-bubble { max-width: 94%; }
            .db-benefits-bar { grid-template-columns: 1fr; }
            .db-footer { grid-template-columns: 1fr 1fr; }
            .st-key-store_hero_image img { min-height: 250px; }
        }
        @media (max-width: 430px) {
            .db-sidebar-brand { padding-bottom: 14px; }
            .db-store-logo { font-size: 21px; }
            .db-kpi-card, .db-panel { padding: 15px; }
            .db-table th, .db-table td { padding: 10px; }
        }
        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after {
                scroll-behavior: auto !important;
                transition-duration: 0.01ms !important;
                animation-duration: 0.01ms !important;
            }
        }
        </style>
        """
    )


def inject_admin_button_css(*, include_workspace_buttons: bool = True) -> None:
    workspace_rules = ""
    if include_workspace_buttons:
        workspace_rules = """
        .st-key-admin_workspace .stButton > button,
        .st-key-admin_workspace .stButton > button *,
        .st-key-admin_workspace .stFormSubmitButton > button,
        .st-key-admin_workspace .stFormSubmitButton > button * {
            color: #fff !important;
        }
        """
    st.html(
        f"""
        <style>
        [data-testid="stSidebar"] .stButton > button,
        [data-testid="stSidebar"] .stButton > button * {{
            color: #fff !important;
        }}
        {workspace_rules}
        </style>
        """
    )
