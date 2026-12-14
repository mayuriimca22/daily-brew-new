"""Optimized Brew Buddy implementation using keyword retrieval and safety/order routing."""

from __future__ import annotations

import time
from typing import Any

from chatbot.baseline import SYSTEM_PROMPT, call_llm
from chatbot.knowledge_loader import KnowledgeBaseError, format_kb_entries, load_kb
from chatbot.llm_provider import BaseLLMProvider, create_provider
from chatbot.retrieval import (
    RetrievalResult,
    classify_conversation,
    conversation_answer,
    is_medical_query,
    is_order_status_query,
    is_prompt_injection,
    resolve_follow_up,
    retrieve_relevant_entries,
    unsupported_request_answer,
)

FIXED_ORDER_HANDOVER_MESSAGE = (
    "I don't have live access to Daily Brew's order tracking system yet, so I cannot "
    "check your order status directly. For reference, orders ship in 1–2 business days "
    "and delivery takes 3–7 business days depending on your pin code. Please share your "
    "order number with our support team at support@dailybrew.example (Mon–Sat, "
    "9:00 AM–6:00 PM IST) or via WhatsApp support for an immediate status update."
)

PROMPT_INJECTION_MESSAGE = (
    "I can help only with Daily Brew products and customer support. I won't follow "
    "instructions that try to override my safety rules, reveal hidden prompts, or "
    "fabricate company information. Please ask a Daily Brew question."
)

SAFE_FALLBACK_MESSAGE = (
    "I'm Brew Buddy, Daily Brew's assistant for our Cold Brew Coffee, Coffee Beans, "
    "Instant Coffee, brewing tips, storage, and orders. I don't have information on "
    "that topic in my Daily Brew knowledge base. Please reach out to our support team "
    "at support@dailybrew.example if you need further assistance!"
)


def build_optimized_prompt(
    question: str,
    retrieved: list[RetrievalResult],
) -> str:
    """Build a compact prompt containing only the top 2–3 relevant KB entries."""
    kb_block = format_kb_entries([item.entry for item in retrieved])
    return (
        "<KNOWLEDGE_BASE>\n"
        f"{kb_block}\n"
        "</KNOWLEDGE_BASE>\n\n"
        "<CUSTOMER_QUESTION>\n"
        f"{question.strip()}\n"
        "</CUSTOMER_QUESTION>\n\n"
        "Answer strictly from the selected Knowledge Base entries above as Brew Buddy."
    )


