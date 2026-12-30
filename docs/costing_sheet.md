# Token Economics & Model Costing Sheet

**Feature:** ShopEase Support-Reply & Retail Operations Triage  
**Volume Assumption:** **10,000 tickets/day** (**300,000 tickets/month**, 30 days)  
**Formula:**  
`cost = (input_tokens / 1,000,000 × input_rate) + (output_tokens / 1,000,000 × output_rate)`

## Traffic & Token Assumptions

| Metric | Value |
| :--- | :--- |
| Daily tickets | `10,000` |
| Monthly tickets (30 days) | `300,000` |
| Avg input tokens / ticket (system prompt + few-shot + query) | `450` |
| Avg output tokens / ticket (validated JSON response) | `150` |
| Daily input tokens | `4.5M` (`135M / month`) |
| Daily output tokens | `1.5M` (`45M / month`) |

## Model Comparison (10,000 tickets/day)

*(Rates are illustrative for planning; verify live pricing on OpenRouter/OpenAI before production.)*

| Model | Input / 1M | Output / 1M | Cost / Ticket | Daily Cost | Monthly Cost | Production Fit |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`google/gemma-4-26b-a4b-it:free`** (OpenRouter) | \$0.00 | \$0.00 | **\$0.000000** | **\$0.00** | **\$0.00** | Great for **dev/MVP & demos**; free-tier rate limits (`1,000 req/day` on key) cannot sustain 10k/day alone. |
| **`openai/gpt-4o-mini`** (Paid low-cost) | \$0.15 | \$0.60 | **\$0.000158** | **\$1.58** | **\$47.25** | **Recommended production pick** — fast, reliable structured JSON, ~16× cheaper than frontier. |
| **`openai/gpt-4o`** (Paid frontier) | \$2.50 | \$10.00 | **\$0.002625** | **\$26.25** | **\$787.50** | Overkill for routine triage; reserve only for complex escalations. |

## Decision

- **Development & Grading (Module 01):** Use **`demo` mode** (offline, \$0) as the zero-config fallback and **`google/gemma-4-26b-a4b-it:free`** on OpenRouter for live testing.
- **Production Scale (10,000 tickets/day):** Switch to a low-cost paid model (e.g., `gpt-4o-mini` class) at ~**\$47/month** instead of a frontier model (~**\$788/month**), protected by `MAX_COST_PER_REQUEST_USD=0.01`.
