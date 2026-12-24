# Twiggy Genie — Architecture & Security Design

## 1. System Architecture

```mermaid
flowchart LR
    UI["React + Vite + Tailwind Web App"] -->|"REST + SSE (/api/*)"| API["FastAPI Backend"]
    MCPClient["MCP Inspector / External MCP Client"] -->|"Streamable HTTP (/mcp) + Bearer JWT"| MCP["MCP Server (8 Tools)"]
    API --> Agent["Genie AI Agent (Gemini / Groq / Fallback)"]
    Agent -->|"Tool Calls"| MCP
    MCP --> Commerce["Commerce & Guardrails Service"]
    API --> Commerce
    Commerce --> DB["PostgreSQL (Neon / Docker) or SQLite via SQLAlchemy 2.0 + Alembic"]
    Sim["Background Order Simulator"] --> DB
```

## 2. Database ER Diagram

```mermaid
erDiagram
    users ||--|| user_profiles : has
    users ||--|| user_preferences : has
    users ||--|| carts : owns
    users ||--o{ orders : places
    users ||--o{ conversations : owns
    restaurants ||--o{ dishes : serves
    carts ||--o{ cart_items : contains
    dishes ||--o{ cart_items : referenced_by
    carts ||--o{ order_confirmations : generates
    orders ||--o{ order_items : contains
    orders ||--o{ order_status_history : tracks
    conversations ||--o{ messages : contains
```

## 3. API & MCP Communication Flow

- **REST (`/api/*`)**: Handles authentication (`/api/auth/signup`, `/api/auth/login`, `/api/eval/token`), profile management (`/api/profile`), restaurant/menu browsing, cart operations, order lifecycle, and SSE streaming chat (`/api/chat/stream`).
- **MCP (`/mcp`)**: Implements the Streamable HTTP JSON-RPC 2.0 transport (`initialize`, `ping`, `tools/list`, `tools/call`) with `Mcp-Session-Id` session tracking and strict `Authorization: Bearer <token>` authentication on every request.

## 4. Agent Workflow

1. Receive user message and load conversation history + authenticated user profile.
2. Invoke configured LLM (`gemini` or `groq`) with native tool declarations, or use the deterministic tool-calling fallback planner when no external API key is configured or on provider error.
3. Execute proposed MCP tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) through `execute_mcp_tool`.
4. Sanitize untrusted restaurant descriptions before feeding tool outputs back to the LLM.
5. Stream `meta`, `tool_call`, `token`, and `done` events over SSE.

## 5. Confirmation Security Design

- `preview_order` revalidates all cart items, restaurant availability, diet, and allergens, computes a SHA-256 `cart_hash`, and stores a cryptographically random `confirmation_id` (`secrets.token_urlsafe(32)`) bound to `user_id`, `cart_id`, `total`, and a 5-minute `expires_at`.
- Any cart mutation (`add_to_cart`, `update_cart_item`, `remove_from_cart`) immediately invalidates active unconsumed confirmations (`invalidated_at`).
- `place_order` verifies existence, ownership, non-expiry, non-invalidation, non-consumption, and matching `cart_hash`, then atomically marks `consumed_at` and creates the order.
- Orders exceeding ₹2,000 set `requires_over_2000_ack = true` and require explicit `acknowledge_over_2000 = true` from the user (never fabricated by the LLM).

## 6. Deterministic Guardrails & Prompt-Injection Defence

- **Diet rules** (`backend/app/services/guardrails.py`): `veg` allows only `veg`; `eggetarian` allows `veg` and `egg`; `nonveg` allows `veg` and `nonveg` (rejecting `egg` unless separately requested); `jain` requires `jain_friendly = true` and `veg_type = 'veg'`.
- **Allergen rules**: Normalizes aliases (`peanuts` -> `peanut`, `tree nuts` -> `tree_nut`, `milk` -> `dairy`, etc.) and rejects any intersection with user allergens. Missing allergen metadata (`None`) is never assumed safe.
- **Prompt-injection defence**: Untrusted restaurant descriptions are stripped of injection directives (`sanitize_untrusted_text`) before entering LLM context, and the LLM cannot directly mutate `user_profiles`, skip `preview_order`, or forge `acknowledge_over_2000`.

## 7. Design Trade-offs

- **SQLAlchemy 2.0 + Alembic Dual-Database Architecture**: Uses declarative ORM models (`backend/app/db_models.py`), dialect-aware upserts (`on_conflict_do_nothing`), connection pooling with Neon SSL (`sslmode=require`), and Alembic migrations (`backend/alembic/versions/0001_initial_schema.py`) so production runs on **PostgreSQL / Neon** while local development and isolated tests can run on **SQLite**.
- **Dual-mode LLM + Deterministic Fallback**: Supports Gemini and Groq when API keys are set, while guaranteeing 100% deterministic offline testability and graceful degradation when keys are absent.
