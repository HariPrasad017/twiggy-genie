import uuid
import requests


def _signup(
    server_url: str,
    *,
    diet: str = "veg",
    ordering_mode: str = "individual",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 3000,
) -> str:
    email = f"cca_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Commerce Audit User",
            "password": "Password123!",
            "diet": diet,
            "ordering_mode": ordering_mode,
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


# --- A. Bulk Additions ---

def test_a1_bulk_add_four_dishes_from_one_restaurant_and_repeat_idempotency(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=3000)
    r_menu = _chat(server_url, tok, "Show me the menu of Dragon Hub 67")
    cid = r_menu["conversation_id"]
    dishes = r_menu["recommended_dishes"]
    assert len(dishes) >= 4

    r_bulk = _chat(server_url, tok, "Add the first four dishes to the cart", conv_id=cid)
    assert r_bulk["intent"] == "ADD_TO_CART"
    cart = _get_cart(server_url, tok)
    assert cart["item_count"] == 4
    expected_ids = [d["id"] for d in dishes[:4]]
    assert [i["dish_id"] for i in cart["items"]] == expected_ids

    # Repeated bulk-add MUST NOT silently duplicate quantities
    r_rep = _chat(server_url, tok, "Add the first four dishes to the cart", conv_id=cid)
    assert "already in your cart" in r_rep["reply"].lower()
    assert _get_cart(server_url, tok)["item_count"] == 4


def test_a2_bulk_add_multi_restaurant_selection_rejected_atomically(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="individual", allergens=["peanut"], city="Bengaluru", budget=1000)
    r_find = _chat(server_url, tok, "Find meals without peanuts")
    cid = r_find["conversation_id"]
    dishes = r_find["recommended_dishes"]
    assert len(dishes) == 4
    assert len({d["restaurant_id"] for d in dishes}) > 1

    r_bulk = _chat(server_url, tok, "Add all four dish to the cart", conv_id=cid)
    assert "multiple restaurants" in r_bulk["reply"].lower()
    assert "did **not** add" in r_bulk["reply"].lower()
    # Atomic: zero items added!
    assert _get_cart(server_url, tok)["item_count"] == 0


def test_a3_bulk_add_last_two_and_indices_and_two_of_each_and_out_of_range(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=5000)
    r_menu = _chat(server_url, tok, "Show me the menu of Dragon Hub 67")
    cid = r_menu["conversation_id"]
    dishes = r_menu["recommended_dishes"]
    assert len(dishes) >= 5

    # Out of range -> atomic failure
    r_bad = _chat(server_url, tok, "Add dishes 2 and 99 to the cart", conv_id=cid)
    assert _get_cart(server_url, tok)["item_count"] == 0
    assert "not" in r_bad["reply"].lower()

    # Dishes 2 and 4
    _chat(server_url, tok, "Add dishes 2 and 4 to the cart", conv_id=cid)
    cart1 = _get_cart(server_url, tok)
    assert {i["dish_id"] for i in cart1["items"]} == {dishes[1]["id"], dishes[3]["id"]}

    # Last two dishes
    _chat(server_url, tok, "Add the last two dishes to the cart", conv_id=cid)
    cart2 = _get_cart(server_url, tok)
    cart2_ids = {i["dish_id"] for i in cart2["items"]}
    assert dishes[-2]["id"] in cart2_ids and dishes[-1]["id"] in cart2_ids

    # Clear and test "Add two of each" on a 4-dish veg search or menu subset
    _chat(server_url, tok, "Clear my cart", conv_id=cid)
    assert _get_cart(server_url, tok)["item_count"] == 0
    _chat(server_url, tok, "Add two of each", conv_id=cid)
    cart3 = _get_cart(server_url, tok)
    assert cart3["item_count"] == len(dishes) * 2


# --- B. Mixed / Family Ordering Mode ---

