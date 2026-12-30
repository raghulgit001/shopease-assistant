"""Centralized environment settings for ShopEase Retail Intelligence API."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

from app.schemas.common import LLMMode

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def _load_dotenv_if_present(path: Path = ENV_FILE) -> None:
    """Minimal .env loader that never overwrites existing environment variables."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class Settings(BaseModel):
    """Typed application settings loaded from environment variables / local .env."""

    llm_mode: LLMMode = Field(default=LLMMode.DEMO)
    llm_model: str = Field(default="google/gemma-4-26b-a4b-it:free")
    openrouter_api_key: str | None = Field(default=None, repr=False)
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1/chat/completions"
    )
    openai_base_url: str = Field(default="https://api.openai.com/v1/chat/completions")
    max_cost_per_request_usd: float = Field(default=0.01, ge=0.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    request_timeout_seconds: int = Field(default=30, ge=5, le=120)
    app_version: str = Field(default="v1.0.0")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache Settings once per process."""
    _load_dotenv_if_present()
    raw_mode = os.getenv("LLM_MODE", LLMMode.DEMO.value).strip().lower()
    try:
        mode = LLMMode(raw_mode)
    except ValueError:
        mode = LLMMode.DEMO

    raw_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    api_key = (
        raw_key
        if raw_key and raw_key != "your_openrouter_api_key_here"
        else None
    )

    return Settings(
        llm_mode=mode,
        llm_model=os.getenv("LLM_MODEL", "google/gemma-4-26b-a4b-it:free").strip(),
        openrouter_api_key=api_key,
        max_cost_per_request_usd=float(os.getenv("MAX_COST_PER_REQUEST_USD", "0.01")),
        max_retries=int(os.getenv("MAX_RETRIES", "2")),
        request_timeout_seconds=int(os.getenv("REQUEST_TIMEOUT_SECONDS", "30")),
    )
