import uuid
import requests

from app.database import db_session


def _signup(
    server_url: str,
    *,
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 1000,
) -> str:
    email = f"rba_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Acceptance Test User",
            "password": "Password123!",
            "diet": diet,
            "allergens": allergens or [],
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


def test_royal_co_19_last_dish_and_stt_add_to_cart(server_url):
    token = _signup(server_url, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    r_menu = _chat(server_url, token, "Show the menu of Royal Co 19")
    cid = r_menu["conversation_id"]
    dishes = r_menu.get("recommended_dishes") or []
    assert len(dishes) > 0
    assert all(d["restaurant_id"] == "R019" for d in dishes)
    last_dish = dishes[-1]

    # Exact "Add the last dish to the cart" must add THAT exact dish from R019
    r_add = _chat(server_url, token, "Add the last dish to the cart", conv_id=cid)
    cart = _get_cart(server_url, token)
    assert cart["item_count"] == 1
    assert cart["items"][0]["dish_id"] == last_dish["id"]
    assert cart["items"][0]["restaurant_id"] == "R019"
    assert last_dish["name"].lower() in r_add["reply"].lower()


def test_royal_co_19_stt_typo_at_last_dish_and_second_dish(server_url):
    token = _signup(server_url, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    r_menu = _chat(server_url, token, "Show the menu of Royal Co 19")
    cid = r_menu["conversation_id"]
    dishes = r_menu["recommended_dishes"]
    assert len(dishes) >= 2

    # STT phrasing: "In the above menu you have shared for Royal Co 19 at the last dish to the cart"
    _chat(
        server_url,
        token,
        "In the above menu you have shared for Royal Co 19 at the last dish to the cart",
        conv_id=cid,
    )
    cart = _get_cart(server_url, token)
    assert any(i["dish_id"] == dishes[-1]["id"] and i["restaurant_id"] == "R019" for i in cart["items"])

    # Positional "Add the second dish from Royal Co 19 to the cart"
    _chat(server_url, token, "Add the second dish from Royal Co 19 to the cart", conv_id=cid)
    cart2 = _get_cart(server_url, token)
    assert any(i["dish_id"] == dishes[1]["id"] and i["restaurant_id"] == "R019" for i in cart2["items"])


def test_royal_co_19_ambiguous_compo_chicken_never_substitutes(server_url):
    token = _signup(server_url, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    r_menu = _chat(server_url, token, "Show the menu of Royal Co 19")
    cid = r_menu["conversation_id"]
    assert len(r_menu["recommended_dishes"]) > 0

    r_bad = _chat(server_url, token, "Add compo chicken regular to the cart", conv_id=cid)
    cart = _get_cart(server_url, token)
    # MUST NOT silently add Chettinad Chicken from Chaat Hub 1 or any other substitute
    assert cart["item_count"] == 0
    assert "did **not** add a substitute" in r_bad["reply"].lower() or "couldn't find an exact match" in r_bad["reply"].lower()
    assert "chaat hub 1" not in r_bad["reply"].lower()


def test_sweet_corner_85_and_other_named_menus_not_treated_as_dessert(server_url):
    token = _signup(server_url, diet="veg", allergens=[], city="Bengaluru", budget=1000)
    for rname, expected_rid in [
        ("Sweet Corner 85", "R085"),
        ("Chaat Hub 1", "R001"),
        ("Tadka Cafe 73", "R073"),
    ]:
        resp = _chat(server_url, token, f"Show me the menu of {rname}")
        assert "does not have any desserts" not in resp["reply"].lower()
        dishes = resp.get("recommended_dishes") or []
        assert len(dishes) > 0, f"Expected eligible dishes for {rname}, got: {resp['reply']}"
        assert all(d["restaurant_id"] == expected_rid for d in dishes)


def test_category_only_queries_return_no_dish_cards_and_accurate_bengaluru_nonveg(server_url):
    # Vegetarian category-only query
    tok_veg = _signup(server_url, diet="veg", allergens=[], city="Bengaluru", budget=1000)
    r_var = _chat(server_url, tok_veg, "Show me the varieties of which dishes you have")
    assert r_var["presentation"] == "category_summary"
    assert (r_var.get("recommended_dishes") or []) == []
    assert "available cuisines" in r_var["reply"].lower()

    r_no_food = _chat(server_url, tok_veg, "Just tell me the variety don't show the food", conv_id=r_var["conversation_id"])
    assert r_no_food["presentation"] == "category_summary"
    assert (r_no_food.get("recommended_dishes") or []) == []

    # Non-veg category availability in Bengaluru MUST NOT claim Mutton or Seafood are available
    tok_nv = _signup(server_url, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    r_nv_cat = _chat(server_url, tok_nv, "What non-veg categories do you have?")
    assert r_nv_cat["presentation"] == "category_summary"
    assert (r_nv_cat.get("recommended_dishes") or []) == []
    assert "chicken" in r_nv_cat["reply"].lower()
    assert "currently unavailable in bengaluru" in r_nv_cat["reply"].lower()
    assert "mutton" in r_nv_cat["reply"].lower()
    assert "seafood" in r_nv_cat["reply"].lower()


def test_nonveg_restaurant_discovery_typo_excludes_veg_only_restaurants(server_url):
    tok_nv = _signup(server_url, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    resp = _chat(server_url, tok_nv, "Suggest good restaurant of non-wich dishes")
    rests = resp.get("recommended_restaurants") or []
    assert len(rests) > 0
    with db_session() as conn:
        for r in rests:
            cnt = conn.execute(
                "SELECT COUNT(*) AS cnt FROM dishes WHERE restaurant_id = ? AND veg_type = 'nonveg'",
                (r["id"],),
            ).fetchone()["cnt"]
            assert cnt > 0, f"Restaurant {r['id']} ({r['name']}) has 0 non-veg dishes!"


def test_soup_and_garlic_short_queries(server_url):
    tok_veg = _signup(server_url, diet="veg", allergens=[], city="Bengaluru", budget=1000)
    r_soup = _chat(server_url, tok_veg, "soup")
    assert "soup" in r_soup["reply"].lower()
    assert "couldn't find" in r_soup["reply"].lower() or "no " in r_soup["reply"].lower()

    r_garlic = _chat(server_url, tok_veg, "garlic")
    assert "with garlic" in r_garlic["reply"].lower()
    assert "without garlic" in r_garlic["reply"].lower()


def test_order_management_natural_variants_and_two_phase_confirmation(server_url):
    tok = _signup(server_url, diet="veg", allergens=[], city="Bengaluru", budget=1000)

    # Confirm without cart or preview must NOT place an order
    r_empty = _chat(server_url, tok, "Confirm the order")
    assert "cart is empty" in r_empty["reply"].lower()

    # Add a dish from Sweet Corner 85
    r_menu = _chat(server_url, tok, "Show me the menu of Sweet Corner 85")
    cid = r_menu["conversation_id"]
    _chat(server_url, tok, "Add the first dish to the cart", conv_id=cid)

    # STT "Show me the card" -> VIEW_CART
    r_card = _chat(server_url, tok, "Show me the card", conv_id=cid)
    assert r_card["presentation"] == "cart_summary"
    assert "total" in r_card["reply"].lower()

    # "Okay confirm the order" with existing cart and no preview -> creates preview (does NOT bypass confirmation)
    r_prev = _chat(server_url, tok, "Okay confirm the order", conv_id=cid)
    assert r_prev["presentation"] == "order_preview"
    assert "confirmation id" in r_prev["reply"].lower()
    assert any(tc["tool"] == "preview_order" and not tc["is_error"] for tc in r_prev["tool_calls"])
    assert not any(tc["tool"] == "place_order" for tc in r_prev["tool_calls"])

    # Now explicit "Confirm" places the order
    r_conf = _chat(server_url, tok, "Confirm", conv_id=cid)
    assert any(tc["tool"] == "place_order" and not tc["is_error"] for tc in r_conf["tool_calls"])
    assert "order placed" in r_conf["reply"].lower()

    # Natural order details & status queries
    r_det = _chat(server_url, tok, "Details about the order", conv_id=cid)
    assert "order details" in r_det["reply"].lower()
    assert "restaurant:" in r_det["reply"].lower()

    r_stat = _chat(server_url, tok, "Status about the order", conv_id=cid)
    assert "status:" in r_stat["reply"].lower()

    # Cancel permitted PLACED order
    r_cancel = _chat(server_url, tok, "Cancel my order", conv_id=cid)
    assert "cancelled" in r_cancel["reply"].lower()


def test_per_user_cart_and_order_isolation(server_url):
    tok_a = _signup(server_url, diet="veg", city="Bengaluru", budget=1000)
    tok_b = _signup(server_url, diet="veg", city="Bengaluru", budget=1000)
    r_menu = _chat(server_url, tok_a, "Show me the menu of Sweet Corner 85")
    _chat(server_url, tok_a, "Add the first dish to the cart", conv_id=r_menu["conversation_id"])
    assert _get_cart(server_url, tok_a)["item_count"] == 1
    assert _get_cart(server_url, tok_b)["item_count"] == 0
    r_b_confirm = _chat(server_url, tok_b, "Okay confirm the order")
    assert "cart is empty" in r_b_confirm["reply"].lower()
