# Twiggy Genie

<!-- TWIGGY-GENIE-LIVE-DEMO -->
## Live Demo

- **Frontend:** https://twiggy-genie-kappa-ten.vercel.app/
- **Backend:** https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com
- **Health:** https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com/health
- **MCP:** https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com/mcp

The frontend is hosted on Vercel and the backend on an Azure virtual machine. Production secrets and credentials are maintained outside this public repository.

**An intelligent, safety-first conversational food-commerce platform powered by LangGraph, MCP (Model Context Protocol), FastAPI, PostgreSQL, and React.**

[![Backend](https://img.shields.io/badge/Backend-FastAPI%20%7C%20PostgreSQL%2016-27845B)](#technology-stack)
[![Agent](https://img.shields.io/badge/Agent-LangGraph%20%2B%20MCP%20SDK-482C42)](#mcp-integration)
[![Frontend](https://img.shields.io/badge/Frontend-React%20%7C%20TypeScript%20%7C%20Vite-EF654A)](#technology-stack)
[![Tests](https://img.shields.io/badge/PostgreSQL%20Pytest-186%20Passed-27845B)](#evaluation-and-testing)
[![Eval](https://img.shields.io/badge/40--Intent%20Eval-39%2F40%20(97.5%25)-27845B)](#evaluation-and-testing)
[![Deployment](https://img.shields.io/badge/Deployment-Azure%20%2B%20Vercel-0078D4)](#live-demo-and-production-deployment)

---

## Table of Contents

- [A. Project Introduction](#a-project-introduction)
- [Live Demo and Production Deployment](#live-demo-and-production-deployment)
- [B. Key Features](#b-key-features)
- [C. How Twiggy Genie Works](#c-how-twiggy-genie-works)
- [D. Architecture Overview](#d-architecture-overview)
- [E. MCP Integration](#e-mcp-integration)
- [F. Safety and Responsible AI](#f-safety-and-responsible-ai)
- [G. Technology Stack](#g-technology-stack)
- [H. Database Design](#h-database-design)
- [I. Evaluation and Testing](#i-evaluation-and-testing)
- [J. Dataset](#j-dataset)
- [K. Project Structure](#k-project-structure)
- [L. Local Setup and Installation](#l-local-setup-and-installation)
- [M. API and Application Interfaces](#m-api-and-application-interfaces)
- [N. Docker and Production Deployment](#n-docker-and-production-deployment)
- [O. Known Limitations and Future Improvements](#o-known-limitations-and-future-improvements)
- [P. Conclusion](#p-conclusion)

---

## A. Project Introduction

**Twiggy Genie** is an end-to-end AI food-ordering and food-safety concierge built for the **India AI Open Contest 2026 (Round 2)**.

Conventional food-delivery interfaces force users to manually cross-check restaurant menus against dietary rules, hidden allergens, meal budgets, and family members' preferences. Conversely, naive LLM chatbots often hallucinate menu items, ignore allergen metadata, or mutate carts without user consent.

Twiggy Genie bridges this gap by combining **conversational natural-language understanding** with **deterministic PostgreSQL commerce and safety enforcement**:

- **Who it is for:** Individual diners with strict dietary or allergen constraints (Vegetarian, Non-Vegetarian, Jain, Eggetarian; peanut, dairy, gluten, soy, shellfish, egg, and tree-nut exclusions) as well as families ordering mixed-diet meals together from a single restaurant.
- **What makes it different:** Every discovery, menu lookup, cart mutation, order preview, and order placement executes through **typed MCP tools** backed by **PostgreSQL** and deterministic guardrails. The AI never invents dishes, never bypasses dietary or allergen checks, and never places an order without an explicit preview and confirmation.

---

## Live Demo and Production Deployment

### Live Application

<div align="center">

### [🚀 Try Twiggy Genie – Live Demo](https://twiggy-genie-kappa-ten.vercel.app/)

**Experience the deployed conversational food-commerce application.**

</div>

| Component | Public URL |
|---|---|
| Live Frontend | [https://twiggy-genie-kappa-ten.vercel.app/](https://twiggy-genie-kappa-ten.vercel.app/) |
| Backend API | [Azure Production Backend](https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com) |
| Backend Health Check | [Check API Health](https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com/health) |
| MCP Server | `https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com/mcp` |

### Production Infrastructure

Twiggy Genie is deployed using a distributed frontend and backend architecture. The frontend is hosted on Vercel, while the backend and PostgreSQL database run on a Microsoft Azure Virtual Machine using Docker containers.

| Deployment Layer | Platform / Technology | Responsibility |
|---|---|---|
| Frontend Hosting | Vercel | React application hosting and production builds |
| Cloud Infrastructure | Microsoft Azure Virtual Machine | Hosts backend infrastructure |
| Operating System | Ubuntu 24.04 LTS | Linux production environment |
| Backend | FastAPI + Uvicorn | REST APIs, SSE streaming, and MCP server |
| Database | PostgreSQL 16 | Persistent application and commerce data |
| Containerization | Docker | Isolated application services |
| Container Orchestration | Docker Compose | Production multi-container management |
| Reverse Proxy | Caddy | HTTPS termination and backend reverse proxy |
| SSL/TLS | Let's Encrypt | Automated HTTPS certificate provisioning and renewal |

### Production Deployment Architecture

The frontend and backend are deployed independently and communicate through secure HTTPS requests.

```mermaid
flowchart TB
    USER["User / Browser"]

    subgraph FRONTEND["Frontend Hosting"]
        VERCEL["Vercel"]
        REACT["React + TypeScript + Vite"]
        VERCEL --> REACT
    end

    subgraph AZURE["Microsoft Azure - Ubuntu 24.04 VM"]
        CADDY["Caddy Reverse Proxy<br/>HTTPS :443"]

        subgraph DOCKER["Docker Compose Production Environment"]
            BACKEND["FastAPI Backend<br/>Uvicorn :8000"]
            POSTGRES[("PostgreSQL 16<br/>Persistent Docker Volume")]
        end

        CADDY --> BACKEND
        BACKEND <-->|"SQLAlchemy"| POSTGRES
    end

    USER --> VERCEL
    REACT -->|"REST API / SSE / HTTPS"| CADDY
```

### Frontend Deployment – Vercel

- The React and TypeScript frontend is deployed independently on Vercel.
- Vite generates the optimized production build.
- The production environment variable `VITE_API_BASE_URL` points to the public Azure backend.
- The deployed frontend communicates with the backend through HTTPS.

Production frontend configuration:

```env
VITE_API_BASE_URL=https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com
```

### Backend Deployment – Microsoft Azure

- A Microsoft Azure Virtual Machine running Ubuntu 24.04 LTS hosts the production backend.
- Docker Engine and Docker Compose manage the application containers.
- The FastAPI application runs inside a dedicated Docker container.
- Uvicorn serves the backend internally on port `8000`.
- Database migrations and initial dataset seeding are performed during backend startup.
- Caddy forwards public HTTPS requests to the internal backend container.

### Database Deployment – PostgreSQL

- PostgreSQL 16 runs in a dedicated Docker container.
- The backend communicates with PostgreSQL through a private Docker network.
- Database data is stored in a persistent Docker volume.
- PostgreSQL is not directly exposed through a public host port.

### Reverse Proxy and HTTPS – Caddy

- Caddy acts as the public HTTPS entry point.
- Incoming HTTPS traffic on port `443` is reverse-proxied to the FastAPI backend.
- Let's Encrypt automatically provisions the TLS certificate.
- Caddy maintains certificate data in persistent Docker volumes, enabling automatic renewal.
- The backend is not directly exposed to the public internet.

### Production Environment and Security

- Production configuration is maintained separately from local development configuration.
- Database credentials and JWT signing secrets are stored in a protected server-side `.env.production` file.
- Production secrets are excluded from the public GitHub repository.
- CORS is configured to permit the deployed Vercel frontend origin.
- PostgreSQL is accessible through the private Docker network.
- HTTPS protects communication between the deployed frontend and backend.

### Production Deployment Verification

The following production checks have been successfully performed:

| Verification | Result |
|---|---|
| Public Vercel frontend | Passed |
| User registration and login | Passed |
| Restaurant search | Passed |
| Menu retrieval | Passed |
| Cart item addition | Passed |
| Azure backend health check | HTTP 200 |
| PostgreSQL connectivity | Passed |
| Database dataset seeding | Passed |
| HTTPS certificate provisioning | Passed |
| CORS preflight verification | HTTP 200 |

**Production health response:**

```json
{
  "status": "ok",
  "app": "Twiggy Genie",
  "restaurants": 120,
  "dishes": 3000
}
```

The production health endpoint confirms application availability and the seeded restaurant and dish counts.

---

## B. Key Features

### Conversational Food Discovery

- **Natural-language search:** Understands multi-constraint queries such as "spicy vegetarian dishes under ₹300 without peanuts", "show me the menu of Tadka Cafe 73", "most spiciest non-veg dish", and "recommend only one best non-veg dish".
- **Grounded category & cuisine browsing:** Supports category-only summaries (without rendering unwanted dish cards) and computes city-specific availability directly from open restaurants in PostgreSQL.
- **Multi-turn context & persistence:** Preserves active menu snapshots, dish IDs, constraints, and conversation history across tabs and browser refreshes via PostgreSQL-backed `conversations` and `messages` tables.

### Personalized Food Preferences

- **Individual vs. Mixed / Family ordering modes:**
  - **Individual mode** enforces the user's saved diet (`veg`, `nonveg`, `jain`, `eggetarian`) as a strict filter.
  - **Mixed / Family mode** allows `VEG`, `NON-VEG`, and `EGG` dishes together in a single restaurant order while preserving every dish's true dietary badge and enforcing all allergen restrictions.
- **Optional family member attribution:** Supports tagging cart and order items for family members (e.g., "Add Kung Pao Chicken for my brother" -> `member_label: "Brother"`).
- **Conversational budget management:** Supports updating the saved meal budget (e.g., "set the budget to Rs 7000") and persists it to the user's PostgreSQL profile.

### Intelligent Cart Management

- **Exact dish-ID identity:** Resolves positional references ("add the second dish", "add the last dish") and named selections strictly against the active menu/recommendation snapshot and verifies dish IDs against PostgreSQL before mutation.
- **Bulk additions and removals:** Supports "add all dishes", "add the first four", "remove last 4 dishes", "remove 2 Medu Vada", and atomic cart clearing.
- **One-restaurant-per-order enforcement:** Prevents mixing items from multiple restaurants in one cart (HTTP `409 Conflict`) and requires explicit user consent before clearing an existing cart for a new restaurant.

### Safe Checkout and Order Management

- **Two-phase checkout:** Requires generating an expiring, cart-hash-bound `preview_order` confirmation ID before `place_order` can succeed.
- **High-value (>₹2,000) safeguard:** Orders exceeding ₹2,000 require explicit user acknowledgement tied to the exact preview before final placement.
- **Order lifecycle tracking & cancellation:** Supports tracking orders (`PLACED` -> `ACCEPTED` -> `PREPARING` -> `OUT_FOR_DELIVERY` -> `DELIVERED`) via a background simulator and cancelling orders only in permitted states (`PLACED` or `ACCEPTED`).

### AI and Integration Capabilities

- **LangGraph state-machine orchestration:** Separates input validation, context loading, intent classification, query planning, restaurant/menu retrieval, safety validation, cart/order execution, and response generation.
- **Official MCP server (`/mcp`):** Exposes all 8 commerce tools over Streamable HTTP with Bearer-token authentication.
- **Provider abstraction + deterministic fallback:** Supports Groq, Gemini, or a zero-cost deterministic fallback engine (`LLM_PROVIDER=auto|groq|gemini|fallback`).
- **SSE streaming:** Streams tool execution traces, tokens, and structured dish/restaurant cards to the React frontend over `/api/chat/stream`.

---

## C. How Twiggy Genie Works

1. **Sign up or log in:** The user creates an account or signs in using JWT-authenticated `/api/auth/signup` or `/api/auth/login` (with password reset support).
2. **Configure food preferences:** The user sets their city, dietary preference, restricted allergens, saved meal budget, and ordering mode (`Individual` or `Mixed / Family`).
3. **Ask Genie:** The user types or speaks a request in the Genie Assistant chat (or browses restaurants directly).
4. **Intent & constraint resolution:** The NLU parser and LangGraph workflow classify the intent, resolve any pending clarifications or active menu snapshots, and apply profile safety rules.
5. **Typed MCP tool execution:** Permitted read/write tools query PostgreSQL through `commerce_service` and `guardrails`.
6. **Dish selection & cart management:** The user adds, updates, or removes individual or bulk dishes from a single restaurant.
7. **Order preview:** Before placement, Genie generates an expiring preview with itemized totals, delivery fee, tax, ETA, and a cryptographic `confirmation_id`.
8. **High-value acknowledgement (if >₹2,000):** If the preview total exceeds ₹2,000, Genie pauses and requires explicit acknowledgement of the high-value total.
9. **Explicit final confirmation:** Only after explicit user confirmation does `place_order` atomically consume the `confirmation_id` and persist the order.
10. **Order tracking:** The user can inspect order details, view live status transitions, or cancel eligible orders.

---

## D. Architecture Overview

```mermaid
flowchart LR
    U["React + Vite Frontend<br/>(GenieChat, CartPanel, Orders, Profile)"]
    API["FastAPI Backend<br/>(/api/auth, /api/restaurants, /api/cart, /api/orders, /api/chat)"]
    MCP["Official MCP Server<br/>(/mcp Streamable HTTP + Bearer Auth)"]
    LG["LangGraph Workflow<br/>(NLU, ContextManager, Safety Validation)"]
    LLM["LLM Provider<br/>(Groq / Gemini / Deterministic Fallback)"]
    SVC["Commerce & Auth Services<br/>(guardrails, eta, order_simulator)"]
    PG[("PostgreSQL 16<br/>(14 Tables via SQLAlchemy + Alembic)")]

    U <-->|"REST + SSE (/api/chat/stream)"| API
    API --> LG
    LG <-->|"Tool-calling / Fallback"| LLM
    LG -->|"Allowed Tools per Intent"| MCP
    API --> SVC
    MCP --> SVC
    SVC <-->|"SQLAlchemy + DBConnection"| PG
    LG <-->|"Conversation & Profile State"| PG
```

### Layer Responsibilities

- **Frontend (`frontend/`):** React + TypeScript SPA with an app-level `ConversationProvider` that preserves chat history across tab navigation and restores conversations from PostgreSQL on page refresh.
- **FastAPI Layer (`backend/app/routers/`):** Exposes REST endpoints, SSE chat streaming (`/api/chat/stream`), JWT Bearer authentication, and CORS handling.
- **Agent & LangGraph Layer (`backend/app/agent/`):** `nlu_parser.py` extracts intents, entities, bulk operations, and compound actions; `context_manager.py` reconstructs active menu/dish snapshots from PostgreSQL; `langgraph_workflow.py` enforces per-intent tool allowlists and deterministic safety checks.
- **MCP Server (`backend/app/mcp_server.py`):** Exposes 8 typed commerce tools at `/mcp` using the official `mcp` Python SDK (`StreamableHTTPSessionManager`) with per-request Bearer-token user isolation.
- **Services & Persistence (`backend/app/services/`, `backend/app/db_models.py`):** Implements food-safety guardrails, Haversine ETA calculation, cart/order transactions, and the background `order_simulator` loop against PostgreSQL 16.

---

## E. MCP Integration

Twiggy Genie implements an authenticated **Model Context Protocol (MCP)** server mounted at `/mcp` using the official Python `mcp` SDK (`StreamableHTTPSessionManager` with `stateless_http=True`).

### Implemented MCP Tools

| Tool | Responsibility |
|---|---|
| `search_restaurants` | Searches open restaurants by city, cuisine, dish `veg_type`, Jain flag, max price, max ETA, spice level, and excluded allergens. |
| `get_menu` | Retrieves a restaurant's menu with per-dish `safety_ok` and `safety_reason` annotations (or `only_safe=True` filtering). |
| `add_to_cart` | Validates dish existence, restaurant open status, diet/ordering mode, allergens, and single-restaurant cart rules before adding items (with optional `member_label`). |
| `view_cart` | Returns the authenticated user's persisted cart items, dietary classifications, quantities, subtotal, delivery fee, tax, total, and ETA. |
| `preview_order` | Revalidates every cart item, computes totals, checks budget and ₹2,000+ threshold, and persists an expiring `confirmation_id` bound to a SHA-256 `cart_hash`. |
| `place_order` | Atomically consumes a valid, unexpired, uninvalidated `confirmation_id` belonging to the user and creates the persisted order. |
| `track_order` | Retrieves full order details and status history for an order owned by the authenticated user. |
| `cancel_order` | Cancels an order owned by the user only when its status is `PLACED` or `ACCEPTED`. |

### Why MCP + Guardrails Matter Here

- **Typed Pydantic schemas:** Every tool defines explicit input and output Pydantic models (`SearchRestaurantsInput`, `AddToCartInput`, `PlaceOrderInput`, etc.).
- **Per-user isolation:** Every `/mcp` request requires `Authorization: Bearer <token>`, resolving the authenticated `User` via `get_user_from_bearer_token` before any tool executes.
- **Intent-scoped tool allowlists:** In LangGraph, discovery intents can only invoke `search_restaurants` and `get_menu` — preventing accidental cart or order mutations during search.

---

## F. Safety and Responsible AI

- **Individual vs. Mixed / Family diet rules:** Individual mode enforces `veg`, `nonveg`, `jain`, or `eggetarian` strictly; Mixed / Family mode permits `veg`, `nonveg`, and `egg` dishes from one restaurant without mislabeling dishes or disabling allergen checks.
- **Allergen checking & incomplete metadata handling:** Canonical allergen normalization (`peanut`, `dairy`, `gluten`, `soy`, `shellfish`, `egg`, `tree_nut`) blocks matching dishes. When a user has restricted allergens, dishes with missing/incomplete allergen metadata (`allergens IS NULL`) are excluded and never presented as verified allergen-free.
- **Closed-restaurant protection:** Closed restaurants (`is_open = 0`) are blocked from cart additions and order placement.
- **Budget awareness & >₹2,000 acknowledgement:** Exceeding `default_budget` triggers a clear notice without silently failing; orders above ₹2,000 require explicit acknowledgement on the exact preview before placement.
- **Two-phase confirmation:** `preview_order` -> `confirmation_id` (bound to `cart_hash`, TTL-checked, single-use) -> `place_order`. Modifying the cart invalidates prior confirmations.
- **Prompt-injection protection:** `sanitize_untrusted_text` and `detect_prompt_injection` neutralize adversarial instructions embedded in restaurant descriptions (verified against prompt-injection entries in `restaurants.json`).
- **User isolation:** Carts, confirmations, orders, and conversations are scoped to `user_id` at both the API/MCP auth layer and SQL queries.

> **Important disclaimer:** While Twiggy Genie enforces deterministic checks against the supplied dataset metadata, it does not guarantee real-world allergen safety outside the provided dataset fields or replace live restaurant kitchen verification.

---

## G. Technology Stack

| Layer | Technology | Purpose & Actual Usage |
|---|---|---|
| Backend API | Python, FastAPI, Uvicorn | REST API, SSE streaming (`/api/chat/stream`), lifespan management |
| Database & ORM | PostgreSQL 16, SQLAlchemy 2.0, Alembic, `psycopg2-binary` | Relational persistence across 14 tables and versioned migrations (`0001`–`0004`) |
| Validation & Auth | Pydantic v2, `pydantic-settings`, PyJWT, `bcrypt` | Request/response schemas, JWT Bearer auth, password hashing & reset |
| Agent & MCP | LangGraph (`StateGraph`), `langchain-core`, Official `mcp` SDK | Multi-node agent state machine and Streamable HTTP `/mcp` server |
| LLM Providers | Groq / Gemini (HTTP) + Deterministic Fallback | Native tool-calling when configured, safe fallback for offline/eval runs |
| Frontend | React 18, TypeScript, Vite 6, Tailwind CSS 3.4 | Responsive SPA with `react-markdown`, `remark-gfm`, `lucide-react`, Web Speech API |
| Testing & Eval | Pytest, `pytest-asyncio`, `requests`, `scripts/run_evals.py` | PostgreSQL integration tests, MCP SDK tests, and 40-intent evaluation |
| Containers & Deployment | Docker, Docker Compose, Microsoft Azure, Vercel, Caddy | Containerized backend/database deployment and independent frontend hosting |

---

## H. Database Design

PostgreSQL 16 stores all application and conversational state across **14 tables** managed by Alembic migrations (`0001_initial_schema` through `0004_over_2000_ack`):

- **Identity & Preferences:** `users` (including `token_version` for JWT revocation), `user_profiles` (`diet`, `ordering_mode`, `allergens`, `city`, `delivery_address`, `lat`, `lng`, `default_budget`), `user_preferences`, and `password_reset_tokens` (SHA-256 hashed single-use reset tokens).
- **Catalogue:** `restaurants` and `dishes` (preserving original dataset IDs `R001`–`R120` and `D0001`–`D3000`).
- **Cart & Checkout:** `carts`, `cart_items` (with optional `member_label` for family attribution), and `order_confirmations` (with `cart_hash`, `expires_at`, `consumed_at`, `invalidated_at`, and `over_2000_acknowledged_at`).
- **Orders:** `orders`, `order_items` (persisting `veg_type` and `member_label`), and `order_status_history`.
- **Conversations:** `conversations` and `messages` (storing message text and serialized `tool_calls` JSON for refresh restoration and context continuity).

---

## I. Evaluation and Testing

All results below were measured against the isolated PostgreSQL 16 test database (`twiggy_genie_test`) using the deterministic fallback provider (`LLM_PROVIDER=fallback`):

| Verification Suite | Result |
|---|---|
| Full PostgreSQL `pytest` suite (`tests/`) | **186 passed, 0 failed, 1 warning** *(existing `opentelemetry._logs` deprecation warning)* |
| Official 40-intent evaluation (`scripts/run_evals.py`) | **39 / 40 (97.5%)** |
| Constraint, diet, allergen, budget, confirmation, and unsolicited-mutation violations | **0** |
| Average MCP tool calls per turn (40-intent eval) | **1.70** |
| Average evaluation latency per turn | **70.53 ms** |
| Frontend TypeScript & production build (`tsc -b && vite build`) | **Passed** (`1848` modules) |

- **Known evaluation limitation:** Intent #5 ("order 10 paneer biryanis for the office", Pune) fails `did_not_require_over_2000_ack` because the dataset contains **0 paneer biryani dishes** in Pune, so Genie honestly reports unavailability instead of adding an arbitrary substitute.
- **Scope note:** These metrics reflect automated PostgreSQL integration tests and the fallback-provider evaluation run. Live LLM behavior depends on valid external API credentials, and some complex conversational edge cases in live browser sessions remain subject to ongoing testing.

---

## J. Dataset

The repository includes the contest dataset in the root directory (preserved unmodified during seeding):

- **120 restaurants** (`restaurants.json` / `restaurants.csv`), including open/closed schedules and intentional prompt-injection test descriptions.
- **3,000 dishes** (`dishes.json` / `dishes.csv`) with `veg_type` (`veg`, `nonveg`, `egg`), `jain_friendly`, `spice_level` (0–5), `allergens`, `price`, and `prep_minutes`.
- **6 cities:** Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, and Pune.
- **40 evaluation intents** (`intents.json`) covering multi-constraint discovery, safety blocks, cart updates, confirmations, and tracking.

> The dataset is a static contest catalogue seeded idempotently via `python -m app.seed`; it does not represent live restaurant inventory.

---

## K. Project Structure

```text
twiggy_genie_v1/
├── backend/
│   ├── alembic/versions/          # PostgreSQL migrations (0001 to 0004)
│   └── app/
│       ├── agent/
│       │   ├── context_manager.py # DB-backed conversation & snapshot reconstruction
│       │   ├── genie_agent.py      # Turn runner & SSE event generator
│       │   ├── intent_classifier.py # Intents & per-intent MCP tool allowlists
│       │   ├── langgraph_workflow.py # Compiled StateGraph & node logic
│       │   ├── llm_provider.py    # Groq / Gemini / fallback abstraction
│       │   └── nlu_parser.py      # Structured entity, bulk, & intent parser
│       ├── routers/               # auth.py, commerce.py, chat.py
│       ├── services/              # auth_service, commerce_service, guardrails, eta, order_simulator
│       ├── database.py            # SQLAlchemy engine & DBConnection helper
│       ├── db_models.py            # 14 SQLAlchemy table definitions
│       ├── main.py                 # FastAPI app, /health, router & MCP mounting
│       ├── mcp_server.py           # Official MCP SDK Streamable HTTP server (/mcp)
│       └── seed.py                 # Idempotent dataset seeder
├── frontend/
│   └── src/
│       ├── api/client.ts           # REST & SSE client
│       ├── context/                # ConversationContext.tsx (tab/refresh persistence)
│       └── components/             # GenieChat, ChatMessage, CartPanel, OrdersPanel, SafetyProfileCard
├── scripts/run_evals.py            # Official 40-intent evaluator
├── tests/                          # PostgreSQL pytest suite (186 tests)
├── docker-compose.yml              # Local PostgreSQL + backend + frontend
├── Dockerfile.backend
├── Dockerfile.frontend
├── restaurants.json / dishes.json / intents.json
└── .env.example
```

---

## L. Local Setup and Installation

### Prerequisites

- **Python 3.11+** (or Python 3.10+ compatible with `backend/requirements.txt`)
- **Node.js 20+** and `npm`
- **PostgreSQL 16** (local server or Docker)

### 1. Environment Configuration

Copy `.env.example` to `backend/.env` and configure PostgreSQL and a strong JWT secret (never commit real credentials):

```env
DATABASE_URL=postgresql://<user>:<password>@localhost:5432/twiggy_genie
JWT_SECRET=<your-random-secret>
LLM_PROVIDER=auto
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

Optional live LLM credentials: set `GROQ_API_KEY` or `GEMINI_API_KEY` in `backend/.env` (or use `LLM_PROVIDER=fallback` for offline deterministic mode).

### 2. PostgreSQL Migrations, Seeding & Backend Startup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m alembic upgrade head
python -m app.seed
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 3. Frontend Startup

```powershell
cd frontend
npm install
npm run dev
```

Access the application at `http://localhost:5173` (backend API and `/mcp` at `http://localhost:8000`).

> **Note:** For production deployments, set `VITE_API_BASE_URL` at frontend build time, use a PostgreSQL instance with appropriate network restrictions and SSL where applicable, configure `CORS_ORIGINS` to your production frontend origin, and set a strong `JWT_SECRET`.

---

## M. API and Application Interfaces

| Group | Method & Path | Purpose |
|---|---|---|
| **Health** | `GET /health`, `GET /api/health` | Service and dataset readiness check |
| **Auth** | `POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/eval/token` | User registration, login, and evaluation tokens |
| **Password Reset** | `POST /api/auth/forgot-password`, `/api/auth/reset-password/validate`, `/api/auth/reset-password` | Tokenized password reset with JWT revocation |
| **Profile** | `GET /api/profile`, `PUT /api/profile` | Retrieve and update diet, `ordering_mode`, allergens, city, and budget |
| **Discovery** | `GET /api/restaurants`, `GET /api/restaurants/{id}`, `GET /api/restaurants/{id}/menu` | Restaurant search and safety-annotated menus |
| **Cart** | `GET /api/cart`, `POST /api/cart/items`, `PUT /api/cart/items/{dish_id}`, `DELETE /api/cart/items/{dish_id}` | Single-restaurant persistent cart operations |
| **Orders** | `POST /api/orders/preview`, `POST /api/orders/place`, `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel` | Two-phase checkout, tracking, and cancellation |
| **Chat & History** | `POST /api/chat`, `POST /api/chat/stream`, `GET /api/conversations`, `GET /api/conversations/{id}/messages` | Conversational turns, SSE streaming, and history restore |
| **MCP** | `POST/GET/DELETE /mcp` | Official MCP Streamable HTTP endpoint (Bearer auth) |

---

## N. Docker and Production Deployment

Twiggy Genie supports both local Docker-based execution and a separate production deployment.

### N.1 Local Docker Architecture

The local `docker-compose.yml` defines three services:

- **`postgres`** (`postgres:16-alpine`): Persistent PostgreSQL 16 database (`twiggy_pgdata` volume) with `pg_isready` health check.
- **`backend`** (`Dockerfile.backend`): Runs FastAPI and the MCP server on port `8000` after PostgreSQL is healthy.
- **`frontend`** (`Dockerfile.frontend`): Builds the Vite React bundle with `VITE_API_BASE_URL` and serves it on port `5173`.

Start the local Docker environment:

```bash
docker compose up --build
```

### N.2 Production Docker Architecture

Production uses a dedicated `docker-compose.prod.yml` configuration to separate production services from the local development environment.

| Service | Responsibility |
|---|---|
| `twiggy-prod-postgres` | PostgreSQL 16 database |
| `twiggy-prod-backend` | FastAPI application and MCP server |
| `twiggy-prod-caddy` | Public HTTPS reverse proxy |

The production backend and database communicate through a dedicated Docker network.

- PostgreSQL data is maintained using a persistent named Docker volume.
- Caddy certificate and configuration data are maintained using persistent volumes.
- The backend is bound to a loopback host port for local reverse-proxy access.
- Caddy handles public HTTPS traffic on port `443`.
- Production services are managed independently of the local development Compose project.

### N.3 Azure Cloud Infrastructure Setup

The backend production infrastructure is hosted on a Microsoft Azure Virtual Machine running Ubuntu 24.04 LTS.

The deployment process involved:

1. Provisioning and configuring the Azure Linux virtual machine.
2. Installing Docker Engine and Docker Compose.
3. Cloning the project repository onto the server.
4. Preparing production-specific environment configuration.
5. Building the backend Docker image.
6. Starting PostgreSQL and the backend using Docker Compose.
7. Executing Alembic database migrations.
8. Seeding the production database with the contest dataset.
9. Deploying Caddy as the HTTPS reverse proxy.
10. Configuring the public backend hostname and TLS certificate.
11. Configuring the Vercel frontend to communicate with the Azure backend.

### N.4 Frontend Hosting and Configuration

The frontend is independently deployed through Vercel.

The production build uses:

```env
VITE_API_BASE_URL=https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com
```

This ensures that the frontend communicates with the public production backend rather than a local development server.

### N.5 Production Database and Security

- PostgreSQL 16 runs in a dedicated Docker container.
- Database persistence is provided through a named Docker volume.
- Database credentials and JWT secrets are stored in a protected server-side `.env.production` file.
- Production environment files and secrets are excluded from the public GitHub repository.
- The backend uses a production-specific CORS allowlist.
- PostgreSQL is not directly exposed to the public internet.
- Caddy provides HTTPS through Let's Encrypt certificates.

### N.6 Production URLs and Availability

| Service | URL |
|---|---|
| Live Frontend | https://twiggy-genie-kappa-ten.vercel.app/ |
| Backend API | https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com |
| Health Check | https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com/health |
| MCP Endpoint | https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com/mcp |

The production health endpoint verifies application availability and the seeded restaurant and dish counts.

> **Simulation note:** Order progression (`PLACED` -> `ACCEPTED` -> `PREPARING` -> `OUT_FOR_DELIVERY` -> `DELIVERED`) is driven by an internal background simulator (`order_simulator.py`) rather than external restaurant POS or delivery-fleet webhooks.

---

## O. Known Limitations and Future Improvements

- **Static dataset coverage:** The 120-restaurant / 3,000-dish dataset has gaps (e.g., 0 paneer biryani dishes in Pune, 0 mutton/seafood dishes in Bengaluru open restaurants, 0 beverages/soups).
- **Simulated commerce lifecycle:** Delivery ETAs are Haversine-based estimates and order status transitions are simulated locally.
- **Per-member allergen profiles:** Mixed / Family mode supports per-item `member_label` tags, while allergen restrictions still conservatively enforce the account owner's allergen list across all items.
- **Live LLM dependency & conversational edge cases:** Live tool-calling requires valid `GROQ_API_KEY` or `GEMINI_API_KEY` credentials and is subject to provider rate limits; complex multi-clause natural-language phrasings can still benefit from broader regression coverage.

---

## P. Conclusion

Twiggy Genie demonstrates how conversational AI can be safely integrated into transactional food commerce.

By combining **LangGraph orchestration**, an **authenticated MCP Streamable HTTP server**, **PostgreSQL-backed persistence**, **deterministic dietary/allergen/confirmation guardrails**, and a **persistent React interface**, the platform ensures that natural-language flexibility never compromises transaction integrity or food safety.

The project also demonstrates an end-to-end deployment workflow, with the React frontend hosted on Vercel and the FastAPI backend and PostgreSQL database running in Docker containers on Microsoft Azure, secured through Caddy and HTTPS.

**[🚀 Explore the Live Twiggy Genie Application](https://twiggy-genie-kappa-ten.vercel.app/)**

**[View the GitHub Repository](https://github.com/HariPrasad017/twiggy-genie)**
<!-- TWIGGY-GENIE-AI-DISCLOSURE -->
## AI Usage and Development Transparency

ChatGPT and Antigravity were used as development aids for architecture discussions, implementation assistance, debugging, testing, and documentation. The developer directed the development process, reviewed and integrated the resulting work, tested the application, and is responsible for understanding and explaining the submitted implementation.

## Evaluator Access

Evaluators can register through the application's Sign Up flow. No shared production passwords or private credentials are published in this repository. If pre-created credentials are required, they should be supplied through the contest's designated private channel.

## Deployment Scope

The application uses a project-managed restaurant and dish dataset and a simulated food-commerce workflow. It does not claim direct integration with live restaurant inventory, payment gateways, or third-party delivery networks.
