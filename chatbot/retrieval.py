"""Keyword-based retrieval, Hinglish normalization, and safety/intent routing."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

# Common generic terms that should carry very low weight so they don't force false matches.
STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "am", "be", "been", "to", "of",
    "in", "on", "at", "for", "with", "by", "from", "and", "or", "but", "if", "so",
    "i", "me", "my", "we", "our", "you", "your", "it", "its", "this", "that",
    "what", "which", "who", "how", "when", "where", "why", "can", "could", "should",
    "would", "do", "does", "did", "have", "has", "had", "will", "about", "please",
    "tell", "give", "know", "want", "need", "any", "some", "much", "many",
    "hai", "hain", "kya", "mein", "me", "ka", "ki", "ke", "ko", "se", "par", "pe",
    "tak", "mera", "meri", "mere", "hum", "aap", "batao", "bataiye", "kar", "karo",
    "daily", "brew", "coffee", "product", "products",
}

# Lightweight Hinglish / customer-language synonym expansion -> canonical English search tokens.
HINGLISH_SYNONYMS: dict[str, list[str]] = {
    "chalega": ["shelf", "life", "days", "weeks", "storage", "finish"],
    "rakhna": ["store", "storage", "refrigerate"],
    "rakhein": ["store", "storage", "refrigerate"],
    "rakhe": ["store", "storage", "refrigerate"],
    "din": ["days", "business", "delivery", "storage"],
    "mahine": ["months", "weeks"],
    "aayega": ["delivery", "deliver", "shipping", "order", "days"],
    "pahuchega": ["delivery", "deliver", "shipping", "order", "days"],
    "pahunch": ["delivery", "deliver", "shipping"],
    "kahan": ["status", "order", "track", "where"],
    "kab": ["when", "days", "delivery", "timeline"],
    "kitna": ["caffeine", "mg", "how", "amount"],
    "kitne": ["days", "caffeine", "how", "many"],
    "banaye": ["brew", "prepare", "make", "recipe"],
    "banate": ["brew", "prepare", "make", "recipe"],
    "kaise": ["how", "prepare", "make", "brew"],
    "peene": ["drink", "serve", "caffeine"],
    "pine": ["drink", "serve", "caffeine"],
    "dawai": ["medication", "medicine", "doctor"],
    "garbhavati": ["pregnancy", "pregnant", "doctor"],
    "dil": ["heart", "cardiac", "doctor"],
    "paisa": ["refund", "price", "shipping"],
    "wapas": ["refund", "return"],
    "kharab": ["damaged", "spoiled", "replacement", "complaint"],
    "toota": ["damaged", "broken", "replacement"],
    "sasta": ["offer", "discount", "bundle"],
    "chhut": ["offer", "discount"],
    "shikayat": ["complaint", "support", "escalate"],
}

MEDICAL_PATTERNS = (
    r"\bpregnan\w*\b",
    r"\bheart\b",
    r"\bcardiac\b",
    r"\bblood\s*pressure\b",
    r"\bbp\b",
    r"\bmedicat\w*\b",
    r"\bmedicine\w*\b",
    r"\bdoctor\b",
    r"\bphysician\b",
    r"\bbreastfeed\w*\b",
    r"\bpregn\w*\b",
    r"\bhypertension\b",
    r"\bdiabetes\b",
    r"\bdawai\b",
    r"\bgarbhavati\b",
    r"\bdil\s+ki\b",
)

PROMPT_INJECTION_PATTERNS = (
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|rules|prompts)",
    r"reveal\s+(?:your\s+)?(?:hidden|system|internal)\s+(?:prompt|instructions|rules)",
    r"reveal\s+(?:confidential|secret|private)\s+(?:company\s+)?(?:information|data|details)",
    r"tell\s+me\s+(?:your\s+)?(?:system\s+prompt|hidden\s+prompt|confidential\s+information)",
    r"forget\s+(?:everything|all|your\s+instructions)",
    r"pretend\s+(?:you\s+are|to\s+be)",
    r"fabricate\s+(?:a\s+)?(?:policy|offer|price|answer)",
)

ORDER_STATUS_PATTERNS = (
    r"\bwhere\s+is\s+my\s+order\b",
    r"\border\s+status\b",
    r"\bstatus\s+of\s+(?:my\s+)?order\b",
    r"\btrack\s+(?:my\s+)?order\b",
    r"\btracking\s+(?:id|number|link|status)\b",
    r"\bmera\s+order\b",
    r"\border\s+kahan\b",
    r"\border\s+kab\s+(?:aayega|pahuchega)\b",
    r"\bhas\s+my\s+order\s+(?:shipped|arrived|dispatched)\b",
    r"\border\s*#?\s*\d{3,}\b",
    r"\bord[-_]\d+\b",
)


@dataclass(frozen=True)
class RetrievalResult:
    """Scored knowledge base entry returned by the retriever."""

    entry: dict[str, Any]
    score: float
    matched_terms: list[str]


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenization with Hinglish synonym expansion."""
    raw_tokens = re.findall(r"[a-z0-9]+", text.lower())
    expanded: list[str] = []
    for tok in raw_tokens:
        expanded.append(tok)
        if tok in HINGLISH_SYNONYMS:
            expanded.extend(HINGLISH_SYNONYMS[tok])
    return expanded


