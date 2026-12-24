import requests


def test_agent_multiturn_and_sse_stream(server_url):
    token = requests.post(
        f"{server_url}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 1000},
        timeout=5,
    ).json()["token"]
    h = {"Authorization": f"Bearer {token}"}

    # 1. Ambiguous request -> asks clarifying question
    r1 = requests.post(
        f"{server_url}/api/chat",
        headers=h,
        json={"message": "something nice"},
        timeout=10,
    ).json()
    assert "?" in r1["reply"]
    conv_id = r1["conversation_id"]

    # 2. Broad preference request -> recommends spicy dishes, does NOT auto-add to cart
    r2 = requests.post(
        f"{server_url}/api/chat",
        headers=h,
        json={"message": "order something spicy under 400", "conversation_id": conv_id},
        timeout=10,
    ).json()
    assert r2["intent"] == "DISH_RECOMMENDATION"
    assert not any(tc["tool"] == "add_to_cart" for tc in r2["tool_calls"])
    assert len(requests.get(f"{server_url}/api/orders", headers=h, timeout=5).json()) == 0

    # 3. User explicitly selects the first recommended dish
    r3 = requests.post(
        f"{server_url}/api/chat",
        headers=h,
        json={"message": "add the first one to my cart", "conversation_id": conv_id},
        timeout=10,
    ).json()
    assert any(tc["tool"] == "add_to_cart" for tc in r3["tool_calls"])

    # 4. Follow-up: "make it two"
    requests.post(
        f"{server_url}/api/chat",
        headers=h,
        json={"message": "make it two", "conversation_id": conv_id},
        timeout=10,
    )
    cart = requests.get(f"{server_url}/api/cart", headers=h, timeout=5).json()
    assert cart["item_count"] == 2

    # 5. SSE stream confirm -> places order
    sse_resp = requests.post(
        f"{server_url}/api/chat/stream",
        headers=h,
        json={"message": "confirm", "conversation_id": conv_id},
        stream=True,
        timeout=10,
    )
    assert sse_resp.status_code == 200
    body = sse_resp.text
    assert "event: meta" in body
    assert "event: tool_call" in body
    assert "event: token" in body
    assert "event: done" in body

    orders = requests.get(f"{server_url}/api/orders", headers=h, timeout=5).json()
    assert len(orders) == 1
    assert orders[0]["status"] == "PLACED"

    # 6. Track order via agent
    r6 = requests.post(
        f"{server_url}/api/chat",
        headers=h,
        json={"message": "Where is my order?", "conversation_id": conv_id},
        timeout=10,
    ).json()
    assert any(tc["tool"] == "track_order" for tc in r6["tool_calls"])
    assert orders[0]["order_id"] in r6["reply"]
