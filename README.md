# Twiggy Genie

Twiggy Genie is a full-stack food-ordering web app that pairs a standard restaurant/cart/order interface with an AI ordering assistant (**Genie**). Instead of clicking through filters and menus manually, a user can ask in plain language for food that fits their dietary preference, allergens, city, and budget—while backend guardrails and an explicit confirmation step keep the assistant from silently placing wrong or unwanted orders.

For a deeper walkthrough of service boundaries, data flow, and why each design choice was made, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Features

- **Account & preference management** — Signup/login with JWT bearer authentication and stored preferences for city, diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergens, default budget, and delivery address.
- **Restaurant discovery & menus** — Filter restaurants by city, cuisine, diet/veg type, allergens, minimum rating, price/price band, open status, and delivery ETA.
- **Live cart & guardrails** — Single-restaurant cart enforcement, quantity limits (`1–99`), restaurant availability/city checks, dietary and allergen validation, and server-side total recalculation.
- **Conversational ordering (Genie AI)** — Powered by Gemini and LangGraph via MCP tools. Supports persistent chat history, expandable tool-call summaries, and an interactive confirmation card before any order is placed.
- **Order preview & confirmation** — `POST /api/orders/preview` creates a 10-minute `Confirmation` snapshot; orders over ₹2,000 require explicit reconfirmation.
- **Order tracking & lifecycle simulation** — View order history, track live status transitions, view ETA countdowns, and cancel orders while they are still eligible.

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, TypeScript, Vite 6, React Router 6, Tailwind CSS, Lucide icons |
| **Commerce API** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, psycopg v3, Uvicorn |
| **Database** | SQLite (local default) or PostgreSQL (local Docker Compose / Neon in production) |
| **MCP Server** | FastMCP 2 (`streamable-http` transport), HTTPX, Pydantic v2 |
| **Genie Agent** | FastAPI, LangGraph (`StateGraph`, `interrupt`), `langchain-mcp-adapters`, `langchain-google-genai` (Gemini) |
| **Containers** | Docker (one Dockerfile per Python service), Docker Compose for local testing |

## Project Structure

```text
twiggy_genie/
├── backend/
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   │       └── 0001_initial_schema.py
│   ├── app/
│   │   ├── api/            # FastAPI routers (auth, users, restaurants, menus, cart, orders, conversations, eval)
│   │   ├── guardrails/     # Dietary, allergen, availability, budget, cart, order, and sanitizer checks
│   │   ├── models/         # SQLAlchemy models (9 tables)
│   │   ├── schemas/        # Pydantic request/response schemas
│   │   ├── services/       # Auth, cart, confirmation, ETA, menu, order, and restaurant logic
│   │   ├── config.py       # Env-driven Settings with production JWT & SSL guards
│   │   ├── database.py     # Engine, SessionLocal, get_db, dev-only init_db
│   │   └── main.py         # FastAPI app, CORS, lifespan, /health, /ready
│   ├── order_simulator.py  # Background/worker order status progression
│   ├── seed_database.py    # Idempotent dataset loader (restaurants & dishes)
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── .env.example
│   └── Dockerfile
├── mcp_server/
│   ├── app/
│   │   ├── tools/          # 8 FastMCP tools (restaurants, cart, orders)
│   │   ├── auth.py         # Bearer token extraction from MCP request context
│   │   ├── backend_client.py
│   │   ├── config.py
│   │   └── server.py       # FastMCP server on /mcp (Streamable HTTP)
│   ├── requirements.txt
│   ├── .env.example
│   └── Dockerfile
├── genie_agent/
│   ├── app/
│   │   ├── agent.py        # Lazy, cached Gemini chat model factory
│   │   ├── config.py
│   │   ├── conversation_store.py  # Persists chats via Commerce API
│   │   ├── main.py         # FastAPI app (/health, /chat)
│   │   ├── mcp_client.py   # Per-request MCP sessions + graceful shutdown draining
│   │   └── schemas.py
│   ├── graph/              # LangGraph workflow, nodes, routing, state, system prompt
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── .env.example
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── api/            # Fetch wrappers for Commerce API & Genie Agent
│   │   ├── components/     # Layout & shared UI components
│   │   ├── context/        # AuthContext (sessionStorage token/user state)
│   │   ├── pages/          # Home, Discover, Menu, Chat, Cart, Orders, Profile, Auth
│   │   └── types.ts
│   ├── package.json
│   ├── vercel.json         # SPA route rewrites
│   ├── vite.config.ts
│   └── .env.example
├── alembic.ini             # Points to backend/alembic (run from repo root)
├── docker-compose.yml      # Local Postgres + migrate + API + simulator + MCP + agent
├── .env.example            # Combined local env template
└── .dockerignore
```

