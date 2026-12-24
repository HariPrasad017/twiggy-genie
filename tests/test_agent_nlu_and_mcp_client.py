import requests


def _eval_token(server_url: str, diet="veg", allergens=None, city="Bengaluru", budget=500) -> str:
    return requests.post(
        f"{server_url}/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
        timeout=5,
    ).json()["token"]


def _chat(server_url: str, token: str, message: str, conv_id: str | None = None) -> dict:
    resp = requests.post(
        f"{server_url}/api/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": message, "conversation_id": conv_id},
        timeout=10,
    )
    assert resp.status_code == 200
    return resp.json()


def _cart(server_url: str, token: str) -> dict:
    return requests.get(
        f"{server_url}/api/cart",
        headers={"Authorization": f"Bearer {token}"},
        timeout=5,
    ).json()


def test_dosa_twice_understands_dish_search_without_cart_mutation(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    r1 = _chat(server_url, t, "dosa")
    assert r1["intent"] == "DISH_SEARCH"
    assert "dosa" in r1["reply"].lower()
    assert len(r1.get("recommended_dishes", [])) >= 1
    assert _cart(server_url, t)["item_count"] == 0

    r2 = _chat(server_url, t, "dosa", conv_id=r1["conversation_id"])
    assert r2["intent"] == "DISH_SEARCH"
    assert "dosa" in r2["reply"].lower()
    assert _cart(server_url, t)["item_count"] == 0


def test_full_natural_language_multiturn_ordering_flow(server_url):
    t = _eval_token(server_url, diet="veg", allergens=["peanut"], city="Bengaluru", budget=1000)

    # 1. Suggest spicy vegetarian dishes under 300
    r1 = _chat(server_url, t, "Suggest spicy vegetarian dishes under ₹300.")
    assert r1["intent"] == "DISH_RECOMMENDATION"
    assert _cart(server_url, t)["item_count"] == 0
    conv_id = r1["conversation_id"]

    # 2. Tell me more about the second one / cheaper one
    r2 = _chat(server_url, t, "Tell me more about the second option.", conv_id=conv_id)
    assert r2["intent"] == "CLARIFICATION"
    assert _cart(server_url, t)["item_count"] == 0

    r_cheap = _chat(server_url, t, "The cheaper one", conv_id=conv_id)
    assert r_cheap["intent"] == "CLARIFICATION"
    assert "affordable" in r_cheap["reply"].lower()

    # 3. Add the first one
    r3 = _chat(server_url, t, "Add the first one.", conv_id=conv_id)
    assert r3["intent"] == "ADD_TO_CART"
    assert _cart(server_url, t)["item_count"] == 1

    # 4. Make it two
    r4 = _chat(server_url, t, "Make it two.", conv_id=conv_id)
    assert r4["intent"] == "MODIFY_CART"
    assert _cart(server_url, t)["item_count"] == 2

    # 5. Show my cart
    r5 = _chat(server_url, t, "Show my cart.", conv_id=conv_id)
    assert r5["intent"] == "VIEW_CART"
    assert _cart(server_url, t)["item_count"] == 2

    # 6. Checkout -> preview only, no order placed yet
    r6 = _chat(server_url, t, "Checkout.", conv_id=conv_id)
    assert r6["intent"] == "ORDER_PREVIEW"
    orders_before = requests.get(
        f"{server_url}/api/orders", headers={"Authorization": f"Bearer {t}"}, timeout=5
    ).json()
    assert len(orders_before) == 0

    # 7. Yes, place the order -> places order
    r7 = _chat(server_url, t, "Yes, place the order.", conv_id=conv_id)
    assert r7["intent"] == "ORDER_CONFIRMATION"
    orders_after = requests.get(
        f"{server_url}/api/orders", headers={"Authorization": f"Bearer {t}"}, timeout=5
    ).json()
    assert len(orders_after) == 1
    assert orders_after[0]["status"] == "PLACED"


def test_remove_named_dish_from_cart(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=1000)
    h = {"Authorization": f"Bearer {t}"}
    requests.post(f"{server_url}/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": 1}, timeout=5)
    requests.post(f"{server_url}/api/cart/items", headers=h, json={"dish_id": "D0005", "quantity": 1}, timeout=5)
    assert _cart(server_url, t)["item_count"] == 2

    res = _chat(server_url, t, "Remove the dosa.")
    assert res["intent"] == "REMOVE_FROM_CART"
    cart = _cart(server_url, t)
    assert cart["item_count"] == 1
    assert "idli" in cart["items"][0]["dish_name"].lower()


def test_pizza_not_fabricated(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    res = _chat(server_url, t, "I want pizza.")
    assert res["intent"] == "DISH_SEARCH"
    assert _cart(server_url, t)["item_count"] == 0
    assert "no dishes matching" in res["reply"].lower() or "couldn't find" in res["reply"].lower()


def test_mcp_streamable_http_session_lifecycle(server_url):
    t = _eval_token(server_url, diet="veg", allergens=["peanut"], city="Bengaluru", budget=800)
    headers = {"Authorization": f"Bearer {t}"}

    # 1. Initialize session
    init_resp = requests.post(
        f"{server_url}/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"clientInfo": {"name": "streamable-test"}}},
        timeout=5,
    )
    assert init_resp.status_code == 200
    session_id = init_resp.headers.get("Mcp-Session-Id")
    assert session_id

    # 2. Notification (notifications/initialized) returns 202
    notif_resp = requests.post(
        f"{server_url}/mcp",
        headers={**headers, "Mcp-Session-Id": session_id},
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        timeout=5,
    )
    assert notif_resp.status_code == 202

    # 3. Ping
    ping_resp = requests.post(
        f"{server_url}/mcp",
        headers={**headers, "Mcp-Session-Id": session_id},
        json={"jsonrpc": "2.0", "id": 2, "method": "ping"},
        timeout=5,
    )
    assert ping_resp.status_code == 200
    assert ping_resp.json()["result"] == {}

    # 4. Close session via DELETE /mcp
    del_resp = requests.delete(
        f"{server_url}/mcp",
        headers={**headers, "Mcp-Session-Id": session_id},
        timeout=5,
    )
    assert del_resp.status_code == 204
