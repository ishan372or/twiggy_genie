# Twiggy Genie — Production Deployment Guide

This guide covers deploying all five components of **Twiggy Genie** using the target production topology:

| Component | Platform | Root Directory | Build Context | Dockerfile Path | Public Endpoint |
| --- | --- | --- | --- | --- | --- |
| **PostgreSQL** | Neon | — | — | — | TLS connection string |
| **Commerce API** | Northflank | `/` (repo root) | `/` (repo root) | `backend/Dockerfile` | `https://<api>.northflank.app` |
| **Order Simulator Worker** | Northflank (1 replica) | `/` (repo root) | `/` (repo root) | `backend/Dockerfile` | Internal worker (no public port) |
| **MCP Server** | Northflank | `/` (repo root) | `/` (repo root) | `mcp_server/Dockerfile` | `https://<mcp>.northflank.app/mcp` |
| **Genie Agent** | Render | `/` (repo root) | `/` (repo root) | `genie_agent/Dockerfile` | `https://<agent>.onrender.com` |
| **Frontend** | Vercel | `frontend` | `frontend` | — (Vite build) | `https://<app>.vercel.app` |

> **Important:** All three Python Dockerfiles expect the **repository root** as the Docker build context so that `alembic.ini` and package imports (`backend.app.main`, `mcp_server.app.server`, `genie_agent.app.main`) match identically across local development, Docker Compose, Northflank, and Render.

---

## 1. Create the Neon PostgreSQL Database

