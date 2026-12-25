# Twiggy Genie — System Architecture & Security Design

> **Project:** Twiggy Genie  
> **Track:** India AI Open Contest — AI Engineer  
> **Architecture:** React + FastAPI + PostgreSQL + AI Agent + Model Context Protocol (MCP)  
> **Deployment:** Vercel (Frontend) + Microsoft Azure (Backend)

---

## 1. System Overview

Twiggy Genie is a safety-first conversational food-commerce application. It combines a web-based conversational interface, an AI agent, a commerce backend, a PostgreSQL database, and an authenticated Model Context Protocol (MCP) server.

The system supports two interaction paths:

1. **Web application:** Users interact with Genie through a React interface. The frontend communicates with FastAPI through REST APIs and Server-Sent Events (SSE).
2. **External MCP clients:** Compatible AI clients connect to the MCP endpoint using Streamable HTTP and user-specific Bearer authentication.

Both interaction paths use the backend commerce services and the same core business rules. The AI model is not the authority for enforcing order safety or modifying protected application data.

### 1.1 High-Level Architecture

```mermaid
flowchart TB
    User["End User"]

    subgraph Frontend["Frontend Layer"]
        UI["React + TypeScript + Vite + Tailwind"]
        Chat["Genie Conversational Interface"]
        CartUI["Cart, Profile & Order Interface"]
        UI --> Chat
        UI --> CartUI
    end

    subgraph Backend["Backend Application — FastAPI"]
        API["REST API"]
        SSE["Streaming Chat / SSE"]
        Agent["Genie Agent Orchestration"]
        MCPExec["Shared MCP Tool Execution"]
        Commerce["Commerce Services"]
        Guard["Deterministic Guardrails"]
        Auth["Authentication & Authorization"]
    end

    External["External MCP Client / MCP Inspector"]
    MCP["Streamable HTTP MCP Endpoint"]
    DB[("PostgreSQL 16")]
    Dataset["Restaurant & Dish Dataset"]

    User --> UI
    UI -->|"HTTPS REST"| API
    Chat -->|"Chat request"| SSE
    SSE --> Agent
    API --> Auth
    API --> Commerce
    Agent --> MCPExec
    MCPExec --> Commerce
    Commerce --> Guard
    Guard --> DB
    Commerce --> DB
    Dataset --> DB

    External -->|"HTTPS + Bearer JWT"| MCP
    MCP --> Auth
    MCP --> MCPExec
```

### 1.2 Architectural Principles

- **Shared business logic:** REST operations and MCP tool handlers use the backend commerce services rather than maintaining separate ordering implementations.
- **Server-side enforcement:** Dietary restrictions, allergens, restaurant availability, confirmation requirements, and order constraints are enforced by application code.
- **Authenticated user isolation:** User-specific operations are performed in the context of the authenticated account.
- **Explicit order confirmation:** An AI-generated response alone cannot authorize order placement.
- **Persistent application state:** User profiles, preferences, carts, orders, conversations, and messages are stored in PostgreSQL.
- **Graceful AI degradation:** The application supports configured LLM providers and a deterministic fallback path.

---

## 2. Production Deployment Architecture

Twiggy Genie is deployed as a separately accessible frontend and backend.

### 2.1 Production Infrastructure

| Component | Technology | Responsibility |
|---|---|---|
| Frontend hosting | Vercel | Hosts the React application |
| Backend hosting | Microsoft Azure Virtual Machine | Runs backend services |
| Operating system | Ubuntu 24.04 | Backend host operating system |
| Container runtime | Docker | Runs application containers |
| Container orchestration | Docker Compose | Coordinates backend and database containers |
| Reverse proxy | Caddy | Handles HTTPS and forwards requests |
| TLS certificates | Let's Encrypt via Caddy | Provides HTTPS certificates |
| Application server | FastAPI | Exposes REST, SSE, and MCP endpoints |
| Database | PostgreSQL 16 | Persistent application storage |

### 2.2 Production Request Flow

```mermaid
flowchart TB
    Browser["User Browser"]
    Vercel["Vercel Frontend<br/>React + Vite"]
    Caddy["Azure VM<br/>Caddy HTTPS Reverse Proxy"]
    Backend["FastAPI Backend Container"]
    DB[("PostgreSQL 16 Container")]

    Browser -->|"HTTPS"| Vercel
    Vercel -->|"HTTPS API Requests"| Caddy
    Caddy -->|"Reverse Proxy"| Backend
    Backend --> DB
```

