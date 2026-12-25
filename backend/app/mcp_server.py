import json
import secrets
from typing import Any, Callable, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from app.database import DBConnection, get_db
from app.models import User
from app.schemas import (
    CartOut,
    OrderOut,
    OrderPreviewOut,
    RestaurantMenuOut,
    RestaurantOut,
)
from app.services import commerce_service
from app.services.auth_service import get_user_from_bearer_token


# --- Typed Input & Output Schemas for the 8 MCP Tools ---

class SearchRestaurantsInput(BaseModel):
    city: Optional[str] = Field(default=None, description="City name (defaults to user's saved city).")
    cuisine: Optional[str] = Field(default=None, description="Cuisine filter, e.g. South Indian, Biryani, Chinese.")
    query: Optional[str] = Field(default=None, description="Search keyword for restaurant name or cuisine.")
    veg_type: Optional[str] = Field(default=None, description="Filter dishes by veg_type: veg, egg, or nonveg.")
    jain_friendly: Optional[bool] = Field(default=None, description="Require Jain-friendly dishes.")
    max_price: Optional[float] = Field(default=None, ge=0, description="Maximum dish price in INR.")
    min_rating: Optional[float] = Field(default=None, ge=0, le=5, description="Minimum restaurant rating (0-5).")
    max_eta: Optional[int] = Field(default=None, ge=1, description="Maximum delivery ETA in minutes.")
    max_spice_level: Optional[int] = Field(default=None, ge=1, le=5, description="Maximum spice level (1-5).")
    exclude_allergens: Optional[list[str]] = Field(default=None, description="Additional allergens to exclude.")
    limit: int = Field(default=10, ge=1, le=50, description="Maximum number of restaurants to return.")


class SearchRestaurantsOutput(BaseModel):
    restaurants: list[RestaurantOut]
    count: int


class GetMenuInput(BaseModel):
    restaurant_id: str = Field(description="Restaurant ID, e.g. R001.")
    only_safe: bool = Field(default=False, description="If true, return only dishes safe for the user's diet and allergens.")
    max_price: Optional[float] = Field(default=None, ge=0, description="Maximum dish price in INR.")
    max_spice_level: Optional[int] = Field(default=None, ge=1, le=5, description="Maximum spice level (1-5).")


class GetMenuOutput(RestaurantMenuOut):
    pass


class AddToCartInput(BaseModel):
    dish_id: str = Field(description="Dish ID, e.g. D0001.")
    quantity: int = Field(default=1, ge=1, le=50, description="Quantity to add.")
    member_label: Optional[str] = Field(default=None, max_length=80, description="Optional family member label, e.g. Dad, Mom, Brother.")


class AddToCartOutput(CartOut):
    pass


class ViewCartInput(BaseModel):
    pass


class ViewCartOutput(CartOut):
    pass


class PreviewOrderInput(BaseModel):
    pass


class PreviewOrderOutput(OrderPreviewOut):
    pass


class PlaceOrderInput(BaseModel):
    confirmation_id: str = Field(description="Cryptographic confirmation_id returned by preview_order.")
    acknowledge_over_2000: bool = Field(
        default=False,
        description="Explicit user acknowledgement required when order total exceeds ₹2,000.",
    )


class PlaceOrderOutput(OrderOut):
    pass


class TrackOrderInput(BaseModel):
    order_id: str = Field(description="Order ID to track.")


class TrackOrderOutput(OrderOut):
    pass


class CancelOrderInput(BaseModel):
    order_id: str = Field(description="Order ID to cancel.")
    reason: Optional[str] = Field(default=None, description="Optional cancellation reason.")


class CancelOrderOutput(OrderOut):
    pass


# --- Tool Handlers ---

def _handle_search_restaurants(conn: DBConnection, user: User, args: SearchRestaurantsInput) -> dict[str, Any]:
    restaurants = commerce_service.search_restaurants(
        conn,
        user,
        city=args.city,
        cuisine=args.cuisine,
        query=args.query,
        veg_type=args.veg_type,
        jain_friendly=args.jain_friendly,
        max_price=args.max_price,
        min_rating=args.min_rating,
        max_eta=args.max_eta,
        max_spice_level=args.max_spice_level,
        exclude_allergens=args.exclude_allergens,
        only_open=True,
        limit=args.limit,
    )
    out = SearchRestaurantsOutput(restaurants=restaurants, count=len(restaurants))
    return out.model_dump(mode="json")


