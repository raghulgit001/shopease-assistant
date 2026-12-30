"""Regression test suite for ShopEase Retail Intelligence API (Module 01).

Runs with `pytest -v` (zero API keys required — uses offline Demo mode).
"""

import asyncio
import json

from fastapi import HTTPException

from app.main import (
    CostEstimateRequest,
    cost_estimate,
    get_prompts,
    health,
    run_query,
)
from app.schemas import LLMMode, QueryRequest, TaskType
from app.services import (
    BudgetExceededError,
    LLMCallResult,
    enforce_budget,
    log_event,
    run_with_validation_and_retry,
)


def _run(coro):
    return asyncio.run(coro)


def test_health_endpoint_no_secrets():
    data = _run(health())
    assert data["status"] == "healthy"
    assert data["version"] == "v1.0.0"
    assert data["default_mode"] in {"demo", "openrouter", "byok"}
    assert isinstance(data["openrouter_key_configured"], bool)
    assert "sk-or-" not in json.dumps(data)


def test_prompts_catalog_lists_all_five_tasks():
    data = _run(get_prompts())
    assert data["count"] == 5
    tasks = {entry["task"] for entry in data["prompts"]}
    assert tasks == {t.value for t in TaskType}


def test_cost_estimate_10k_tickets_per_day():
    data = _run(
        cost_estimate(
            CostEstimateRequest(
                model="openai/gpt-4o-mini",
                daily_tickets=10_000,
                avg_input_tokens=450,
                avg_output_tokens=150,
            )
        )
    )
    assert abs(data["daily_cost_usd"] - 1.575) < 0.01
    assert abs(data["monthly_cost_usd"] - 47.25) < 0.05


def test_all_five_tasks_return_validated_json_in_demo_mode():
    for task in TaskType:
        resp = _run(
            run_query(
                QueryRequest(
                    task=task,
                    query="Order #SE-4821 arrived damaged and customer needs assistance.",
                    mode=LLMMode.DEMO,
                )
            )
        )
        assert resp.task == task
        assert resp.mode == LLMMode.DEMO
        assert resp.prompt_version == "v1.0.0"
        assert resp.telemetry.retries == 0
        assert resp.telemetry.cost_usd == 0.0
        assert isinstance(resp.data, dict)
        assert "requires_human_agent" in resp.data


def test_human_handoff_triggered_on_escalation_keywords():
    resp = _run(
        run_query(
            QueryRequest(
                task=TaskType.ESCALATION_DIGEST,
                query="Customer billed twice and demanding a human supervisor immediately.",
                mode=LLMMode.DEMO,
            )
        )
    )
    assert resp.requires_human_agent is True
    assert resp.handoff_reason is not None
    assert len(resp.handoff_reason) > 5


def test_cost_guardrail_blocks_oversized_paid_prompt():
    assert enforce_budget("google/gemma-4-26b-a4b-it:free", 10_000, 512, 0.01) == 0.0
    try:
        enforce_budget("openai/gpt-4o", 100_000, 2_000, 0.01)
        raise AssertionError("Expected BudgetExceededError for oversized paid prompt")
    except BudgetExceededError:
        pass


def test_validator_recovers_from_invalid_json_and_fences():
    calls = {"n": 0}

    def flaky_llm(_msgs):
        calls["n"] += 1
        if calls["n"] == 1:
            return LLMCallResult(
                raw_text="not valid json",
                model="mock-flaky",
                input_tokens=10,
                output_tokens=5,
            )
        fenced = (
            "```json\n"
            '{"category":"damaged_item","priority":"high","sentiment":"frustrated",'
            '"recommended_action":"ship_replacement",'
            '"draft_reply":"Sorry your order arrived damaged, sending a replacement!",'
            '"requires_human_agent":false,"handoff_reason":null}\n'
            "```"
        )
        return LLMCallResult(
            raw_text=fenced,
            model="mock-flaky",
            input_tokens=20,
            output_tokens=30,
        )

    validated, in_tok, out_tok, retries, model_used = run_with_validation_and_retry(
        task=TaskType.SUPPORT_REPLY,
        initial_messages=[{"role": "user", "content": "damaged item"}],
        invoke_fn=flaky_llm,
        max_retries=2,
    )
    assert retries == 1
    assert in_tok == 30
    assert out_tok == 35
    assert model_used == "mock-flaky"
    assert validated.requires_human_agent is False


def test_byok_missing_key_returns_http_502():
    try:
        _run(
            run_query(
                QueryRequest(
                    task=TaskType.SUPPORT_REPLY,
                    query="Check my order status please.",
                    mode=LLMMode.BYOK,
                )
            )
        )
        raise AssertionError("Expected HTTPException for missing BYOK key")
    except HTTPException as exc:
        assert exc.status_code == 502


def test_secrets_never_appear_in_repr_or_logs():
    fake_secret = "sk-or-test-secret-do-not-leak"
    req = QueryRequest(
        task=TaskType.SUPPORT_REPLY,
        query="Test secret redaction",
        mode=LLMMode.BYOK,
        api_key=fake_secret,
    )
    assert fake_secret not in repr(req)
    assert "api_key" not in req.model_dump()

    log_line = log_event(
        "secret_test",
        api_key=fake_secret,
        nested={"authorization": f"Bearer {fake_secret}"},
    )
    assert fake_secret not in log_line
    assert "[REDACTED]" in log_line