### 2.3 Production Endpoints

| Resource | URL |
|---|---|
| Web application | https://twiggy-genie-kappa-ten.vercel.app/ |
| Backend base URL | https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com |
| Health endpoint | https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com/health |
| MCP endpoint | https://twiggy-genie-hari-03.indiasouthcentral.cloudapp.azure.com/mcp |

### 2.4 Container Architecture

The production Docker Compose configuration contains three principal services:

**PostgreSQL**
- Runs PostgreSQL 16 using a dedicated container.
- Stores persistent application data in a named Docker volume.
- Is connected to the application through the internal Docker network.
- Is not published as a public database endpoint.

**FastAPI backend**
- Built using the backend Dockerfile.
- Connects to PostgreSQL through the internal Docker network.
- Exposes the application internally on port 8000.
- Is made accessible through a host-local port binding for the reverse proxy.

**Caddy**
- Runs as a reverse proxy.
- Publishes HTTPS on port 443.
- Forwards incoming application requests to the backend container.
- Manages TLS certificates through its automatic HTTPS functionality.

Production environment configuration and secrets are maintained on the server and are not committed to the public repository.

### 2.5 Local and Production Environments

| Concern | Local development | Production |
|---|---|---|
| Frontend | Vite development server | Vercel |
| Backend | FastAPI development environment or Docker | FastAPI Docker container |
| Database | PostgreSQL development database | PostgreSQL 16 Docker container |
| HTTPS | Local development configuration | Caddy and Let's Encrypt |
| Configuration | Local environment file | Server-side production environment file |

The deployed production database is PostgreSQL. SQLite should not be considered a production database option. Any additional database dialect support must be established from the current database implementation before being documented as supported.

---

## 3. Backend Application Architecture

The backend is implemented with FastAPI and separates HTTP interface handling from authentication, agent orchestration, commerce operations, and persistence.

### 3.1 Main Backend Responsibilities

| Layer | Responsibility |
|---|---|
| API routers | Handle incoming REST requests |
| Authentication services | Authenticate users and resolve Bearer tokens |
| Agent orchestration | Process conversational requests and coordinate tool execution |
| MCP server | Expose authenticated commerce operations through MCP |
| Commerce services | Implement restaurant, menu, cart, and order operations |
| Guardrail services | Enforce dietary, allergen, and ordering constraints |
| Database layer | Manage PostgreSQL connections and persistence |
| Schemas | Validate request and response structures |

### 3.2 Shared Commerce Execution

The application uses shared commerce services for the web API and MCP operations.

```mermaid
flowchart TB
    REST["REST API Request"]
    MCP["MCP tools/call"]
    Agent["Genie Agent Tool Execution"]

    REST --> Commerce["Commerce Service Layer"]
    MCP --> ToolExec["execute_mcp_tool"]
    Agent --> ToolExec
    ToolExec --> Commerce

    Commerce --> Guard["Business Rules & Guardrails"]
    Guard --> DB[("PostgreSQL")]
    Commerce --> DB
```

This design prevents the web interface and external MCP clients from maintaining independent versions of the core commerce rules.

---

## 4. Database Architecture

PostgreSQL is the persistent storage layer for application data.

The database stores account information, user preferences, restaurant and dish information, shopping carts, order records, confirmations, and conversation history.

### 4.1 Main Data Entities

The architecture includes the following logical entities:

| Entity | Responsibility |
|---|---|
| `users` | User account and authentication identity |
| `user_profiles` | User profile, dietary information, and ordering mode |
| `user_preferences` | Saved user preferences |
| `restaurants` | Restaurant catalogue and availability information |
| `dishes` | Menu items, prices, dietary classifications, and allergen metadata |
| `carts` | User shopping carts |
| `cart_items` | Individual items and quantities in a cart |
| `order_confirmations` | Short-lived order confirmation records |
| `orders` | Placed order records |
| `order_items` | Persisted order line items |
| `order_status_history` | Order lifecycle history |
| `conversations` | Persisted user conversation records |
| `messages` | Messages associated with conversations |

The exact physical schema and foreign-key constraints are defined by the backend database models and migrations.

### 4.2 Logical Entity Relationship Diagram

