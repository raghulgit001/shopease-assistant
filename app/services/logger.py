"""Structured JSON logger ready for Cloud Run logs and AWS CloudWatch."""

import json
import sys
from datetime import datetime, timezone
from typing import Any

REDACTED_KEYS = {"api_key", "authorization", "openrouter_api_key", "token", "secret"}


def _sanitize(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip or redact any sensitive fields so secrets never reach stdout logs."""
    cleaned: dict[str, Any] = {}
    for key, value in payload.items():
        if key.lower() in REDACTED_KEYS:
            cleaned[key] = "[REDACTED]"
        elif isinstance(value, dict):
            cleaned[key] = _sanitize(value)
        else:
            cleaned[key] = value
    return cleaned


def log_event(event: str, **fields: Any) -> str:
    """Emit a single-line structured JSON log to stdout and return the serialized line."""
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **_sanitize(fields),
    }
    line = json.dumps(record, ensure_ascii=False, default=str)
    print(line, file=sys.stdout, flush=True)
    return line
