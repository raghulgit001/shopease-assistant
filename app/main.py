"""FastAPI gateway for the ShopEase Retail Intelligence API (Module 01)."""

import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.config import get_settings
from app.schemas import LLMMode, QueryRequest, QueryResponse, TaskType, Telemetry
from app.schemas.tasks import TASK_SCHEMAS
from app.services import (
    BudgetExceededError,
    LLMProviderError,
    OutputValidationError,
    call_llm,
    enforce_budget,
    estimate_cost_usd,
    estimate_daily_cost,
    estimate_tokens,
    log_event,
    run_with_validation_and_retry,
)

UI_INDEX_FILE = Path(__file__).resolve().parent.parent / "ui" / "index.html"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
MAX_EXPECTED_OUTPUT_TOKENS = 512

TASK_DESCRIPTIONS: dict[TaskType, str] = {
    TaskType.SUPPORT_REPLY: "Triage a customer support message and draft a concise, empathetic reply.",
    TaskType.RETURN_ELIGIBILITY: "Check return or refund eligibility and list required evidence.",
    TaskType.ORDER_EXCEPTION: "Summarize shipping, fulfillment, or payment exceptions with next steps.",
    TaskType.INVENTORY_ALERT: "Assess low-stock or stockout risk alerts and suggest restock actions.",
    TaskType.ESCALATION_DIGEST: "Condense complex multi-issue escalations and route to the right team.",
}


class CostEstimateRequest(BaseModel):
    """Input payload for POST /api/v1/cost-estimate."""

    model: str = Field(default="openai/gpt-4o-mini", min_length=2, max_length=120)
    daily_tickets: int = Field(default=10_000, ge=1, le=10_000_000)
    avg_input_tokens: int = Field(default=450, ge=1, le=200_000)
    avg_output_tokens: int = Field(default=150, ge=1, le=32_000)


app = FastAPI(
    title="ShopEase Retail Intelligence API",
    version="v1.0.0",
    description=(
        "Containerized FastAPI service that answers retail operations queries with "
        "Pydantic-validated JSON, versioned prompts, cost guardrails, structured logs, "
        "and a 3-way LLM mode toggle (demo / openrouter / BYOK)."
    ),
)


def _safe_build_messages(task: TaskType, query: str, version: str) -> list[dict[str, str]]:
    """Use the YAML prompt loader when PyYAML is available, else build directly from schema."""
    try:
        from app.services.prompt_loader import build_messages

        return build_messages(task, query, version)
    except ModuleNotFoundError:
        import json

        schema_json = json.dumps(TASK_SCHEMAS[task].model_json_schema(), ensure_ascii=False)
        return [
            {
                "role": "system",
                "content": (
                    "You are the ShopEase Retail Operations Assistant. Return ONLY a valid JSON "
                    f"object matching this JSON Schema:\n{schema_json}"
                ),
            },
            {"role": "user", "content": query},
        ]


def _safe_list_prompts() -> list[dict[str, str]]:
    """List prompts from YAML catalog, with a schema-backed fallback if PyYAML is absent."""
    try:
        from app.services.prompt_loader import list_prompts

        prompts = list_prompts()
        if prompts:
            return prompts
    except ModuleNotFoundError:
        pass
    return [
        {
            "version": "v1.0.0",
            "task": task.value,
            "description": TASK_DESCRIPTIONS[task],
        }
        for task in TaskType
    ]


@app.get("/", include_in_schema=False)
async def serve_ui() -> FileResponse:
    """Serve the standalone Operations Desk web interface."""
    if not UI_INDEX_FILE.exists():
        raise HTTPException(status_code=404, detail="UI file not found.")
    return FileResponse(UI_INDEX_FILE)


@app.get("/health")
async def health() -> dict[str, Any]:
    """Liveness and readiness check (never exposes secret values)."""
    settings = get_settings()
    return {
        "status": "healthy",
        "service": "shopease-retail-intelligence-api",
        "version": settings.app_version,
        "default_mode": settings.llm_mode.value,
        "default_model": settings.llm_model,
        "openrouter_key_configured": bool(settings.openrouter_api_key),
        "max_cost_per_request_usd": settings.max_cost_per_request_usd,
    }


