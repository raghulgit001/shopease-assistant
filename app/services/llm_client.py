"""3-way LLM client router supporting demo (offline), openrouter (server key), and BYOK."""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from app.config import Settings
from app.schemas.common import LLMMode, TaskType
from app.services.cost_guardrail import estimate_tokens

ESCALATION_KEYWORDS = (
    "human",
    "real person",
    "agent",
    "supervisor",
    "manager",
    "lawyer",
    "legal",
    "lawsuit",
    "chargeback",
    "fraud",
    "scam",
)


class LLMProviderError(RuntimeError):
    """Raised when an upstream LLM API call fails or is misconfigured."""


@dataclass
class LLMCallResult:
    """Raw completion response and usage counts returned by the client."""

    raw_text: str
    model: str
    input_tokens: int
    output_tokens: int


def _needs_human_handoff(query: str) -> tuple[bool, str | None]:
    """Detect obvious escalation phrases for realistic offline demo responses."""
    lowered = query.lower()
    for kw in ESCALATION_KEYWORDS:
        if kw in lowered:
            return (
                True,
                f"Query mentions '{kw}' — routed directly to a human support agent.",
            )
    return False, None


def _build_demo_payload(task: TaskType, query: str) -> dict[str, Any]:
    """Deterministic, schema-valid sample outputs for offline Demo mode."""
    handoff, reason = _needs_human_handoff(query)
    snippet = query[:80].strip()

    if task == TaskType.SUPPORT_REPLY:
        lowered = query.lower()
        if "damaged" in lowered or "cracked" in lowered or "broken" in lowered:
            category, priority, sentiment = "damaged_item", "high", "frustrated"
            action = "verify_photo_and_ship_replacement"
            reply = (
                "I'm really sorry your item arrived damaged. Please share a quick photo "
                "and we'll arrange a free replacement right away."
            )
        elif "delay" in lowered or "late" in lowered or "where" in lowered:
            category, priority, sentiment = "delivery_delay", "medium", "frustrated"
            action = "check_carrier_tracking_and_update_eta"
            reply = (
                "Thanks for reaching out about the delay. I'm checking the latest carrier "
                "scan now and will send you an updated delivery ETA."
            )
        elif "bill" in lowered or "charge" in lowered or "double" in lowered:
            category, priority, sentiment = "billing_issue", "high", "angry"
            action = "verify_payment_ledger_and_refund_duplicate"
            reply = (
                "I'm sorry for the billing trouble. Our team is checking the payment "
                "records and will resolve any duplicate charge promptly."
            )
        else:
            category, priority, sentiment = "product_question", "low", "neutral"
            action = "send_standard_help_response"
            reply = (
                "Thanks for contacting ShopEase support! Here's what we found for your "
                f"request: '{snippet}'. Let us know if you'd like further help."
            )
        return {
            "category": category,
            "priority": "urgent" if handoff else priority,
            "sentiment": "angry" if handoff else sentiment,
            "recommended_action": "escalate_to_human_agent" if handoff else action,
            "draft_reply": (
                "I'm connecting you directly with a ShopEase support specialist right now "
                "so they can assist you personally."
                if handoff
                else reply
            ),
            "requires_human_agent": handoff,
            "handoff_reason": reason,
        }

    if task == TaskType.RETURN_ELIGIBILITY:
        unopened = "unopened" in query.lower() or "sealed" in query.lower()
        return {
            "eligible": False if handoff else unopened or "within" in query.lower(),
            "policy_reason": (
                "Requires policy specialist review before approving an exception."
                if handoff
                else "Eligible under standard 14-day return window pending order verification."
            ),
            "recommended_option": "manual_review" if handoff else ("full_refund" if unopened else "replacement"),
            "required_evidence": ["order_number", "product_condition_photo"],
            "requires_human_agent": handoff,
            "handoff_reason": reason,
        }

    if task == TaskType.ORDER_EXCEPTION:
        return {
            "exception_type": "lost_in_transit" if "lost" in query.lower() or "stuck" in query.lower() else "damaged_package",
            "severity": "critical" if handoff else "high",
            "likely_root_cause": "Carrier transit delay or sorting hub scan gap.",
            "next_step": "Initiate carrier trace and notify customer with reshipment options.",
            "customer_impact": "Delayed delivery affecting customer satisfaction.",
            "requires_human_agent": handoff,
            "handoff_reason": reason,
        }

    if task == TaskType.INVENTORY_ALERT:
        critical = handoff or "0 units" in query.lower() or "out of stock" in query.lower()
        return {
            "sku_or_product": "SKU-DEMO-101",
            "stock_risk_level": "critical" if critical else "high",
            "estimated_stockout_window": "< 48 hours" if critical else "~3 days",
            "restock_recommendation": "Expedite warehouse transfer and pause active promo spend until PO arrives.",
            "affected_channels": ["web", "mobile_app"],
            "requires_human_agent": handoff,
            "handoff_reason": reason,
        }

    return {
        "urgency": "critical" if handoff else "high",
        "key_issues": [
            f"Reported issue: {snippet}",
            "Requires operational follow-up and customer update",
        ],
        "summary": (
            f"Demo escalation digest for: '{snippet}'. "
            + ("Flagged for immediate human supervisor review." if handoff else "Ready for ops desk triage.")
        ),
        "assigned_team": "human_supervisor" if handoff else "tier1_support",
        "requires_human_agent": handoff,
        "handoff_reason": reason,
    }