def test_b1_veg_owner_mixed_mode_allows_nonveg_and_egg_while_individual_blocks(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="individual", allergens=["peanut"], city="Bengaluru", budget=3000)
    headers = {"Authorization": f"Bearer {tok}"}

    # Individual veg blocks non-veg
    r_ind = _chat(server_url, tok, "Recommend non-veg dishes")
    assert all(d["veg_type"] == "veg" for d in r_ind["recommended_dishes"]) or len(r_ind["recommended_dishes"]) == 0

    # Switch to Mixed / Family mode
    r_sw = _chat(server_url, tok, "I am ordering for my family", conv_id=r_ind["conversation_id"])
    cid = r_sw["conversation_id"]
    assert requests.get(f"{server_url}/api/profile", headers=headers, timeout=5).json()["ordering_mode"] == "mixed"

    # Veg owner can now request non-veg dishes in Mixed mode
    r_nv = _chat(server_url, tok, "Show me non-veg dishes", conv_id=cid)
    assert len(r_nv["recommended_dishes"]) > 0
    assert all(d["veg_type"] == "nonveg" for d in r_nv["recommended_dishes"])
    # Peanut allergen STILL enforced in Mixed mode!
    for d in r_nv["recommended_dishes"]:
        assert d["allergen_info_complete"] is not False
        assert "peanut" not in [a.lower() for a in d["allergens"]]

    # Eggetarian & Jain in Individual mode still enforce their rules
    tok_egg = _signup(server_url, diet="eggetarian", ordering_mode="individual", city="Bengaluru")
    assert requests.post(
        f"{server_url}/api/cart/items",
        headers={"Authorization": f"Bearer {tok_egg}"},
        json={"dish_id": "D1652", "quantity": 1},
        timeout=5,
    ).status_code == 400


# --- C. Menu & Context Consistency ---

def test_c1_chaat_hub_cards_and_text_identical_and_last_dish_matches(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=3000)
    r_menu = _chat(server_url, tok, "Show me the menu of Chaat Hub 1")
    cid = r_menu["conversation_id"]
    cards = r_menu["recommended_dishes"]
    assert len(cards) > 0
    # Every card ID must appear in the textual menu in exact order
    last_pos = -1
    for d in cards:
        pos = r_menu["reply"].find(f"`{d['id']}`")
        assert pos > last_pos, f"Card {d['id']} missing or out of order in textual menu"
        last_pos = pos
    # Must NOT claim vegetarian-only when non-veg/egg cards are shown
    if any(d["veg_type"] != "veg" for d in cards):
        assert "diet: veg (saved profile)" not in r_menu["reply"].lower()

    # "Add last dish" must add the exact last visible card
    _chat(server_url, tok, "Add last dish", conv_id=cid)
    cart = _get_cart(server_url, tok)
    assert cart["item_count"] == 1
    assert cart["items"][0]["dish_id"] == cards[-1]["id"]


# --- D & E. Restaurant Boundaries & Checkout Intent Routing ---

def test_de_checkout_phrases_route_to_preview_without_placing(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=3000)
    headers = {"Authorization": f"Bearer {tok}"}
    r_menu = _chat(server_url, tok, "Show me the menu of Dragon Hub 67")
    cid = r_menu["conversation_id"]
    _chat(server_url, tok, "Add the first dish to the cart", conv_id=cid)

    for phrase in ["Process the order", "Complete my order", "Proceed with checkout", "Let's checkout"]:
        r_prev = _chat(server_url, tok, phrase, conv_id=cid)
        assert r_prev["intent"] == "ORDER_PREVIEW"
        assert r_prev["presentation"] == "order_preview"
        assert "confirmation id" in r_prev["reply"].lower()
        # Never places order without explicit confirmation
        assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 0
        assert _get_cart(server_url, tok)["item_count"] == 1

    # Explicit confirmation places exactly once
    r_conf = _chat(server_url, tok, "Confirm", conv_id=cid)
    assert "order placed" in r_conf["reply"].lower()
    assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 1