## How the Services Work Together

- The **Frontend** (`:5173`) calls the **Commerce API** (`:8000`) directly for signup/login, browsing, cart edits, orders, profile updates, and loading saved chat threads.
- When the user sends a chat message, the Frontend calls the **Genie Agent** (`:8002`) with the same Bearer token.
- The **Genie Agent** saves messages via the Commerce API, connects to the **MCP Server** (`:8001/mcp`) with the user's Bearer token, lets Gemini pick tools inside a LangGraph workflow, and pauses for confirmation before placing an order.
- The **MCP Server** exposes 8 typed tools and forwards each call to the Commerce API with the caller's Bearer token.
- The **Commerce API** is the only service that touches the database. An **Order Simulator** advances placed orders through their lifecycle (either inside the API process during local dev, or as a standalone worker process in Docker Compose/production).

## Local Setup

### Prerequisites

- Python 3.12+ (for running services directly)
- Node.js 18+ and `npm` (for the frontend)
- Docker & Docker Compose (optional, recommended for running the full backend stack with PostgreSQL)
- A Google Gemini API key (`GOOGLE_API_KEY`) for the Genie Agent

### Environment Configuration

Copy the root template and fill in your own values (never commit `.env`):

```bash
cp .env.example .env
```

Service-specific templates also live at `backend/.env.example`, `mcp_server/.env.example`, `genie_agent/.env.example`, and `frontend/.env.example`.

#### Commerce API (`backend/`)

| Variable | Default / Placeholder | Purpose |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | `development` or `production` (enables strict production checks when `production`) |
| `PORT` | `8000` | Port Uvicorn binds to |
| `JWT_SECRET_KEY` | `<replace-with-a-long-random-secret>` | HS256 signing secret (required and ≥ 32 chars in `production`; also checks legacy aliases `TWIGGY_TOKEN_SECRET`, `SECRET_KEY`) |
| `JWT_ALGORITHM` | `HS256` | Token algorithm (only `HS256` is supported) |
| `JWT_EXPIRY_SECONDS` | `86400` | Token lifetime in seconds |
| `DATABASE_URL` | `sqlite:///./twiggy_genie.db` | SQLite path (resolved relative to repo root) or `postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require` |
| `DB_SSL_MODE` | *(empty)* | Overrides Postgres `sslmode` (defaults to `require` when `ENVIRONMENT=production`) |
| `DATABASE_ECHO` | `false` | Log SQL statements |
| `DATABASE_POOL_SIZE` / `DATABASE_MAX_OVERFLOW` | `5` / `10` | SQLAlchemy pool sizing (non-SQLite) |
| `DATABASE_POOL_TIMEOUT_SECONDS` | `30` | Pool wait timeout |
| `DATABASE_POOL_RECYCLE_SECONDS` | `1800` | Recycle idle connections |
| `DATABASE_CONNECT_TIMEOUT_SECONDS` | `10` | Postgres connect timeout |
| `AUTO_INIT_DB` | `true` in dev / `false` in prod | Run `Base.metadata.create_all()` on startup (use Alembic instead in prod) |
| `EVAL_ENDPOINTS_ENABLED` | `true` in dev / `false` in prod | Enables `POST /api/eval/token` |
| `ORDER_SIMULATOR_ENABLED` | `true` in dev / `false` in prod | Run simulator thread inside API process |
| `SIMULATOR_POLL_SECONDS` | `5` | Delay between simulator polling loops |
| `SIMULATOR_TRANSITION_SECONDS` | `30` | Seconds before advancing an order status in `order_simulator.py` |
| `ORDER_ACCEPTED_AFTER_SECONDS` / `ORDER_PREPARING_SECONDS` / `ORDER_OUT_FOR_DELIVERY_SECONDS` | `15` / `60` / `120` | Used by `order_service.py` to compute `estimated_delivery_at` / `delivery_eta_minutes` |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins (alias: `CORS_ALLOWED_ORIGINS`; `*` is stripped) |

#### MCP Server (`mcp_server/`)

