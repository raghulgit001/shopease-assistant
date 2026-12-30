"""Standalone end-to-end smoke test script for ShopEase Retail Intelligence API.

Uses Python standard library only so it runs against localhost, Docker, Cloud Run, or AWS.

Usage:
    python tests/smoke_test.py http://127.0.0.1:8000
    python tests/smoke_test.py https://your-service-url.run.app
"""

import json
import sys
import urllib.error
import urllib.request


def _get_json(url: str) -> tuple[int, dict]:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _post_json(url: str, payload: dict) -> tuple[int, dict]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def run_smoke_test(base_url: str) -> int:
    base = base_url.rstrip("/")
    checks = []

    try:
        status, health = _get_json(f"{base}/health")
        assert status == 200 and health.get("status") == "healthy", health
        checks.append(f"PASS: GET /health ({health.get('version')}, mode={health.get('default_mode')})")

        status, prompts = _get_json(f"{base}/api/v1/prompts")
        assert status == 200 and prompts.get("count") == 5, prompts
        checks.append(f"PASS: GET /api/v1/prompts ({prompts.get('count')} prompts)")

        status, ce = _post_json(
            f"{base}/api/v1/cost-estimate",
            {
                "model": "openai/gpt-4o-mini",
                "daily_tickets": 10000,
                "avg_input_tokens": 450,
                "avg_output_tokens": 150,
            },
        )
        assert status == 200 and ce.get("monthly_cost_usd", 0) > 0, ce
        checks.append(f"PASS: POST /api/v1/cost-estimate (${ce['monthly_cost_usd']}/mo)")

        status, q1 = _post_json(
            f"{base}/api/v1/query",
            {
                "task": "support_reply",
                "prompt_version": "v1.0.0",
                "query": "Order #SE-4821 arrived with a cracked jar.",
                "mode": "demo",
            },
        )
        assert status == 200 and q1.get("data", {}).get("category") == "damaged_item", q1
        checks.append(f"PASS: POST /api/v1/query [support_reply] (req={q1['request_id']})")

        status, q2 = _post_json(
            f"{base}/api/v1/query",
            {
                "task": "escalation_digest",
                "prompt_version": "v1.0.0",
                "query": "Double charged and demanding a human supervisor now.",
                "mode": "demo",
            },
        )
        assert status == 200 and q2.get("requires_human_agent") is True, q2
        checks.append(f"PASS: POST /api/v1/query [human handoff] (req={q2['request_id']})")
    except (AssertionError, urllib.error.HTTPError, Exception) as exc:
        for line in checks:
            print(line)
        print(f"FAIL: {exc}")
        return 1

    for line in checks:
        print(line)
    print("\nALL SMOKE TESTS PASSED")
    return 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    raise SystemExit(run_smoke_test(target))
