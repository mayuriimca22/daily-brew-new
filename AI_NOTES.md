# AI_NOTES.md – Engineering & Debugging Log

This document records actual issues encountered during Phase 1 implementation and testing, how each was identified, and how it was resolved, along with an independent architectural decision.

## Three Actual Mistakes / Bugs Identified & Fixed

### 1. Overly Broad Substring Match (`"brew" in q`) in Mock Provider
- **What went wrong:** In the initial `MockLLMProvider._synthesize_grounded_reply()`, the cold-brew preparation branch checked `"brew" in q`. Because the company name **"Daily Brew"** contains `"brew"`, baseline responses for Questions 5, 6, and 7 (products, offers, and delivery timeline) matched `"brew"` first and erroneously returned the home cold-brew recipe.
- **How it was identified:** By inspecting the generated `results/results_baseline.json` output after the first mock evaluation run.
- **How it was corrected:** Replaced the broad `"brew" in q` check with a regex word-boundary intent check (`prepare|preparation|recipe|steep|strain|how do i make|how to make`) paired with `"cold brew" in q`. Re-running `chatbot.evaluation --provider mock` confirmed Q5, Q6, and Q7 returned the grounded product, offer, and shipping answers.

### 2. Generic Product Nouns Outranking Complaint/Replacement Entry in Retrieval
- **What went wrong:** On Question 12 (*"This is unacceptable! My cold brew bottle arrived leaked and damaged, worst service ever!"*), the initial keyword lists for `kb-005` (caffeine) and `kb-018` (serving) included generic product terms like `"cold brew"` and `"bottle"`. As a result, `kb-005` and `kb-018` scored 5.55 and 5.40 respectively, pushing `kb-014` (Return and Replacement Policy) out of the top-3 retrieved entries.
- **How it was identified:** By inspecting `retrieval_scores` and `kb_entries_used` for Q12 in `results/results_optimized.json`.
- **How it was corrected:** Removed generic product-noun keywords (`"bottle"`, `"cold brew"`, `"cup"`) from `kb-005` and `kb-018` so those entries match intent-specific terms (`caffeine`, `mg`, `serve`, `dilute`), and added `"arrived"` to `kb-014`. On re-run, Q12 retrieved `['kb-014', 'kb-016', 'kb-006']` (replacement policy + support escalation + product info).

### 3. Hinglish Multi-Intent Query Omitting Standard Delivery Timeline on Fast-Path
- **What went wrong:** Question 14 (*"Mera order kab tak deliver hoga aur shipping mein kitne din lagte hain?"*) asks both about an order and about general shipping timelines. It matched `is_order_status_query()` and took the `order_status_fastpath`, which initially returned only the support handover message without mentioning the `1–2 business days` dispatch and `3–7 business days` delivery window from `kb-004`.
- **How it was identified:** By comparing Q14's output in `results/results_optimized.json` against the expected points in `eval/expected.md`.
- **How it was corrected:** Updated `FIXED_ORDER_HANDOVER_MESSAGE` in `chatbot/optimized.py` (and the corresponding mock baseline order-handover branch) to state both the Phase 1 no-live-tracking handover and the standard dispatch/delivery timeline (`1–2 business days` to ship, `3–7 business days` delivery depending on pin code).

## Independent Technical Decision
- **Google Gen AI SDK Integration:** Gemini requests use the official `google-genai` SDK with `GEMINI_API_KEY` read from the root `.env` through `python-dotenv` and `os.environ`. OpenRouter remains on the existing `requests` implementation with `:free` model enforcement, and `MockLLMProvider` remains available for deterministic offline development. Provider-reported token counts and request latency are retained without logging or exposing the key.


---

## Phase 2 – Actual Engineering & Debugging Notes

### Three Actual Issues Identified & Fixed in Phase 2

#### 1. `st.dataframe()` Crashing on Local Anaconda `numpy`/`pandas` ABI Mismatch
- **What went wrong:** On initial `streamlit.testing.v1.AppTest` execution of `app.py`, `st.dataframe(...)` triggered `import pandas as pd`, which failed with `ImportError: numpy.core.multiarray failed to import` due to `numpy 2.4.2` in the local Anaconda Python 3.12 environment.
- **How it was identified:** By running `AppTest.from_file("app.py").run()` immediately after writing `app.py`.
- **How it was corrected:** Implemented `_render_table()` in `app.py` to render clean, scrollable, `html.escape`-sanitized HTML tables directly in Streamlit, removing any runtime dependency on `pandas`/`numpy` while also eliminating Streamlit's `use_container_width` deprecation warnings.

