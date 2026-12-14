# Daily Brew – Product Store, Brew Buddy AI, and Support Operations

## Integrated commerce architecture

Daily Brew uses one SQLite primary database for storefront carts, customers, addresses, products, orders, order items, tickets, and support searches.

- Storefront products are synchronized from `data/products/*.json` into `ecommerce_products`.
- Carts and quantities persist in SQLite using a session identifier in the URL.
- Checkout validates Indian mobile and pincode values, validates stock, calculates totals on the server, and creates a database transaction.
- Successful orders create the existing `orders` record used by Part C, plus detailed `ecommerce_order_items`.
- Demo payment is simulation-only; no real payment or external API is called.
- Brew Buddy continues to use the local mock provider and existing knowledge base.

## Unified customer and admin experience

The application has one Streamlit entry point and two role-specific layouts:

- **Customer**: full-width storefront, account profile, isolated account cart, checkout, customer-only order tracking, customer support requests and ticket history, and Brew Buddy.
- **Admin**: persistent operations sidebar, dashboard and support queues, Brew Buddy AI, Orders & Tickets, and **Shop Preview**. The preview uses the same storefront and product service inside the admin layout; it does not remove the sidebar or permit checkout.
- Both roles share the same SQLite database. Customer order history and confirmations are scoped to the signed-in account. Customers can create and view tickets linked to their registered phone; ticket queues and operational details remain in the admin workspace.

Local interview demo credentials:

| Role | Email | Password |
| --- | --- | --- |
| Customer | `customer@dailybrew.demo` | `Customer@123` |
| Admin | `admin@dailybrew.demo` | `Admin@123` |

Passwords are stored as salted PBKDF2 hashes. These static demo accounts are inserted idempotently and are disabled when `DAILY_BREW_ENV=production`. Authentication is held in the Streamlit session and ends when the user logs out or the session is discarded. Do not use the demo credentials as production accounts.

To open admin workspace from the customer storefront, select **Sign in** and use the admin demo account. **Shop Preview** in the admin sidebar displays the customer storefront while keeping admin navigation available.

## Database initialization

```powershell
.\.venv\Scripts\python.exe -m database.seed
```

## Integrated test commands

```powershell
.\.venv\Scripts\python.exe -m compileall -q chatbot database order_support ui services tests app.py
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m chatbot.evaluation --provider mock
```

## Part A – Daily Brew storefront

The **Shop** navigation page provides a premium, JSON-driven product experience for:

- Velvet Noir Cold Brew, `200 ml bottle`, ₹299
- Monsoon Reserve Coffee Beans, `250 g pack`, ₹499
- Sunrise Roast Instant Coffee, `50 g jar`, ₹349
- Daily Brew Hazelnut Cold Brew, `200 ml x 6 pack`

Product content comes from `data/products/*.json`; promotional date logic comes from `data/offer-config.json`. The storefront includes a responsive gallery, quantity selector, cart count, pincode validation, benefits, ingredients, serving suggestions, FAQs, and clearly marked demo reviews.
The existing product IDs and slugs are unchanged. Product synchronization applies the catalog prices to cart calculations and future checkouts; historical order records and their recorded totals are not rewritten.

Featured product photography is stored locally in `static/images/`:

