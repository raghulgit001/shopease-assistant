"""Shared API request/response contracts for ShopEase Retail Intelligence API."""

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LLMMode(str, Enum):
    """Execution mode selected per request or via environment default."""

    DEMO = "demo"
    OPENROUTER = "openrouter"
    BYOK = "byok"


class TaskType(str, Enum):
    """Supported ShopEase retail operations query types."""

    SUPPORT_REPLY = "support_reply"
    RETURN_ELIGIBILITY = "return_eligibility"
    ORDER_EXCEPTION = "order_exception"
    INVENTORY_ALERT = "inventory_alert"
    ESCALATION_DIGEST = "escalation_digest"


class QueryRequest(BaseModel):
    """Standard request envelope accepted by POST /api/v1/query."""

    model_config = ConfigDict(str_strip_whitespace=True)

    task: TaskType = Field(..., description="Which retail operations task to run.")
    query: str = Field(
        ...,
        min_length=5,
        max_length=4000,
        description="Retail operations ticket, order note, or alert text.",
    )
    prompt_version: str = Field(
        default="v1.0.0",
        pattern=r"^v\d+\.\d+\.\d+$",
        description="Semantic version of the prompt template to use.",
    )
    mode: LLMMode = Field(
        default=LLMMode.DEMO,
        description="LLM mode: demo (offline), openrouter (server key), or byok.",
    )
    model: str | None = Field(
        default=None,
        max_length=120,
        description="Optional model override (used in openrouter/byok modes).",
    )
    provider: str | None = Field(
        default=None,
        max_length=40,
        description="Optional provider name for BYOK mode (e.g., openrouter, openai).",
    )
    api_key: str | None = Field(
        default=None,
        repr=False,
        exclude=True,
        description="Per-request BYOK key. Kept in memory only; never logged or stored.",
    )


class Telemetry(BaseModel):
    """Per-request execution metrics returned alongside structured output."""

    input_tokens: int = Field(..., ge=0)
    output_tokens: int = Field(..., ge=0)
    latency_ms: int = Field(..., ge=0)
    cost_usd: float = Field(..., ge=0.0)
    retries: int = Field(default=0, ge=0)


class QueryResponse(BaseModel):
    """Standard response envelope returned by POST /api/v1/query."""

    request_id: str
    task: TaskType
    prompt_version: str
    mode: LLMMode
    model: str
    requires_human_agent: bool = Field(
        default=False,
        description="True when the case should be routed directly to a human support agent.",
    )
    handoff_reason: str | None = Field(
        default=None,
        description="Short explanation when human handoff is required.",
    )
    data: dict[str, Any]
    telemetry: Telemetry