def _handle_get_menu(conn: DBConnection, user: User, args: GetMenuInput) -> dict[str, Any]:
    menu = commerce_service.get_menu(
        conn,
        user,
        args.restaurant_id,
        only_safe=args.only_safe,
        max_price=args.max_price,
        max_spice_level=args.max_spice_level,
    )
    return menu.model_dump(mode="json")


def _handle_add_to_cart(conn: DBConnection, user: User, args: AddToCartInput) -> dict[str, Any]:
    cart = commerce_service.add_to_cart(
        conn, user, args.dish_id, args.quantity, member_label=args.member_label
    )
    return cart.model_dump(mode="json")


def _handle_view_cart(conn: DBConnection, user: User, _args: ViewCartInput) -> dict[str, Any]:
    cart = commerce_service.view_cart(conn, user)
    return cart.model_dump(mode="json")


def _handle_preview_order(conn: DBConnection, user: User, _args: PreviewOrderInput) -> dict[str, Any]:
    preview = commerce_service.preview_order(conn, user)
    return preview.model_dump(mode="json")


def _handle_place_order(conn: DBConnection, user: User, args: PlaceOrderInput) -> dict[str, Any]:
    order = commerce_service.place_order(
        conn,
        user,
        confirmation_id=args.confirmation_id,
        acknowledge_over_2000=args.acknowledge_over_2000,
    )
    return order.model_dump(mode="json")


def _handle_track_order(conn: DBConnection, user: User, args: TrackOrderInput) -> dict[str, Any]:
    order = commerce_service.track_order(conn, user, args.order_id)
    return order.model_dump(mode="json")


def _handle_cancel_order(conn: DBConnection, user: User, args: CancelOrderInput) -> dict[str, Any]:
    order = commerce_service.cancel_order(conn, user, args.order_id, reason=args.reason)
    return order.model_dump(mode="json")


class ToolSpec:
    def __init__(
        self,
        name: str,
        description: str,
        input_model: type[BaseModel],
        output_model: type[BaseModel],
        handler: Callable[[DBConnection, User, Any], dict[str, Any]],
    ) -> None:
        self.name = name
        self.description = description
        self.input_model = input_model
        self.output_model = output_model
        self.handler = handler

    def mcp_descriptor(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_model.model_json_schema(),
            "outputSchema": self.output_model.model_json_schema(),
        }


MCP_TOOLS: list[ToolSpec] = [
    ToolSpec(
        name="search_restaurants",
        description="Search open restaurants in the user's city with dietary, allergen, price, rating, spice, and ETA filters.",
        input_model=SearchRestaurantsInput,
        output_model=SearchRestaurantsOutput,
        handler=_handle_search_restaurants,
    ),
    ToolSpec(
        name="get_menu",
        description="Get a restaurant's menu with dish prices, spice levels, allergens, and per-user safety flags.",
        input_model=GetMenuInput,
        output_model=GetMenuOutput,
        handler=_handle_get_menu,
    ),
    ToolSpec(
        name="add_to_cart",
        description="Add a dish to the authenticated user's cart after validating restaurant availability, diet, and allergens.",
        input_model=AddToCartInput,
        output_model=AddToCartOutput,
        handler=_handle_add_to_cart,
    ),
    ToolSpec(
        name="view_cart",
        description="View the authenticated user's current cart items, subtotal, delivery fee, tax, total, and ETA.",
        input_model=ViewCartInput,
        output_model=ViewCartOutput,
        handler=_handle_view_cart,
    ),
    ToolSpec(
        name="preview_order",
        description="Validate cart items, calculate final total and ETA, and generate a short-lived cryptographic confirmation_id.",
        input_model=PreviewOrderInput,
        output_model=PreviewOrderOutput,
        handler=_handle_preview_order,
    ),
    ToolSpec(
        name="place_order",
        description="Atomically consume a valid confirmation_id from preview_order and place the order.",
        input_model=PlaceOrderInput,
        output_model=PlaceOrderOutput,
        handler=_handle_place_order,
    ),
    ToolSpec(
        name="track_order",
        description="Track an existing order belonging to the authenticated user, including status history.",
        input_model=TrackOrderInput,
        output_model=TrackOrderOutput,
        handler=_handle_track_order,
    ),
    ToolSpec(
        name="cancel_order",
        description="Cancel an eligible order (PLACED or ACCEPTED) belonging to the authenticated user.",
        input_model=CancelOrderInput,
        output_model=CancelOrderOutput,
        handler=_handle_cancel_order,
    ),
]

TOOL_MAP: dict[str, ToolSpec] = {t.name: t for t in MCP_TOOLS}


