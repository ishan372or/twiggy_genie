# Twiggy Genie — Architecture

This document explains how Twiggy Genie is put together, how requests move through it, and **why** the codebase is organized the way it is. For setup instructions and environment variables, see [README.md](README.md).

## Overall Architecture

Twiggy Genie splits the system into four runtime services backed by one relational database, plus a small order-simulator loop:

```mermaid
flowchart LR
    User(["Browser User"])
    FE["Frontend\nReact + Vite (:5173)"]
    API["Commerce API\nFastAPI (:8000)"]
    Agent["Genie Agent\nFastAPI + LangGraph (:8002)"]
    MCP["MCP Server\nFastMCP /mcp (:8001)"]
    DB[("PostgreSQL / SQLite\n9 tables")]
    Sim["Order Simulator\nbackend/order_simulator.py"]
    Gemini(["Google Gemini API"])

    User --> FE
    FE -->|"REST + JWT\n/api/*"| API
    FE -->|"POST /chat + JWT"| Agent
    Agent -->|"REST + forwarded JWT\n/api/conversations*"| API
    Agent -->|"Streamable HTTP + forwarded JWT\n/mcp (8 tools)"| MCP
    Agent -->|"HTTPS (GOOGLE_API_KEY)"| Gemini
    MCP -->|"REST + forwarded JWT\n/api/*"| API
    API -->|"SQLAlchemy"| DB
    Sim -->|"SQLAlchemy polling"| DB
```

### Why Separate Services Instead of One App?

- **The Commerce API stays the single source of truth.** Every write to carts, orders, confirmations, users, and conversations goes through one place where all business rules and guardrails live. Neither the frontend nor the AI agent gets direct database access.
- **Why an MCP server sits between the agent and the API:** Giving an LLM raw access to every REST endpoint (including auth, eval, profile updates, and conversation writes) widens the blast radius and bloats tool prompts. The MCP server exposes a tight, explicit surface of **8 food-ordering tools** with clean schemas and typed arguments, using the standard MCP Streamable HTTP protocol (`langchain-mcp-adapters` on the agent side, `FastMCP` on the server side).
- **Why Genie Agent is separate from the Commerce API:** LLM orchestration, LangGraph state, and Gemini SDK dependencies are heavy, slow, and prone to different scaling/timeout characteristics than standard CRUD endpoints. Keeping them separate means a slow Gemini response won't tie up the core ordering API, and you can upgrade or replace the agent stack without touching commerce code.
- **Why FastAPI, SQLAlchemy/Alembic, and PostgreSQL/SQLite:** FastAPI + Pydantic v2 give automatic request validation and clean OpenAPI contracts for every service. SQLAlchemy 2 lets the same models run on SQLite for quick local work and PostgreSQL (via `psycopg` v3) in Docker/production, while Alembic (`backend/alembic/versions/0001_initial_schema.py`) manages repeatable schema changes instead of relying on `create_all()` in production.

## Responsibilities by Service

### 1. Frontend (`frontend/`)
- React 18 + TypeScript + Vite SPA routed with React Router (`src/App.tsx`): `/login`, `/signup`, `/`, `/discover`, `/restaurants/:id`, `/genie/:conversationId?`, `/cart`, `/orders`, `/orders/:id`, and `/profile`.
- `src/api/client.ts` keeps two explicit API clients:
  - `api` → `VITE_API_BASE_URL` (Commerce API)
  - `agentApi` → `VITE_AGENT_API_URL` (Genie Agent)
- Stores the JWT and user snapshot in `sessionStorage` (`twiggy_token`, `twiggy_user`) and attaches `Authorization: Bearer <token>` on every request. On `401`/`403`, it clears storage and dispatches a `twiggy:auth-expired` window event so `AuthContext` redirects the user to `/login`.
- Keeps UI state in sync across pages using lightweight window events (e.g., `twiggy:cart-refresh` whenever the user or Genie changes the cart).
- `frontend/vercel.json` rewrites non-asset paths to `/index.html` so direct reloads on nested routes work on Vercel.