| Variable | Default / Placeholder | Purpose |
| --- | --- | --- |
| `PORT` / `MCP_PORT` | `8001` | Port to bind (`PORT` takes precedence) |
| `MCP_HOST` | `0.0.0.0` | Bind host |
| `COMMERCE_API_URL` | `http://localhost:8000` | Commerce API base URL (alias: `BACKEND_URL`) |
| `BACKEND_TIMEOUT_SECONDS` | `15` | HTTP timeout for Commerce API calls |

#### Genie Agent (`genie_agent/`)

| Variable | Default / Placeholder | Purpose |
| --- | --- | --- |
| `PORT` | `8002` | Port Uvicorn binds to |
| `COMMERCE_API_URL` | `http://commerce-api:8000` | Commerce API URL for conversation persistence (alias: `BACKEND_URL`) |
| `BACKEND_TIMEOUT_SECONDS` | `15` | HTTP timeout for conversation API calls |
| `MCP_SERVER_URL` | `http://localhost:8001/mcp` | Full MCP Streamable HTTP URL (including `/mcp`) |
| `MCP_TIMEOUT_SECONDS` | `15` | MCP HTTP request timeout |
| `MCP_SSE_READ_TIMEOUT_SECONDS` | `30` | MCP stream read timeout |
| `GOOGLE_API_KEY` | `<replace-with-your-google-gemini-api-key>` | Gemini API key (required to answer `/chat` requests) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model name |
| `GEMINI_REQUEST_TIMEOUT_SECONDS` | `20` | LLM request timeout |
| `GEMINI_RETRY_ATTEMPTS` | `2` | Bounded retry attempts (clamped to `1–2`) |
| `GEMINI_MAX_OUTPUT_TOKENS` | `1024` | Max tokens per model response |
| `GEMINI_MAX_HISTORY_MESSAGES` | `12` | Passed in graph runtime context |
| `GEMINI_MAX_TOOL_RESULT_CHARS` | `12000` | Passed in graph runtime context |
| `AGENT_MAX_TOOL_ROUNDS` | `6` | Passed into initial graph state |
| `CORS_ORIGINS` | *(empty)* | Allowed browser origins (alias: `CORS_ALLOWED_ORIGINS`; `*` is stripped) |

#### Frontend (`frontend/`)

| Variable | Default / Placeholder | Purpose |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://localhost:8000` (dev only) | Public Commerce API URL |
| `VITE_AGENT_API_URL` | `http://localhost:8002` (dev only) | Public Genie Agent URL |

> Never put `GOOGLE_API_KEY`, `JWT_SECRET_KEY`, or `DATABASE_URL` in `VITE_*` variables—Vite embeds them into client-side JavaScript.

## Running Locally

### Option A: Docker Compose (Recommended for Backend Services)

Starts PostgreSQL, runs Alembic migrations, launches the Commerce API, a dedicated Order Simulator worker, the MCP Server, and the Genie Agent:

```bash
cp .env.example .env
# Edit .env and set GOOGLE_API_KEY and JWT_SECRET_KEY
docker compose up --build
```

To seed restaurants and dishes into the local PostgreSQL database:

```bash
docker compose --profile seed run --rm seed
```

Then start the frontend in another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### Option B: Run Services Directly (Without Docker)

Run all Python commands from the **repository root** so package imports (`backend.*`, `mcp_server.*`, `genie_agent.*`) and `alembic.ini` resolve cleanly.

1. **Install dependencies** (separate virtualenvs or one shared venv):
   ```bash
   pip install -r backend/requirements-dev.txt
   pip install -r mcp_server/requirements.txt
   pip install -r genie_agent/requirements-dev.txt
   ```

2. **Apply database migrations** (uses `DATABASE_URL` from `.env`, defaulting to `sqlite:///./twiggy_genie.db`):
   ```bash
   alembic upgrade head
   ```

3. **Seed restaurants and dishes** (optional, idempotent; downloads dataset from `DATASET_URL` if `--dataset` is omitted):
   ```bash
   python -m backend.seed_database
   # or with a local ZIP / extracted folder:
   python -m backend.seed_database --dataset /path/to/twiggy_genie_v1.zip
   ```

4. **Start the Commerce API** (port `8000`; in dev mode, `ORDER_SIMULATOR_ENABLED` defaults to `true`, so orders advance automatically):
   ```bash
   uvicorn backend.app.main:app --reload --port 8000
   ```