- `velvet-noir.jpg`: “Cold Brew Coffee | Bottled” by [media.digest](https://www.flickr.com/photos/21712103@N06/12787268155), [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/); the bottle label is modified for the Daily Brew demo.
- `monsoon-reserve.jpg`: “Coffee Beans, Glass, Jar” by [John Beans](https://www.flickr.com/photos/147592390@N06/47698954802), [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/); the source title credits myfriendscoffee.com.
- `sunrise-roast.jpg`: “Front - Nescafe Noir - 2yo instant coffee” by [avlxyz](https://www.flickr.com/photos/10559879@N00/4605291784), [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/). The product label is modified for the Daily Brew demo; the derivative is shared under the same license.

Set `DAILY_BREW_DB_PATH` to an isolated SQLite file when running the app for safe local UI validation. An explicit database path passed to a repository or service call takes precedence.

Safe live-store release checklist:

1. Deploy from a preview branch and run the full pytest suite.
2. Verify desktop and 375 px mobile layouts against the approved product reference.
3. Confirm final product images, prices, offer dates, ingredient copy, and review labeling.
4. Roll out with a staged percentage, monitor browser console and server logs, then promote.
5. Keep the previous deployment available and roll back immediately if pricing or checkout behavior regresses.

---

# Daily Brew – Brew Buddy AI (Phase 1)

## 1. Project Overview
**Brew Buddy** is the Phase 1 AI customer support assistant for **Daily Brew**, a fictional D2C coffee brand selling Cold Brew Coffee, Coffee Beans, and Instant Coffee.
This phase delivers a modular, cost-efficient, safety-guarded Python chatbot system ready for Phase 2 integration with the Order Tracking Support Tool.

## 2. Business Problem
Customer support teams for D2C food & beverage brands face repetitive queries about brewing ratios, shelf life, caffeine content, offers, and delivery timelines, alongside sensitive medical questions and frustrated customers. Sending an entire company knowledge base to an LLM on every message wastes tokens, increases cost/latency, and adds context noise.

## Brew Buddy Streamlit Integration
Brew Buddy is available as a dedicated **Brew Buddy AI** navigation page. It preserves per-session chat history in Streamlit session state and provides clear and new-conversation actions. The mock provider remains available for offline use; Gemini can be enabled with a local `GEMINI_API_KEY`.

## 3. Solution
Brew Buddy implements and compares two architectures over a curated JSON knowledge base (`kb/knowledge_base.json`):
- **Baseline (`chatbot/baseline.py`)**: Sends all 18 KB entries in every LLM prompt (`load_kb()`, `SYSTEM_PROMPT`, `call_llm()`, `answer()`).
- **Optimized (`chatbot/optimized.py`)**:
  - Uses keyword + Hinglish synonym retrieval (`chatbot/retrieval.py`) with a calibrated relevance threshold (`min_score=1.5`) to inject only the top 2–3 relevant entries.
  - Enforces a `health-safety` guardrail so medical queries always include `kb-003`.
  - Uses a zero-token fast path for live order-status queries (asking for the order number and handing over to support without claiming live tracking).
  - Returns a zero-token safe fallback when no KB entry meets the relevance threshold (off-topic or out-of-scope questions).

## 4. Technology Stack
- Python 3.11+ (verified on Python 3.12.3)
- `google-genai` + `python-dotenv` for Google Gemini API access
- Google Gemini API free tier (`gemini-3.1-flash-lite`)
- OpenRouter `:free` models (optional backup, strictly rejects non-`:free` models)
- `MockLLMProvider` for offline development and unit testing
- `pytest` for automated testing

## 5. Architecture
```text
Customer Question
   │
   ▼
[Empty / Order-Status Fast-Path?] ──Yes──▶ Fixed Handover / Prompt (0 LLM tokens)
   │ No
   ▼
[Keyword + Hinglish Retriever] ──No match (< threshold)──▶ Safe Fallback (0 LLM tokens)
   │ Top 2–3 entries (+ health-safety guardrail if medical)
   ▼
[LLM Provider Abstraction] ──▶ Gemini (free tier) / OpenRouter (:free) / Mock
```

## 6. Installation
```powershell
py -3.12 -m pip install -r requirements.txt
```

## 7. Free API Configuration
1. Copy `.env.example` to `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Generate your own free API key:
   1. Open Google AI Studio (`https://aistudio.google.com/`).
   2. Generate an API key using your Google account.
   3. Copy the key.
   4. Paste it into `.env` as `GEMINI_API_KEY=<your-key>` (never commit `.env` or share the key).
3. Verify `.env` settings:
   ```env
   LLM_PROVIDER=gemini
   LLM_MODEL=gemini-3.1-flash-lite
   GEMINI_API_KEY=
   ```

`gemini-3.1-flash-lite` is currently listed by Google as a stable model with free-tier input and output tokens. Gemini uses the official `google-genai` SDK. OpenRouter continues to use `LLM_API_KEY` and requires an explicitly `:free` model.

> **Spending Guardrail:** No paid-model fallback is used. If Gemini returns HTTP 404 or 429, `GeminiProvider` raises `ModelUnavailableError` and stops.

## 8. Execution Instructions
Run offline mock evaluation (no API key required):
```powershell
py -3.12 -m chatbot.evaluation --provider mock
```
Run automated tests:
```powershell
py -3.12 -m pytest -v
```
Run live evaluation once `.env` has a valid free-tier `GEMINI_API_KEY`:
```powershell
py -3.12 -m chatbot.evaluation --provider gemini --limit 15
```

## 9. Evaluation Process
`eval/questions.txt` contains the original 15 evaluation questions followed by 5 supplemental cases. By default, both `baseline` and `optimized` run all questions; use `--limit 15` to compare the original assignment set. The questions cover brewing, storage, beans, caffeine, products, offers, shipping, order status, safety, Hinglish, and out-of-scope requests. Expected answer criteria are documented in `eval/expected.md`.

## 10. Baseline vs. Optimized Comparison
> **Measurement Disclaimer:** No API key is configured yet. The numbers below are **mock provider measurements (`mock-brew-buddy-v1`) with character-estimated tokens**, NOT live Gemini/OpenRouter API measurements.

| Metric | Baseline (`mock`) | Optimized (`mock`) | Difference |
| --- | --- | --- | --- |
| Provider / Model | `mock` / `mock-brew-buddy-v1` | `mock` / `mock-brew-buddy-v1` | Same |
| Measurement Status | `mock_provider_measurement_not_live_api` | `mock_provider_measurement_not_live_api` | Offline mock |
| LLM Calls Made | 15 / 15 | 11 / 15 | -4 calls (-26.7%) |
| Average Input Tokens (est.) | 1,796.73 | 420.40 | **-76.60%** |
| Average Output Tokens (est.) | 51.00 | 32.47 | -36.33% |
| Average Latency (mock) | 0.22 ms | 0.93 ms | Local regex retrieval overhead (<1 ms) |
| Payable Cost / 1,000 Qs (INR) | ₹0.00 (mock) | ₹0.00 (mock) | ₹0 spent |
| Good Answers (vs `expected.md`) | Pending live API run (15/15 in mock) | Pending live API run (15/15 in mock) | Manual live grading required |

## 11. Cost Formula
```text
Input cost  = (Input tokens  × Input price per 1M tokens)  / 1,000,000
Output cost = (Output tokens × Output price per 1M tokens) / 1,000,000
Total cost  = Input cost + Output cost
Cost per 1,000 questions = Average cost per question × 1,000
```
When using a verified free-tier model, actual payable API cost is **₹0**, while token consumption is tracked separately to monitor quota efficiency.

## 12. Actual Results
- **Mock evaluation saved**: `results/results_baseline.json` and `results/results_optimized.json`.
- **Unit tests**: `23 passed, 1 skipped` (`test_live_api_integration_optional` skipped until `RUN_LIVE_API_TESTS=1` and `LLM_API_KEY` are provided).
- **Live API results**: **Not yet executed** (no API key configured yet per user instruction).

## 13. Limitations
- Live Gemini / OpenRouter model availability, free-tier rate limits, actual latency, and provider-reported token counts have not been verified against a live API key yet.
- Keyword + Hinglish synonym retrieval may miss unseen slang or heavy spelling typos compared to semantic embeddings.
- Order status queries cannot look up real shipments until Phase 2 integrates the Order Tracking Support Tool.

## 14. Future Improvements (Phase 2+)
- Configure free-tier Gemini (`gemini-3.1-flash-lite`) or OpenRouter `:free` backup and record live API metrics in `results/`.
- Connect Phase 2 Order Tracking Support Tool for authenticated order lookup.
- Expand Hinglish synonym coverage based on real customer chat logs.


---

# Phase 2 – Where Is My Order? Support Tool

## 1. Business Problem
Daily Brew's support team receives high-volume repetitive customer inquiries (*"Where is my order?"*, *"Has it shipped?"*, *"Why is it delayed?"*, *"Marked delivered but not received"*, *"I want a refund"*). Manually searching order sheets and drafting replies slows down resolution and risks inconsistent tracking details or missed follow-ups on delayed packages and repeat-complaint customers.

## 2. Features Implemented
1. **Order Search (`order_support/search.py`)**:
   - Search by 10-digit **Phone Number**, **Order ID**, or **AWB Number** (or auto-detect), case-insensitive and whitespace-trimmed.
   - Displays all matching orders sorted **newest first** with all 10 required fields (`Order ID`, `Customer Name`, `Phone`, `Order Date`, `Status`, `Courier`, `AWB`, `Pincode`, `Items`, `Total`).
2. **Open Tickets & Suggested Replies (`order_support/ticket_manager.py`, `order_support/reply_generator.py`)**:
   - Lists all `open` tickets paired with the customer's latest order (by `created_at`, with deterministic tie-breaker).
   - Generates status-specific draft replies (`packed`, `shipped`, `delivered`, `returned`, plus safe fallbacks when courier/AWB or order records are missing).
   - Support agents can edit drafts per ticket (edits persist when switching between tickets) and copy the final text via the built-in copy block. **No messages are automatically sent.**
3. **Delayed Shipment Flag (`order_support/flags.py`)**:
   - Flags `shipped` orders that have been in transit for **more than 7 days** (`days_since_shipment > 7`; orders exactly 7 days old are not flagged).
   - Uses `shipped_at` when available and falls back to `created_at` when `shipped_at` is blank (e.g., original assignment sample `DB10231`).
4. **Multiple Open Tickets Flag (`order_support/flags.py`)**:
   - Groups `open` tickets by normalized phone number (ignoring `closed` tickets) and highlights unique customers with **2 or more open tickets**.
5. **Internal Support Dashboard (`app.py`)**:
   - Dynamic overview metrics (`Total Orders`, `Total Open Tickets`, `Delayed Shipments`, `Customers w/ Multiple Open Tickets`) computed directly from the CSVs.

## 3. Technology Used
- **Python 3.12** (compatible with 3.10+)
- **Streamlit** (`app.py`) for the internal web dashboard
- **CSV storage** (`data/orders.csv`, `data/tickets.csv`) with defensive validation (`order_support/data_loader.py`)
- **Pytest** (`tests/test_order_support.py`)

## 4. Project Structure (Phase 1 + Phase 2)
```text
Daily Brew/
├── chatbot/                  # Phase 1 – Brew Buddy AI
├── kb/                       # Phase 1 – Knowledge Base
├── eval/                     # Phase 1 – Evaluation questions & expected criteria
├── results/                  # Phase 1 – Evaluation JSON outputs
├── data/
│   ├── orders.csv            # 4 original assignment orders + 996 synthetic orders (1,000 total)
│   └── tickets.csv           # 2 original assignment tickets + 118 synthetic tickets (120 total)
├── order_support/
│   ├── __init__.py
│   ├── generate_data.py      # Deterministic synthetic dataset generator (seed=42)
│   ├── data_loader.py        # CSV loading, phone/date normalization, validation warnings
│   ├── search.py             # Phone / Order ID / AWB search & latest-order lookup
│   ├── reply_generator.py    # Status-based suggested reply templates
│   ├── ticket_manager.py     # Open ticket filtering & enrichment
│   └── flags.py              # Delayed shipment (>7d) & multiple open ticket detection
├── tests/
│   ├── test_chatbot.py       # Phase 1
│   ├── test_retrieval.py     # Phase 1
│   ├── test_safety.py        # Phase 1
│   └── test_order_support.py # Phase 2 (unit + Streamlit AppTest)
├── app.py                    # Phase 2 – Internal Support Dashboard
├── requirements.txt
├── README.md
├── AGENTS.md
└── AI_NOTES.md
```

## 5. Dataset Details
- **`data/orders.csv`** (**1,000 rows**, 1,000 unique `order_id` values):
  - Rows 1–4 (`DB10231`–`DB10234`) are the **original assignment sample orders**, preserved verbatim with blank `shipped_at`.
  - Rows 5–1000 (`DB10235`–`DB11230`) are **synthetic sample records** generated with realistic Indian names, 10-digit phone numbers, pincodes, Daily Brew catalog items, INR totals, couriers (`Delhivery`, `BlueDart`, `DTDC`), and AWBs.
- **`data/tickets.csv`** (**120 rows**, 120 unique `ticket_id` values):
  - Rows 1–2 (`T501`–`T502`) are the **original assignment sample tickets**, preserved verbatim.
  - Rows 3–120 (`T503`–`T620`) are **synthetic sample tickets** mapped to existing synthetic customers across `whatsapp` and `email`, mixing `open` and `closed` tickets and including customers with 2–3 open tickets.

## 6. How Synthetic Data Was Generated
Run the deterministic generator script (already pre-generated in `data/`):
```powershell
py -3.12 -m order_support.generate_data
```

## 7. How to Install Dependencies
```powershell
py -3.12 -m pip install -r requirements.txt
```

## 8. How to Run the Phase 2 Application
```powershell
py -3.12 -m streamlit run app.py --server.port=8502
```
Then open `http://localhost:8502`.

## 9. How to Run Tests (Phase 1 + Phase 2)
```powershell
py -3.12 -m pytest -v
```

## 10. Five-Minute Demonstration Walkthrough
1. **Dashboard Overview**: Point out the 4 live metrics at the top (`Total Orders`, `Total Open Tickets`, `Delayed Shipments`, `Customers w/ Multiple Open Tickets`).
2. **Order Search**: In **1. Order Search**, search `9876500011` (Asha R) to show both orders sorted newest first (`DB10233` packed, then `DB10231` shipped). Try an Order ID (`DB10232`), AWB (`DL883355`), and an unknown value (`9999999999`).
3. **Open Tickets & Suggested Replies**: In **2. Open Tickets & Replies**, select `T501` (`9876500011` → `packed`) and `T502` (`9876500033` → `returned`), edit a draft reply, switch tickets and switch back to confirm the edit persists, and use the copy icon on **Copy Final Reply**.
4. **Delayed Shipments**: Open **3. Delayed Shipments** to review `shipped` orders older than 7 days (including `DB10231` using `created_at_fallback`).
5. **Multiple Open Tickets**: Open **4. Multiple Open Tickets** to see flagged repeat-contact customers sorted by open ticket count.

## 11. Known Limitations
- Draft replies are copied manually by the support agent; WhatsApp/Email sending and ticket-status updates are intentionally out of scope for Phase 2.
- CSV files are read into memory on page load, which is instantaneous at ~1,000 rows but not suited for high-concurrency multi-user writes or large-scale tables.
- Original sample order `DB10231` lacks a separate `shipped_at` timestamp, so its shipment age falls back to `created_at`.

## 12. Scalability Answer: 1 Lakh (100,000) Orders
> *"If we had 1 lakh orders, would your search still be fast? Which data structure or database index would you use, and why?"*

- **Would CSV still be fast?** Not ideal. With CSV storage, every search parses and linearly scans all 100,000 rows ($O(N)$ per request), increasing memory churn and response latency—especially under concurrent support agents. While acceptable for ~1,000 rows, scanning 1 lakh rows repeatedly degrades interactive UX.
- **Recommended Upgrade (SQLite + B-Tree Indexes):** Move `orders` and `tickets` into **SQLite** (built into Python's standard library, zero external infrastructure) and create **B-Tree indexes** on the three search keys plus filtering/sorting columns:
  - `CREATE INDEX idx_orders_order_id ON orders(order_id);`
  - `CREATE INDEX idx_orders_customer_phone ON orders(customer_phone, created_at DESC);`
  - `CREATE INDEX idx_orders_awb ON orders(awb);`
  - `CREATE INDEX idx_orders_status_shipped ON orders(status, shipped_at);`
  - `CREATE INDEX idx_tickets_status_phone ON tickets(status, customer_phone);`
- **Why this works:** B-Tree indexes reduce point and customer-history lookups from $O(N)$ full-table scans to $O(\log N)$ index seeks, and SQLite performs `WHERE` filtering and `ORDER BY created_at DESC` sorting directly in the database engine without loading 1 lakh rows into Python memory.


---

# Phase 2 Upgrade – SQLite Database & SaaS UI/UX Redesign

## Database Architecture
- **Database Engine**: **SQLite** (`sqlite3`, built into Python—zero separate DB server, free, local, and supports parameterized SQL + B-Tree indexes).
- **Database File Location**: `data/daily_brew_2.db`
- **Source CSV Retention**: `data/orders.csv` (1,000 rows) and `data/tickets.csv` (120 rows) are retained strictly as import/source files. The live Streamlit dashboard (`app.py`) reads exclusively from `data/daily_brew_2.db` via `database/repository.py` and **never** reads CSV files directly.

### Tables & Indexes
- **`orders` table** (`order_id` PK `COLLATE NOCASE`, `customer_phone`, `customer_name`, `created_at`, `status` CHECK `('packed','shipped','delivered','returned')`, `courier`, `awb` `COLLATE NOCASE`, `pincode`, `items`, `total` CHECK `(total >= 0)`, `shipped_at`).
- **`tickets` table** (`ticket_id` PK `COLLATE NOCASE`, `customer_phone`, `created_at`, `channel`, `message`, `status` CHECK `('open','closed')`).
- **Indexes Created**:
  - `idx_orders_order_id` on `orders(order_id COLLATE NOCASE)`
  - `idx_orders_customer_phone` on `orders(customer_phone, created_at DESC, order_id DESC)`
  - `idx_orders_awb` on `orders(awb COLLATE NOCASE)`
  - `idx_orders_status` on `orders(status)`
  - `idx_orders_created_at` on `orders(created_at DESC)`
  - `idx_tickets_ticket_id` on `tickets(ticket_id COLLATE NOCASE)`
  - `idx_tickets_customer_phone` on `tickets(customer_phone)`
  - `idx_tickets_status` on `tickets(status, customer_phone)`

### CSV Migration & Idempotent Seeding
- `py -3.12 -m database.seed` initializes the schema and imports `data/orders.csv` and `data/tickets.csv` using `INSERT OR IGNORE` inside an explicit transaction. Running it repeatedly inserts `0` duplicates and preserves existing database records.
- Passing `--reset` creates a timestamped backup under `data/backups/` before clearing and re-importing.

## Application Setup & Editor Interpreter Fix (Windows)
> **Fixing `Cannot find module 'streamlit'` in the Editor:** Default `python` on PATH points to Python 3.10 (without `streamlit`), while `py -3.12` (`C:\Users\Mayuri\anaconda3\python.exe`) has `streamlit 1.52.2` and `pytest` installed. `.vscode/settings.json` sets `"python.defaultInterpreterPath"` to `C:\Users\Mayuri\anaconda3\python.exe`. In VS Code/Cursor, you can also press `Ctrl+Shift+P` → **Python: Select Interpreter** → choose `Python 3.12.3 (anaconda3)`.

```powershell
cd "C:\Users\Mayuri\OneDrive\Desktop\Daily Brew 2"

py -3.12 -m pip install -r requirements.txt

py -3.12 -m database.seed

py -3.12 -m streamlit run app.py --server.port=8502
```

## Testing & Verification Commands
```powershell
# Full Phase 1 + Phase 2 + SQLite + UI test suite
py -3.12 -m pytest -v

# Phase 1 mock evaluation regression
py -3.12 -m chatbot.evaluation --provider mock
```

## Additional Known Limitations (SQLite + SaaS UI)
- The `Support Agent` header badge is a UI role placeholder; user login/authentication is not implemented.
- Order status updates, ticket closing, and automated WhatsApp/email dispatch are outside Phase 2 scope (reply drafts are copied manually).
- Live browser screenshot capture via Chrome DevTools requires Chrome remote debugging (`chrome://inspect/#remote-debugging`) to be enabled locally.


---

## Project Virtual Environment (`.venv`) & Troubleshooting Guide

### Recommended `.venv` Setup (Python 3.12)
```powershell
cd "C:\Users\Mayuri\OneDrive\Desktop\Daily Brew 2"

py -3.12 -m venv .venv

.\.venv\Scripts\python.exe -m pip install -r requirements.txt

.\.venv\Scripts\python.exe -m database.seed

.\.venv\Scripts\python.exe -m streamlit run app.py --server.port=8502
```

### Verification Commands (`.venv`)
```powershell
.\.venv\Scripts\python.exe -m compileall -q .
.\.venv\Scripts\python.exe -c "import app"
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m chatbot.evaluation --provider mock
```

### Troubleshooting
- **`Cannot find module 'streamlit'` in VS Code / Pylance**: Ensure `.vscode/settings.json` has `"python.defaultInterpreterPath": ".venv/Scripts/python.exe"`, then run **Ctrl+Shift+P → Python: Select Interpreter** and pick `.venv\Scripts\python.exe`.
- **`SQLite database is unavailable` on dashboard launch**: Run `.\.venv\Scripts\python.exe -m database.seed` to create and seed `data/daily_brew_2.db` from `data/orders.csv` and `data/tickets.csv`.
- **Schema / missing table error**: Run `.\.venv\Scripts\python.exe -m database.seed` (or `--reset` to back up existing data to `data/backups/` and re-initialize).