### 2. Commerce API (`backend/`)
- FastAPI service (`backend/app/main.py`) owning all business data, auth, guardrails, and database access.
- Routers under `backend/app/api/`:
  - `auth.py` — `POST /api/auth/signup`, `POST /api/auth/login`
  - `users.py` — `GET /api/users/me`, `PUT /api/users/me`
  - `restaurants.py` — `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}`
  - `menus.py` — `GET /api/restaurants/{restaurant_id}/menu`, `GET /api/dishes/{dish_id}`
  - `carts.py` — `GET /api/cart`, `POST /api/cart/items`, `PUT /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}`
  - `orders.py` — `POST /api/orders/preview`, `POST /api/orders`, `GET /api/orders`, `GET /api/orders/{order_id}`, `POST /api/orders/{order_id}/cancel`
  - `conversations.py` — `GET/POST /api/conversations`, `GET/DELETE /api/conversations/{conversation_id}`, `GET/POST /api/conversations/{conversation_id}/messages`
  - `eval.py` — `POST /api/eval/token` (gated by `EVAL_ENDPOINTS_ENABLED`, off in production)
- Health routes on `backend/app/main.py`: `GET /health` (liveness) and `GET /ready` (executes `SELECT 1` against the database).
- Business rules live in `backend/app/services/` and `backend/app/guardrails/` so both direct UI requests and AI tool calls obey the exact same checks.

### 3. MCP Server (`mcp_server/`)
- Thin `FastMCP("Twiggy Genie MCP")` process (`mcp_server/app/server.py`) serving Streamable HTTP at `/mcp`.
- Contains **no** database connection and **no** business logic—every tool simply extracts the caller's Bearer token via `auth.py` (`extract_bearer_token`), creates a short-lived `BackendClient` (`httpx.AsyncClient`), calls the corresponding Commerce API route, and closes the client in `finally:`.
- URL-encodes path parameters (`restaurant_id`, `order_id`) with `urllib.parse.quote(..., safe="")` before sending requests upstream.

| MCP Tool | Commerce API Endpoint |
| --- | --- |
| `search_restaurants` | `GET /api/restaurants` |
| `get_menu` | `GET /api/restaurants/{restaurant_id}/menu` |
| `view_cart` | `GET /api/cart` |
| `add_to_cart` | `POST /api/cart/items` |
| `preview_order` | `POST /api/orders/preview` |
| `place_order` | `POST /api/orders` |
| `track_order` | `GET /api/orders/{order_id}` |
| `cancel_order` | `POST /api/orders/{order_id}/cancel` |

### 4. Genie Agent (`genie_agent/`)
- FastAPI service (`genie_agent/app/main.py`) exposing `GET /health` and `POST /chat`.
- **LangGraph workflow** (`genie_agent/graph/workflow.py`):
  - Nodes: `agent`, `tools`, `clarification`, `confirmation`, `response`.
  - Why LangGraph? Multi-step tool calls and **human-in-the-loop order confirmation** are modeled directly as a graph with `interrupt()` and `Command(resume=...)` instead of ad-hoc prompt hacks or fragile boolean flags.
- **Model loading** (`genie_agent/app/agent.py`): instantiates `ChatGoogleGenerativeAI` lazily on first request and caches it with `@lru_cache(maxsize=4)` keyed on model settings (the app-wide `GOOGLE_API_KEY`, never per-user tokens).
- **Conversation persistence** (`genie_agent/app/conversation_store.py`): reads and writes threads/messages via the Commerce API (`/api/conversations*`), forwarding the user's Bearer token on every call and closing its `httpx.AsyncClient` via `async with`.

## How a User Request Travels Through the System