```mermaid
erDiagram
    users ||--|| user_profiles : has
    users ||--|| user_preferences : has
    users ||--|| carts : owns
    users ||--o{ orders : places
    users ||--o{ conversations : owns

    restaurants ||--o{ dishes : serves

    carts ||--o{ cart_items : contains
    dishes ||--o{ cart_items : references

    carts ||--o{ order_confirmations : generates

    orders ||--o{ order_items : contains
    orders ||--o{ order_status_history : records

    conversations ||--o{ messages : contains
```

This is a logical relationship diagram, not a substitute for the complete physical database schema.

### 4.3 Ordering Mode Persistence

The user profile contains an `ordering_mode` setting:

- `individual`: Applies the user's individual dietary profile to food selection.
- `mixed`: Allows a shared order containing supported vegetarian, non-vegetarian, and egg categories from the same restaurant, subject to individual item and allergen checks.

Family member labels are stored with cart and order items using `member_label`. The selected dish's `veg_type` is also retained in the order-item record.

This allows the system to preserve item-level information instead of treating a mixed family cart as if every item belonged to one dietary category.

### 4.4 Conversation Persistence

Conversations and messages are persisted in PostgreSQL.

The frontend uses an application-level `ConversationProvider` to maintain conversation state across navigation.

Implemented behaviour includes:

- Retrieving the user's conversations.
- Retrieving messages belonging to a conversation.
- Restoring messages when the user navigates between tabs or refreshes the application.
- Enforcing authenticated conversation ownership.
- Reconstructing relevant UI cards from stored tool-call information.
- Resetting client-side conversation state on sign-out without deleting persisted conversation history.

---

## 5. REST API Architecture

The REST API is the primary interface between the web frontend and the backend.

### 5.1 API Responsibilities

| Functional area | Responsibility |
|---|---|
| Authentication | Account registration, login, and token handling |
| Profile | User profile and preference management |
| Restaurant discovery | Restaurant search and filtering |
| Menu | Restaurant-specific dish information |
| Cart | Adding, viewing, updating, and removing items |
| Checkout | Order preview and confirmation |
| Orders | Order placement, retrieval, tracking, and cancellation |
| Conversations | Conversation and message persistence |
| Chat | Conversational agent interaction |
| Streaming | Incremental responses through SSE |
| Health | Backend health reporting |

### 5.2 Important API Routes

The application includes the following documented route groups:

| Endpoint | Purpose |
|---|---|
| `/health` | Backend health check |
| `/api/auth/signup` | User registration |
| `/api/auth/login` | User login |
| `/api/eval/token` | Evaluation token generation |
| `/api/profile` | Profile management |
| `/api/conversations` | Conversation retrieval |
| `/api/conversations/{id}/messages` | Message retrieval |
| `/api/chat` | Conversational request handling |
| `/api/chat/stream` | Streaming conversational response |

Restaurant, menu, cart, and order operations are also exposed through the commerce API.

The exact HTTP methods and request schemas should be taken from the current FastAPI route definitions and OpenAPI specification at `/docs`.

### 5.3 Server-Sent Events

The chat interface supports streaming responses through Server-Sent Events.

The documented event categories are:

| Event | Purpose |
|---|---|
| `meta` | Conversation or response metadata |
| `tool_call` | Tool execution information |
| `token` | Incremental generated response content |
| `done` | Completion of the response |

This allows the frontend to display progress and partial responses instead of waiting for the complete agent response.

---

## 6. Model Context Protocol (MCP) Architecture

Twiggy Genie exposes its commerce capabilities through an authenticated MCP endpoint.

### 6.1 MCP Transport

The MCP server is available at:

`POST /mcp`

The implementation handles Streamable HTTP requests using JSON-RPC 2.0 messages.

Supported protocol operations include:

- `initialize`
- `ping`
- `tools/list`
- `tools/call`

The server also implements GET and DELETE handling for the MCP endpoint.

### 6.2 Authentication

MCP requests require:

`Authorization: Bearer <token>`

The backend resolves the supplied Bearer token to an authenticated user before processing MCP operations.

During initialization, the server issues an `Mcp-Session-Id` and associates the session with the authenticated user in its in-memory session registry.

Authentication is performed on incoming MCP requests. Session tracking and Bearer authentication are separate mechanisms.

### 6.3 MCP Tool Execution

MCP tools use typed Pydantic input and output schemas.

The `execute_mcp_tool` function:

1. Resolves the requested tool from the registered tool map.
2. Validates arguments against the tool's input model.
3. Executes the corresponding handler.
4. Returns structured output.
5. Converts validation and execution errors into tool error responses.

