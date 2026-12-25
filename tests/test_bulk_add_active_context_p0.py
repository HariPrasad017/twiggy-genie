import uuid
import requests

from app.agent.intent_classifier import AgentIntent
from app.agent.nlu_parser import parse_user_query


def _signup(
    server_url: str,
    *,
    diet: str = "veg",
    ordering_mode: str = "individual",
    city: str = "Bengaluru",
    budget: int = 5000,
) -> str:
    email = f"bap0_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Bulk Context User",
            "password": "Password123!",
            "diet": diet,
            "ordering_mode": ordering_mode,
            "allergens": [],
            "city": city,
            "default_budget": budget,
        },
        timeout=5,
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _chat(server_url: str, token: str, message: str, conv_id: str | None = None) -> dict:
    r = requests.post(
        f"{server_url}/api/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": message, "conversation_id": conv_id},
        timeout=20,
    )
    assert r.status_code == 200, r.text
    return r.json()


def _get_cart(server_url: str, token: str) -> dict:
    r = requests.get(f"{server_url}/api/cart", headers={"Authorization": f"Bearer {token}"}, timeout=5)
    assert r.status_code == 200, r.text
    return r.json()


def test_parser_precedence_for_bulk_add_and_read_only_menu():
    for phrase in [
        "Add all food to the cart.",
        "Add all dishes to cart.",
        "Add everything.",
        "Add all the dishes from this menu.",
        "Add all food from Chaat Hub 1.",
        "I told you to add all food to the cart.",
        "Add all four dishes.",
        "No, add the dishes.",
    ]:
        p = parse_user_query(phrase, has_prior_search=True, user_city="Bengaluru")
        assert p.intent == AgentIntent.ADD_TO_CART, f"Failed for {phrase}: got {p.intent}"
        assert p.bulk_mode == "all"

    p_menu = parse_user_query("Show me all dishes", has_prior_search=True, user_city="Bengaluru")
    assert p.intent != AgentIntent.DISH_RECOMMENDATION or p_menu.intent == AgentIntent.DISH_RECOMMENDATION
    assert p_menu.intent != AgentIntent.ADD_TO_CART

    p_neg = parse_user_query("Do not add all food to the cart", has_prior_search=True, user_city="Bengaluru")
    assert p_neg.intent != AgentIntent.ADD_TO_CART


def test_exact_10_step_browser_transcript_chaat_hub_1_bulk_add_and_recovery(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=10000)

    # 1-2: Suggest spicy dishes under 300 (multi-restaurant)
    r1 = _chat(server_url, tok, "Suggest spicy dishes under ₹300")
    cid = r1["conversation_id"]
    assert len(r1["recommended_dishes"]) > 0

    # 3-4: Multi-restaurant "add all food to the cart" -> asks for restaurant selection, 0 added
    r3 = _chat(server_url, tok, "add all food to the cart", conv_id=cid)
    assert r3["intent"] == "ADD_TO_CART"
    assert _get_cart(server_url, tok)["item_count"] == 0
    if len({d["restaurant_id"] for d in r1["recommended_dishes"]}) > 1:
        assert "multiple restaurants" in r3["reply"].lower()

    # 5-6: Show the menu of Chaat Hub 1 -> 19 dishes in Mixed mode
    r5 = _chat(server_url, tok, "Show the menu of chat hub 1", conv_id=cid)
    assert r5["intent"] == "MENU_DISCOVERY"
    menu_dishes = r5["recommended_dishes"]
    assert len(menu_dishes) > 10
    assert all(d["restaurant_id"] == "R001" for d in menu_dishes)

    # 7-8: "Add all food to the cart" -> MUST route to ADD_TO_CART against R001, NEVER city-wide discovery!
    r7 = _chat(server_url, tok, "Add all food to the cart", conv_id=cid)
    assert r7["intent"] == "ADD_TO_CART"
    assert not any(tc["tool"] == "search_restaurants" for tc in r7["tool_calls"])
    assert "biryani express" not in r7["reply"].lower()

    cart = _get_cart(server_url, tok)
    assert cart["item_count"] == len(menu_dishes)
    assert {i["restaurant_id"] for i in cart["items"]} == {"R001"}
    assert {i["dish_id"] for i in cart["items"]} == {d["id"] for d in menu_dishes}

    # 9-10: Correction / repeat "I told you to add all food to the cart" -> does NOT rediscover or duplicate!
    r9 = _chat(server_url, tok, "I told you to add all food to the cart", conv_id=cid)
    assert r9["intent"] == "ADD_TO_CART"
    assert not any(tc["tool"] == "search_restaurants" for tc in r9["tool_calls"])
    assert "already in your cart" in r9["reply"].lower()
    assert _get_cart(server_url, tok)["item_count"] == len(menu_dishes)


def test_named_restaurant_bulk_add_and_correction_recovery(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="individual", city="Bengaluru", budget=5000)

    # Named restaurant bulk add without prior menu view
    r1 = _chat(server_url, tok, "Add all food from Chaat Hub 1")
    cid = r1["conversation_id"]
    assert r1["intent"] == "ADD_TO_CART"
    assert not any(tc["tool"] == "search_restaurants" for tc in r1["tool_calls"])
    cart = _get_cart(server_url, tok)
    assert cart["item_count"] > 0
    assert {i["restaurant_id"] for i in cart["items"]} == {"R001"}
    # Individual veg user must ONLY receive veg dishes
    assert all(i["veg_type"] == "veg" for i in cart["items"])

    # "Do what I asked" recovers the ADD_TO_CART context without triggering discovery
    r2 = _chat(server_url, tok, "Do what I asked", conv_id=cid)
    assert r2["intent"] == "ADD_TO_CART"
    assert not any(tc["tool"] == "search_restaurants" for tc in r2["tool_calls"])
    assert _get_cart(server_url, tok)["item_count"] == cart["item_count"]