### Direct UI flow (example: browsing and updating cart)
1. User clicks a restaurant or adds a dish in the React UI.
2. `frontend/src/api/index.ts` sends a JSON request with `Authorization: Bearer <token>` straight to the Commerce API.
3. `deps.get_current_user` validates the JWT and loads the `User` row.
4. `cart_service.add_item` runs guardrails (restaurant open/city, diet, allergens, single-restaurant rule), updates `carts`/`cart_items`, invalidates any open `Confirmation` rows for that user, and returns the updated cart.

### Conversational ordering flow (example: "Order my usual paneer dish")
1. Frontend posts `{ message, conversation_id?, request_id }` to `POST /chat` on Genie Agent with the user's Bearer token.
2. Genie Agent creates or fetches the conversation in Commerce API (`ConversationStore`), checks `request_id` for duplicate-retry idempotency, and appends the user message.
3. Inside `async with mcp_tools(token, settings=settings) as tools:`, Genie Agent opens a fresh, user-scoped MCP session against `/mcp`, discovers the 8 tools, and invokes the LangGraph workflow.
4. Gemini runs in `agent_node` (receiving `SYSTEM_PROMPT` + history + tool definitions) and emits tool calls (`search_restaurants`, `get_menu`, `add_to_cart`, `preview_order`).
5. `tool_node` invokes each tool over MCP → MCP Server forwards it with the user's Bearer token to the Commerce API → Commerce API enforces all guardrails and returns JSON.
6. When `preview_order` succeeds, `tool_node` stores `pending_confirmation` (`confirmation_id`, `preview`, `status="awaiting_confirmation"`). `routing.route_after_tools` sends the graph to `confirmation_node`.
7. `confirmation_node` calls LangGraph's `interrupt(...)`, pausing execution and returning the preview card to the frontend (`awaiting_confirmation: true, interrupted: true`).
8. The user clicks **Yes, place order** (or **No, cancel**). The frontend sends `{ conversation_id, confirmation_response: "yes" | "no", request_id }` to `POST /chat`.
9. Genie Agent resumes the paused graph with `Command(resume=...)`. Only on explicit approval does `confirmation_node` synthesize a `place_order` tool call with `confirmation_id` and `explicit_confirmation: true`.
10. The Commerce API validates the confirmation record, creates the `Order`, empties the cart, and invalidates remaining confirmations. Genie Agent saves the assistant reply via `ConversationStore` and returns `ChatResponse`.

Notice the key safety property: **the LLM itself never authorizes `place_order`**. `SYSTEM_PROMPT` tells Gemini to stop at `preview_order`, and the application's own `confirmation_node` + backend `Confirmation` validation enforce human approval.

## MCP Session Discovery & Lifecycle

In `genie_agent/app/mcp_client.py`:

1. `mcp_tools(user_token, settings)` creates a dedicated `MCPClient` for each `/chat` request—there is **no** global token-keyed session pool.
2. `MCPClient.get_tools()` configures `MultiServerMCPClient` with `transport="streamable_http"`, `url=settings.mcp_server_url`, and the caller's `Authorization: Bearer <token>` header, enters `client.session("twiggy_genie", auto_initialize=True)`, and converts the server's tool schemas into LangChain `BaseTool` objects via `load_mcp_tools`.
3. `self._session_context` is saved immediately after `__aenter__()` so sessions are still closed if `asyncio.CancelledError` interrupts tool loading.
4. Active `MCPClient` objects are registered in `_active_clients` strictly by `id(client)` (never by bearer token) paired with a completion `asyncio.Event`.
5. When a request ends (or raises), `MCPClient.aclose()` clears `_tools`, `_session_context`, `_client`, and `_user_token = ""`, closes the underlying session context, and signals completion.
6. On FastAPI shutdown, `lifespan` calls `close_pooled_mcp_clients(drain_timeout_seconds=10.0)`, which waits up to 10 seconds for in-flight requests to close their own sessions before force-closing any orphaned clients (e.g., direct `get_mcp_tools()` callers that forgot `aclose()`).