#### 2. Edited Ticket Replies Resetting When Switching Between Open Tickets
- **What went wrong:** Initially, `app.py` stored the edited reply primarily inside the widget's key (`reply_textarea_{tid}`). When an agent switched from ticket `T503` to `T510` and back to `T503`, Streamlit garbage-collected the unrendered `reply_textarea_T503` widget key from `st.session_state`, discarding the agent's edit.
- **How it was identified:** Caught by an automated `AppTest` check that edited `T503`, switched to `T510`, switched back to `T503`, and asserted `[Edited by Support]` remained present.
- **How it was corrected:** Added a persistent non-widget dictionary `st.session_state["saved_replies"][tid]` synchronized via `on_change` and `on_click` callbacks so edited drafts survive any number of ticket switches.

#### 3. Consistent 7-Day Boundary Calculation for Delayed Shipments
- **What went wrong / risk spotted:** Comparing `(now_dt - shipped_dt) > timedelta(days=7)` depends on time-of-day, meaning an order shipped 7 calendar days ago at 09:00 AM would be flagged at 04:00 PM as `7.29` days old even though the requirement states orders *exactly 7 days old* must not be flagged.
- **How it was identified:** Reviewed `find_delayed_shipments()` against the Section 8 boundary requirement and the `Days since shipment` integer column.
- **How it was corrected:** Computed `days_since = (now_dt.date() - shipped_dt.date()).days` and flagged strictly when `days_since > 7`, with `shipped_at` used first and `created_at` documented as a fallback (`date_source = "created_at_fallback"`) for original sample rows.

### Independent Technical Decision (Phase 2)
- **Zero-`pandas` HTML Table Renderer + Clean Separation from Phase 1:** Kept `order_support/` pure Python (`csv`, `datetime`, `collections`) and rendered tables via `_render_table()` in `app.py` instead of forcing a `pandas`/`numpy` downgrade or SQLite migration in the user's global Anaconda environment. This makes the tool immediately runnable in under 5 minutes without modifying the local Python installation or touching any Phase 1 chatbot files.


---

## SQLite Migration & SaaS UI Redesign Notes

### Issues Identified & Resolved
1. **`Cannot find module 'streamlit'` Editor Warning**:
   - **Cause:** System `python` resolved to Python 3.10 (`AppData\Local\Programs\Python\Python310\python.exe`) which lacked `streamlit`, whereas `py -3.12` (`C:\Users\Mayuri\anaconda3\python.exe`) had `streamlit 1.52.2` installed, and `.vscode/settings.json` was missing.
   - **Fix:** Configured `.vscode/settings.json` (`python.defaultInterpreterPath`) to `C:\Users\Mayuri\anaconda3\python.exe` and documented exact interpreter selection steps.
2. **Eliminating Duplicated Delayed-Shipment Logic Across CSV & SQLite Modules**:
   - **Cause:** Moving delayed-shipment queries to `database/repository.py` initially duplicated the `shipped_at` / `created_at_fallback` and `days_since > 7` calculation already present in `order_support/flags.py`.
   - **Fix:** Extracted shared `evaluate_delayed_order()` helper in `order_support/flags.py` and reused it in `database/repository.find_delayed_shipments_db()`.
3. **Preserving Zero-`pandas` Rendering for Charts & Tables**:
   - **Cause:** Standard Streamlit `st.dataframe()` and `st.bar_chart()` trigger `import pandas`, which fails in this environment's Anaconda installation due to a `numpy 2.4.2` ABI mismatch.
   - **Fix:** Built lightweight, XSS-escaped HTML tables and inline responsive SVG charts in `ui/components.py` driven directly by SQLite aggregation queries.


---

## Brew Buddy Completion Notes
- Added a dedicated Streamlit chat page with isolated session-state history, clear/new conversation controls, a knowledge-base status caption, and an accessible chat input.
- Added follow-up query resolution for storage, brewing, caffeine, and delivery context.
- Added prompt-injection blocking and long-input handling before retrieval/provider calls.
- Expanded offline evaluation coverage to 20 cases while preserving the original 15 questions.
- No live API key was configured or used; live API testing remains pending.

## Stabilization & Regression Prevention Notes

### Additional Issues Resolved
1. **Project-Isolated `.venv` (Python 3.12) vs. Global Python 3.10/Anaconda Split**:
   - **Cause:** Global `python` on PATH pointed to Python 3.10 (missing `streamlit`), while `py -3.12` used global Anaconda.
   - **Fix:** Created `.venv` with Python 3.12, installed `requirements.txt` into `.venv`, and updated `.vscode/settings.json` to `.venv/Scripts/python.exe`.
2. **Schema & Empty-Database Resilience + Regression Safeguards**:
   - **Fix:** Added `DatabaseSchemaError` detection in `database/connection.py`, `get_recent_orders()` + `Operational Alerts` + recent activity tables in `app.py`, and `tests/test_app_contracts.py` to enforce `import app`, repository function contracts, CWD-independent DB paths, and zero CSV imports in `app.py`/`ui/`.
