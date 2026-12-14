"""Tests for LLM providers, mocked HTTP failures, chatbot comparison, and optional live API."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx2
import pytest
from google.genai import errors as genai_errors

from chatbot import baseline, evaluation, optimized
from chatbot.knowledge_loader import load_kb
import chatbot.llm_provider as llm_provider
from chatbot.llm_provider import (
    GeminiProvider,
    InvalidResponseError,
    LLMProviderError,
    MissingAPIKeyError,
    MockLLMProvider,
    ModelUnavailableError,
    OpenRouterProvider,
    create_provider,
    mask_secret,
)


def test_missing_api_key_raises_with_instructions_and_no_secret_leak(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("LLM_API_KEY", "")

    with pytest.raises(MissingAPIKeyError) as exc_info:
        create_provider()

    msg = str(exc_info.value)
    assert "Google AI Studio" in msg
    assert "GEMINI_API_KEY" in msg
    assert ".env" in msg

    with pytest.raises(MissingAPIKeyError):
        GeminiProvider(api_key="")

    with pytest.raises(MissingAPIKeyError):
        OpenRouterProvider(api_key="   ")


def test_mask_secret_never_returns_full_key() -> None:
    fake_key = "AIzaSyExampleSecretValue12345"
    masked = mask_secret(fake_key)
    assert fake_key not in masked
    assert masked == "AI***45"


def test_openrouter_rejects_non_free_model_by_default() -> None:
    with pytest.raises(ModelUnavailableError):
        OpenRouterProvider(api_key="dummy-key", model="openai/gpt-4o")


def test_gemini_provider_handles_mocked_success_and_usage_metadata() -> None:
    fake_response = SimpleNamespace(
        text="Keep refrigerated at 2–6°C.",
        usage_metadata=SimpleNamespace(
            prompt_token_count=120,
            candidates_token_count=12,
        ),
    )
    with patch("chatbot.llm_provider.genai.Client") as mock_client_factory:
        mock_client = mock_client_factory.return_value
        mock_client.models.generate_content.return_value = fake_response
        provider = GeminiProvider(api_key="secret-test-key", model="gemini-3.1-flash-lite")
        result = provider.generate("system", "user")

    assert result.text == "Keep refrigerated at 2–6°C."
    assert result.input_tokens == 120
    assert result.output_tokens == 12
    assert result.token_usage_source == "provider_reported"
    assert mock_client_factory.call_args.kwargs["api_key"] == "secret-test-key"
    call = mock_client.models.generate_content.call_args
    assert call.kwargs["model"] == "gemini-3.1-flash-lite"
    assert call.kwargs["contents"] == "user"
    assert call.kwargs["config"].system_instruction == "system"
    assert "secret-test-key" not in repr(result)


def test_gemini_provider_estimates_tokens_when_usage_metadata_absent() -> None:
    fake_response = SimpleNamespace(text="Hello from Brew Buddy!", usage_metadata=None)
    with patch("chatbot.llm_provider.genai.Client") as mock_client_factory:
        mock_client_factory.return_value.models.generate_content.return_value = fake_response
        provider = GeminiProvider(api_key="secret-test-key", model="gemini-3.1-flash-lite")
        result = provider.generate("sys", "usr")

    assert result.token_usage_source == "estimated"
    assert result.input_tokens > 0
    assert result.output_tokens > 0


@pytest.mark.parametrize(
    "response",
    [None, SimpleNamespace(text=""), SimpleNamespace(text="   ")],
)
def test_gemini_provider_rejects_invalid_api_responses(response) -> None:
    with patch("chatbot.llm_provider.genai.Client") as mock_client_factory:
        mock_client_factory.return_value.models.generate_content.return_value = response
        provider = GeminiProvider(api_key="secret-test-key")
        with pytest.raises(InvalidResponseError):
            provider.generate("sys", "usr")


def test_gemini_provider_handles_quota_and_auth_errors_without_exposing_key() -> None:
    with patch("chatbot.llm_provider.genai.Client") as mock_client_factory:
        mock_client_factory.return_value.models.generate_content.side_effect = (
            genai_errors.APIError(404, {"error": {"message": "model not found"}})
        )
        provider = GeminiProvider(api_key="secret-test-key")
        with pytest.raises(ModelUnavailableError):
            provider.generate("sys", "usr")

    with patch("chatbot.llm_provider.genai.Client") as mock_client_factory:
        mock_client_factory.return_value.models.generate_content.side_effect = (
            genai_errors.APIError(429, {"error": {"message": "quota exceeded"}})
        )
        provider = GeminiProvider(api_key="secret-test-key")
        with pytest.raises(ModelUnavailableError):
            provider.generate("sys", "usr")

    with patch("chatbot.llm_provider.genai.Client") as mock_client_factory:
        mock_client_factory.return_value.models.generate_content.side_effect = (
            genai_errors.APIError(403, {"error": {"message": "permission denied"}})
        )
        provider = GeminiProvider(api_key="secret-test-key")
        with pytest.raises(LLMProviderError) as exc_info:
            provider.generate("sys", "usr")
        assert "secret-test-key" not in str(exc_info.value)

    with patch("chatbot.llm_provider.genai.Client") as mock_client_factory:
        mock_client_factory.return_value.models.generate_content.side_effect = (
            httpx2.TimeoutException("timed out")
        )
        provider = GeminiProvider(api_key="secret-test-key")
        with pytest.raises(LLMProviderError):
            provider.generate("sys", "usr")


def test_gemini_provider_loads_gemini_api_key_from_root_dotenv(
    monkeypatch,
    tmp_path: Path,
) -> None:
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "LLM_PROVIDER=gemini\nGEMINI_API_KEY=dotenv-test-key\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(llm_provider, "DOTENV_PATH", dotenv_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "gemini")

    with patch("chatbot.llm_provider.genai.Client") as mock_client_factory:
        provider = create_provider()

    assert isinstance(provider, GeminiProvider)
    assert mock_client_factory.call_args.kwargs["api_key"] == "dotenv-test-key"


def test_gemini_key_selects_gemini_when_provider_is_not_explicitly_configured(
    monkeypatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "environment-test-key")
    monkeypatch.setenv("LLM_PROVIDER", "")
    with patch("chatbot.llm_provider.genai.Client") as mock_client_factory:
        provider = create_provider()

    assert isinstance(provider, GeminiProvider)
    assert mock_client_factory.call_args.kwargs["api_key"] == "environment-test-key"


def test_baseline_vs_optimized_mock_token_reduction_and_eval_runner(tmp_path: Path) -> None:
    kb_entries = load_kb()
    provider = MockLLMProvider()

    q = "How much caffeine is there in a 200 ml cold brew bottle compared to instant coffee?"
    b_res = baseline.answer(q, kb_entries=kb_entries, provider=provider)
    o_res = optimized.answer(q, kb_entries=kb_entries, provider=provider)

    assert len(b_res["kb_entries_used"]) == len(kb_entries)
    assert len(o_res["kb_entries_used"]) <= 3
    assert o_res["input_tokens"] < b_res["input_tokens"]
    assert "150 mg" in o_res["answer"]

    questions = evaluation.load_questions()
    assert len(questions) == 20

    report = evaluation.run_evaluation(provider=provider, results_dir=tmp_path)
    assert (tmp_path / "results_baseline.json").exists()
    assert (tmp_path / "results_optimized.json").exists()
    assert report["baseline"]["summary"]["total_questions"] == 20
    assert report["optimized"]["summary"]["total_questions"] == 20
    assert (
        report["optimized"]["summary"]["avg_input_tokens"]
        < report["baseline"]["summary"]["avg_input_tokens"]
    )

    original_questions_report = evaluation.run_evaluation(
        provider=provider,
        results_dir=tmp_path / "original-15",
        question_limit=15,
    )
    assert original_questions_report["baseline"]["summary"]["total_questions"] == 15
    assert original_questions_report["optimized"]["summary"]["total_questions"] == 15


def test_baseline_reuses_configured_provider_for_generation() -> None:
    provider = MockLLMProvider()
    with (
        patch("chatbot.baseline.create_provider", return_value=provider) as create,
        patch("chatbot.baseline.call_llm", wraps=baseline.call_llm) as call,
    ):
        baseline.answer("How should I store cold brew?", kb_entries=load_kb())

    create.assert_called_once_with()
    assert call.call_args.kwargs["provider"] is provider


def test_evaluation_cli_reports_provider_errors_without_traceback(
    monkeypatch,
    capsys,
) -> None:
    monkeypatch.setattr(sys, "argv", ["chatbot.evaluation", "--provider", "gemini"])
    monkeypatch.setattr(
        evaluation,
        "create_provider",
        MagicMock(side_effect=ModelUnavailableError("Gemini quota reached.")),
    )

    with pytest.raises(SystemExit) as exc_info:
        evaluation.main()

    assert exc_info.value.code == 1
    assert "Gemini quota reached." in capsys.readouterr().out


@pytest.mark.live_api
def test_live_api_integration_optional() -> None:
    if os.getenv("RUN_LIVE_API_TESTS") != "1":
        pytest.skip("Live API integration test skipped: set RUN_LIVE_API_TESTS=1.")

    try:
        provider = create_provider(provider_name="gemini")
    except MissingAPIKeyError:
        pytest.skip("Live API integration test skipped: configure GEMINI_API_KEY in root .env.")
    res = optimized.answer(
        "How should I store Daily Brew cold brew?",
        provider=provider,
    )
    assert res["llm_called"] is True
    assert res["input_tokens"] > 0
    assert "2–6" in res["answer"] or "7 days" in res["answer"]
