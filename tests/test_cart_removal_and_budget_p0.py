import uuid
import requests

from app.database import db_session


def _signup(
    server_url: str,
    *,
    diet: str = "veg",
    ordering_mode: str = "mixed",
    city: str = "Bengaluru",
    budget: int = 500,
) -> str:
    email = f"crb_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Cart Removal User",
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


def test_01_empty_cart_remove_all_and_19_item_chaat_hub_remove_all_and_recovery(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=500)

    # Empty cart -> remove all
    r_empty = _chat(server_url, tok, "remove all the dishes from the cart")
    assert r_empty["intent"] == "REMOVE_FROM_CART"
    assert "empty" in r_empty["reply"].lower()
    assert _get_cart(server_url, tok)["item_count"] == 0

    # Add 19 dishes from Chaat Hub 1
    r_menu = _chat(server_url, tok, "Show the menu of chat hub 1")
    cid = r_menu["conversation_id"]
    _chat(server_url, tok, "Add all food to the cart", conv_id=cid)
    cart_full = _get_cart(server_url, tok)
    assert cart_full["item_count"] >= 15

    # Remove all dishes from the cart -> atomic clear to 0 items and ₹0.00
    r_clear = _chat(server_url, tok, "remove all the dishes from the cart", conv_id=cid)
    assert r_clear["intent"] == "REMOVE_FROM_CART"
    cart_zero = _get_cart(server_url, tok)
    assert cart_zero["item_count"] == 0
    assert cart_zero["total"] == 0.0

    # Correction recovery on empty cart does not crash or re-add
    r_rec = _chat(server_url, tok, "I told you to remove all the dishes", conv_id=cid)
    assert r_rec["intent"] == "REMOVE_FROM_CART"
    assert _get_cart(server_url, tok)["item_count"] == 0


def test_02_remove_last_n_first_n_ordinal_and_indices(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=5000)
    r_menu = _chat(server_url, tok, "Show the menu of Dragon Hub 67")
    cid = r_menu["conversation_id"]
    _chat(server_url, tok, "Add the first 8 dishes to the cart", conv_id=cid)
    initial_items = _get_cart(server_url, tok)["items"]
    assert len(initial_items) == 8
    initial_ids = [i["dish_id"] for i in initial_items]

    # Remove last 4
    _chat(server_url, tok, "remove last 4 dishes from the cart", conv_id=cid)
    after_last4 = [i["dish_id"] for i in _get_cart(server_url, tok)["items"]]
    assert after_last4 == initial_ids[:4]

    # Remove second item (index 1)
    _chat(server_url, tok, "Remove the second item", conv_id=cid)
    after_second = [i["dish_id"] for i in _get_cart(server_url, tok)["items"]]
    assert after_second == [initial_ids[0], initial_ids[2], initial_ids[3]]

    # Remove first 2
    _chat(server_url, tok, "Remove the first 2 dishes", conv_id=cid)
    after_first2 = [i["dish_id"] for i in _get_cart(server_url, tok)["items"]]
    assert after_first2 == [initial_ids[3]]


def test_03_named_item_quantity_ambiguous_match_and_nonexistent_removal(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="individual", city="Bengaluru", budget=5000)
    headers = {"Authorization": f"Bearer {tok}"}

    # Find Medu Vada variants at R001 Chaat Hub 1
    with db_session() as conn:
        mv_rows = conn.execute(
            "SELECT id, name FROM dishes WHERE restaurant_id = 'R001' AND veg_type = 'veg' AND LOWER(name) LIKE '%medu vada%' ORDER BY id"
        ).fetchall()
        assert len(mv_rows) >= 2

    # Add 2 variants of Medu Vada (qty 3 on first) -> ambiguous "remove medu vada from the cart" MUST clarify!
    requests.post(f"{server_url}/api/cart/items", headers=headers, json={"dish_id": mv_rows[0]["id"], "quantity": 3}, timeout=5)
    requests.post(f"{server_url}/api/cart/items", headers=headers, json={"dish_id": mv_rows[1]["id"], "quantity": 1}, timeout=5)
    r_amb = _chat(server_url, tok, "remove medu vada from the cart")
    assert "multiple items in your cart match" in r_amb["reply"].lower()
    assert _get_cart(server_url, tok)["item_count"] == 4

    # Remove the second variant, leaving only mv_rows[0] (qty 3)
    requests.delete(f"{server_url}/api/cart/items/{mv_rows[1]['id']}", headers=headers, timeout=5)
    assert _get_cart(server_url, tok)["item_count"] == 3

    # "Remove 2 Medu Vada" -> reduces qty 3 -> 1
    _chat(server_url, tok, "Remove 2 Medu Vada")
    cart_after_2 = _get_cart(server_url, tok)
    assert cart_after_2["item_count"] == 1
    assert cart_after_2["items"][0]["quantity"] == 1

    # Nonexistent item -> honest message, cart unchanged
    r_none = _chat(server_url, tok, "Remove pizza from my cart")
    assert "couldn't find" in r_none["reply"].lower()
    assert _get_cart(server_url, tok)["item_count"] == 1