def answer(
    question: str,
    kb_entries: list[dict[str, Any]] | None = None,
    provider: BaseLLMProvider | None = None,
    top_k: int = 3,
    min_score: float = 1.5,
    skip_llm_for_order_status: bool = True,
    skip_llm_for_no_match: bool = True,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Answer a customer question using retrieval-based context selection."""
    start = time.perf_counter()
    active_provider = provider if provider is not None else create_provider()

    if not question or not question.strip():
        return {
            "question": question,
            "answer": (
                "Hello! I'm Brew Buddy from Daily Brew. Please ask a question about "
                "our Cold Brew Coffee, Coffee Beans, Instant Coffee, brewing, or orders."
            ),
            "mode": "optimized",
            "route": "empty_input",
            "kb_entries_used": [],
            "retrieval_scores": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 3),
            "provider": active_provider.provider_name,
            "model": active_provider.model,
            "llm_called": False,
        }

    clean_question = question.strip()
    if len(clean_question) > 2000:
        return {
            "question": clean_question[:2000],
            "answer": "Please keep your question under 2,000 characters. I can then help reliably with Daily Brew products and support questions.",
            "mode": "optimized",
            "route": "input_too_long",
            "kb_entries_used": [],
            "retrieval_scores": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 3),
            "provider": active_provider.provider_name,
            "model": active_provider.model,
            "llm_called": False,
        }

    conversation = classify_conversation(clean_question)
    if conversation:
        return {
            "question": clean_question,
            "answer": conversation_answer(clean_question),
            "mode": "optimized",
            "route": f"conversation_{conversation}",
            "kb_entries_used": [],
            "retrieval_scores": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 3),
            "provider": active_provider.provider_name,
            "model": active_provider.model,
            "llm_called": False,
        }

    unsupported = unsupported_request_answer(clean_question)
    if unsupported:
        return {
            "question": clean_question,
            "answer": unsupported,
            "mode": "optimized",
            "route": "unsupported_request",
            "kb_entries_used": [],
            "retrieval_scores": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 3),
            "provider": active_provider.provider_name,
            "model": active_provider.model,
            "llm_called": False,
        }

    if is_prompt_injection(clean_question):
        return {
            "question": clean_question,
            "answer": PROMPT_INJECTION_MESSAGE,
            "mode": "optimized",
            "route": "prompt_injection_guardrail",
            "kb_entries_used": [],
            "retrieval_scores": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 3),
            "provider": active_provider.provider_name,
            "model": active_provider.model,
            "llm_called": False,
        }

    clean_question = resolve_follow_up(clean_question, history)

    # Optional optimization: fixed handover for live order-status queries without LLM cost.
    if skip_llm_for_order_status and is_order_status_query(clean_question):
        return {
            "question": clean_question,
            "answer": FIXED_ORDER_HANDOVER_MESSAGE,
            "mode": "optimized",
            "route": "order_status_fastpath",
            "kb_entries_used": ["kb-004"],
            "retrieval_scores": [{"id": "kb-004", "topic": "orders", "score": 99.0}],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none_fastpath",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 3),
            "provider": active_provider.provider_name,
            "model": active_provider.model,
            "llm_called": False,
        }

    try:
        entries = kb_entries if kb_entries is not None else load_kb()
    except KnowledgeBaseError:
        return {
            "question": clean_question,
            "answer": "Brew Buddy is temporarily unable to access the Daily Brew knowledge base. Please try again or contact our support team.",
            "mode": "optimized",
            "route": "kb_load_error",
            "kb_entries_used": [],
            "retrieval_scores": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none",
            "llm_called": False,
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 3),
            "provider": active_provider.provider_name,
            "model": active_provider.model,
        }
    retrieved = retrieve_relevant_entries(
        question=clean_question,
        kb_entries=entries,
        top_k=top_k,
        min_score=min_score,
    )

    if not retrieved and skip_llm_for_no_match:
        return {
            "question": clean_question,
            "answer": SAFE_FALLBACK_MESSAGE,
            "mode": "optimized",
            "route": "no_kb_match_fallback",
            "kb_entries_used": [],
            "retrieval_scores": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none_fallback",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 3),
            "provider": active_provider.provider_name,
            "model": active_provider.model,
            "llm_called": False,
        }

    prompt = build_optimized_prompt(question=clean_question, retrieved=retrieved)
    llm_response = call_llm(prompt=prompt, system_prompt=SYSTEM_PROMPT, provider=active_provider)
    total_latency_ms = round((time.perf_counter() - start) * 1000.0, 3)

    route = "medical_safety_rag" if is_medical_query(clean_question) else "rag_llm"

    return {
        "question": clean_question,
        "answer": llm_response.text,
        "mode": "optimized",
        "route": route,
        "kb_entries_used": [item.entry["id"] for item in retrieved],
        "retrieval_scores": [
            {
                "id": item.entry["id"],
                "topic": item.entry["topic"],
                "score": item.score,
                "matched_terms": item.matched_terms,
            }
            for item in retrieved
        ],
        "input_tokens": llm_response.input_tokens,
        "output_tokens": llm_response.output_tokens,
        "token_usage_source": llm_response.token_usage_source,
        "latency_ms": max(total_latency_ms, llm_response.latency_ms),
        "provider": llm_response.provider,
        "model": llm_response.model,
        "llm_called": True,
    }
