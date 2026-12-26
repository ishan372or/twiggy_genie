# Twiggy Genie frontend

This is the React/Vite frontend for the existing Twiggy Genie services.

## Run locally

From the repository root, start the commerce backend and MCP server first. Then start the Genie Agent on port `8002` and run:

```powershell
cd frontend
npm install
npm run dev
```

The Vite configuration reads the root `../.env` through `envDir`; there is no
second frontend environment file.

The frontend uses:

- `VITE_API_BASE_URL` for the commerce API (default `http://localhost:8000`)
- `VITE_AGENT_API_URL` for the Genie Agent (default `http://localhost:8002`)

Production verification:

```powershell
npm run build
npm run preview
```

Authentication tokens are kept in `sessionStorage`, matching the existing bearer-token API. The chat confirmation flow always resumes the existing `conversation_id` through `/chat`; it never calls the commerce `place_order` endpoint directly.
