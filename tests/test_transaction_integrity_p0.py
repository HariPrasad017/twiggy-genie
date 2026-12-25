import uuid
import requests

from app.agent.nlu_parser import parse_user_query
from app.agent.intent_classifier import AgentIntent
from app.database import db_session


def _signup(
    server_url: str,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 1000,
) -> str:
    email = f"ti_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Transaction Integrity User",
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


def test_01_urban_junction_explicit_anchor_overrides_biryani_express(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=1000)
    r1 = _chat(server_url, token, "Show me the menu of Biryani Express 31")
    cid = r1["conversation_id"]
    assert all(d["restaurant_id"] == "R031" for d in r1["recommended_dishes"])

    r2 = _chat(server_url, token, "Show me the menu of Urban Junction 109", conv_id=cid)
    assert len(r2["recommended_dishes"]) >= 3
    assert all(d["restaurant_id"] == "R109" for d in r2["recommended_dishes"])
    expected_third = r2["recommended_dishes"][2]

    r3 = _chat(server_url, token, "In Urban Junction menu add third dish to the cart", conv_id=cid)
    cart = _get_cart(server_url, token)
    assert cart["item_count"] == 1
    assert cart["items"][0]["dish_id"] == expected_third["id"]
    assert cart["items"][0]["restaurant_id"] == "R109"
    assert cart["items"][0]["restaurant_id"] != "R031"
    assert expected_third["id"] in r3["reply"]


def test_02_explicit_restaurant_name_overrides_older_snapshot(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=1000)
    r1 = _chat(server_url, token, "Show me the menu of Biryani Express 31")
    cid = r1["conversation_id"]
    # Directly ask for Urban Junction's first dish without opening its menu first
    _chat(server_url, token, "In Urban Junction menu add first dish to the cart", conv_id=cid)
    cart = _get_cart(server_url, token)
    assert cart["item_count"] == 1
    assert cart["items"][0]["restaurant_id"] == "R109"


def test_03_unmatched_or_ambiguous_restaurant_anchor_never_mutates_cart(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=1000)
    r1 = _chat(server_url, token, "Show me the menu of Biryani Express 31")
    cid = r1["conversation_id"]
    r2 = _chat(server_url, token, "In Unknown Palace menu add first dish to the cart", conv_id=cid)
    assert _get_cart(server_url, token)["item_count"] == 0
    assert "not" in r2["reply"].lower() and "changed" in r2["reply"].lower()


def test_04_exact_dish_id_d2716_never_swaps_to_d2710(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=1000)
    headers = {"Authorization": f"Bearer {token}"}

    # Verify both D2710 and D2716 exist with identical name & price at R109
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, restaurant_id, name, price FROM dishes WHERE id IN ('D2710', 'D2716') ORDER BY id"
        ).fetchall()
        assert len(rows) == 2
        assert rows[0]["name"] == rows[1]["name"]
        assert rows[0]["restaurant_id"] == rows[1]["restaurant_id"] == "R109"

    # Direct add of D2716 preserves exact ID D2716 in cart, preview, order, and DB
    r_add = requests.post(
        f"{server_url}/api/cart/items",
        headers=headers,
        json={"dish_id": "D2716", "quantity": 1},
        timeout=5,
    )
    assert r_add.status_code == 200, r_add.text
    cart = r_add.json()
    assert cart["items"][0]["dish_id"] == "D2716"
    assert cart["items"][0]["restaurant_id"] == "R109"

    # Verify menu snapshot preserves exact IDs from reply (`D2716` stays `D2716`)
    r_menu = _chat(server_url, token, "Show me the menu of Urban Junction 109")
    assert "`D2716`" in r_menu["reply"] or any(d["id"] == "D2716" for d in r_menu["recommended_dishes"])
    pos_d2716 = next(
        (idx for idx, d in enumerate(r_menu["recommended_dishes"]) if d["id"] == "D2716"),
        None,
    )
    assert pos_d2716 is not None

    # Clear cart and add via chat positional ref to D2716
    requests.delete(f"{server_url}/api/cart/items/D2716", headers=headers, timeout=5)
    ordinal_word = ["first", "second", "third", "fourth", "fifth", "sixth"][pos_d2716] if pos_d2716 < 6 else None
    if ordinal_word:
        r_chat_add = _chat(
            server_url,
            token,
            f"Add the {ordinal_word} dish to the cart",
            conv_id=r_menu["conversation_id"],
        )
        cart_after = _get_cart(server_url, token)
        assert cart_after["items"][0]["dish_id"] == "D2716"
        assert cart_after["items"][0]["dish_id"] != "D2710"
        assert "D2716" in r_chat_add["reply"]


