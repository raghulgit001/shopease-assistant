"""Strict Pydantic v2 output schemas for the 5 ShopEase retail operations tasks."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import TaskType


class HumanHandoffMixin(BaseModel):
    """Reusable human-escalation fields present on every task output."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    requires_human_agent: bool = Field(
        default=False,
        description="Set true when confidence is low, policy is unclear, or the customer asks for a human.",
    )
    handoff_reason: str | None = Field(
        default=None,
        max_length=240,
        description="Reason to route to a human support agent (null if AI can handle).",
    )


class SupportReplyOutput(HumanHandoffMixin):
    """Structured triage and draft reply for customer support tickets."""

    category: Literal[
        "damaged_item",
        "delivery_delay",
        "billing_issue",
        "product_question",
        "return_request",
        "other",
    ]
    priority: Literal["low", "medium", "high", "urgent"]
    sentiment: Literal["positive", "neutral", "frustrated", "angry"]
    recommended_action: str = Field(..., min_length=3, max_length=200)
    draft_reply: str = Field(..., min_length=10, max_length=1000)


class ReturnEligibilityOutput(HumanHandoffMixin):
    """Structured return/refund eligibility check against retail policy rules."""

    eligible: bool
    policy_reason: str = Field(..., min_length=5, max_length=300)
    recommended_option: Literal[
        "full_refund",
        "replacement",
        "store_credit",
        "deny_return",
        "manual_review",
    ]
    required_evidence: list[str] = Field(default_factory=list, max_length=5)


class OrderExceptionOutput(HumanHandoffMixin):
    """Structured summary for shipping, payment, or fulfillment exceptions."""

    exception_type: Literal[
        "lost_in_transit",
        "damaged_package",
        "address_mismatch",
        "payment_hold",
        "split_shipment_missing",
        "other",
    ]
    severity: Literal["low", "medium", "high", "critical"]
    likely_root_cause: str = Field(..., min_length=5, max_length=250)
    next_step: str = Field(..., min_length=5, max_length=250)
    customer_impact: str = Field(..., min_length=5, max_length=200)


class InventoryAlertOutput(HumanHandoffMixin):
    """Structured summary for low-stock and stockout risk alerts."""

    sku_or_product: str = Field(..., min_length=2, max_length=120)
    stock_risk_level: Literal["low", "moderate", "high", "critical"]
    estimated_stockout_window: str = Field(..., min_length=3, max_length=100)
    restock_recommendation: str = Field(..., min_length=5, max_length=250)
    affected_channels: list[str] = Field(default_factory=list, max_length=6)


class EscalationDigestOutput(HumanHandoffMixin):
    """Structured digest for multi-issue escalations and executive summaries."""

    urgency: Literal["low", "medium", "high", "critical"]
    key_issues: list[str] = Field(..., min_length=1, max_length=6)
    summary: str = Field(..., min_length=10, max_length=500)
    assigned_team: Literal[
        "tier1_support",
        "returns_desk",
        "logistics_ops",
        "billing_team",
        "trust_and_safety",
        "human_supervisor",
    ]


TASK_SCHEMAS: dict[TaskType, type[HumanHandoffMixin]] = {
    TaskType.SUPPORT_REPLY: SupportReplyOutput,
    TaskType.RETURN_ELIGIBILITY: ReturnEligibilityOutput,
    TaskType.ORDER_EXCEPTION: OrderExceptionOutput,
    TaskType.INVENTORY_ALERT: InventoryAlertOutput,
    TaskType.ESCALATION_DIGEST: EscalationDigestOutput,
}