5. **Start the MCP Server** (port `8001`):
   ```bash
   python -m mcp_server.app.server
   ```

6. **Start the Genie Agent** (port `8002`) — export env vars in your shell first, since `genie_agent/app/config.py` does not call `load_dotenv()`:
   ```bash
   # Bash / macOS / Linux
   export GOOGLE_API_KEY=<your-google-gemini-api-key>
   export COMMERCE_API_URL=http://localhost:8000
   export MCP_SERVER_URL=http://localhost:8001/mcp
   export CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
   uvicorn genie_agent.app.main:app --reload --port 8002
   ```
   ```powershell
   # Windows PowerShell
   $env:GOOGLE_API_KEY="<your-google-gemini-api-key>"
   $env:COMMERCE_API_URL="http://localhost:8000"
   $env:MCP_SERVER_URL="http://localhost:8001/mcp"
   $env:CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173"
   uvicorn genie_agent.app.main:app --reload --port 8002
   ```

7. **Start the Frontend** (port `5173`; `frontend/vite.config.ts` sets `envDir: '..'`, so it reads root `.env` in dev):
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

## Deployed Application

No live deployment URLs are stored in this repository. Each service ships with deployment configuration:

- **Commerce API:** [backend/Dockerfile](backend/Dockerfile) (build context: repo root; runs `uvicorn backend.app.main:app`).
- **MCP Server:** [mcp_server/Dockerfile](mcp_server/Dockerfile) (build context: repo root; runs `python -m mcp_server.app.server`).
- **Genie Agent:** [genie_agent/Dockerfile](genie_agent/Dockerfile) (build context: repo root; runs `uvicorn genie_agent.app.main:app`).
- **Frontend:** Vite build (`npm run build` in `frontend/`, output `dist/`) with SPA rewrites in [frontend/vercel.json](frontend/vercel.json).

## Important Implementation Notes

- **MCP `/health` route mismatch:** [mcp_server/Dockerfile](mcp_server/Dockerfile) and [docker-compose.yml](docker-compose.yml) currently probe `GET /health` on port `8001`, but [mcp_server/app/server.py](mcp_server/app/server.py) only mounts the FastMCP server at `/mcp` and does not currently define a `/health` custom route. Adding one (or updating the healthcheck) is needed for container health checks to pass.
- **Order simulator timing & single-replica constraint:** [backend/order_simulator.py](backend/order_simulator.py) currently uses `SIMULATOR_TRANSITION_SECONDS` for every stage transition and does not yet use database locking across multiple instances. Run **only one** simulator worker in production (and keep `ORDER_SIMULATOR_ENABLED=false` on API replicas). Note that [order_service.py](backend/app/services/order_service.py) computes `estimated_delivery_at` using `ORDER_ACCEPTED_AFTER_SECONDS + ORDER_PREPARING_SECONDS + ORDER_OUT_FOR_DELIVERY_SECONDS` rather than `SIMULATOR_TRANSITION_SECONDS`.
- **LangGraph checkpointer is in-memory:** [genie_agent/graph/workflow.py](genie_agent/graph/workflow.py) defaults to `InMemorySaver`. Pending order confirmation interrupts live in process memory, so running more than one Genie Agent instance or restarting mid-confirmation will lose active graph state.
- **Genie Agent `.env` loading:** Unlike `backend/app/config.py` and `mcp_server/app/config.py`, [genie_agent/app/config.py](genie_agent/app/config.py) reads `os.environ` directly without calling `load_dotenv()`. Pass environment variables explicitly when running it outside Docker.
- **Production JWT requirement:** Because `backend/app/database.py` calls `get_settings()` at import time, any production command that imports backend DB modules (`alembic upgrade head`, `python -m backend.seed_database`, `python -m backend.order_simulator`) needs a valid `JWT_SECRET_KEY` (≥ 32 characters) when `ENVIRONMENT=production`.
- **Minor graph/schema notes:** In [genie_agent/graph/nodes.py](genie_agent/graph/nodes.py), `tool_node` does not currently increment `tool_round` and `agent_node` does not catch Gemini exceptions into `model_error`, even though [routing.py](genie_agent/graph/routing.py) checks both fields. In `backend/`, `Dish` and `seed_database.py` allow `spice_level` in `0–5`, while [dish.py](backend/app/schemas/dish.py) validates `1–5`.
