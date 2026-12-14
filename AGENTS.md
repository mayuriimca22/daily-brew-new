# AGENTS.md – Daily Brew / Brew Buddy AI (Phase 1)

## 1. Project Purpose
Build **Brew Buddy**, a reliable, cost-efficient, grounded AI customer support assistant for **Daily Brew**.
Phase 1 focuses strictly on **Part B – Brew Buddy AI** (knowledge base, baseline vs. retrieval-optimized chatbot, provider abstraction, evaluation, and unit tests). Part A (Product Page) and Part C (Order Tracking Support Tool) are **out of scope** for Phase 1.

## 2. Company Context
Daily Brew is a fictional D2C coffee company selling:
- **Cold Brew Coffee** (200 ml bottles)
- **Coffee Beans** (250 g / 500 g packs)
- **Instant Coffee** (50 g / 100 g jars)

## 3. Architecture & Folder Structure
```text
Daily Brew/
├── kb/
│   └── knowledge_base.json      # 5 original assignment entries + 13 hypothetical sample entries
├── eval/
│   ├── questions.txt            # Exactly 15 evaluation questions
│   └── expected.md              # Ground-truth criteria for manual GOOD/BAD grading
├── chatbot/
│   ├── __init__.py
│   ├── knowledge_loader.py      # load_kb() and prompt formatting
│   ├── llm_provider.py          # BaseLLMProvider, GeminiProvider, OpenRouterProvider, MockLLMProvider
│   ├── retrieval.py             # Keyword + Hinglish retrieval, medical & order-status routing
│   ├── baseline.py              # Original naive full-KB baseline (load_kb, SYSTEM_PROMPT, call_llm, answer)
│   ├── optimized.py             # Top-K (2–3) retrieval + fast-path order handover + no-match fallback
│   └── evaluation.py            # Runs baseline vs. optimized on eval/questions.txt & saves JSON results
├── tests/
│   ├── test_retrieval.py
│   ├── test_safety.py
│   └── test_chatbot.py
├── results/
│   ├── results_baseline.json
│   └── results_optimized.json
├── ai-logs/
│   └── README.md                # Instructions for preserving Antigravity session transcripts
├── .env.example
├── .gitignore
├── pytest.ini
├── requirements.txt
├── AGENTS.md
├── AI_NOTES.md
└── README.md
```

## 4. Technology Stack
- **Python**: 3.11+ recommended (tested on Python 3.12.3; compatible with 3.10+)
- **LLM APIs**: Google Gemini API free tier (primary), OpenRouter `:free` models (backup), MockLLMProvider (offline development/tests)
- **Retrieval**: Pure Python keyword + Hinglish synonym expansion with relevance thresholding (no vector database)
- **Testing**: `pytest`
- **Config**: `python-dotenv`, `requests`

## 5. Business Rules (Mandatory)
1. Answer strictly from the Knowledge Base; never invent policies, prices, or delivery status.
2. Mark all non-assignment sample entries in `kb/` as hypothetical sample company information.
3. Never claim to have checked an order (no live tracking integration in Phase 1). Ask for the order number and hand over to support.
4. Never give medical advice. For pregnancy, heart conditions, blood pressure, or medication queries, state products are food (not medicine) and advise consulting a doctor.
5. Handle angry customers calmly, politely, and empathetically with clear escalation steps.
6. Understand basic Hinglish queries.
7. Politely redirect off-topic questions and provide a safe fallback when KB info is missing.

## 6. Coding Conventions & Security Rules
- Keep retrieval, provider abstraction, baseline, optimized, and evaluation cleanly separated.
- Never hardcode or log `GEMINI_API_KEY` or `LLM_API_KEY`. Load secrets from the root `.env` via `python-dotenv`.
- Never silently switch from an unavailable free model to a paid model; raise `ModelUnavailableError` and inform the user.
- Clearly label every measurement as `mock_provider_measurement_not_live_api`, `actual_api_estimated_tokens`, or `actual_api_provider_reported`.

## 7. Setup, Execution & Testing Commands
```powershell
# 1. Install dependencies (if not already installed)
py -3.12 -m pip install -r requirements.txt

# 2. Run automated unit tests (offline mock tests; live API tests skipped by default)
py -3.12 -m pytest -v

# 3. Run offline mock evaluation (baseline vs optimized on the configured questions)
py -3.12 -m chatbot.evaluation --provider mock

# 4. Run the original 15-question live evaluation with GEMINI_API_KEY in .env
py -3.12 -m chatbot.evaluation --provider gemini --limit 15
```

## 8. API Configuration
Copy `.env.example` to `.env` and set:
```env
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.1-flash-lite
GEMINI_API_KEY=<your-google-ai-studio-key>
```
If Gemini free tier is unavailable, set `LLM_PROVIDER=openrouter` and a model explicitly ending with `:free` (e.g., `google/gemma-3-4b-it:free`).


---

## Phase 2 – Where Is My Order? Support Tool

### Additional Structure
- `data/orders.csv` – 4 original sample orders + 996 synthetic orders (1,000 total)
- `data/tickets.csv` – 2 original sample tickets + 118 synthetic tickets (120 total)
- `order_support/` – `generate_data.py`, `data_loader.py`, `search.py`, `reply_generator.py`, `ticket_manager.py`, `flags.py`
- `app.py` – Streamlit internal customer-support dashboard
- `tests/test_order_support.py` – Phase 2 unit and Streamlit UI tests

### Phase 2 Business Rules
- Keep Phase 1 and Phase 2 independently runnable; Phase 2 requires no LLM or API key.
- Preserve the 4 original orders (`DB10231`–`DB10234`) and 2 original tickets (`T501`–`T502`) unchanged.
- Never invent tracking numbers or send messages automatically.
- Delayed shipment flag applies strictly to `shipped` orders `> 7` days old (never `== 7` days, and never `packed`/`delivered`/`returned`).
- Multiple open ticket flag counts only `status == "open"` grouped by normalized customer phone (`>= 2`).

### Phase 2 Commands
```powershell
# Regenerate synthetic CSV datasets (optional; already generated)
py -3.12 -m order_support.generate_data

# Launch the Phase 2 internal support dashboard
py -3.12 -m streamlit run app.py --server.port=8502

# Run all Phase 1 + Phase 2 tests
py -3.12 -m pytest -v
```


---

## SQLite Database & SaaS UI Architecture (Phase 2 Upgrade)
- `database/` – `connection.py` (managed connections, `DatabaseNotFoundError`, `backup_database`), `schema.py` (tables + 8 indexes), `repository.py` (parameterized SQL queries, metrics, analytics, delayed shipments, multi-open tickets), `seed.py` (idempotent CSV-to-SQLite migration CLI)
- `ui/` – `theme.py` (Daily Brew coffee-roast palette, Inter typography, sidebar/header/table CSS), `components.py` (sidebar nav, top header, KPI cards, escaped tables, live-SQLite SVG/bar charts)
- `data/daily_brew_2.db` – Live SQLite primary database; `orders.csv` & `tickets.csv` retained as import sources only.
- `.vscode/settings.json` – Configures Python 3.12 (`C:\Users\Mayuri\anaconda3\python.exe`) as default editor interpreter.

### Updated Run Commands
```powershell
py -3.12 -m database.seed
py -3.12 -m streamlit run app.py --server.port=8502
py -3.12 -m pytest -v
```