def _call_openai_compatible(
    url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    timeout_seconds: int,
    extra_headers: dict[str, str] | None = None,
) -> LLMCallResult:
    """Call an OpenAI-compatible chat completions endpoint using Python stdlib."""
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 512,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    if extra_headers:
        headers.update(extra_headers)

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:300]
        raise LLMProviderError(f"Upstream LLM HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise LLMProviderError(f"Upstream LLM connection error: {exc}") from exc

    choices = body.get("choices") or []
    if not choices:
        raise LLMProviderError("Upstream LLM returned no choices.")
    raw_text = str(choices[0].get("message", {}).get("content", "")).strip()

    usage = body.get("usage") or {}
    in_tokens = int(usage.get("prompt_tokens") or sum(estimate_tokens(m["content"]) for m in messages))
    out_tokens = int(usage.get("completion_tokens") or estimate_tokens(raw_text))
    return LLMCallResult(
        raw_text=raw_text,
        model=str(body.get("model") or model),
        input_tokens=in_tokens,
        output_tokens=out_tokens,
    )


def call_llm(
    *,
    mode: LLMMode,
    task: TaskType,
    query: str,
    messages: list[dict[str, str]],
    settings: Settings,
    model_override: str | None = None,
    provider_override: str | None = None,
    byok_api_key: str | None = None,
) -> LLMCallResult:
    """Route a completion request according to the 3-way LLM mode."""
    if mode == LLMMode.DEMO:
        demo_json = json.dumps(_build_demo_payload(task, query), ensure_ascii=False)
        in_tok = sum(estimate_tokens(m["content"]) for m in messages)
        out_tok = estimate_tokens(demo_json)
        return LLMCallResult(
            raw_text=demo_json,
            model="demo-mock-v1",
            input_tokens=in_tok,
            output_tokens=out_tok,
        )

    target_model = (model_override or settings.llm_model).strip()

    if mode == LLMMode.OPENROUTER:
        if not settings.openrouter_api_key:
            raise LLMProviderError(
                "OPENROUTER_API_KEY is not configured on the server. "
                "Switch to Demo (Offline) mode or use Your Own API Key."
            )
        return _call_openai_compatible(
            url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key,
            model=target_model,
            messages=messages,
            timeout_seconds=settings.request_timeout_seconds,
            extra_headers={"X-Title": "ShopEase Retail Intelligence API"},
        )

    if mode == LLMMode.BYOK:
        if not byok_api_key or not byok_api_key.strip():
            raise LLMProviderError("BYOK mode requires an API key for this request.")
        provider = (provider_override or "openrouter").strip().lower()
        url = (
            settings.openai_base_url
            if provider == "openai"
            else settings.openrouter_base_url
        )
        return _call_openai_compatible(
            url=url,
            api_key=byok_api_key.strip(),
            model=target_model,
            messages=messages,
            timeout_seconds=settings.request_timeout_seconds,
            extra_headers={"X-Title": "ShopEase Retail Intelligence API"}
            if provider != "openai"
            else None,
        )

    raise LLMProviderError(f"Unsupported LLM mode: {mode}")
