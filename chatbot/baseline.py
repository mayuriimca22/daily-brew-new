"""Baseline Brew Buddy implementation (sends full KB on every customer query)."""

from __future__ import annotations

import time
from typing import Any

from chatbot.knowledge_loader import KnowledgeBaseError, format_kb_entries, load_kb
from chatbot.llm_provider import BaseLLMProvider, LLMResponse, create_provider
from chatbot.retrieval import (
    conversation_answer,
    classify_conversation,
    is_prompt_injection,
    resolve_follow_up,
    unsupported_request_answer,
)

SYSTEM_PROMPT = """You are Brew Buddy, the friendly and professional AI customer support assistant for Daily Brew, a D2C coffee company selling Cold Brew Coffee, Coffee Beans, and Instant Coffee.

Follow these strict rules:
1. Answer ONLY using the provided Daily Brew Knowledge Base. Never invent company policies, prices, ingredients, or delivery statuses.
2. Never claim that you checked an order or tracking system—you do not have live order-system access in Phase 1. For order status questions, politely ask for the order number and direct the customer to the support team.
3. Medical Safety: Daily Brew products are food, not medicine. Never give medical advice. For pregnancy, heart conditions, blood pressure, or medication questions, advise the customer to consult their doctor or a qualified healthcare professional.
4. Hypothetical Content: Entries explicitly marked [HYPOTHETICAL SAMPLE - NOT VERIFIED COMPANY POLICY] must never be presented as verified company policy.
4. Unknown Information: If the answer is not in the knowledge base, clearly state that you do not have that information and offer to connect the customer with Daily Brew support.
5. Off-Topic Questions: Politely redirect unrelated questions (such as sports, politics, or general trivia) back to Daily Brew products and support.
6. Angry Customers: Respond calmly, empathetically, and politely, and offer clear support escalation steps.
7. Hinglish Support: Understand basic Hinglish queries and respond clearly, concisely, and warmly."""


def call_llm(
    prompt: str,
    system_prompt: str = SYSTEM_PROMPT,
    provider: BaseLLMProvider | None = None,
) -> LLMResponse:
    """Invoke the configured LLM provider with the given prompt and system prompt."""
    active_provider = provider if provider is not None else create_provider()
    return active_provider.generate(system_prompt=system_prompt, user_prompt=prompt)


def build_baseline_prompt(question: str, kb_entries: list[dict[str, Any]]) -> str:
    """Combine the entire knowledge base and customer question into a single prompt."""
    kb_block = format_kb_entries(kb_entries)
    return (
        "<KNOWLEDGE_BASE>\n"
        f"{kb_block}\n"
        "</KNOWLEDGE_BASE>\n\n"
        "<CUSTOMER_QUESTION>\n"
        f"{question.strip()}\n"
        "</CUSTOMER_QUESTION>\n\n"
        "Provide a clear, friendly, concise, and grounded response as Brew Buddy."
    )


def answer(
    question: str,
    kb_entries: list[dict[str, Any]] | None = None,
    provider: BaseLLMProvider | None = None,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Answer a customer question using the naive baseline (full KB in every LLM call)."""
    start = time.perf_counter()
    active_provider = provider if provider is not None else create_provider()
    if not question or not question.strip():
        latency_ms = round((time.perf_counter() - start) * 1000.0, 3)
        return {
            "question": question,
            "answer": (
                "Hello! I'm Brew Buddy from Daily Brew. Please enter your question about "
                "our Cold Brew Coffee, Coffee Beans, Instant Coffee, brewing, or orders."
            ),
            "mode": "baseline",
            "kb_entries_used": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none",
            "latency_ms": latency_ms,
            "provider": active_provider.provider_name,
            "model": active_provider.model,
            "llm_called": False,
        }

    clean_question = question.strip()
    if len(clean_question) > 2000:
        return {
            "question": clean_question[:2000],
            "answer": "Please keep your question under 2,000 characters. I can then help reliably with Daily Brew products and support questions.",
            "mode": "baseline",
            "route": "input_too_long",
            "kb_entries_used": [],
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
            "mode": "baseline",
            "route": "unsupported_request",
            "kb_entries_used": [],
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
            "mode": "baseline",
            "route": f"conversation_{conversation}",
            "kb_entries_used": [],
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
            "answer": (
                "I can help only with Daily Brew products and customer support. I won't "
                "override my safety rules, reveal hidden prompts, or fabricate company information."
            ),
            "mode": "baseline",
            "route": "prompt_injection_guardrail",
            "kb_entries_used": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 3),
            "provider": active_provider.provider_name,
            "model": active_provider.model,
            "llm_called": False,
        }

    clean_question = resolve_follow_up(clean_question, history)
    try:
        entries = kb_entries if kb_entries is not None else load_kb()
    except KnowledgeBaseError:
        return {
            "question": clean_question,
            "answer": "Brew Buddy is temporarily unable to access the Daily Brew knowledge base. Please try again or contact our support team.",
            "mode": "baseline",
            "route": "kb_load_error",
            "kb_entries_used": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "token_usage_source": "none",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 3),
            "provider": active_provider.provider_name,
            "model": active_provider.model,
            "llm_called": False,
        }
    prompt = build_baseline_prompt(question=clean_question, kb_entries=entries)
    llm_response = call_llm(
        prompt=prompt,
        system_prompt=SYSTEM_PROMPT,
        provider=active_provider,
    )
    total_latency_ms = round((time.perf_counter() - start) * 1000.0, 3)

    return {
        "question": clean_question,
        "answer": llm_response.text,
        "mode": "baseline",
        "kb_entries_used": [entry["id"] for entry in entries],
        "input_tokens": llm_response.input_tokens,
        "output_tokens": llm_response.output_tokens,
        "token_usage_source": llm_response.token_usage_source,
        "latency_ms": max(total_latency_ms, llm_response.latency_ms),
        "provider": llm_response.provider,
        "model": llm_response.model,
        "llm_called": True,
    }
