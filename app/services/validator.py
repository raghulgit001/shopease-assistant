"""JSON extraction, strict Pydantic v2 validation, and bounded retry/repair loop."""

import json
import re
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from app.schemas.common import TaskType
from app.schemas.tasks import TASK_SCHEMAS, HumanHandoffMixin
from app.services.llm_client import LLMCallResult


class OutputValidationError(RuntimeError):
    """Raised when the model fails schema validation after all retries."""


def extract_json_text(raw_text: str) -> str:
    """Extract a raw JSON object string, stripping markdown code fences if present."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def run_with_validation_and_retry(
    *,
    task: TaskType,
    initial_messages: list[dict[str, str]],
    invoke_fn: Callable[[list[dict[str, str]]], LLMCallResult],
    max_retries: int = 2,
) -> tuple[HumanHandoffMixin, int, int, int, str]:
    """Validate LLM output against TASK_SCHEMAS[task] with bounded error-feedback retries.

    Returns: (validated_model, total_input_tokens, total_output_tokens, retries_used, model_used)
    """
    schema_cls = TASK_SCHEMAS[task]
    messages = list(initial_messages)
    total_in = 0
    total_out = 0
    last_error = ""
    last_model = "unknown"

    for attempt in range(max_retries + 1):
        result = invoke_fn(messages)
        total_in += result.input_tokens
        total_out += result.output_tokens
        last_model = result.model

        json_text = extract_json_text(result.raw_text)
        try:
            payload: Any = json.loads(json_text)
            validated = schema_cls.model_validate(payload)
            return validated, total_in, total_out, attempt, last_model
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = str(exc)[:600]
            if attempt < max_retries:
                messages = messages + [
                    {"role": "assistant", "content": result.raw_text},
                    {
                        "role": "user",
                        "content": (
                            "Your previous response did not validate against the required JSON schema. "
                            f"Error:\n{last_error}\n"
                            "Return ONLY the corrected raw JSON object with no markdown fences."
                        ),
                    },
                ]

    raise OutputValidationError(
        f"Failed to produce valid JSON for task '{task.value}' after "
        f"{max_retries + 1} attempts. Last error: {last_error}"
    )