## Database Structure

All 9 tables are defined in `backend/app/models/` and created by `backend/alembic/versions/0001_initial_schema.py`:

| Table | Purpose & Key Columns |
| --- | --- |
| `users` | Auth & preferences: `id`, unique `email`, `hashed_password`, `diet`, `allergens` (JSON), `default_budget`, `address`, `city`. |
| `restaurants` | Catalogue: `id`, `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating` (0–5 check), `open_hours`, `is_open`, `price_band` (1–4 check), `base_prep_minutes`. |
| `dishes` | Menu items linked to `restaurants.id` (`ON DELETE CASCADE`): `veg_type`, `jain_friendly`, `spice_level` (0–5 check), `allergens` (JSON), `price` (≥ 0 check), `prep_minutes`, `rating`, `is_available`, `description`. |
| `carts` | One cart per user (`uq_carts_user`), storing server-computed `subtotal` and `total`. |
| `cart_items` | Line items linking `carts.id` and `dishes.id` (`uq_cart_items_dish`, `quantity > 0` check), `unit_price`, `subtotal`. |
| `confirmations` | Server-side order previews: `user_id`, `cart_snapshot` (JSON), `total_amount`, `expires_at`, `used`. Indexed on `(user_id, used, expires_at)`. |
| `orders` | Placed orders: `user_id`, `restaurant_id`, `order_items` (JSON snapshot), `total_amount`, `delivery_eta`, `delivery_eta_minutes`, `estimated_delivery_at`, `status`. |
| `conversations` | Chat threads owned by `user_id`, with unique `thread_id` tying into LangGraph's checkpointer. |
| `conversation_messages` | Ordered messages (`role`: `user`/`assistant`/`tool`), `content`, `tool_calls` (JSON), `metadata` (JSON; mapped as `message_metadata` in Python to avoid SQLAlchemy's reserved `metadata` name), and `request_id` (`uq_conversation_message_request` for retry idempotency). |

**Why store JSON snapshots on `confirmations` and `orders`?** Dish prices and names can change after a preview or order. Snapshotting line items lets the backend reject stale confirmations (`confirmation.cart_snapshot != current_snapshot`) and preserves accurate historical order receipts.

## Authentication & User Isolation

- **Passwords:** Hashed with PBKDF2-HMAC-SHA256 (210,000 iterations, random 16-byte salt) and compared using `hmac.compare_digest` in `backend/app/services/auth_service.py`.
- **Tokens:** Compact HS256 JWTs signed with `JWT_SECRET_KEY` (legacy aliases `TWIGGY_TOKEN_SECRET`, `SECRET_KEY`). `backend/app/config.py` refuses to start in `ENVIRONMENT=production` if the secret is missing, shorter than 32 characters, a placeholder, or a known development default, and restricts `JWT_ALGORITHM` to `HS256`.
- **Per-user scoping:** Every cart, order, confirmation, and conversation query filters by `current_user.id`. `Confirmation` validation also checks ownership and locks the row with `.with_for_update()`.
- **Agent isolation:** Genie Agent never persists bearer tokens in LangGraph `GenieState`, never pools clients by token, and namespaces LangGraph thread IDs as `sha256(token):conversation_id`.
- **Untrusted restaurant text:** `backend/app/guardrails/restaurant_sanitizer.py` normalizes (NFKC) and strips control characters from restaurant/dish text before returning public data so descriptions remain data rather than control characters/instructions.
- **CORS & eval route:** Both `backend/app/config.py` and `genie_agent/app/config.py` strip wildcard `*` origins. `POST /api/eval/token` (which creates disposable eval users) returns `404` when `EVAL_ENDPOINTS_ENABLED=false` (the default in production).

## Cart, Guardrails & Order Lifecycle

Every mutating cart or order step enforces checks in `backend/app/guardrails/`:
- **Dietary (`dietary.py`):** Matches dish `veg_type` and `jain_friendly` against the user's `diet`.
- **Allergens (`allergen.py`):** Rejects dishes whose allergen list intersects the user's profile allergens.
- **Availability (`restaurant_availability.py`):** Checks `is_open`, city match, and parsed `open_hours`.
- **Cart integrity (`cart_validation.py`):** Non-empty, single restaurant, quantity `1–99`, dish still available, server-recalculated totals.
- **Budget (`budget.py`):** Orders above ₹2,000 require `explicit_confirmation=True`.
- **Confirmation (`confirmation_service.py`):** Valid only for 10 minutes, single-use (`used=True`), must match the exact current `cart_snapshot`. Any cart mutation calls `invalidate_user_confirmations`.

Order status progression in `backend/order_simulator.py`:

```text
placed → accepted → preparing → out_for_delivery → delivered
```

Legacy statuses `pending` (→ `confirmed` → `preparing`) are also mapped in `TRANSITIONS` and accepted by `OrderStatus` in `backend/app/schemas/order.py`. Users can cancel orders while in `pending`, `placed`, `accepted`, `confirmed`, or `preparing`; `out_for_delivery`, `delivered`, and `cancelled` return HTTP `409`.

## Order Status Simulation

`backend/order_simulator.py` can run in two ways:
1. **Embedded in the Commerce API** during local development (`ORDER_SIMULATOR_ENABLED=true` by default when `ENVIRONMENT!=production`), spawned in a background thread via `asyncio.to_thread` in `main.py`'s `lifespan` and stopped cleanly on shutdown with a `threading.Event`.
2. **Standalone worker process** (`python -m backend.order_simulator`) used in Docker Compose and production (`ORDER_SIMULATOR_ENABLED=false` on API replicas). It handles `SIGINT`/`SIGTERM` cleanly using `stop_event.wait(interval)`.

Two current implementation quirks worth knowing:
- `order_simulator.py` currently reads `SIMULATOR_TRANSITION_SECONDS` for every transition stage and does **not** use a database advisory lock or conditional update, so run **only one** simulator instance in production.
- `order_service.create_order` computes `estimated_delivery_at` from `ORDER_ACCEPTED_AFTER_SECONDS + ORDER_PREPARING_SECONDS + ORDER_OUT_FOR_DELIVERY_SECONDS` rather than `SIMULATOR_TRANSITION_SECONDS`.

## Error Handling & Current Limitations

- **Commerce API:** Domain errors raise `ServiceError` subclasses (`NotFoundError` → `404`, `ConflictError` → `409`, `UnauthorizedError` → `401`) converted via `http_error`. Unhandled exceptions are logged and return a generic `500 {"detail": "Internal server error"}`. Database sessions always close in `get_db()` and roll back on `SQLAlchemyError`.
- **MCP Server:** `BackendClient` wraps HTTP timeouts/connectivity failures in `BackendUnavailableError` and non-2xx responses in `BackendAPIError` (status + response detail). It never follows redirects automatically, avoiding leaking `Authorization` headers.
- **Genie Agent:** `main.py` translates `MCPAuthenticationError` → `401`, `MCPConnectionError` / `ConversationStoreError` → `502`, config `RuntimeError` → `503`, and unexpected errors → generic `500`.
- **Known gaps in the current codebase:**
  - `genie_agent/graph/workflow.py` defaults to `InMemorySaver`; active confirmation interrupts do not survive restarts or multi-replica deployments without a persistent checkpointer.
  - `genie_agent/graph/nodes.py` currently does not increment `tool_round` in `tool_node` or catch Gemini errors into `model_error` in `agent_node`, even though `routing.py` references both keys.
  - `mcp_server/app/server.py` does not currently register the `GET /health` route referenced by `mcp_server/Dockerfile` and `docker-compose.yml`.
  - `genie_agent/app/config.py` does not call `load_dotenv()`, unlike the backend and MCP server configs.