### 6.4 The Eight MCP Tools

| Tool | Responsibility |
|---|---|
| `search_restaurants` | Search open restaurants using location, cuisine, dietary, allergen, price, rating, spice, and ETA filters |
| `get_menu` | Retrieve a restaurant's menu and dish information |
| `add_to_cart` | Add a validated dish and quantity to the user's cart |
| `view_cart` | Retrieve the authenticated user's current cart |
| `preview_order` | Validate the cart and generate an order confirmation |
| `place_order` | Place an order using a valid confirmation ID |
| `track_order` | Retrieve order details and status history |
| `cancel_order` | Cancel an eligible order |

### 6.5 MCP Request Flow

```mermaid
sequenceDiagram
    participant Client as MCP Client
    participant Server as FastAPI MCP Endpoint
    participant Auth as Authentication Service
    participant Executor as MCP Tool Executor
    participant Commerce as Commerce Service
    participant DB as PostgreSQL

    Client->>Server: JSON-RPC request + Bearer token
    Server->>Auth: Validate token
    Auth-->>Server: Authenticated user

    Client->>Server: tools/list or tools/call
    Server->>Executor: Validate tool and arguments
    Executor->>Commerce: Execute business operation
    Commerce->>DB: Read or modify data
    DB-->>Commerce: Result
    Commerce-->>Executor: Structured result
    Executor-->>Server: Tool response
    Server-->>Client: JSON-RPC response
```

The MCP server is an interface to the same commerce capabilities used by the web application. It does not bypass server-side validation.

---

## 7. Genie Agent Architecture

Genie is the conversational agent responsible for translating user requests into commerce operations and presenting the results in natural language.

The application supports configured LLM providers, including Gemini and Groq, along with a deterministic fallback execution path.

### 7.1 Agent Responsibilities

- Receive the user's conversational request.
- Use authenticated user context and relevant conversation history.
- Interpret the requested food, restaurant, budget, dietary, and ordering constraints.
- Select appropriate commerce operations.
- Execute supported tool operations.
- Process tool results.
- Return a user-facing response through the streaming interface.

### 7.2 Agent Execution Flow

```mermaid
flowchart TD
    Start["User Message"]
    Context["Load User Context & Conversation History"]
    Agent["Genie Agent Orchestration"]
    Provider{"Configured LLM Available?"}
    LLM["Gemini / Groq Tool Calling"]
    Fallback["Deterministic Fallback Planner"]
    Tool["Execute MCP Tool"]
    Commerce["Shared Commerce Services"]
    Guard["Server-Side Validation"]
    Result["Structured Tool Result"]
    Response["Generate User-Facing Response"]
    Stream["Stream Response through SSE"]
    End["Complete"]

    Start --> Context
    Context --> Agent
    Agent --> Provider
    Provider -->|"Yes"| LLM
    Provider -->|"No / Provider Error"| Fallback
    LLM --> Tool
    Fallback --> Tool
    Tool --> Commerce
    Commerce --> Guard
    Guard --> Result
    Result --> Response
    Response --> Stream
    Stream --> End
```

### 7.3 LLM Provider and Fallback Strategy

The application supports:

- Gemini as a configurable LLM provider.
- Groq as a configurable LLM provider.
- Deterministic fallback execution when no external provider key is configured or a provider error requires fallback.

The fallback path allows supported application workflows to remain testable without depending on a successful external LLM request.

The fallback is not equivalent to a general-purpose LLM. It is a controlled execution path for supported application operations.

### 7.4 Agent and Business Logic Separation

The agent can propose operations, but the commerce service remains responsible for deciding whether those operations are valid.

The agent cannot independently:

- Override stored dietary preferences.
- Bypass allergen validation.
- Create a valid order confirmation without the preview operation.
- Reuse an invalidated or consumed confirmation.
- Replace server-side order totals with model-generated values.

---

## 8. Commerce Architecture

The commerce service manages the food-discovery and ordering lifecycle.

### 8.1 Restaurant Discovery

Restaurant discovery supports filtering using available catalogue information, including:

- City
- Cuisine
- Restaurant or dish search keywords
- Dietary category
- Jain-friendly requirements
- Maximum dish price
- Minimum restaurant rating
- Maximum delivery ETA
- Maximum spice level
- Allergen exclusions
- Restaurant availability

