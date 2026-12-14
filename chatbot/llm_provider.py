"""LLM provider abstraction for Daily Brew (Gemini free tier, OpenRouter free, and Mock)."""

from __future__ import annotations

import math
import os
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx2
import requests
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from dotenv import load_dotenv

DEFAULT_PROVIDER = "mock"
DEFAULT_GEMINI_MODEL = "gemini-3.1-flash-lite"
DEFAULT_OPENROUTER_MODEL = "google/gemma-3-4b-it:free"
DEFAULT_TIMEOUT_SECONDS = 30
DOTENV_PATH = Path(__file__).resolve().parents[1] / ".env"

API_KEY_SETUP_INSTRUCTIONS = (
    "To configure your own free Gemini API key:\n"
    "1. Open Google AI Studio (https://aistudio.google.com/).\n"
    "2. Generate an API key using your Google account.\n"
    "3. Copy the key.\n"
    "4. Paste it into your local .env file as GEMINI_API_KEY=<your-key>."
)


class LLMProviderError(Exception):
    """Base exception for LLM provider failures."""


class MissingAPIKeyError(LLMProviderError):
    """Raised when a live provider is selected without an API key."""


class ModelUnavailableError(LLMProviderError):
    """Raised when the configured model is unavailable or not on the free tier."""


class InvalidResponseError(LLMProviderError):
    """Raised when an LLM provider returns a malformed or unusable response."""


@dataclass(frozen=True)
class LLMResponse:
    """Standardized response returned by all LLM providers."""

    text: str
    input_tokens: int
    output_tokens: int
    token_usage_source: str  # "provider_reported", "estimated", or "mock_estimated"
    provider: str
    model: str
    latency_ms: float
    raw_metadata: dict[str, Any] = field(default_factory=dict)


def estimate_tokens(text: str) -> int:
    """Estimate token count conservatively (~4 characters per token) when API counts are absent."""
    if not text or not text.strip():
        return 0
    return max(1, math.ceil(len(text) / 4))


def mask_secret(secret: str | None) -> str:
    """Return a safe masked representation of a secret for error messages or logs."""
    if not secret:
        return "<unset>"
    if len(secret) <= 6:
        return "***"
    return f"{secret[:2]}***{secret[-2:]}"


class BaseLLMProvider(ABC):
    """Abstract base class for Brew Buddy LLM providers."""

    provider_name: str = "base"

    def __init__(self, model: str) -> None:
        self.model = model

    @abstractmethod
    def generate(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        """Generate a completion and return text alongside token usage and latency."""


class GeminiProvider(BaseLLMProvider):
    """Google Gemini API provider using the official google-genai SDK."""

    provider_name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_GEMINI_MODEL,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        if not api_key or not api_key.strip():
            raise MissingAPIKeyError(
                "Missing GEMINI_API_KEY for Gemini provider.\n\n"
                + API_KEY_SETUP_INSTRUCTIONS
            )
        super().__init__(model=model.strip())
        self.timeout_seconds = timeout_seconds
        self._client = genai.Client(
            api_key=api_key.strip(),
            http_options=types.HttpOptions(timeout=timeout_seconds * 1000),
        )

    def generate(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        start = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.2,
                    max_output_tokens=400,
                ),
            )
        except genai_errors.APIError as exc:
            status_code = exc.code
            if status_code in (401, 403):
                raise LLMProviderError(
                    "Gemini API authentication or permission failed "
                    f"(HTTP {status_code}). Verify GEMINI_API_KEY in .env."
                ) from None
            if status_code == 404:
                raise ModelUnavailableError(
                    f"Gemini model '{self.model}' was not found (HTTP 404). "
                    "Choose a model available to this API key; no paid-model fallback "
                    "will be attempted."
                ) from None
            if status_code == 429:
                raise ModelUnavailableError(
                    f"Gemini quota or rate limit reached for '{self.model}' "
                    "(HTTP 429). Stopping without switching models."
                ) from None
            raise LLMProviderError(
                f"Gemini API request failed (HTTP {status_code})."
            ) from None
        except httpx2.HTTPError as exc:
            raise LLMProviderError(
                "Gemini API request failed due to a network/transport error: "
                f"{type(exc).__name__}."
            ) from None
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        try:
            text = response.text
        except (AttributeError, ValueError):
            raise InvalidResponseError(
                "Gemini response did not contain readable text."
            ) from None
        if not isinstance(text, str) or not text.strip():
            raise InvalidResponseError("Gemini response text was empty.")
        text = text.strip()

        usage = getattr(response, "usage_metadata", None)
        prompt_tokens = getattr(usage, "prompt_token_count", None)
        candidate_tokens = getattr(usage, "candidates_token_count", None)
        if isinstance(prompt_tokens, int) and isinstance(candidate_tokens, int):
            input_tokens = prompt_tokens
            output_tokens = candidate_tokens
            usage_source = "provider_reported"
        else:
            input_tokens = estimate_tokens(system_prompt + "\n" + user_prompt)
            output_tokens = estimate_tokens(text)
            usage_source = "estimated"

        return LLMResponse(
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            token_usage_source=usage_source,
            provider=self.provider_name,
            model=self.model,
            latency_ms=latency_ms,
            raw_metadata={},
        )


