# Twiggy Genie — System Architecture

## 1. Overview

Twiggy Genie is a safety-first conversational food-commerce application built using React, FastAPI, PostgreSQL, LangGraph, and an authenticated Model Context Protocol (MCP) server.

It supports restaurant discovery, menu exploration, dietary and allergen constraints, individual and family ordering, persistent carts, explicit order confirmation, and order tracking.

## 2. High-Level Architecture

```mermaid
flowchart TB
    U[User] --> FE[React Frontend - Vercel]
    FE --> API[FastAPI Backend - Azure VM]
    API --> AUTH[Authentication and Profiles]
    API --> CHAT[Conversation API]
    CHAT --> GRAPH[LangGraph Workflow]
    GRAPH --> GUARD[Safety Guardrails]
    GRAPH --> SERVICES[Commerce Services]
    API --> MCP[Authenticated MCP Server]
    MCP --> SERVICES
    AUTH --> DB[(PostgreSQL 16)]
    SERVICES --> DB
    CHAT --> DB
```

## 3. Deployment Architecture

```mermaid
flowchart TB
    B[Browser] --> V[Vercel Frontend]
    B -->|HTTPS| C[Caddy Reverse Proxy]
    C --> F[FastAPI Backend on Azure VM]
    F --> P[(PostgreSQL)]
```

The frontend is deployed on Vercel. The backend is hosted on an Azure virtual machine and exposed over HTTPS through Caddy. PostgreSQL provides persistent application storage.

## 4. Backend Components

- Authentication and account management.
- User profiles and preferences.
- Restaurant and menu discovery.
- Cart and order management.
- Dietary, allergen, budget, and confirmation guardrails.
- Conversation processing and persistence.
- MCP server exposing supported application operations.

## 5. Conversational Workflow

```mermaid
flowchart TD
    A[User Message] --> B[Context Processing]
    B --> C[Intent Interpretation]
    C --> D[LangGraph Workflow]
    D --> E[Relevant Service or Tool]
    E --> F[Application Validation]
    F --> G[Response to User]
```

The workflow interprets requests, uses conversation context, and invokes relevant application services. Configured LLM providers may assist with language understanding and response generation. Application-level validation remains responsible for consequential operations.

## 6. MCP Integration

The MCP endpoint is `/mcp`. The application exposes the following eight tools:

| Tool | Purpose |
|---|---|
| `search_restaurants` | Search restaurants |
| `get_menu` | Retrieve a restaurant menu |
| `add_to_cart` | Add dishes to a cart |
| `view_cart` | View cart contents |
| `preview_order` | Preview an order |
| `place_order` | Place a confirmed order |
| `track_order` | Retrieve order status |
| `cancel_order` | Request order cancellation |

MCP operations use authenticated access and backend validation.

## 7. Data Architecture

The principal logical entities include:

- Users, profiles, and preferences.
- Restaurants and dishes.
- Carts and cart items.
- Orders and order items.
- Order confirmations and order status history.
- Conversations and messages.
- Password reset tokens.

```mermaid
erDiagram
    USERS ||--o| USER_PROFILES : has
    USERS ||--o{ USER_PREFERENCES : configures
    USERS ||--o{ CARTS : owns
    USERS ||--o{ ORDERS : places
    USERS ||--o{ CONVERSATIONS : starts
    RESTAURANTS ||--o{ DISHES : offers
    CARTS ||--o{ CART_ITEMS : contains
    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ ORDER_STATUS_HISTORY : records
    CONVERSATIONS ||--o{ MESSAGES : contains
```

This is a logical overview. Database models and migrations define the actual schema and constraints.

## 8. Safety and Order Integrity

- Dietary and allergen restrictions are validated by application logic.
- Budget constraints are considered during relevant operations.
- Family-order items can retain member labels.
- Order preview is separate from order placement.
- Order placement requires an explicit confirmation flow.
- The backend validates consequential operations rather than trusting conversational text alone.

## 9. Order Confirmation Flow

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant A as FastAPI
    participant D as PostgreSQL
    U->>F: Request order preview
    F->>A: Preview request
    A->>D: Validate cart
    D-->>A: Cart information
    A-->>F: Preview and confirmation information
    U->>F: Explicit confirmation
    F->>A: Order placement request
    A->>D: Validate and create order
    D-->>A: Order result
    A-->>F: Confirmation response
```

## 10. API Surface

- `/health` and `/api/health` — health checks.
- `/api/auth/*` — authentication.
- `/api/profile` — profile operations.
- `/api/restaurants` — restaurant and menu discovery.
- `/api/cart` — cart operations.
- `/api/orders` — order operations.
- `/api/chat` — conversational requests.
- `/api/conversations` — conversation history.
- `/mcp` — MCP protocol endpoint.

Refer to the README and backend route definitions for exact HTTP methods and request formats.

## 11. Testing and Evaluation

The README documents automated backend tests, intent evaluation, MCP tool-call metrics, and frontend build validation.

Recorded evaluation results describe specific project test runs. They are not guarantees of live LLM performance or external service availability.

## 12. Design Trade-offs and Limitations

- PostgreSQL provides persistent relational storage.
- LangGraph organizes conversational processing into a workflow.
- MCP exposes selected application capabilities through a standard tool interface.
- Backend guardrails separate conversational suggestions from consequential commerce operations.
- The application uses its own restaurant and dish dataset.
- Order status and delivery estimates are simulated application features.
- The project does not claim live payment gateway, restaurant inventory, or third-party delivery integration.

## 13. Source of Truth

Backend source code, database models, migrations, API route definitions, tests, and deployment configuration are authoritative for implementation-level details.