def test_04_negated_and_hypothetical_removal_never_mutates_cart(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=5000)
    r_menu = _chat(server_url, tok, "Show the menu of Dragon Hub 67")
    _chat(server_url, tok, "Add the first 2 dishes to the cart", conv_id=r_menu["conversation_id"])
    assert _get_cart(server_url, tok)["item_count"] == 2

    for safe_q in [
        "Should I remove everything?",
        "Do not remove the dishes",
        "What happens if I clear my cart?",
    ]:
        r = _chat(server_url, tok, safe_q, conv_id=r_menu["conversation_id"])
        assert r["intent"] != "REMOVE_FROM_CART"
        assert _get_cart(server_url, tok)["item_count"] == 2


def test_05_budget_update_persists_and_does_not_bypass_over_2000_ack(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=500)
    headers = {"Authorization": f"Bearer {tok}"}

    # Change order limit to 10000 rs -> updates PostgreSQL profile, NEVER triggers discovery
    r_bud = _chat(server_url, tok, "change the order limit to 10000 rs")
    assert r_bud["intent"] == "BUDGET_UPDATE"
    assert (r_bud.get("recommended_dishes") or []) == []
    assert "10,000" in r_bud["reply"]
    prof = requests.get(f"{server_url}/api/profile", headers=headers, timeout=5).json()
    assert prof["default_budget"] == 10000.0

    # Seed >₹2,000 cart
    for did, qty in [("D1651", 4), ("D1652", 3)]:
        requests.post(f"{server_url}/api/cart/items", headers=headers, json={"dish_id": did, "quantity": qty}, timeout=5)
    r_prev = _chat(server_url, tok, "Checkout")
    cid = r_prev["conversation_id"]

    # Budget update during checkout MUST NOT auto-acknowledge ₹2,000+ or place order
    _chat(server_url, tok, "increase my order limit to 15000 rupees", conv_id=cid)
    assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 0

    r_yes = _chat(server_url, tok, "yes", conv_id=cid)
    assert "2,000" in r_yes["reply"]
    assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 0

    # Explicit ack + final confirm places the order
    _chat(server_url, tok, "I acknowledge the total is above ₹2,000.", conv_id=cid)
    _chat(server_url, tok, "Confirm", conv_id=cid)
    assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 1


def test_06_user_isolation_and_removal_clarification_followup(server_url):
    tok_a = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=5000)
    tok_b = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=5000)

    r_menu = _chat(server_url, tok_a, "Show the menu of Dragon Hub 67")
    cid_a = r_menu["conversation_id"]
    _chat(server_url, tok_a, "Add the first 3 dishes to the cart", conv_id=cid_a)
    assert _get_cart(server_url, tok_a)["item_count"] == 3

    # User B cannot clear User A's cart
    _chat(server_url, tok_b, "Clear my cart")
    assert _get_cart(server_url, tok_a)["item_count"] == 3

    # User A triggers ambiguous "remove from cart" -> clarification -> "all the dishes" -> clears User A's cart
    r_ask = _chat(server_url, tok_a, "remove from cart", conv_id=cid_a)
    assert "which item would you like to remove" in r_ask["reply"].lower()
    r_all = _chat(server_url, tok_a, "all the dishes", conv_id=cid_a)
    assert r_all["intent"] == "REMOVE_FROM_CART"
    assert _get_cart(server_url, tok_a)["item_count"] == 0
