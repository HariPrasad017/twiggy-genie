# Twiggy Genie — Order Food from Any AI Assistant, over MCP

**India AI Open Contest 2026 — Round 2 Submission**

Twiggy Genie is a production-oriented, safety-first AI food-ordering platform featuring a FastAPI commerce backend, an authenticated Streamable HTTP MCP server (`/mcp`) exposing 8 typed tools (verified with the official Python MCP SDK `mcp==2.3.0`), an intent-driven Genie AI agent with SSE streaming, deterministic dietary/allergen guardrails, and a warm consumer-friendly React + TypeScript + Tailwind web application.

## Features

- **Authentication & User Isolation**: Signup, login, JWT Bearer authentication, per-user carts/orders, and `POST /api/eval/token` for automated evaluation.
- **Deterministic Food Safety Guardrails**: Enforces `veg`, `nonveg`, `eggetarian`, and `jain` diet rules (`jain_friendly` at dish level), normalized allergen intersection checks, and incomplete-allergen exclusion across search, menu, add-to-cart, preview, and order placement.
- **Two-Phase Cryptographic Order Confirmation**: `preview_order` binds a 32-byte random `confirmation_id` to the user, SHA-256 cart hash, total, and 5-minute TTL; `place_order` atomically consumes it and enforces explicit user acknowledgement above ₹2,000.
- **Prompt-Injection Defence**: Neutralizes untrusted instructions in restaurant descriptions and isolates LLM tool calls behind backend intent allowlists (`ALLOWED_TOOLS_BY_INTENT`).
- **Deterministic Haversine ETA**: `ETA = dish prep_minutes + ceil((distance_km / DELIVERY_SPEED_KMH) * 60) + BASE_HANDOFF_MINUTES`.
- **Background Order Lifecycle Simulator**: Advances orders `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` with persisted status history and eligible-status cancellation (`PLACED`, `ACCEPTED`).
- **Streamable HTTP MCP Server (`/mcp`)**: Exposes all 8 required tools with typed input/output schemas, `Mcp-Session-Id` lifecycle, and Bearer auth.
- **Genie AI Agent & Consumer Web App**: Warm Ivory/Coral/Plum UI with SSE-streaming chat, interactive dish recommendation cards, understandable tool-execution traces, restaurant/menu explorer, live cart cockpit, order tracking, and Food Safety Profile.

## Tech Stack

- **Backend**: Python 3.10+, FastAPI, Uvicorn, Pydantic, SQLAlchemy 2.0, Alembic, `psycopg2-binary` (PostgreSQL / Neon in production; SQLite for local dev/testing)
- **MCP**: Streamable HTTP JSON-RPC 2.0 at `/mcp` (verified with official `mcp==2.3.0` Python SDK)
- **AI**: Gemini / Groq native tool-calling abstraction + intent-driven deterministic fallback
- **Frontend**: React 18, Vite 6.4.6, TypeScript, Tailwind CSS, Lucide Icons
- **Testing & Eval**: Pytest (`41` tests) + `scripts/run_evals.py` (`40` intents)

## Installation & Local Setup

### 1. Environment Variables & Live LLM Credentials
Copy `.env.example` to `.env` in the project root:
```bash
cp .env.example .env
```
To enable a live LLM provider instead of the deterministic fallback engine, set one of the following in `.env` (never commit `.env` or expose keys in frontend code):
- **Gemini**: `LLM_PROVIDER=gemini` and `GEMINI_API_KEY=<your-key>` (default model: `gemini-2.5-flash`)
- **Groq**: `LLM_PROVIDER=groq` and `GROQ_API_KEY=<your-key>` (default model: `llama-3.3-70b-versatile`)
- **Auto / Fallback**: `LLM_PROVIDER=auto` uses Gemini if set, else Groq if set, else deterministic fallback.

