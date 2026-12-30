# ShopEase Assistant — Module 01 System Design

**Module 01 Build (`D02`):** Retail Intelligence API  
**Client:** ShopEase · Operations Desk  
**Status:** Piece 1 complete (repo setup, secrets hygiene, token economics)

## Architecture Overview

- **Operations Web UI (`ui/`)**: Standalone interface supporting a **3-way LLM execution mode toggle**:
  1. `Demo (Offline)` — zero-config deterministic Pydantic-validated JSON (default when no server key is set)
  2. `OpenRouter (Free)` — server-configured key using `google/gemma-4-26b-a4b-it:free`
  3. `Your Own API Key` — per-request key sent in memory only (never stored or logged on the server)
- **FastAPI Gateway (`app/main.py`)**: Typed REST contracts (`/health`, `/api/v1/prompts`, `/api/v1/query`, `/api/v1/cost-estimate`).
- **Versioned Prompt Library (`app/prompts/v1.0.0/`)**: System, user, and few-shot templates for 5 retail operations queries.
- **Cost Guardrail & Validation (`app/services/`)**: Pre-flight token estimator, `MAX_COST_PER_REQUEST_USD` fuse, Pydantic v2 validation with bounded retries, and structured JSON logs.

## Cloud-Agnostic Deployment Plan ("Package Once, Run Anywhere")

The exact same `Dockerfile` runs across three targets:
1. **Local Docker** (`docker compose up --build`) for offline grading & downloads.
2. **Google Cloud Run** — always-on public HTTPS link (\$0 free tier) for reviewers.
3. **AWS App Runner + ECR + CloudWatch** — temporary deploy for syllabus proof screenshots & logs, then paused/deleted to preserve credits.

## RAPID Assumptions (Module 01)

- No end-user login/auth in Module 01 (single-tenant operations MVP).
- Real secrets never enter Git or the submission `.zip`; only `.env.example` is tracked.
- Modules 02–09 will evolve this same repository incrementally (`workflows/`, `rag/`, `tools/`, etc.).
