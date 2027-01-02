# ShopEase Assistant — Retail Intelligence API (Module 01)

[![CI](https://github.com/raghulgit001/shopease-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/raghulgit001/shopease-assistant/actions/workflows/ci.yml)

Containerized **FastAPI** service that answers retail operations queries with **Pydantic-validated JSON**, a **versioned prompt library (`v1.0.0`)**, a **cost guardrail**, **structured JSON logs**, and a **3-way LLM toggle** (`Demo (Offline)` / `OpenRouter (Free)` / `Your Own API Key`).

Built as **Module 01 (`D02` — From Prompt to Production API)** of the FDE Academy Oct 2026 Curriculum.

---

## Architecture

```mermaid
flowchart LR
    UI["Operations Desk UI\n(ui/index.html)"] -->|"POST /api/v1/query"| API["FastAPI Gateway\n(app/main.py)"]
    API --> Cost["Cost Guardrail\n(MAX_COST_PER_REQUEST_USD)"]
    Cost --> Prompts["Versioned Prompts\n(app/prompts/v1.0.0/*.yaml)"]
    Prompts --> LLM["3-Way LLM Client\n(demo / openrouter / BYOK)"]
    LLM --> Val["Pydantic v2 Validator\n& Bounded Retry Loop"]
    Val -->|"Valid JSON + Telemetry"| API
    API --> Logs["Structured JSON Logs\n(secrets redacted)"]
```

## 3-Way LLM Execution Mode

| Mode | How it works | Cost |
| :--- | :--- | :--- |
| **`Demo (Offline)`** *(default)* | Deterministic, Pydantic-validated sample responses for all 5 tasks (auto-detects human escalation keywords) | **\$0** (no API key needed) |
| **`OpenRouter (Free)`** | Calls OpenRouter using your server `.env` `OPENROUTER_API_KEY` (default: `google/gemma-4-26b-a4b-it:free`) | **\$0** (free tier) or paid model |
| **`Your Own API Key`** | Per-request key pasted in the UI (kept in memory only — never stored or logged) | Your provider key |

## Quick Start

### Option 1 — Run with Docker (recommended)
```bash
docker compose up --build
```
Open:
- **Operations Desk UI:** `http://localhost:8080`
- **Interactive Swagger Docs:** `http://localhost:8080/docs`

### Option 2 — Run locally with Python
```bash
pip install -r requirements.txt
cp .env.example .env   # optional — only needed for live OpenRouter mode
uvicorn app.main:app --reload --port 8080
```

## API Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service status, version, default mode, and key-configured boolean |
| `GET` | `/api/v1/prompts` | List all 5 versioned retail operations prompts (`v1.0.0`) |
| `POST` | `/api/v1/query` | Run one of the 5 tasks → validated JSON, `requires_human_agent`, telemetry |
| `POST` | `/api/v1/cost-estimate` | Project per-ticket, daily, and monthly LLM cost (default: 10,000 tickets/day) |

## Verification & Evidence

- **Regression suite:** `pytest -v` → **9 / 9 passed** (`tests/test_api.py`)
- **Smoke test:** `python tests/smoke_test.py http://127.0.0.1:8080` → **5 / 5 passed**
  - `GET /health` (`v1.0.0`, `mode=demo`)
  - `GET /api/v1/prompts` (5 prompts)
  - `POST /api/v1/cost-estimate` (`$47.25/mo` for 10k tickets/day on `openai/gpt-4o-mini`)
  - `POST /api/v1/query` (`support_reply` + `escalation_digest` human handoff)
- **GitHub Actions CI:** Passing on Python 3.12 (offline `demo` mode)

## Cloud-Agnostic Deployment ("Package Once, Run Anywhere")

The exact same `Dockerfile` runs on Local Docker, **Google Cloud Run**, and **AWS App Runner** (listens on `${PORT:-8080}`).

### Google Cloud Run (Starter Tier project: `marklar-formula-s3zd3`, region: `asia-east1`)
```bash
pip install --target ./vendor --platform manylinux2014_x86_64 --implementation cp --python-version 3.13 --only-binary=:all: -r requirements.txt --quiet
CLOUDSDK_CORE_INTERACTIVE_UX_STYLE=OFF gcloud alpha run deploy shopease-assistant \
  --project=marklar-formula-s3zd3 \
  --source . --no-build --base-image=python313 --run-upload \
  --region=asia-east1 --allow-unauthenticated \
  --max=1 --no-cpu-boost \
  --update-env-vars PYTHONPATH=./vendor:. \
  --labels=managed-by=antigravity --quiet
```

### AWS App Runner + ECR + CloudWatch
*(Optional proof deployment to be added after circling back with IAM credentials.)*

## Secrets Hygiene (`.env.example` vs `.env`)

- **`.env.example`** is a blank template included in the repo and submission `.zip`.
- **`.env`** is your private local file holding a real `OPENROUTER_API_KEY`. It is excluded by `.gitignore` and `.dockerignore` and must **never** be committed or zipped.

## Repository Structure

```text
shopease-assistant/
├── app/
│   ├── main.py              # FastAPI gateway
│   ├── config.py            # Environment & .env settings
│   ├── schemas/             # Pydantic v2 contracts & 5 task schemas (with human handoff)
│   ├── prompts/v1.0.0/      # Versioned YAML prompt templates
│   └── services/            # Prompt loader, cost guardrail, 3-way LLM client, retry validator, JSON logger
├── ui/index.html            # Standalone Operations Desk UI
├── tests/
│   ├── test_api.py          # 9-test pytest regression suite
│   └── smoke_test.py        # Standalone stdlib smoke test
├── docs/
│   ├── costing_sheet.md     # 10,000 tickets/day token economics sheet
│   └── system_design.md     # Module 01 architecture & RAPID assumptions
├── .github/workflows/ci.yml # GitHub Actions CI
├── Dockerfile               # Cloud-agnostic container
├── docker-compose.yml       # One-command local run
├── .dockerignore
├── .gcloudignore
├── .env.example
├── .gitignore
├── Procfile
├── pyproject.toml
└── requirements.txt
```
