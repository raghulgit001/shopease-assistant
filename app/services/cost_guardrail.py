"""Token estimation, model pricing table, and per-request cost guardrail."""

import math
from typing import Any

# USD per 1,000,000 tokens (illustrative reference rates matching docs/costing_sheet.md)
MODEL_PRICING: dict[str, dict[str, float]] = {
    "google/gemma-4-26b-a4b-it:free": {"input": 0.0, "output": 0.0},
    "google/gemma-4-31b-it:free": {"input": 0.0, "output": 0.0},
    "nvidia/nemotron-3.5-lightning:free": {"input": 0.0, "output": 0.0},
    "openai/gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "openai/gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o": {"input": 2.50, "output": 10.00},
}

DEFAULT_PAID_RATES = {"input": 0.50, "output": 1.50}


class BudgetExceededError(RuntimeError):
    """Raised when estimated request cost exceeds MAX_COST_PER_REQUEST_USD."""


def estimate_tokens(text: str) -> int:
    """Lightweight heuristic token counter (~4 characters per token)."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def get_model_rates(model: str) -> dict[str, float]:
    """Return input/output USD rates per 1M tokens for a given model name."""
    if model.endswith(":free") or model == "demo-mock-v1":
        return {"input": 0.0, "output": 0.0}
    return MODEL_PRICING.get(model, DEFAULT_PAID_RATES)


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Compute estimated USD cost for a single call."""
    rates = get_model_rates(model)
    cost = (input_tokens / 1_000_000) * rates["input"] + (
        output_tokens / 1_000_000
    ) * rates["output"]
    return round(cost, 8)


def enforce_budget(
    model: str,
    input_tokens: int,
    max_output_tokens: int,
    max_cost_per_request_usd: float,
) -> float:
    """Check pre-flight estimated cost against the configured per-request budget cap."""
    estimated = estimate_cost_usd(model, input_tokens, max_output_tokens)
    if estimated > max_cost_per_request_usd:
        raise BudgetExceededError(
            f"Estimated cost ${estimated:.6f} for model '{model}' exceeds "
            f"MAX_COST_PER_REQUEST_USD (${max_cost_per_request_usd:.6f})."
        )
    return estimated


def estimate_daily_cost(
    model: str,
    daily_tickets: int = 10_000,
    avg_input_tokens: int = 450,
    avg_output_tokens: int = 150,
) -> dict[str, Any]:
    """Project per-ticket, daily, and monthly (30-day) LLM cost for planning."""
    per_ticket = estimate_cost_usd(model, avg_input_tokens, avg_output_tokens)
    daily = round(per_ticket * daily_tickets, 4)
    monthly = round(daily * 30, 2)
    return {
        "model": model,
        "daily_tickets": daily_tickets,
        "avg_input_tokens": avg_input_tokens,
        "avg_output_tokens": avg_output_tokens,
        "rates_per_1m_usd": get_model_rates(model),
        "cost_per_ticket_usd": per_ticket,
        "daily_cost_usd": daily,
        "monthly_cost_usd": monthly,
    }