1. Sign in to [Neon](https://neon.tech) and create a new project (e.g., `twiggy-genie-prod`).
2. Select a PostgreSQL version (PostgreSQL 16 recommended) and region close to your Northflank Commerce API.
3. Open **Connection Details** and copy the connection string:
   ```text
   postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
   ```
4. Save this string as `DATABASE_URL`.
   - `backend/app/config.py` automatically normalizes `postgres://` and `postgresql://` to `postgresql+psycopg://` (psycopg v3).
   - In production (`ENVIRONMENT=production`), `sslmode=require` is enforced automatically if omitted from `DATABASE_URL`.
   - For Alembic migrations (`alembic upgrade head`), prefer the **direct (non-pooled)** Neon connection string.

---

## 2. Deploy Commerce API to Northflank

1. Create a new **Combined Service** (or **Deployment Service**) in Northflank connected to your Git repository.
2. Build settings:
   - **Build Engine:** Dockerfile
   - **Build Context:** `/` (repository root)
   - **Dockerfile Path:** `backend/Dockerfile`
3. Networking:
   - Expose port `8000` (HTTP) and enable public HTTPS domain.
   - Copy the generated HTTPS URL (e.g., `https://<your-commerce-api-host>`).
4. Health Checks:
   - **Liveness Probe:** `GET /health` on port `8000`
   - **Readiness Probe:** `GET /ready` on port `8000` (verifies database connectivity with `SELECT 1`)
5. Runtime / Start command (matches `Dockerfile` default):
   ```sh
   sh -c "exec uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"
   ```
6. Environment Variables (see `backend/.env.example`):
   ```env
   ENVIRONMENT=production
   PORT=8000
   DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
   DB_SSL_MODE=require
   JWT_SECRET_KEY=<generate-a-long-random-secret>
   JWT_ALGORITHM=HS256
   JWT_EXPIRY_SECONDS=86400
   AUTO_INIT_DB=false
   EVAL_ENDPOINTS_ENABLED=false
   ORDER_SIMULATOR_ENABLED=false
   CORS_ORIGINS=https://<your-vercel-app>.vercel.app
   ORDER_ACCEPTED_AFTER_SECONDS=15
   ORDER_PREPARING_SECONDS=60
   ORDER_OUT_FOR_DELIVERY_SECONDS=120
   ```
   > **Tip:** Generate `JWT_SECRET_KEY` with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
   > You can temporarily leave `CORS_ORIGINS` as a placeholder and update it once Vercel provides your frontend URL.

---

## 3. Run Database Migrations

Do **not** set `AUTO_INIT_DB=true` in production. Run Alembic once before starting traffic (and before every schema release).

Option A — **Northflank One-off Job** (recommended):
- Build Context: `/`
- Dockerfile Path: `backend/Dockerfile`
- Command: `alembic upgrade head`
- Environment Variables: `ENVIRONMENT=production`, `DATABASE_URL=<neon-direct-url>`, `DB_SSL_MODE=require`, `AUTO_INIT_DB=false`

Option B — **From a local shell with the repo checked out**:
```bash
DATABASE_URL="postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require" ENVIRONMENT=production alembic upgrade head
```

Verify the current revision:
```bash
alembic current
```
Expected initial revision: `0001_initial_schema`.

---

## 4. Run Database Seeding (Idempotent)

The API never auto-seeds on startup. Run the seed job manually after migrations succeed.

Option A — **Northflank One-off Job**:
- Build Context: `/`
- Dockerfile Path: `backend/Dockerfile`
- Command: `python -m backend.seed_database`
- Environment Variables: `ENVIRONMENT=production`, `DATABASE_URL=<neon-url>`, `DB_SSL_MODE=require`, `AUTO_INIT_DB=false`

Option B — **From a local shell**:
```bash
DATABASE_URL="postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require" ENVIRONMENT=production python -m backend.seed_database
```
Or pass a local dataset ZIP / extracted directory:
```bash
python -m backend.seed_database --dataset /path/to/twiggy_genie_v1.zip
```
Seeding uses primary-key upserts (`db.get`) and is safe to re-run without creating duplicate restaurants or dishes.

---

## 5. Deploy the Order Simulator Worker (Single Replica)

Keep `ORDER_SIMULATOR_ENABLED=false` on the Commerce API so multiple API replicas never race on order transitions.

Run **exactly 1 replica** as a Northflank **Worker Service**:
- Build Context: `/`
- Dockerfile Path: `backend/Dockerfile`
- Command: `python -m backend.order_simulator`
- Replicas: `1` (the simulator also uses PostgreSQL `pg_try_advisory_lock` + conditional CAS updates as a second safety layer against duplicate transitions)
- Environment Variables:
  ```env
  ENVIRONMENT=production
  DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
  DB_SSL_MODE=require
  AUTO_INIT_DB=false
  SIMULATOR_POLL_SECONDS=5
  ORDER_ACCEPTED_AFTER_SECONDS=15
  ORDER_PREPARING_SECONDS=60
  ORDER_OUT_FOR_DELIVERY_SECONDS=120
  ```
The worker listens for `SIGTERM` / `SIGINT` and exits cleanly without dropping active DB transactions.

---

## 6. Deploy MCP Server to Northflank

1. Create a new **Combined Service** in Northflank connected to your Git repository.
2. Build settings:
   - **Build Engine:** Dockerfile
   - **Build Context:** `/` (repository root)
   - **Dockerfile Path:** `mcp_server/Dockerfile`
3. Networking:
   - Expose port `8001` (HTTP) and enable public HTTPS domain.
   - Note the full Streamable HTTP endpoint: `https://<your-mcp-server-host>/mcp`.
4. Health Check:
   - `GET /health` on port `8001`
5. Start Command (matches `Dockerfile` default):
   ```sh
   python -m mcp_server.app.server
   ```
6. Environment Variables (see `mcp_server/.env.example`):
   ```env
   PORT=8001
   MCP_HOST=0.0.0.0
   COMMERCE_API_URL=https://<your-commerce-api-host>
   BACKEND_TIMEOUT_SECONDS=15
   ```
   - Bearer tokens are forwarded per request from the Genie Agent to the MCP server and then to the Commerce API.
   - All 8 tools remain registered under Streamable HTTP at `/mcp`: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

---

## 7. Deploy Genie Agent to Render

1. Create a new **Web Service** on [Render](https://render.com) connected to your Git repository.
2. Configure:
   - **Language / Runtime:** Docker
   - **Root Directory:** *(leave blank — repository root)*
   - **Docker Build Context Directory:** `.`
   - **Dockerfile Path:** `genie_agent/Dockerfile`
   - **Health Check Path:** `/health`
   - **Instances:** `1` (recommended while using LangGraph `InMemorySaver`; scaling past 1 replica requires swapping in a persistent checkpointer such as `langgraph-checkpoint-postgres` so mid-flow confirmation interrupts survive across replicas/restarts)
3. Start Command (matches `Dockerfile` default):
   ```sh
   sh -c "exec uvicorn genie_agent.app.main:app --host 0.0.0.0 --port ${PORT:-8002}"
   ```
4. Environment Variables (see `genie_agent/.env.example`):
   ```env
   PORT=8002
   COMMERCE_API_URL=https://<your-commerce-api-host>
   BACKEND_TIMEOUT_SECONDS=15
   MCP_SERVER_URL=https://<your-mcp-server-host>/mcp
   MCP_TIMEOUT_SECONDS=15
   MCP_SSE_READ_TIMEOUT_SECONDS=30
   GOOGLE_API_KEY=<your-google-gemini-api-key>
   GEMINI_MODEL=gemini-3.5-flash-lite
   GEMINI_REQUEST_TIMEOUT_SECONDS=20
   GEMINI_RETRY_ATTEMPTS=2
   GEMINI_MAX_OUTPUT_TOKENS=1024
   GEMINI_MAX_HISTORY_MESSAGES=12
   GEMINI_MAX_TOOL_RESULT_CHARS=12000
   AGENT_MAX_TOOL_ROUNDS=6
   CORS_ORIGINS=https://<your-vercel-app>.vercel.app
   ```
   - Never use wildcard `*` for `CORS_ORIGINS`.
   - Every `/chat` request opens its own scoped MCP session via `async with mcp_tools(...)` and closes it even on exceptions. User bearer tokens are never cached globally or persisted in LangGraph state.

---

## 8. Deploy Frontend to Vercel

1. Import your Git repository into [Vercel](https://vercel.com).
2. Configure Build & Development Settings:
   - **Framework Preset:** Vite
   - **Root Directory:** `frontend`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
3. Environment Variables (see `frontend/.env.example`):
   ```env
   VITE_API_BASE_URL=https://<your-commerce-api-host>
   VITE_AGENT_API_URL=https://<your-genie-agent-host>
   ```
   - Do **not** include any secret keys (`GOOGLE_API_KEY`, `JWT_SECRET_KEY`, `DATABASE_URL`) in `VITE_*` variables.
   - `frontend/vercel.json` is already configured with SPA rewrites so direct route refreshes (`/orders/...`, `/genie/...`, `/restaurants/...`) resolve to `index.html`.
4. Deploy and copy your Vercel URL (e.g., `https://<your-vercel-app>.vercel.app`).

---

## 9. Configure CORS

Once Vercel assigns your production URL, update `CORS_ORIGINS` (comma-separated, no trailing slash, no `*`) on **both**:

1. **Commerce API (Northflank):** `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
2. **Genie Agent (Render):** `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`

Redeploy/restart both services after updating environment variables.
(MCP Server is called server-to-server by Genie Agent and does not need browser CORS.)

---

## 10. Local Testing with Docker Compose

1. Copy `.env.example` to `.env` and fill in `GOOGLE_API_KEY` and `JWT_SECRET_KEY`.
2. Start PostgreSQL, run Alembic migrations, start Commerce API, Order Simulator, MCP Server, and Genie Agent:
   ```bash
   docker compose up --build
   ```
3. (Optional) Seed restaurants and dishes into the local PostgreSQL database:
   ```bash
   docker compose --profile seed run --rm seed
   ```
4. Start the frontend against the local stack:
   ```bash
   cd frontend && npm install && npm run dev
   ```

---

## 11. End-to-End Production Smoke Test

1. Health checks:
   - `GET https://<your-commerce-api-host>/health` → `{"status":"healthy","service":"twiggy-genie-api"}`
   - `GET https://<your-commerce-api-host>/ready` → `{"status":"ready","service":"twiggy-genie-api"}`
   - `GET https://<your-mcp-server-host>/health` → `{"status":"healthy","service":"twiggy-genie-mcp"}`
   - `GET https://<your-genie-agent-host>/health` → `{"status":"healthy","service":"twiggy-genie-agent"}`
2. Open `https://<your-vercel-app>.vercel.app`:
   - Sign up a new user (e.g., in a city present in the seeded dataset).
   - Browse `/discover` and open a restaurant menu.
   - Ask Genie AI to search for food, add an item to cart, and preview the order.
   - Confirm the order in the UI card (`yes`) and verify the order appears under `/orders`.
   - Confirm the Order Simulator transitions status: `placed` → `accepted` → `preparing` → `out_for_delivery` → `delivered`.
   - Reload `/orders/<id>` directly in the browser to verify Vercel SPA rewrites.
3. Auth & Security checks:
   - Verify `POST https://<your-commerce-api-host>/api/eval/token` returns `404` in production.
   - Verify `POST https://<your-mcp-server-host>/mcp` rejects unauthenticated requests.
   - Verify browser requests from an unapproved origin are blocked by CORS.
