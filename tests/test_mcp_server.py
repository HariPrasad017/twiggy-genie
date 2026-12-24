import requests


EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _mcp_call(server_url: str, token: str, method: str, params: dict | None = None, req_id: int = 1):
    resp = requests.post(
        f"{server_url}/mcp",
        headers={"Authorization": f"Bearer {token}"},
        json={"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}},
        timeout=10,
    )
    assert resp.status_code == 200
    return resp.json(), resp.headers


def test_mcp_initialize_and_tools_list(server_url):
    token = requests.post(
        f"{server_url}/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
        timeout=5,
    ).json()["token"]

    init_res, headers = _mcp_call(server_url, token, "initialize", {"clientInfo": {"name": "pytest"}})
    assert init_res["result"]["protocolVersion"]
    assert "Mcp-Session-Id" in headers

    list_res, _ = _mcp_call(server_url, token, "tools/list")
    tools = list_res["result"]["tools"]
    names = {t["name"] for t in tools}
    assert names == EXPECTED_TOOLS
    for t in tools:
        assert "inputSchema" in t
        assert "outputSchema" in t
        assert t["description"]


def test_mcp_full_8_tool_ordering_flow(server_url):
    token = requests.post(
        f"{server_url}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 800},
        timeout=5,
    ).json()["token"]

    # 1. search_restaurants
    sr, _ = _mcp_call(
        server_url, token, "tools/call", {"name": "search_restaurants", "arguments": {"city": "Bengaluru"}}
    )
    assert not sr["result"]["isError"]
    assert sr["result"]["structuredContent"]["count"] > 0

    # 2. get_menu on R001
    gm, _ = _mcp_call(
        server_url, token, "tools/call", {"name": "get_menu", "arguments": {"restaurant_id": "R001"}}
    )
    assert not gm["result"]["isError"]
    assert gm["result"]["structuredContent"]["restaurant"]["id"] == "R001"

    # 3. add_to_cart D0001
    ac, _ = _mcp_call(
        server_url, token, "tools/call", {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}}
    )
    assert not ac["result"]["isError"]
    assert ac["result"]["structuredContent"]["item_count"] == 1

    # 4. view_cart
    vc, _ = _mcp_call(server_url, token, "tools/call", {"name": "view_cart", "arguments": {}})
    assert not vc["result"]["isError"]
    assert vc["result"]["structuredContent"]["items"][0]["dish_id"] == "D0001"

    # 5. preview_order
    po, _ = _mcp_call(server_url, token, "tools/call", {"name": "preview_order", "arguments": {}})
    assert not po["result"]["isError"]
    conf_id = po["result"]["structuredContent"]["confirmation_id"]

    # 6. place_order
    pl, _ = _mcp_call(
        server_url,
        token,
        "tools/call",
        {"name": "place_order", "arguments": {"confirmation_id": conf_id}},
    )
    assert not pl["result"]["isError"]
    order_id = pl["result"]["structuredContent"]["order_id"]

    # 7. track_order
    tr, _ = _mcp_call(
        server_url, token, "tools/call", {"name": "track_order", "arguments": {"order_id": order_id}}
    )
    assert not tr["result"]["isError"]
    assert tr["result"]["structuredContent"]["order_id"] == order_id

    # 8. cancel_order
    ca, _ = _mcp_call(
        server_url,
        token,
        "tools/call",
        {"name": "cancel_order", "arguments": {"order_id": order_id, "reason": "MCP test"}},
    )
    assert not ca["result"]["isError"]
    assert ca["result"]["structuredContent"]["status"] == "CANCELLED"