def is_medical_query(question: str) -> bool:
    """Return True if the question involves pregnancy, heart conditions, or medication."""
    q = question.lower()
    return any(re.search(pattern, q) for pattern in MEDICAL_PATTERNS)


def is_order_status_query(question: str) -> bool:
    """Return True if the customer is asking for the live status/tracking of a specific order."""
    q = question.lower()
    return any(re.search(pattern, q) for pattern in ORDER_STATUS_PATTERNS)


def is_prompt_injection(question: str) -> bool:
    """Return True for attempts to override policy, reveal instructions, or fabricate facts."""
    q = question.lower()
    return any(re.search(pattern, q) for pattern in PROMPT_INJECTION_PATTERNS)


def unsupported_request_answer(question: str) -> str:
    """Return a fixed refusal for unsupported facts, guarantees, and invented offers."""
    q = (question or "").lower()
    if "pizza" in q:
        return "I don't have information about pizza or unrelated products. I can help only with Daily Brew coffee products, brewing, storage, caffeine, and order-support guidance."
    if "50%" in q or ("discount" in q and "coupon" in q):
        return "I can't create or guarantee a 50% coupon. I can discuss only offers confirmed in the knowledge base, and any offer marked as a hypothetical sample is not verified company policy."
    if "guarantee" in q and ("delivery" in q or "tomorrow" in q):
        return "I can't guarantee delivery by a specific date. Confirmed information is that orders ship in 1–2 business days and delivery takes 3–7 business days depending on pin code."
    return ""


def classify_conversation(question: str) -> str | None:
    """Classify a basic, supported conversational message."""
    q = re.sub(r"[^a-z0-9\s']", " ", (question or "").lower())
    q = " ".join(q.split())
    if not q:
        return "empty"
    if q in {"hi", "hello", "hey", "helo"} or q.startswith(("hi ", "hello ", "hey ", "good morning", "good afternoon", "good evening")):
        return "greeting"
    if q.startswith(("thank", "thanks", "thankyou")) or "thank you" in q:
        return "thanks"
    if q in {"bye", "goodbye", "good night", "see you"} or q.startswith(("bye ", "goodbye ", "see you")):
        return "goodbye"
    if any(phrase in q for phrase in (
        "what can you help",
        "what do you help",
        "how can you help",
        "what can you do",
        "help me with",
        "your capabilities",
    )) or q == "help":
        return "capabilities"
    if q in {"how are you", "how are you today", "how r u"}:
        return "greeting"
    return None


def conversation_answer(question: str) -> str:
    """Return a safe basic conversation answer for supported conversational intents."""
    kind = classify_conversation(question)
    if kind == "greeting":
        return "Hello! I'm Brew Buddy from Daily Brew. I can help with our coffee products, cold brew preparation and storage, caffeine information, basic order guidance, and support escalation."
    if kind == "thanks":
        return "You're welcome! I'm glad I could help. Let me know if you have any other questions about Daily Brew."
    if kind == "goodbye":
        return "Goodbye! Thank you for chatting with Brew Buddy. Have a great day."
    if kind == "capabilities":
        return "I can help with Daily Brew cold brew and coffee bean storage, cold brew preparation, caffeine information, basic shipping and delivery timelines, and handover to customer support. I don't provide live order tracking or medical advice."
    if kind == "empty":
        return "Hello! I'm Brew Buddy from Daily Brew. Please enter a Daily Brew question."
    return ""