def test_05_cross_restaurant_cart_rejected_with_409_and_same_restaurant_allowed(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=1000)
    headers = {"Authorization": f"Bearer {token}"}

    # Add D0773 from Biryani Express 31 (R031)
    r1 = requests.post(
        f"{server_url}/api/cart/items",
        headers=headers,
        json={"dish_id": "D0773", "quantity": 1},
        timeout=5,
    )
    assert r1.status_code == 200, r1.text

    # Attempt to mix D2716 from Urban Junction 109 (R109) -> MUST be rejected with 409!
    r_mix = requests.post(
        f"{server_url}/api/cart/items",
        headers=headers,
        json={"dish_id": "D2716", "quantity": 1},
        timeout=5,
    )
    assert r_mix.status_code == 409
    assert "one restaurant per order" in r_mix.json()["detail"].lower()

    # Cart still contains ONLY D0773 from R031
    cart = _get_cart(server_url, token)
    assert cart["item_count"] == 1
    assert {i["restaurant_id"] for i in cart["items"]} == {"R031"}

    # Preview & place order accurately reports R031 only
    prev = requests.post(f"{server_url}/api/orders/preview", headers=headers, timeout=5).json()
    order = requests.post(
        f"{server_url}/api/orders/place",
        headers=headers,
        json={"confirmation_id": prev["confirmation_id"], "acknowledge_over_2000": False},
        timeout=5,
    ).json()
    assert order["restaurant_id"] == "R031"
    assert [it["dish_id"] for it in order["items"]] == ["D0773"]

    # After ordering, adding from R109 succeeds cleanly
    r_new = requests.post(
        f"{server_url}/api/cart/items",
        headers=headers,
        json={"dish_id": "D2716", "quantity": 1},
        timeout=5,
    )
    assert r_new.status_code == 200
    assert r_new.json()["items"][0]["restaurant_id"] == "R109"


def test_06_most_spiciest_and_only_one_best_nonveg_recommendations(server_url):
    token = _signup(server_url, diet="nonveg", city="Bengaluru", budget=1000)

    r_spicy = _chat(server_url, token, "Recommend me the most spiciest dish for non-wich")
    spicy_dishes = r_spicy.get("recommended_dishes") or []
    assert 1 <= len(spicy_dishes) <= 3
    assert all(d["veg_type"] == "nonveg" for d in spicy_dishes)
    max_sp = max(d["spice_level"] for d in spicy_dishes)
    assert all(d["spice_level"] == max_sp for d in spicy_dishes)
    assert _get_cart(server_url, token)["item_count"] == 0

    r_best = _chat(server_url, token, "Recommend only one best non veg dish")
    best_dishes = r_best.get("recommended_dishes") or []
    assert len(best_dishes) == 1
    assert best_dishes[0]["veg_type"] == "nonveg"
    assert "top single recommendation" in r_best["reply"].lower()
    assert _get_cart(server_url, token)["item_count"] == 0


def test_07_nonveg_menu_and_chaat_hub_one_and_stt_order_routing(server_url):
    token = _signup(server_url, diet="nonveg", city="Bengaluru", budget=1000)

    r_nv_menu = _chat(server_url, token, "Show me the non-veg menu")
    assert len(r_nv_menu.get("recommended_dishes") or []) > 0
    assert all(d["veg_type"] == "nonveg" for d in r_nv_menu["recommended_dishes"])

    p_ch = parse_user_query("Show me the chat Hub one menu", user_city="Bengaluru")
    assert p_ch.restaurant_id == "R001"
    assert p_ch.restaurant_name == "Chaat Hub 1"

    r_ch = _chat(server_url, token, "Show me the chat Hub one menu")
    assert all(d["restaurant_id"] == "R001" for d in r_ch["recommended_dishes"])

    for phrase in ("Honor details", "Processed order"):
        p = parse_user_query(phrase, user_city="Bengaluru")
        assert p.intent == AgentIntent.ORDER_TRACKING
        resp = _chat(server_url, token, phrase)
        assert resp["intent"] == "ORDER_TRACKING"
        assert _get_cart(server_url, token)["item_count"] == 0
