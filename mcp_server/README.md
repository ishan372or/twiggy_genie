# Twiggy Genie MCP Server

The MCP server exposes eight authenticated tools over FastMCP Streamable HTTP. Each tool is a thin adapter to the Twiggy Genie FastAPI backend; dietary, allergen, pricing, cart, confirmation, and order rules remain enforced by the backend.

## Tools

The public tool set is exactly:

```text
search_restaurants
get_menu
add_to_cart
view_cart
preview_order
place_order
track_order
cancel_order
```

`preview_order` returns the backend-generated confirmation ID. `place_order` requires that ID and forwards it to the backend, which performs expiry, ownership, cart-state, single-use, and high-value confirmation checks.

## Architecture

- `app/server.py` creates the FastMCP instance and registers the eight tools.
- `app/auth.py` extracts the Bearer token from the current MCP request.
- `app/backend_client.py` creates a per-request async HTTP client and forwards the token to FastAPI.
- `app/config.py` reads environment-based URLs, timeouts, host, and port.
- `app/schemas/tools.py` defines typed MCP input/output contracts.
- `app/utils.py` preserves the existing tools' `get_backend_client` import path.

No token or user ID is stored globally. User identity comes from the forwarded backend Bearer token; tool arguments never supply the authenticated user.

## Configuration

```text
BACKEND_URL=http://localhost:8000
BACKEND_TIMEOUT_SECONDS=15
MCP_HOST=0.0.0.0
MCP_PORT=8001
```

The backend must be running and initialized before calling the tools. The
repository root `.env` is the single configuration source for these values.

## Local installation and run

From the repository root:

```powershell
venv\Scripts\python.exe -m pip install -r mcp_server\requirements.txt
venv\Scripts\fastmcp.exe run mcp_server\app\server.py `
  --transport streamable-http `
  --host 0.0.0.0 `
  --port 8001 `
  --path /mcp
```

Alternatively, from `mcp_server/`:

```powershell
..\venv\Scripts\fastmcp.exe run app\server.py --transport streamable-http --host 0.0.0.0 --port 8001 --path /mcp
```

The MCP endpoint is:

```text
http://localhost:8001/mcp
```

## Authentication

Send the backend-generated token on the MCP request:

```text
Authorization: Bearer <token>
```

Tokens can be obtained from the FastAPI evaluation endpoint or normal login endpoint. The MCP server only forwards the credential; the backend validates it on every request.

## MCP Inspector

Start the server, open MCP Inspector, and connect to `http://localhost:8001/mcp`. Configure the connection with the same `Authorization: Bearer <token>` header. Verify that the Tools panel lists exactly eight tools.

## Docker

```powershell
docker build -t twiggy-genie-mcp mcp_server
docker run --rm -p 8001:8001 `
  -e BACKEND_URL=http://host.docker.internal:8000 `
  twiggy-genie-mcp
```

The Dockerfile exposes port `8001` and starts Streamable HTTP at `/mcp`.

## Verification

From the repository root:

```powershell
venv\Scripts\python.exe -m py_compile mcp_server\app\server.py mcp_server\app\auth.py mcp_server\app\backend_client.py
```

The in-process FastMCP protocol test should discover the eight names listed above. Backend-dependent tool calls additionally require the FastAPI service and its database to be running.