The MCP restaurant search handler explicitly requests open restaurants.

### 8.2 Menu Retrieval

The menu operation returns restaurant-specific dish information, including relevant pricing, spice, dietary, and allergen metadata.

Where safe filtering is requested, the backend applies the relevant user restrictions.

### 8.3 Cart Management

Each authenticated user operates on their own persisted cart.

Cart operations include:

- Adding dishes.
- Updating item quantities.
- Removing items.
- Viewing cart contents.
- Calculating subtotal and applicable charges.
- Calculating the final total and ETA.

In mixed ordering mode, cart items can include `member_label` values to identify the intended family member.

### 8.4 Individual and Family Ordering

The `ordering_mode` profile setting controls the ordering behaviour.

**Individual mode**

The user's saved dietary profile is applied to food selection and cart validation.

**Mixed mode**

The cart can contain supported VEG, NON-VEG, and EGG items from one restaurant. Item-level dietary and allergen restrictions remain enforced.

Cross-restaurant cart operations are rejected with an HTTP 409 conflict rather than silently mixing items from different restaurants.

The family-ordering feature does not disable allergen checks or other server-side restrictions.

### 8.5 Order Lifecycle

The order lifecycle includes:

1. Restaurant discovery.
2. Menu selection.
3. Cart creation and modification.
4. Order preview.
5. Explicit user confirmation.
6. Order placement.
7. Order tracking.
8. Eligible order cancellation.

Order records retain item-level information, including relevant member labels and dietary classifications.

---

## 9. Order Confirmation and Checkout Security

Order placement is protected by a two-phase confirmation process.

The AI agent cannot directly convert an unconfirmed cart into an order.

### 9.1 Phase One — Order Preview

When `preview_order` is called, the backend:

1. Revalidates the cart contents.
2. Rechecks restaurant availability.
3. Rechecks dietary and allergen restrictions.
4. Calculates the order total.
5. Computes a SHA-256 cart fingerprint (`cart_hash`).
6. Generates a cryptographically random confirmation ID using `secrets.token_urlsafe(32)`.
7. Stores the confirmation against the authenticated user and cart.
8. Sets a five-minute expiration time.

The confirmation record is associated with the user, cart, total, and cart fingerprint.

### 9.2 Phase Two — Order Placement

The `place_order` operation verifies:

- Confirmation existence.
- Confirmation ownership.
- Expiration status.
- Invalidation status.
- Whether the confirmation was already consumed.
- Whether the current cart fingerprint matches the confirmed fingerprint.

If validation succeeds, the backend consumes the confirmation and creates the order as a single protected operation.

### 9.3 Confirmation Invalidation

Cart changes invalidate active, unconsumed confirmations.

Relevant mutations include:

- Adding a cart item.
- Updating an item.
- Removing an item.

This prevents an earlier preview from authorizing a different cart.

### 9.4 High-Value Order Acknowledgement

Orders exceeding ₹2,000 require explicit acknowledgement.

The confirmation flow uses:

`requires_over_2000_ack`

and:

`acknowledge_over_2000`

The acknowledgement must be explicitly provided by the user. It must not be fabricated or inferred by the LLM.

### 9.5 Checkout Sequence

```mermaid
sequenceDiagram
    participant User
    participant Agent as Genie Agent
    participant Commerce as Commerce Service
    participant DB as PostgreSQL

    User->>Agent: Request order
    Agent->>Commerce: preview_order
    Commerce->>DB: Validate cart and store confirmation
    DB-->>Commerce: Confirmation ID and expiry
    Commerce-->>Agent: Order preview
    Agent-->>User: Display order summary and request confirmation

    User->>Agent: Explicit confirmation
    Agent->>Commerce: place_order(confirmation_id)
    Commerce->>DB: Validate ownership, expiry, hash and consumption
    DB-->>Commerce: Validated confirmation
    Commerce->>DB: Consume confirmation and create order
    DB-->>Commerce: Created order
    Commerce-->>Agent: Order result
    Agent-->>User: Order confirmation
```

---

## 10. Deterministic Safety and Guardrails

Safety is enforced in backend code rather than relying exclusively on the LLM prompt.

The commerce services and guardrail layer validate relevant operations before data is accepted or an order is placed.

### 10.1 Dietary Restrictions

The documented dietary categories include:

