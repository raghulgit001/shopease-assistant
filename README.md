# ShopEase Assistant — Retail Intelligence API (Module 01)

Containerized FastAPI service that answers retail operations queries with **Pydantic-validated JSON**, a **versioned prompt library**, a **cost guardrail**, structured logs, and a **3-way LLM toggle** (`Demo (Offline)` / `OpenRouter (Free)` / `Your Own API Key`).

> **Status:** Piece 1 complete (repo structure, secrets hygiene, and token economics sheet).

## Folder Structure

```text
shopease-assistant/
├── app/
│   ├── schemas/           # Piece 2: Pydantic v2 request/response contracts
│   ├── prompts/v1.0.0/    # Piece 2: Versioned retail operations prompts
│   └── services/          # Piece 3: LLM client, retries, cost guardrail, logger
├── ui/                    # Piece 4: Operations Desk web UI
├── tests/                 # Piece 5: pytest regression suite & smoke test
├── docs/
│   ├── costing_sheet.md   # 10,000 tickets/day token economics & model choice
│   └── system_design.md   # Architecture, cloud-agnostic plan & RAPID assumptions
├── .github/workflows/     # Piece 5: GitHub Actions CI
├── .env.example           # Safe template (copy to .env locally for live mode)
├── .gitignore
└── requirements.txt
```

## Quick Notes on Secrets (`.env.example` vs `.env`)

- **`.env.example`** is a blank template included in this repo so you know which settings the app uses.
- **`.env`** is your private local file containing a real `OPENROUTER_API_KEY`. It is listed in `.gitignore`, so it is **never** pushed to GitHub.
