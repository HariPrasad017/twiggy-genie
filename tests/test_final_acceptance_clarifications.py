import uuid
import requests


def _signup(
    server_url: str,
    *,
    diet: str = "veg",
    ordering_mode: str = "mixed",
    city: str = "Bengaluru",
    budget: int = 500,
) -> str:
    email = f"fac_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Final Acceptance User",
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


def test_01_pending_budget_clarification_direct_and_followup_and_cancel_and_unrelated(server_url):
    tok = _signup(server_url, budget=500)
    headers = {"Authorization": f"Bearer {tok}"}

    # Direct "set the budget to 7000" now resolves immediately
    r_dir = _chat(server_url, tok, "set the budget to 7000")
    assert r_dir["intent"] == "BUDGET_UPDATE"
    assert requests.get(f"{server_url}/api/profile", headers=headers, timeout=5).json()["default_budget"] == 7000.0

    # Budget prompt without amount -> "Rs 7000" -> completes pending budget update (NOT dish search!)
    r1 = _chat(server_url, tok, "change my budget")
    cid = r1["conversation_id"]
    assert "what amount would you like" in r1["reply"].lower()
    r2 = _chat(server_url, tok, "Rs 8500", conv_id=cid)
    assert r2["intent"] == "BUDGET_UPDATE"
    assert (r2.get("recommended_dishes") or []) == []
    assert requests.get(f"{server_url}/api/profile", headers=headers, timeout=5).json()["default_budget"] == 8500.0

    # Unrelated message during pending budget clarification is NOT captured
    r3 = _chat(server_url, tok, "change my budget", conv_id=cid)
    assert "what amount would you like" in r3["reply"].lower()
    r4 = _chat(server_url, tok, "Show me dosa", conv_id=cid)
    assert r4["intent"] == "DISH_SEARCH"
    assert len(r4["recommended_dishes"]) > 0
    assert requests.get(f"{server_url}/api/profile", headers=headers, timeout=5).json()["default_budget"] == 8500.0

    # Cancellation during pending budget clarification
    _chat(server_url, tok, "change my budget", conv_id=cid)
    r_cancel = _chat(server_url, tok, "cancel", conv_id=cid)
    assert r_cancel["intent"] == "CLARIFICATION"
    assert requests.get(f"{server_url}/api/profile", headers=headers, timeout=5).json()["default_budget"] == 8500.0


def test_02_cross_restaurant_conflict_add_now_and_explicit_clear_consent(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=10000)

    # 1. Add Chaat Hub 1 (R001) dish to cart
    r_ch = _chat(server_url, tok, "Show the menu of Chaat Hub 1")
    cid = r_ch["conversation_id"]
    _chat(server_url, tok, "Add the first dish to the cart", conv_id=cid)
    cart_before = _get_cart(server_url, tok)
    assert cart_before["item_count"] == 1
    assert {i["restaurant_id"] for i in cart_before["items"]} == {"R001"}

    # 2. View Tadka Cafe 73 (R073) menu and say "add all dishes to cart" -> refused
    r_tk = _chat(server_url, tok, "Tadka Cafe 73 menu", conv_id=cid)
    tk_dishes = r_tk["recommended_dishes"]
    assert len(tk_dishes) > 5
    r_ref = _chat(server_url, tok, "add all dishes to cart", conv_id=cid)
    assert "one restaurant per order" in r_ref["reply"].lower()
    assert _get_cart(server_url, tok)["item_count"] == 1

    # 3. Follow-up "add now" -> explains conflict remains, asks to clear or keep, NEVER mutates cart
    r_now = _chat(server_url, tok, "add now", conv_id=cid)
    assert "chaat hub 1" in r_now["reply"].lower()
    assert "clear" in r_now["reply"].lower()
    cart_still = _get_cart(server_url, tok)
    assert cart_still["item_count"] == 1
    assert {i["restaurant_id"] for i in cart_still["items"]} == {"R001"}

    # 4. Explicit clear-cart consent -> clears R001 and adds R073 dishes cleanly
    _chat(server_url, tok, "yes, clear my existing cart", conv_id=cid)
    cart_after = _get_cart(server_url, tok)
    assert cart_after["item_count"] == len(tk_dishes)
    assert {i["restaurant_id"] for i in cart_after["items"]} == {"R073"}


def test_03_compound_budget_and_cart_or_checkout_requests(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=500)
    headers = {"Authorization": f"Bearer {tok}"}

    # Seed >₹2,000 cart at Dragon Hub 67
    for did, qty in [("D1651", 4), ("D1652", 3)]:
        requests.post(f"{server_url}/api/cart/items", headers=headers, json={"dish_id": did, "quantity": qty}, timeout=5)

    # Compound 1: change budget to 10000 and show my cart
    r_cart = _chat(server_url, tok, "change my budget to 10000 and show my cart")
    assert requests.get(f"{server_url}/api/profile", headers=headers, timeout=5).json()["default_budget"] == 10000.0
    assert "10,000" in r_cart["reply"]
    assert "your cart" in r_cart["reply"].lower()
    assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 0

    # Compound 2: set budget to Rs 7000 and place the order -> updates budget, opens preview, NEVER bypasses >₹2,000 ack
    r_place = _chat(server_url, tok, "set the budget to Rs 7000 and place the order")
    assert requests.get(f"{server_url}/api/profile", headers=headers, timeout=5).json()["default_budget"] == 7000.0
    assert "7,000" in r_place["reply"]
    assert "confirmation id" in r_place["reply"].lower()
    assert "2,000" in r_place["reply"]
    assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 0
    assert _get_cart(server_url, tok)["item_count"] == 7