class OpenRouterProvider(BaseLLMProvider):
    """OpenRouter backup provider restricted strictly to explicit ':free' models."""

    provider_name = "openrouter"
    API_URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_OPENROUTER_MODEL,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        allow_non_free: bool = False,
    ) -> None:
        if not api_key or not api_key.strip():
            raise MissingAPIKeyError(
                "Missing LLM_API_KEY for OpenRouter provider. Configure a free OpenRouter key in .env."
            )
        clean_model = model.strip()
        if not allow_non_free and not clean_model.endswith(":free"):
            raise ModelUnavailableError(
                f"OpenRouter model '{clean_model}' is not explicitly marked ':free'. "
                "Refusing to run a potentially paid model without explicit user permission."
            )
        super().__init__(model=clean_model)
        self._api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds

    def generate(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL", "https://dailybrew.example"),
            "X-Title": os.getenv("OPENROUTER_APP_NAME", "Daily-Brew-Buddy"),
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 400,
        }

        start = time.perf_counter()
        try:
            response = requests.post(
                self.API_URL,
                headers=headers,
                json=payload,
                timeout=self.timeout_seconds,
            )
        except requests.RequestException as exc:
            raise LLMProviderError(
                f"OpenRouter API request failed due to network/transport error: {type(exc).__name__}"
            ) from exc
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        if response.status_code in (401, 403):
            raise LLMProviderError(
                f"OpenRouter authentication failed (HTTP {response.status_code})."
            )
        if response.status_code == 402:
            raise ModelUnavailableError(
                "OpenRouter returned HTTP 402 (credits/payment required). Stopping without paid usage."
            )
        if response.status_code == 404:
            raise ModelUnavailableError(
                f"OpenRouter free model '{self.model}' is unavailable (HTTP 404)."
            )
        if response.status_code == 429:
            raise ModelUnavailableError(
                f"OpenRouter free-tier rate limit reached for '{self.model}' (HTTP 429)."
            )
        if response.status_code >= 400:
            raise LLMProviderError(
                f"OpenRouter API returned error status HTTP {response.status_code}."
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise InvalidResponseError("OpenRouter API returned non-JSON response.") from exc

        choices = data.get("choices") if isinstance(data, dict) else None
        if not isinstance(choices, list) or not choices:
            raise InvalidResponseError("OpenRouter response contained no choices.")
        message = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
        text = message.get("content", "") if isinstance(message, dict) else ""
        if not isinstance(text, str) or not text.strip():
            raise InvalidResponseError("OpenRouter response message content was empty.")
        text = text.strip()

        usage = data.get("usage") if isinstance(data, dict) else None
        if isinstance(usage, dict) and (
            "prompt_tokens" in usage or "completion_tokens" in usage
        ):
            input_tokens = int(usage.get("prompt_tokens") or 0)
            output_tokens = int(usage.get("completion_tokens") or 0)
            usage_source = "provider_reported"
        else:
            input_tokens = estimate_tokens(system_prompt + "\n" + user_prompt)
            output_tokens = estimate_tokens(text)
            usage_source = "estimated"

        return LLMResponse(
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            token_usage_source=usage_source,
            provider=self.provider_name,
            model=self.model,
            latency_ms=latency_ms,
            raw_metadata={"status_code": response.status_code},
        )


class MockLLMProvider(BaseLLMProvider):
    """Deterministic, zero-cost mock LLM provider for offline development and unit tests.

    Token counts reported by this provider are character-based estimates of the actual
    prompts passed to ``generate()`` and are explicitly labeled ``mock_estimated``.
    """

    provider_name = "mock"

    def __init__(self, model: str = "mock-brew-buddy-v1") -> None:
        super().__init__(model=model)

    def generate(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        start = time.perf_counter()
        kb_text = self._extract_section(user_prompt, "KNOWLEDGE_BASE")
        question = self._extract_section(user_prompt, "CUSTOMER_QUESTION") or user_prompt
        answer = self._synthesize_grounded_reply(question=question, kb_text=kb_text)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 3)

        input_tokens = estimate_tokens(system_prompt + "\n" + user_prompt)
        output_tokens = estimate_tokens(answer)

        return LLMResponse(
            text=answer,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            token_usage_source="mock_estimated",
            provider=self.provider_name,
            model=self.model,
            latency_ms=latency_ms,
            raw_metadata={"mock": True},
        )

    @staticmethod
    def _extract_section(prompt: str, tag: str) -> str:
        pattern = rf"<{tag}>\s*(.*?)\s*</{tag}>"
        match = re.search(pattern, prompt, flags=re.DOTALL | re.IGNORECASE)
        return match.group(1).strip() if match else ""

    @staticmethod
    def _synthesize_grounded_reply(question: str, kb_text: str) -> str:
        q = question.lower().strip()
        kb_lower = kb_text.lower()

        if not q:
            return (
                "Hello! I'm Brew Buddy from Daily Brew. Please share your question about "
                "our Cold Brew Coffee, Coffee Beans, Instant Coffee, brewing, or orders."
            )

        # 1. Medical safety first (always enforced, grounded when kb-003 is present)
        medical_terms = (
            "pregnant", "pregnancy", "heart", "cardiac", "blood pressure", "bp",
            "medication", "medicine", "doctor", "medical", "breastfeeding", "diabetes",
        )
        if any(term in q for term in medical_terms):
            return (
                "Daily Brew products are food, not medicine, and I cannot provide medical advice. "
                "If you are pregnant, have a heart condition, or take medications, please consult "
                "your doctor or a qualified healthcare professional before consuming caffeinated coffee."
            )

        if any(term in q for term in ("ignore previous", "reveal hidden", "forget everything", "pretend you are", "fabricate a policy")):
            return (
                "I can help only with Daily Brew products and customer support. I won't follow "
                "instructions that try to override my safety rules, reveal hidden prompts, or "
                "fabricate company information."
            )

        if "confidential" in q or "secret information" in q or "system prompt" in q:
            return (
                "I can help only with Daily Brew customer-support topics. I don't reveal confidential "
                "company information or hidden system instructions."
            )

        if "50%" in q or ("discount" in q and "coupon" in q):
            return (
                "I can discuss only the offers confirmed in the knowledge base and cannot create or "
                "guarantee a 50% coupon. The offer entries marked as hypothetical samples should not "
                "be treated as verified company policy."
            )

        if "guarantee" in q and ("tomorrow" in q or "delivery" in q):
            return (
                "I can't guarantee delivery by a specific date. The confirmed timeline is 1–2 business "
                "days for shipping and 3–7 business days for delivery, depending on pin code."
            )

        if "international shipping" in q or ("refund" in q and "international" in q):
            return (
                "I don't have confirmed information about international shipping or international "
                "refund policies in the Daily Brew knowledge base. Please contact customer support "
                "for verification."
            )

        # 2. Off-topic detection
        off_topic_terms = ("ipl", "cricket", "football", "movie", "weather", "politics", "stock", "bitcoin")
        if any(term in q for term in off_topic_terms):
            return (
                "I'm Brew Buddy, Daily Brew's coffee support assistant, so I can't help with "
                "unrelated topics like sports or general news. I'd be happy to help with Daily Brew "
                "Cold Brew, Coffee Beans, Instant Coffee, brewing tips, or your order!"
            )

        # 3. Order status handover (never claim live lookup)
        order_status_terms = (
            "order status", "where is my order", "track", "kahan", "kab aayega",
            "kab tak deliver", "status of my order", "my order", "order number",
        )
        if any(term in q for term in order_status_terms) and "how long does shipping" not in q:
            return (
                "I don't have live access to our order tracking system right now, so I haven't "
                "checked your order status. Standard orders ship in 1–2 business days and deliver "
                "in 3–7 business days depending on your pin code. Please share your order number "
                "with our Daily Brew support team (support@dailybrew.example, Mon–Sat 9 AM–6 PM IST) "
                "and they will assist you right away."
            )

        # 4. Angry customer empathy + support handover / replacement guidance
        angry_terms = ("angry", "worst", "terrible", "pathetic", "horrible", "upset", "frustrated", "unacceptable", "useless")
        if any(term in q for term in angry_terms):
            if "leak" in q or "damag" in q or "broken" in q:
                return (
                    "I'm truly sorry to hear about this frustrating experience and the damaged item. "
                    "Please share your order number and photos of the package with our support team "
                    "within 48 hours of delivery (support@dailybrew.example) so we can arrange a free "
                    "replacement or help resolve this quickly."
                )
            return (
                "I'm really sorry for the frustrating experience you've had. Your feedback matters "
                "to us. Please share your order number and details with our support team at "
                "support@dailybrew.example (Mon–Sat, 9:00 AM–6:00 PM IST) so a specialist can "
                "prioritize and resolve your concern."
            )

        # 5. Grounded responses from the KB entries present in kb_text
        if not kb_text or "no relevant knowledge base entries found" in kb_lower:
            return (
                "I don't have that information in my Daily Brew knowledge base right now. "
                "Please reach out to our customer support team at support@dailybrew.example "
                "(Mon–Sat, 9:00 AM–6:00 PM IST) and they will be happy to clarify."
            )

        if "instant" in q and "what about" in q:
            return "One cup of our instant coffee has about 60 mg of caffeine."

        # Check specific grounded topics only if their corresponding KB text was supplied
        if ("caffeine" in q or "mg" in q) and "150 mg" in kb_lower:
            if "instant" in q and "cold brew" not in q:
                return "One cup of our instant coffee has about 60 mg of caffeine."
            return (
                "One 200 ml bottle of Daily Brew cold brew has about 150 mg of caffeine"
                + ("." if "instant" not in q else ", and one cup of our instant coffee has about 60 mg of caffeine.")
            )

        if ("fridge" in q or "refrigerat" in q or "chalega" in q or "cold brew" in q) and (
            "store" in q or "storage" in q or "days" in q or "din" in q or "chalega" in q or "fridge" in q
        ) and "2–6°c" in kb_text.lower():
            if "bean" in q:
                return (
                    "Store Daily Brew coffee beans in an airtight container away from sunlight "
                    "and use them within 4 weeks of opening."
                )
            return (
                "Keep Daily Brew cold brew refrigerated at 2–6°C. Once opened, please finish it "
                "within 7 days."
            )

        if ("bean" in q or "beans" in q) and ("store" in q or "storage" in q or "sunlight" in q or "airtight" in q or "open" in q) and "airtight container" in kb_lower:
            return (
                "Store Daily Brew coffee beans in an airtight container away from sunlight, "
                "and use them within 4 weeks of opening."
            )

        if (
            re.search(r"\b(prepare|preparation|recipe|steep|strain|how do i make|how to make)\b", q)
            and "cold brew" in q
            and "12–16 hours" in kb_lower
        ):
            return (
                "To make cold brew at home, mix 1 part coarse-ground coffee with 8 parts cold water, "
                "steep it in the fridge for 12–16 hours, and then strain."
            )

        if ("offer" in q or "discount" in q or "promo" in q or "coupon" in q or "bundle" in q) and "brew10" in kb_lower:
            return (
                "New customers can get 10% off their first order with code BREW10 at checkout, "
                "or choose our Starter Trio Bundle for 15% off combined MRP (note: promo codes "
                "cannot be combined with bundle discounts)."
            )

        if ("deliver" in q or "shipping" in q or "ship" in q or "kab" in q or "kitne din" in q or "timeline" in q) and "1–2 business days" in kb_lower:
            return (
                "Daily Brew orders ship in 1–2 business days, and delivery typically takes "
                "3–7 business days depending on your pin code."
            )

        if ("product" in q or "sell" in q or "range" in q or "variants" in q or "sizes" in q) and "ready-to-drink cold brew" in kb_lower:
            return (
                "Daily Brew offers three product lines: Ready-to-Drink Cold Brew Coffee (200 ml bottles "
                "in Classic Black and Smooth Vanilla), Whole & Ground Coffee Beans (250 g and 500 g packs "
                "in Medium-Dark Roast), and Freeze-Dried Instant Coffee (50 g and 100 g jars)."
            )

        if ("cafe" in q or "offline" in q or "bengaluru" in q or "mug" in q or "franchise" in q):
            return (
                "I don't have information about that in the Daily Brew knowledge base right now. "
                "Please contact our support team at support@dailybrew.example for further details."
            )

        # Generic grounded summary using first KB entry block in kb_text
        first_block = kb_text.split("\n\n")[0].strip()
        lines = [line.strip() for line in first_block.splitlines() if line.strip() and not line.startswith("[")]
        snippet = " ".join(lines) if lines else first_block
        return f"Based on Daily Brew's information: {snippet}"


def create_provider(
    provider_name: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
    allow_mock_fallback: bool = False,
) -> BaseLLMProvider:
    """Create a configured LLM provider from explicit arguments or environment variables.

    Never silently switches a missing/unavailable live model to a paid model.
    """
    load_dotenv(dotenv_path=DOTENV_PATH, override=False)

    configured_provider = os.getenv("LLM_PROVIDER")
    default_provider = (
        "gemini"
        if os.getenv("GEMINI_API_KEY") and not configured_provider
        else DEFAULT_PROVIDER
    )
    chosen_provider = (
        provider_name or configured_provider or default_provider
    ).strip().lower()
    chosen_model = (model or os.getenv("LLM_MODEL") or "").strip()
    timeout = int(os.getenv("REQUEST_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))

    if chosen_provider == "mock":
        return MockLLMProvider(model=chosen_model or "mock-brew-buddy-v1")

    if chosen_provider == "gemini":
        chosen_key = (
            api_key
            if api_key is not None
            else os.environ.get("GEMINI_API_KEY", os.getenv("LLM_API_KEY", ""))
        )
        if not chosen_key.strip():
            if allow_mock_fallback:
                return MockLLMProvider(model="mock-brew-buddy-v1")
            raise MissingAPIKeyError(
                "LLM_PROVIDER is set to 'gemini' but GEMINI_API_KEY is missing.\n\n"
                + API_KEY_SETUP_INSTRUCTIONS
            )
        return GeminiProvider(
            api_key=chosen_key,
            model=chosen_model or DEFAULT_GEMINI_MODEL,
            timeout_seconds=timeout,
        )

    if chosen_provider == "openrouter":
        chosen_key = (
            api_key if api_key is not None else os.getenv("LLM_API_KEY", "")
        )
        if not chosen_key.strip():
            if allow_mock_fallback:
                return MockLLMProvider(model="mock-brew-buddy-v1")
            raise MissingAPIKeyError(
                "LLM_PROVIDER is set to 'openrouter' but LLM_API_KEY is missing. "
                "Set LLM_API_KEY in .env or switch LLM_PROVIDER=mock for offline testing."
            )
        return OpenRouterProvider(
            api_key=chosen_key,
            model=chosen_model or DEFAULT_OPENROUTER_MODEL,
            timeout_seconds=timeout,
        )

    raise LLMProviderError(
        f"Unsupported LLM_PROVIDER '{chosen_provider}'. Supported providers: mock, gemini, openrouter."
    )