| User preference | Permitted category |
|---|---|
| `veg` | `veg` |
| `eggetarian` | `veg`, `egg` |
| `nonveg` | `veg`, `nonveg` |
| `jain` | Requires `jain_friendly = true` and `veg_type = 'veg'` |

The non-vegetarian rule does not automatically permit egg-category items unless separately requested.

Dietary checks are applied to relevant food-selection and ordering operations.

### 10.2 Allergen Validation

Allergen handling includes normalization of common aliases.

Examples:

| Input alias | Normalized category |
|---|---|
| `peanuts` | `peanut` |
| `tree nuts` | `tree_nut` |
| `milk` | `dairy` |

The backend rejects items when their known allergen metadata intersects with the user's excluded allergens.

Missing allergen metadata (`None`) is not treated as proof that a dish is safe.

### 10.3 Restaurant Availability

Restaurant discovery and cart operations account for restaurant availability.

An unavailable or closed restaurant must not be treated as a valid source for a new order.

### 10.4 Budget and High-Value Controls

Budget-related constraints are considered during food discovery and ordering.

The backend calculates the authoritative cart total. High-value orders above ₹2,000 require the separate explicit acknowledgement described in the checkout section.

### 10.5 Prompt-Injection Defence

Restaurant descriptions and other external catalogue text are untrusted input.

The application includes sanitization of untrusted restaurant text through `sanitize_untrusted_text` before relevant content is passed into the LLM context.

The agent is not the authority for protected account changes or order confirmation. The backend enforces the actual business rules even when a model proposes an invalid operation.

### 10.6 Safety Enforcement Points

| Operation | Relevant enforcement |
|---|---|
| Restaurant search | Availability and supported dietary/allergen filters |
| Menu retrieval | Dish metadata and optional safe filtering |
| Add to cart | Restaurant availability, diet, and allergen validation |
| Cart modification | Cart ownership and confirmation invalidation |
| Order preview | Complete cart revalidation and total calculation |
| Order placement | Confirmation ownership, expiry, cart hash, consumption, and acknowledgement |
| Order tracking | Authenticated order ownership |
| Order cancellation | Authenticated ownership and cancellation eligibility |

---

## 11. Evaluation and Testing Architecture

Twiggy Genie includes automated backend tests, MCP testing, frontend build validation, and an intent-based evaluation process.

### 11.1 Recorded Evaluation Results

The project evaluation reported:

| Metric | Recorded result |
|---|---:|
| Automated tests passed | 186 |
| Evaluated intents | 40 |
| Successful intents | 39 |
| Intent success rate | 97.5% |
| Observed safety violations | 0 |
| Average MCP tool calls | 1.70 |
| Average latency | 70.53 ms |

The 39/40 evaluation result includes a known dataset limitation involving Pune paneer biryani availability.

The evaluation result is specific to the tested dataset, intent set, and execution environment. It should not be interpreted as a guarantee of zero violations under all possible real-world inputs.

### 11.2 MCP Verification

Local MCP verification included:

- Successful initialization.
- Successful tool discovery through `tools/list`.
- Discovery of all eight registered tools.
- Successful authenticated restaurant search.
- Rejection of an invalid Bearer token.

These are local verification results. They should not be represented as proof that every MCP operation has been independently tested against the production endpoint.

### 11.3 Frontend Validation

The frontend TypeScript and production build checks were executed successfully.

The production web interface was also manually checked for:

- Homepage access.
- User registration and login.
- Restaurant search.
- Menu viewing.
- Adding items to the cart.

Checkout, order placement, tracking, cancellation, and all eight production MCP tool calls should only be marked as production-verified after corresponding live tests have been completed.

---

## 12. Dataset and Application Scope

The application uses a seeded food-commerce catalogue.

The documented dataset contains:

| Dataset component | Size |
|---|---:|
| Restaurants | 120 |
| Dishes | 3,000 |
| Supported cities | 6 |
| Evaluation intents | 40 |

Restaurant and dish data provide the catalogue information used for restaurant discovery, menu retrieval, food filtering, and commerce operations.

Relevant dish metadata includes dietary classification, allergen information, spice level, and price.

The application uses this dataset for its simulated food-commerce experience. It is not a live integration with restaurant inventory, payment processors, or delivery partners.

---

## 13. Authentication and Data Protection

Authentication is enforced at the backend boundary.

### 13.1 User Authentication

The application supports account registration and login.

Authenticated requests use the backend's token-based authentication mechanism.

