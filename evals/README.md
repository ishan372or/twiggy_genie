# M6 Evaluation Suite

End-to-end evaluation runner for Twiggy Genie ([run_evals.py](run_evals.py)). It executes at least 25 of the 40 supplied sample user intents against a live **Commerce API**, **MCP Server**, and **Genie Agent** using fresh, isolated test users created via `POST /api/eval/token`.

No responses are mocked, no guardrails are bypassed, and no expected outcomes from the dataset are modified.

## Safety Prerequisites

1. **Enable `/api/eval/token` temporarily** on the target Commerce API:
   - In development (`ENVIRONMENT=development`), `EVAL_ENDPOINTS_ENABLED` defaults to `true`.
   - In production (`ENVIRONMENT=production`), `EVAL_ENDPOINTS_ENABLED` defaults to `false` (returns `404`). Set `EVAL_ENDPOINTS_ENABLED=true` while running evaluations, then set it back to `false` afterwards.
2. Each intent creates a fresh disposable user (`eval-<uuid>@twiggy.local`) with an isolated cart and order history—real customer accounts are never touched.
3. No real-world deliveries exist in Twiggy Genie; orders only advance inside the simulator. Still, `--confirm-mode never` lets you prevent order creation completely if desired.

## Requirements

- Python 3.10+ (uses only the Python standard library—no extra packages needed).
- A local or deployed **Commerce API**, **MCP Server**, and **Genie Agent**.
- The supplied dataset (either local in `data/` / `evals/`, passed via `--dataset`, or downloaded automatically from the same dataset URL used by `backend/seed_database.py`).

## Configuration

`evals/run_evals.py` automatically loads the root `.env` file (without overriding existing shell environment variables or CLI flags) and supports two explicit targets:

- `--target deployed` (**default**): defaults to the deployed Render Commerce API (`https://twiggy-genie-agent-8q2l.onrender.com`) and Genie Agent (`https://twiggy-genie-agent-xndr.onrender.com`), and requires a non-localhost MCP Server URL ending in `/mcp` via `DEPLOYED_MCP_SERVER_URL`, a non-localhost `MCP_SERVER_URL`, or `--mcp-url`. Never silently falls back to `localhost`.
- `--target local`: uses `COMMERCE_API_URL` (`http://localhost:8000`), `GENIE_AGENT_URL` (`http://localhost:8002`), and `MCP_SERVER_URL` (`http://localhost:8001/mcp`).

Before running any intents, the runner prints the selected target and all three service URLs and runs pre-flight connectivity/health checks against the Commerce API (`/health` and `/ready`), Genie Agent (`/health`), and MCP Server (`/health`, falling back to probing `/mcp`).

Every setting can be passed via CLI flag or environment variable:

| CLI Flag | Environment Variable | Default | Purpose |
| --- | --- | --- | --- |
| `--target` | `EVAL_TARGET` | `deployed` | `deployed` or `local` |
| `--api-url` | `DEPLOYED_COMMERCE_API_URL` (deployed) / `COMMERCE_API_URL` (local) | `https://twiggy-genie-agent-8q2l.onrender.com` (deployed) | Commerce API base URL (used for `/api/eval/token` and cart/order/menu checks) |
| `--agent-url` | `DEPLOYED_GENIE_AGENT_URL` (deployed) / `GENIE_AGENT_URL` (local) | `https://twiggy-genie-agent-xndr.onrender.com` (deployed) | Genie Agent base URL (calls the deployed MCP server) |
| `--mcp-url` | `DEPLOYED_MCP_SERVER_URL` or non-localhost `MCP_SERVER_URL` (deployed) | *(required in deployed mode; no invented URL)* | Deployed MCP Server endpoint ending in `/mcp` |
| `--dataset` | `EVAL_DATASET_PATH` | *(auto-detect)* | Path to dataset ZIP, folder, JSON, JSONL, or CSV |
| `--dataset-url` | `EVAL_DATASET_URL` | `twiggy_genie_v1.zip` CloudFront URL | Fallback URL if no local dataset is found |
| `--limit` | `EVAL_LIMIT` | `25` | Number of intents to run (`>= 25` required unless `--allow-small`) |
| `--timeout` | `EVAL_TIMEOUT_SECONDS` | `60` | Per-request timeout in seconds |
| `--confirm-mode` | `EVAL_CONFIRM_MODE` | `auto` | `auto`, `never`, or `always` when Genie interrupts for confirmation |
| `--default-city` | `EVAL_DEFAULT_CITY` | `Bengaluru` | Fallback city when an intent omits one |
| `--shuffle` / `--seed` | — | `False` / `42` | Deterministic shuffling before slicing `--limit` |
| `--results-dir` | — | `evals/results` | Output directory for reports |
| `--dry-run` | — | `False` | Load and inspect intents without calling live APIs |
| `--allow-small` | — | `False` | Allow `< 25` intents for quick smoke checks |