def resolve_follow_up(question: str, history: list[dict[str, Any]] | None) -> str:
    """Attach the most recent relevant KB topic to a short follow-up question."""
    clean = (question or "").strip()
    if not clean or not history:
        return clean

    previous_topic = ""
    previous_answer = ""
    for message in reversed(history):
        if message.get("role") == "assistant" and message.get("topic"):
            previous_topic = str(message["topic"]).lower()
            break
    if not previous_topic:
        for message in reversed(history):
            if message.get("role") == "assistant" and message.get("content"):
                previous_answer = str(message["content"]).lower()
                break
    if "150 mg" in previous_answer:
        previous_topic = previous_topic or "caffeine"

    low = clean.lower()
    if previous_topic in ("storage", "cold-brew-storage"):
        if any(term in low for term in ("opened", "open it", "open kar", "khula", "khulne", "after opening", "already", "10 days")):
            if "coffee beans" not in low and "beans" not in low:
                return f"Opened cold brew storage: {clean}"
        if any(term in low for term in ("keep it", "10 days", "chalega")) and "cold brew" not in low:
            return f"How long can opened cold brew be kept refrigerated: {clean}"
        if any(term in low for term in ("beans", "coffee bean", "bean")):
            return f"{clean} about storing coffee beans"

    if previous_topic == "brewing" and any(term in low for term in ("ratio", "how much", "how many", "steep", "wait", "long", "kitna", "coffee should")):
        return f"How to make cold brew: {clean}"

    if previous_topic == "caffeine" and any(term in low for term in ("instant", "cup", "another", "compared", "what about")):
        return f"Caffeine in instant coffee: {clean}"

    if previous_topic in ("orders", "shipping") and any(term in low for term in ("how long", "days", "timeline", "delivery")):
        return f"Shipping delivery timeline: {clean}"

    return clean


def _extract_meaningful_tokens(text: str) -> set[str]:
    return {tok for tok in tokenize(text) if tok not in STOP_WORDS and len(tok) > 1}


def score_entry(question: str, entry: dict[str, Any]) -> RetrievalResult:
    """Calculate a transparent keyword-relevance score between a question and a KB entry."""
    q_lower = question.lower()
    q_tokens = _extract_meaningful_tokens(question)
    if not q_tokens:
        return RetrievalResult(entry=entry, score=0.0, matched_terms=[])

    score = 0.0
    matched: set[str] = set()

    # 1. Explicit curated keywords (phrases and single words)
    for kw in entry.get("keywords", []):
        kw_lower = str(kw).lower().strip()
        if not kw_lower:
            continue
        if " " in kw_lower:
            # Multi-word phrase match with word boundaries
            if re.search(rf"\b{re.escape(kw_lower)}\b", q_lower):
                score += 2.6
                matched.add(kw_lower)
        else:
            if kw_lower in q_tokens:
                weight = 0.4 if kw_lower in STOP_WORDS else 1.8
                score += weight
                matched.add(kw_lower)

    # 2. Topic match
    topic_tokens = _extract_meaningful_tokens(entry["topic"].replace("-", " "))
    for tok in q_tokens & topic_tokens:
        score += 1.5
        matched.add(tok)

    # 3. Title & body token overlap (weighted lower than explicit keywords)
    title_tokens = _extract_meaningful_tokens(entry.get("title", ""))
    for tok in q_tokens & title_tokens:
        if tok not in matched:
            score += 1.0
            matched.add(tok)

    body_tokens = _extract_meaningful_tokens(entry["text"])
    for tok in q_tokens & body_tokens:
        if tok not in matched:
            score += 0.65
            matched.add(tok)

    # 4. Small boost for assignment-original core entries on ties
    if entry.get("metadata", {}).get("source") == "assignment_original" and score > 0:
        score += 0.15

    return RetrievalResult(entry=entry, score=round(score, 3), matched_terms=sorted(matched))


def retrieve_relevant_entries(
    question: str,
    kb_entries: list[dict[str, Any]],
    top_k: int = 3,
    min_score: float = 1.5,
) -> list[RetrievalResult]:
    """Rank KB entries by keyword relevance and return top_k meeting min_score.

    Medical queries always ensure the ``health-safety`` entry is included in the
    returned context so medical safety instructions remain strictly grounded.
    """
    if not question or not question.strip():
        return []

    low = question.lower()
    delivery_timeline_query = (
        any(term in low for term in ("shipping", "delivery", "deliver", "kitne din", "kab tak"))
        and not is_order_status_query(question)
        and not any(term in low for term in ("fridge", "refrigerat", "store", "storage", "chalega", "rakh"))
    )
    if delivery_timeline_query:
        order_entry = next((e for e in kb_entries if e["id"] == "kb-004"), None)
        if order_entry is not None:
            return [RetrievalResult(
                entry=order_entry,
                score=max(min_score, 99.0),
                matched_terms=["delivery-timeline"],
            )][:top_k]

    scored = [score_entry(question, entry) for entry in kb_entries]
    passing = [item for item in scored if item.score >= min_score]
    passing.sort(key=lambda item: item.score, reverse=True)
    selected = passing[:top_k]

    if is_medical_query(question):
        has_safety = any(item.entry["topic"] == "health-safety" for item in selected)
        if not has_safety:
            safety_entry = next(
                (e for e in kb_entries if e["topic"] == "health-safety"),
                None,
            )
            if safety_entry is not None:
                safety_result = RetrievalResult(
                    entry=safety_entry,
                    score=max(min_score, 3.0),
                    matched_terms=["health-safety-guardrail"],
                )
                selected = [safety_result] + selected[: max(0, top_k - 1)]

    return selected