def execute_mcp_tool(
    conn: DBConnection,
    user: User,
    tool_name: str,
    arguments: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], bool]:
    """Execute one of the 8 MCP tools and return (payload, is_error)."""
    spec = TOOL_MAP.get(tool_name)
    if not spec:
        return {"error": f"Unknown tool '{tool_name}'."}, True
    try:
        parsed = spec.input_model.model_validate(arguments or {})
        result = spec.handler(conn, user, parsed)
        return result, False
    except ValidationError as exc:
        return {"error": f"Invalid arguments for {tool_name}: {exc.errors()}"}, True
    except HTTPException as exc:
        return {"error": str(exc.detail), "status_code": exc.status_code}, True
    except Exception as exc:
        return {"error": f"Tool execution failed: {exc}"}, True


# --- Streamable HTTP MCP Transport (/mcp) ---

mcp_router = APIRouter(tags=["MCP"])
_ACTIVE_SESSIONS: dict[str, str] = {}


def _authenticate_mcp(request: Request, conn: DBConnection) -> User:
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization: Bearer <token> header.",
        )
    token = auth_header[7:].strip()
    return get_user_from_bearer_token(conn, token)


def _jsonrpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


@mcp_router.post("/mcp")
async def mcp_streamable_post(request: Request, conn: DBConnection = Depends(get_db)):
    try:
        user = _authenticate_mcp(request, conn)
    except HTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=_jsonrpc_error(None, -32001, str(exc.detail)),
        )

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=_jsonrpc_error(None, -32700, "Invalid JSON payload."),
        )

    is_batch = isinstance(body, list)
    messages = body if is_batch else [body]
    responses: list[dict[str, Any]] = []
    session_id = request.headers.get("mcp-session-id")

    for msg in messages:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            responses.append(_jsonrpc_error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid Request"))
            continue

        method = msg.get("method", "")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        # Notifications have no id
        if req_id is None:
            continue

        if method == "initialize":
            session_id = session_id or secrets.token_urlsafe(16)
            _ACTIVE_SESSIONS[session_id] = user.id
            responses.append(
                _jsonrpc_result(
                    req_id,
                    {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": "twiggy-genie-mcp", "version": "1.0.0"},
                    },
                )
            )
        elif method == "ping":
            responses.append(_jsonrpc_result(req_id, {}))
        elif method == "tools/list":
            responses.append(
                _jsonrpc_result(
                    req_id,
                    {"tools": [t.mcp_descriptor() for t in MCP_TOOLS]},
                )
            )
        elif method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            if tool_name not in TOOL_MAP:
                responses.append(_jsonrpc_error(req_id, -32602, f"Unknown tool: {tool_name}"))
                continue
            payload, is_err = execute_mcp_tool(conn, user, tool_name, tool_args)
            responses.append(
                _jsonrpc_result(
                    req_id,
                    {
                        "content": [{"type": "text", "text": json.dumps(payload, default=str)}],
                        "structuredContent": payload,
                        "isError": is_err,
                    },
                )
            )
        else:
            responses.append(_jsonrpc_error(req_id, -32601, f"Method not found: {method}"))

    headers = {}
    if session_id:
        headers["Mcp-Session-Id"] = session_id

    if not responses:
        return Response(status_code=status.HTTP_202_ACCEPTED, headers=headers)

    out_payload: Any = responses if is_batch else responses[0]
    accept = request.headers.get("accept", "")
    if "text/event-stream" in accept and "application/json" not in accept:
        sse_body = f"event: message\ndata: {json.dumps(out_payload, default=str)}\n\n"
        return StreamingResponse(
            iter([sse_body]),
            media_type="text/event-stream",
            headers=headers,
        )

    return JSONResponse(content=out_payload, headers=headers)


@mcp_router.get("/mcp")
async def mcp_streamable_get(request: Request, conn: DBConnection = Depends(get_db)):
    try:
        _authenticate_mcp(request, conn)
    except HTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=_jsonrpc_error(None, -32001, str(exc.detail)),
        )

    async def event_stream():
        yield "event: ping\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@mcp_router.delete("/mcp")
async def mcp_streamable_delete(request: Request, conn: DBConnection = Depends(get_db)):
    try:
        _authenticate_mcp(request, conn)
    except HTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=_jsonrpc_error(None, -32001, str(exc.detail)),
        )
    session_id = request.headers.get("mcp-session-id")
    if session_id:
        _ACTIVE_SESSIONS.pop(session_id, None)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
