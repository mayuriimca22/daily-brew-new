"""Evaluation runner for comparing Baseline vs. Optimized Brew Buddy."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from chatbot import baseline, optimized
from chatbot.knowledge_loader import PROJECT_ROOT, load_kb
from chatbot.llm_provider import BaseLLMProvider, LLMProviderError, create_provider

DEFAULT_QUESTIONS_PATH = PROJECT_ROOT / "eval" / "questions.txt"
DEFAULT_RESULTS_DIR = PROJECT_ROOT / "results"

# Reference exchange rate for hypothetical cost projection if paid rates were ever used.
USD_TO_INR = 85.0


def load_questions(questions_path: str | Path | None = None) -> list[str]:
    """Load evaluation questions from a newline-delimited text file."""
    path = Path(questions_path) if questions_path is not None else DEFAULT_QUESTIONS_PATH
    if not path.exists():
        raise FileNotFoundError(f"Evaluation questions file not found: {path}")

    lines = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    return lines


def compute_cost_inr(
    input_tokens: float,
    output_tokens: float,
    input_price_per_million_usd: float = 0.0,
    output_price_per_million_usd: float = 0.0,
    usd_to_inr: float = USD_TO_INR,
) -> float:
    """Compute API cost in INR using the assignment's per-million token formula."""
    input_cost_usd = (input_tokens * input_price_per_million_usd) / 1_000_000.0
    output_cost_usd = (output_tokens * output_price_per_million_usd) / 1_000_000.0
    return round((input_cost_usd + output_cost_usd) * usd_to_inr, 6)


def _summarize_runs(
    records: list[dict[str, Any]],
    provider: BaseLLMProvider,
    mode: str,
    is_free_tier: bool = True,
) -> dict[str, Any]:
    count = len(records)
    if count == 0:
        return {"mode": mode, "total_questions": 0}

    total_in = sum(r["input_tokens"] for r in records)
    total_out = sum(r["output_tokens"] for r in records)
    avg_in = round(total_in / count, 2)
    avg_out = round(total_out / count, 2)
    avg_latency = round(sum(r["latency_ms"] for r in records) / count, 2)
    llm_calls = sum(1 for r in records if r.get("llm_called"))

    usage_sources = sorted({r["token_usage_source"] for r in records})
    if provider.provider_name == "mock":
        measurement_status = "mock_provider_measurement_not_live_api"
    elif "provider_reported" in usage_sources:
        measurement_status = "actual_api_provider_reported"
    else:
        measurement_status = "actual_api_estimated_tokens"

    avg_cost_inr = 0.0 if is_free_tier else compute_cost_inr(avg_in, avg_out)
    cost_per_1000_inr = round(avg_cost_inr * 1000.0, 4)

    return {
        "mode": mode,
        "provider": provider.provider_name,
        "model": provider.model,
        "measurement_status": measurement_status,
        "token_usage_sources": usage_sources,
        "is_free_tier_or_mock": is_free_tier,
        "total_questions": count,
        "llm_calls_made": llm_calls,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "avg_input_tokens": avg_in,
        "avg_output_tokens": avg_out,
        "avg_latency_ms": avg_latency,
        "actual_payable_cost_per_1000_inr": cost_per_1000_inr,
        "manual_good_answers_out_of_15": None,
        "manual_evaluation_note": "Populate manual GOOD/BAD review against eval/expected.md.",
    }


def run_evaluation(
    provider: BaseLLMProvider | None = None,
    questions_path: str | Path | None = None,
    results_dir: str | Path | None = None,
    question_limit: int | None = None,
) -> dict[str, Any]:
    """Run both baseline and optimized chatbots on the same evaluation questions."""
    active_provider = provider if provider is not None else create_provider(provider_name="mock")
    questions = load_questions(questions_path)
    if question_limit is not None:
        if question_limit < 1:
            raise ValueError("question_limit must be at least 1.")
        questions = questions[:question_limit]
    kb_entries = load_kb()

    out_dir = Path(results_dir) if results_dir is not None else DEFAULT_RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    baseline_records: list[dict[str, Any]] = []
    optimized_records: list[dict[str, Any]] = []

    for idx, question in enumerate(questions, start=1):
        b_res = baseline.answer(question=question, kb_entries=kb_entries, provider=active_provider)
        b_res["question_number"] = idx
        baseline_records.append(b_res)

        o_res = optimized.answer(question=question, kb_entries=kb_entries, provider=active_provider)
        o_res["question_number"] = idx
        optimized_records.append(o_res)

    baseline_payload = {
        "summary": _summarize_runs(baseline_records, active_provider, mode="baseline"),
        "results": baseline_records,
    }
    optimized_payload = {
        "summary": _summarize_runs(optimized_records, active_provider, mode="optimized"),
        "results": optimized_records,
    }

    (out_dir / "results_baseline.json").write_text(
        json.dumps(baseline_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (out_dir / "results_optimized.json").write_text(
        json.dumps(optimized_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return {
        "baseline": baseline_payload,
        "optimized": optimized_payload,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Daily Brew Brew Buddy evaluation.")
    parser.add_argument(
        "--provider",
        default="mock",
        choices=["mock", "gemini", "openrouter"],
        help="LLM provider to run evaluation with (default: mock).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Optional model override for the chosen provider.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Evaluate only the first N questions from eval/questions.txt.",
    )
    args = parser.parse_args()

    try:
        if args.limit is not None and args.limit < 1:
            parser.error("--limit must be at least 1.")
        provider = create_provider(provider_name=args.provider, model=args.model)
        report = run_evaluation(provider=provider, question_limit=args.limit)
    except LLMProviderError as exc:
        print(f"Evaluation stopped: {exc}")
        raise SystemExit(1) from None
    b_sum = report["baseline"]["summary"]
    o_sum = report["optimized"]["summary"]

    print("=== Daily Brew Evaluation Summary ===")
    print(f"Provider: {b_sum['provider']} | Model: {b_sum['model']}")
    print(f"Measurement status: {b_sum['measurement_status']}")
    print(
        f"Baseline  -> Avg In: {b_sum['avg_input_tokens']} | Avg Out: {b_sum['avg_output_tokens']} "
        f"| LLM calls: {b_sum['llm_calls_made']}/{b_sum['total_questions']} "
        f"| Avg Latency: {b_sum['avg_latency_ms']} ms"
    )
    print(
        f"Optimized -> Avg In: {o_sum['avg_input_tokens']} | Avg Out: {o_sum['avg_output_tokens']} "
        f"| LLM calls: {o_sum['llm_calls_made']}/{o_sum['total_questions']} "
        f"| Avg Latency: {o_sum['avg_latency_ms']} ms"
    )


if __name__ == "__main__":
    main()