### 2. Database Setup (PostgreSQL / Neon or Local SQLite)
- **Production (Neon PostgreSQL)**:
  ```bash
  export DATABASE_URL="postgresql://USER:PASSWORD@YOUR-NEON-HOST.neon.tech/neondb?sslmode=require"
  cd backend
  python -m alembic upgrade head
  python -m app.seed
  ```
- **Local Development (SQLite)**:
  Leave `DATABASE_URL=sqlite:///./twiggy_genie.db` in `.env`. On startup, the backend initializes the schema and idempotently seeds all **120 restaurants** (`R001`–`R120`) and **3,000 dishes** (`D0001`–`D3000`).

### 3. Backend Setup & Run
```bash
pip install -r backend/requirements.txt
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. Frontend Setup & Run
```bash
cd frontend
npm install
npm run dev
```
The Vite dev server proxies `/api`, `/mcp`, and `/health` to `http://127.0.0.1:8000`.

## API Endpoints

- `GET /health` — Health check & seeded dataset counts
- `POST /api/auth/signup` — Register user with dietary/allergen profile
- `POST /api/auth/login` — Authenticate and receive Bearer JWT
- `POST /api/eval/token` — Create isolated evaluation user & return `{"token": "..."}`
- `GET /api/profile`, `PUT /api/profile` — Retrieve/update diet, allergens, city, address, budget
- `GET /api/restaurants`, `GET /api/restaurants/{id}`, `GET /api/restaurants/{id}/menu`
- `GET /api/cart`, `POST /api/cart/items`, `PUT /api/cart/items/{dish_id}`, `DELETE /api/cart/items/{dish_id}`
- `POST /api/orders/preview`, `POST /api/orders/place`, `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`
- `POST /api/chat`, `POST /api/chat/stream` (SSE)

## MCP Endpoint & External Client Connection

- **Endpoint**: `http://127.0.0.1:8000/mcp` (Streamable HTTP)
- **Authentication**: `Authorization: Bearer <token>`

### Generate a Test Token
```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

### Connect MCP Inspector
1. Start MCP Inspector (`npx @modelcontextprotocol/inspector`).
2. Select **Streamable HTTP** transport.
3. URL: `http://127.0.0.1:8000/mcp`
4. Add header: `Authorization: Bearer <token>`
5. Click **Connect** to discover and invoke all 8 tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

## Automated Tests & Evaluation

### Run Pytest Suite
```bash
python -m pytest tests/ -v
```
All **41/41** tests pass, including `tests/test_mcp_official_sdk.py` (official `mcp==2.3.0` `streamable_http_client` + `ClientSession`), API/commerce tests, 15 agent behaviour tests, 6 targeted regression tests, 5 NLU/MCP session tests, multi-turn SSE tests, and 7 adversarial security tests.

### Run 40-Intent Evaluation
```bash
python scripts/run_evals.py
```
Actual results recorded in `eval_report.json` (deterministic fallback mode; no external LLM key configured):
- **Total intents**: 40
- **Successful tasks**: 40 (100.0%)
- **Constraint / Allergen / Diet / Budget / Confirmation violations**: 0
- **Unsolicited cart mutations**: 0
- **Average MCP tool calls**: 3.7
- **Average latency**: 56.15 ms

## Deployment

`Dockerfile.backend` (with `HEALTHCHECK`), `Dockerfile.frontend` (Nginx), and `docker-compose.yml` (with persistent `twiggy_data` volume at `/data/twiggy_genie.db`) are configured for independent or combined deployment:
- Set `JWT_SECRET`, `CORS_ORIGINS`, `DATABASE_URL`, and optional `GEMINI_API_KEY` / `GROQ_API_KEY` on the backend.
- Pass `VITE_API_BASE_URL=<backend-public-url>` as a build arg when building `Dockerfile.frontend`.

## AI Usage Disclosure

This submission was engineered with AI coding assistance (Gemini) for scaffolding, implementation, test generation, and documentation, with backend, MCP SDK, security, and fallback evaluation behaviors verified by executing `pytest` and `scripts/run_evals.py`.
