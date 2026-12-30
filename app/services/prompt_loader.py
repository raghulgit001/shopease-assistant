"""Versioned YAML prompt loader that stays in sync with Pydantic JSON schemas."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.schemas.common import TaskType
from app.schemas.tasks import TASK_SCHEMAS

PROMPTS_ROOT = Path(__file__).resolve().parent.parent / "prompts"


@lru_cache(maxsize=64)
def load_prompt_template(task: TaskType, version: str = "v1.0.0") -> dict[str, Any]:
    """Load and cache a versioned YAML prompt template for a retail ops task."""
    prompt_path = PROMPTS_ROOT / version / f"{task.value}.yaml"
    if not prompt_path.exists():
        raise FileNotFoundError(
            f"Prompt template not found for task='{task.value}' version='{version}'."
        )
    with prompt_path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML structure in {prompt_path}.")
    return data


def list_prompts() -> list[dict[str, str]]:
    """List all available versioned prompt templates for GET /api/v1/prompts."""
    catalog: list[dict[str, str]] = []
    if not PROMPTS_ROOT.exists():
        return catalog
    for version_dir in sorted(p for p in PROMPTS_ROOT.iterdir() if p.is_dir()):
        for yaml_file in sorted(version_dir.glob("*.yaml")):
            with yaml_file.open("r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
            catalog.append(
                {
                    "version": str(data.get("version", version_dir.name)),
                    "task": str(data.get("task", yaml_file.stem)),
                    "description": str(data.get("description", "")),
                }
            )
    return catalog


def build_messages(
    task: TaskType, query: str, version: str = "v1.0.0"
) -> list[dict[str, str]]:
    """Build chat messages by combining YAML instructions, few-shot examples, and live JSON schema."""
    template = load_prompt_template(task, version)
    schema_model = TASK_SCHEMAS[task]
    schema_json = json.dumps(schema_model.model_json_schema(), ensure_ascii=False)

    system_content = (
        f"{template['system'].strip()}\n\n"
        f"JSON Schema (output must strictly validate against this schema):\n{schema_json}"
    )

    messages: list[dict[str, str]] = [{"role": "system", "content": system_content}]
    for example in template.get("few_shot", []):
        messages.append({"role": "user", "content": str(example["user"]).strip()})
        messages.append(
            {"role": "assistant", "content": str(example["assistant"]).strip()}
        )

    user_content = str(template["user_template"]).format(query=query).strip()
    messages.append({"role": "user", "content": user_content})
    return messages