### 13.2 MCP Authentication

External MCP clients must supply a valid Bearer token.

The authenticated identity is used to scope MCP operations to the corresponding user.

### 13.3 User Data Isolation

User-specific data includes:

- Profiles and preferences.
- Shopping carts.
- Orders.
- Conversations.
- Messages.

Operations involving these resources must be scoped to the authenticated user.

### 13.4 Secrets and Environment Configuration

Sensitive configuration is maintained outside the public source repository.

Production secrets, database credentials, and signing keys must not be committed to Git.

The production frontend and backend communicate over HTTPS.

---

## 14. Technology Stack

| Layer | Technology |
|---|---|
| Frontend framework | React |
| Frontend language | TypeScript |
| Frontend build tool | Vite |
| UI styling | Tailwind CSS |
| Backend framework | FastAPI |
| Backend language | Python |
| Data validation | Pydantic |
| ORM / persistence | SQLAlchemy |
| Database | PostgreSQL 16 |
| Database migrations | Alembic |
| Agent orchestration | LangGraph-based Genie agent workflow |
| LLM providers | Gemini and Groq, when configured |
| Tool integration | Model Context Protocol |
| MCP transport | Streamable HTTP |
| API streaming | Server-Sent Events |
| Backend containerization | Docker |
| Container orchestration | Docker Compose |
| Reverse proxy | Caddy |
| Frontend hosting | Vercel |
| Backend hosting | Microsoft Azure Virtual Machine |
| TLS | Let's Encrypt |

---

## 15. Design Decisions and Trade-offs

### 15.1 Shared Commerce Services

REST and MCP interfaces use shared backend commerce logic.

**Benefit:** Reduces the risk of different interfaces applying different business rules.

### 15.2 Deterministic Safety

Dietary, allergen, and confirmation rules are enforced in backend code.

**Benefit:** A model-generated response cannot independently override the core ordering constraints.

### 15.3 Two-Phase Checkout

Order preview and explicit placement are separate operations.

**Benefit:** The user sees the calculated order before the backend accepts it.

### 15.4 PostgreSQL Persistence

PostgreSQL stores user, commerce, and conversation state.

**Benefit:** Supports persistent application data across sessions and deployments.

### 15.5 MCP as an Integration Interface

The commerce capabilities are exposed through typed MCP tools.

**Benefit:** External MCP-compatible clients can access the same business operations without implementing a separate commerce backend.

### 15.6 LLM and Deterministic Fallback

The application supports configured LLM providers and a deterministic fallback.

**Benefit:** The application can retain supported commerce functionality when external LLM access is unavailable.

### 15.7 Separate Frontend and Backend Hosting

The frontend is deployed on Vercel, while the backend and PostgreSQL run on Azure.

**Benefit:** Separates frontend delivery from backend application and database operations.

---

## 16. Known Scope and Limitations

The following distinctions are important when evaluating the system:

1. **Simulated commerce:** The application demonstrates food discovery and ordering workflows using its seeded catalogue. It is not a live restaurant fulfilment or courier network.
2. **Payment processing:** The documented architecture does not establish a live payment gateway integration.
3. **LLM dependency:** Gemini and Groq availability depends on provider configuration and service availability. The fallback path is not a full replacement for LLM reasoning.
4. **Catalogue coverage:** Evaluation results depend on the seeded dataset. Missing dishes can affect otherwise valid user requests.
5. **Allergen metadata:** Safety decisions depend on the catalogue's available allergen information. Missing metadata is not treated as proof of safety.
6. **Production verification:** Local tests, local MCP verification, and manually tested production flows are separate verification categories.
7. **Deployment configuration:** Production environment files, secrets, and server-specific Docker Compose/Caddy configuration are maintained on the deployment host and are not necessarily part of the public repository.

---

## 17. Conclusion

Twiggy Genie combines a conversational AI interface, shared commerce services, authenticated MCP integration, PostgreSQL persistence, and deterministic safety enforcement in one food-commerce application.

Its architecture separates AI-assisted request interpretation from authoritative backend operations. The agent can interpret user intent and coordinate tools, while the commerce services validate user permissions, dietary requirements, allergens, cart state, order confirmations, and order lifecycle operations.

The result is a deployable, extensible conversational commerce system with both a web interface and an MCP integration layer.

**Core architectural principle:** The AI assists with decisions and interaction; the backend remains responsible for enforcing business rules and protecting commerce operations.