@app.get("/api/v1/prompts")
async def get_prompts() -> dict[str, Any]:
    """Return all available versioned retail operations prompt templates."""
    prompts = _safe_list_prompts()
    return {"count": len(prompts), "prompts": prompts}


@app.post("/api/v1/cost-estimate")
async def cost_estimate(payload: CostEstimateRequest) -> dict[str, Any]:
    """Project per-ticket, daily, and monthly LLM cost."""
    return estimate_daily_cost(
        model=payload.model,
        daily_tickets=payload.daily_tickets,
        avg_input_tokens=payload.avg_input_tokens,
        avg_output_tokens=payload.avg_output_tokens,
    )


@app.post("/api/v1/query", response_model=QueryResponse)
async def run_query(request: QueryRequest) -> QueryResponse:
    """Execute one of the 5 retail operations tasks and return validated JSON + telemetry."""
    settings = get_settings()
    request_id = f"req_{uuid.uuid4().hex[:10]}"
    start = time.perf_counter()

    effective_model = (
        "demo-mock-v1"
        if request.mode == LLMMode.DEMO
        else (request.model or settings.llm_model).strip()
    )

    try:
        messages = _safe_build_messages(
            task=request.task,
            query=request.query,
            version=request.prompt_version,
        )
    except FileNotFoundError as exc:
        log_event("query_error", request_id=request_id, task=request.task.value, error=str(exc))
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    est_input_tokens = sum(estimate_tokens(m["content"]) for m in messages)

    if request.mode != LLMMode.DEMO:
        try:
            enforce_budget(
                model=effective_model,
                input_tokens=est_input_tokens,
                max_output_tokens=MAX_EXPECTED_OUTPUT_TOKENS,
                max_cost_per_request_usd=settings.max_cost_per_request_usd,
            )
        except BudgetExceededError as exc:
            log_event(
                "budget_blocked",
                request_id=request_id,
                task=request.task.value,
                mode=request.mode.value,
                model=effective_model,
                estimated_input_tokens=est_input_tokens,
            )
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    def _invoke(msgs: list[dict[str, str]]):
        return call_llm(
            mode=request.mode,
            task=request.task,
            query=request.query,
            messages=msgs,
            settings=settings,
            model_override=request.model,
            provider_override=request.provider,
            byok_api_key=request.api_key,
        )

    try:
        validated, in_tokens, out_tokens, retries_used, model_used = (
            run_with_validation_and_retry(
                task=request.task,
                initial_messages=messages,
                invoke_fn=_invoke,
                max_retries=settings.max_retries,
            )
        )
    except LLMProviderError as exc:
        log_event(
            "provider_error",
            request_id=request_id,
            task=request.task.value,
            mode=request.mode.value,
            model=effective_model,
            error=str(exc),
        )
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except OutputValidationError as exc:
        log_event(
            "validation_failed",
            request_id=request_id,
            task=request.task.value,
            mode=request.mode.value,
            model=effective_model,
            error=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    latency_ms = int((time.perf_counter() - start) * 1000)
    cost_usd = estimate_cost_usd(model_used, in_tokens, out_tokens)

    log_event(
        "query_completed",
        request_id=request_id,
        task=request.task.value,
        prompt_version=request.prompt_version,
        mode=request.mode.value,
        model=model_used,
        input_tokens=in_tokens,
        output_tokens=out_tokens,
        latency_ms=latency_ms,
        cost_usd=cost_usd,
        retries=retries_used,
        requires_human_agent=validated.requires_human_agent,
        status="ok",
    )

    return QueryResponse(
        request_id=request_id,
        task=request.task,
        prompt_version=request.prompt_version,
        mode=request.mode,
        model=model_used,
        requires_human_agent=validated.requires_human_agent,
        handoff_reason=validated.handoff_reason,
        data=validated.model_dump(),
        telemetry=Telemetry(
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            retries=retries_used,
        ),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_, exc: Exception) -> JSONResponse:
    """Return clean JSON on unexpected errors without leaking internals."""
    log_event("unhandled_error", error=type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Check structured logs for details."},
    )