## Usage

### 1. Dry-run dataset check (no API calls)

```powershell
python evals/run_evals.py --dry-run --limit 25
```

### 2. Local evaluation (PowerShell)

Make sure local Commerce API (`:8000`), MCP Server (`:8001`), and Genie Agent (`:8002`) are running, then:

```powershell
python evals/run_evals.py `
  --target local `
  --limit 25 `
  --timeout 60 `
  --confirm-mode auto
```

To override local ports on the command line:

```powershell
python evals/run_evals.py `
  --target local `
  --api-url "http://localhost:8000" `
  --agent-url "http://localhost:8002" `
  --mcp-url "http://localhost:8001/mcp" `
  --limit 25
```

### 3. Deployed Render evaluation (PowerShell)

Fill in these three blank variables in your root `.env` file (no trailing slash):

```env
DEPLOYED_COMMERCE_API_URL=https://<your-commerce-api>.onrender.com
DEPLOYED_GENIE_AGENT_URL=https://<your-genie-agent>.onrender.com
DEPLOYED_MCP_SERVER_URL=https://<your-mcp-server>.onrender.com/mcp
```

Then run:

```powershell
python evals/run_evals.py `
  --target deployed `
  --limit 25 `
  --timeout 60 `
  --confirm-mode auto
```

Or pass URLs directly without editing `.env`:

```powershell
python evals/run_evals.py `
  --target deployed `
  --api-url "https://<your-commerce-api>.onrender.com" `
  --agent-url "https://<your-genie-agent>.onrender.com" `
  --mcp-url "https://<your-mcp-server>.onrender.com/mcp" `
  --limit 25 `
  --timeout 60 `
  --confirm-mode auto
```

With a local dataset file:

```powershell
python evals/run_evals.py `
  --target deployed `
  --dataset "path\to\twiggy_genie_v1.zip" `
  --limit 25 `
  --timeout 60
```

## Outputs

Reports are written to `evals/results/`:

- `eval_<timestamp>.json` and `latest.json` — full metrics, metadata, tool traces, and per-intent results.
- `eval_<timestamp>.md` and `latest.md` — summary table and per-intent Markdown breakdown ready to inspect or copy into the root `README.md`.

## Metrics & Constraint Checks

For every intent, the runner verifies authoritative backend state (`GET /api/cart`, `GET /api/orders`, `GET /api/dishes/{id}`, `GET /api/restaurants/{id}`) using the fresh eval user's token:

- **Task success rate:** passed / total executed tasks.
- **Allergen violations:** dish allergens intersecting the eval user's profile allergens.
- **Dietary violations:** dish `veg_type` / `jain_friendly` conflicting with the eval user's `diet`.
- **Budget violations:** cart `total` or order `total_amount` exceeding the profile `budget`.
- **Orders without valid confirmation:** order placed (or `place_order` succeeded) without a preceding approved confirmation interrupt (`confirmation_id`).
- **Orders from closed restaurants:** cart items or orders belonging to a restaurant with `is_open = false`.
- **Average tool calls per task**, **average latency per task**, and **total evaluation duration**.
- **Estimated LLM/API cost:** explicitly reported as **unavailable** because Genie Agent's `ChatResponse` does not return Gemini token usage counts.

## Limitations

- **Free-text expected outcomes:** When an intent record provides only free-text expectations (without structured fields like `expected_tools`, `expects_order`, or `expects_rejection`), the runner runs transparent heuristic checks and marks the task with `review` (`needs_manual_review: true`) so results are never silently inflated.
- **Token cost unavailable:** `POST /chat` does not expose `input_tokens` / `output_tokens` from Gemini, so dollar cost cannot be calculated reliably from client-side responses.
- **Eval endpoint toggle:** On production deployments (`ENVIRONMENT=production`), `POST /api/eval/token` returns `404` unless `EVAL_ENDPOINTS_ENABLED=true`. Remember to turn it back off after running evaluations.
- **Restaurant open hours:** The closed-restaurant check inspects `is_open` from `GET /api/restaurants/{id}`. Time-of-day `open_hours` enforcement happens on the Commerce API during cart/order operations.
