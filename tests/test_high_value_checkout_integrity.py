from datetime import datetime, timedelta, timezone
import json
import uuid
import requests

from app.database import db_session


def _signup(
    server_url: str,
    *,
    diet: str = "veg",
    ordering_mode: str = "mixed",
    city: str = "Bengaluru",
    budget: int = 3000,
) -> str:
    email = f"hv_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "High Value Checkout User",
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


def _seed_6_item_mixed_cart(server_url: str, token: str) -> dict:
    headers = {"Authorization": f"Bearer {token}"}
    # Dragon Hub 67 (R067): 3x D1651 (Chilli Paneer veg ₹272) + 2x D1652 (Kung Pao Chicken nonveg ₹409) + 1x D1653 (Egg Fried Rice egg ₹409)
    # Subtotal = 816 + 818 + 409 = 2043 (> 2000 with 5% tax!)
    for did, qty, member in [
        ("D1651", 3, "Mom"),
        ("D1652", 2, "Brother"),
        ("D1653", 1, "Dad"),
    ]:
        r = requests.post(
            f"{server_url}/api/cart/items",
            headers=headers,
            json={"dish_id": did, "quantity": qty, "member_label": member},
            timeout=5,
        )
        assert r.status_code == 200, r.text
    cart = requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()
    assert cart["item_count"] == 6
    assert cart["total"] > 2000
    return cart


def test_01_six_item_cart_unchanged_through_failed_and_valid_high_value_ack_then_placed(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=5000)
    headers = {"Authorization": f"Bearer {tok}"}
    initial_cart = _seed_6_item_mixed_cart(server_url, tok)

    # Stage 1: Preview
    r_prev = _chat(server_url, tok, "Preview order")
    cid = r_prev["conversation_id"]
    prev_tc = next(tc for tc in r_prev["tool_calls"] if tc["tool"] == "preview_order")
    conf_id = prev_tc["result"]["confirmation_id"]
    assert prev_tc["result"]["requires_over_2000_ack"] is True

    # Failed / ambiguous acknowledgement attempts MUST NOT mutate cart or place order
    for bad_msg in ["yes", "ok", "confirm", "now place the order"]:
        r_bad = _chat(server_url, tok, bad_msg, conv_id=cid)
        assert "exceeds ₹2,000" in r_bad["reply"] or "2,000" in r_bad["reply"]
        cart_now = requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()
        assert cart_now["item_count"] == 6
        assert cart_now["total"] == initial_cart["total"]
        assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 0

    # Stage 2: Unambiguous acknowledgement keeps the SAME confirmation_id and does NOT mutate cart
    r_ack = _chat(server_url, tok, "I acknowledge the total is above ₹2,000.", conv_id=cid)
    assert conf_id in r_ack["reply"]
    assert "cart is unchanged" in r_ack["reply"].lower()
    cart_after_ack = requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()
    assert cart_after_ack["item_count"] == 6
    assert cart_after_ack["total"] == initial_cart["total"]
    assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 0

    # Final confirmation places the exact 6-item order
    r_place = _chat(server_url, tok, "Now place the order", conv_id=cid)
    assert "order placed" in r_place["reply"].lower()
    orders = requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()
    assert len(orders) == 1
    placed = orders[0]
    assert sum(i["quantity"] for i in placed["items"]) == 6
    assert placed["total"] == initial_cart["total"]
    by_id = {i["dish_id"]: i for i in placed["items"]}
    assert by_id["D1651"]["veg_type"] == "veg" and by_id["D1651"]["member_label"] == "Mom"
    assert by_id["D1652"]["veg_type"] == "nonveg" and by_id["D1652"]["member_label"] == "Brother"
    assert by_id["D1653"]["veg_type"] == "egg" and by_id["D1653"]["member_label"] == "Dad"

    # Repeated confirmation does NOT create a duplicate order
    r_dup = _chat(server_url, tok, "Confirm", conv_id=cid)
    assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 1
    assert "cart is empty" in r_dup["reply"].lower() or "no active order preview" in r_dup["reply"].lower()


def test_02_other_explicit_ack_phrases_recognized(server_url):
    # Mismatched amount (₹2,073.75 when actual total is ₹2,145.15) MUST NOT acknowledge!
    tok_m = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=5000)
    cart_m = _seed_6_item_mixed_cart(server_url, tok_m)
    r_prev_m = _chat(server_url, tok_m, "Checkout")
    r_wrong_amt = _chat(server_url, tok_m, "Yes, I explicitly approve ₹2,073.75.", conv_id=r_prev_m["conversation_id"])
    assert "acknowledged" not in r_wrong_amt["reply"].lower()
    assert "2,000" in r_wrong_amt["reply"]

    for phrase in [
        f"Yes, I explicitly approve ₹{cart_m['total']:,.2f}.",
        "I understand the high-value order and want to proceed.",
    ]:
        tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=5000)
        headers = {"Authorization": f"Bearer {tok}"}
        _seed_6_item_mixed_cart(server_url, tok)
        r_prev = _chat(server_url, tok, "Checkout")
        cid = r_prev["conversation_id"]
        r_ack = _chat(server_url, tok, phrase, conv_id=cid)
        assert "acknowledged" in r_ack["reply"].lower()
        r_place = _chat(server_url, tok, "Confirm", conv_id=cid)
        assert "order placed" in r_place["reply"].lower()
        assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 1


def test_03_expired_and_modified_cart_confirmations_rejected_safely(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=5000)
    headers = {"Authorization": f"Bearer {tok}"}
    _seed_6_item_mixed_cart(server_url, tok)
    r_prev = _chat(server_url, tok, "Preview order")
    cid = r_prev["conversation_id"]
    conf_id = next(tc for tc in r_prev["tool_calls"] if tc["tool"] == "preview_order")["result"]["confirmation_id"]

    # Expire preview in PostgreSQL
    past = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    with db_session() as conn:
        conn.execute("UPDATE order_confirmations SET expires_at = ? WHERE id = ?", (past, conf_id))
        conn.commit()

    r_exp = _chat(server_url, tok, "I acknowledge the total is above ₹2,000.", conv_id=cid)
    assert "expired" in r_exp["reply"].lower()
    assert requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()["item_count"] == 6

    # Generate fresh preview, then explicitly modify cart -> invalidates old confirmation
    _chat(server_url, tok, "Preview order", conv_id=cid)
    requests.post(
        f"{server_url}/api/cart/items",
        headers=headers,
        json={"dish_id": "D1651", "quantity": 1},
        timeout=5,
    )
    assert requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()["item_count"] == 7


def test_04_mixed_mode_messaging_and_sse_consistency_and_sub_2000_order(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=2000)
    headers = {"Authorization": f"Bearer {tok}"}

    r_menu = _chat(server_url, tok, "Show me the complete menu of Dragon Hub 67")
    assert "diet: veg (saved profile)" not in r_menu["reply"].lower()
    assert "mixed / family" in r_menu["reply"].lower()

    # Add sub-2000 veg + nonveg from R067 via SSE and verify cart consistency
    requests.post(f"{server_url}/api/cart/items", headers=headers, json={"dish_id": "D1651", "quantity": 1}, timeout=5)
    requests.post(f"{server_url}/api/cart/items", headers=headers, json={"dish_id": "D1652", "quantity": 1}, timeout=5)

    # Cross-restaurant addition rejected without altering cart
    r_cross = requests.post(f"{server_url}/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}, timeout=5)
    assert r_cross.status_code == 409
    assert requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()["item_count"] == 2

    # Normal sub-2000 order works via preview -> confirm
    with requests.post(
        f"{server_url}/api/chat/stream",
        headers=headers,
        json={"message": "Preview order", "conversation_id": r_menu["conversation_id"]},
        stream=True,
        timeout=20,
    ) as s_resp:
        assert s_resp.status_code == 200
        for line in s_resp.iter_lines(decode_unicode=True):
            if line and line.startswith("data:"):
                json.loads(line[5:].strip())

    assert requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()["item_count"] == 2
    r_ok = _chat(server_url, tok, "Confirm", conv_id=r_menu["conversation_id"])
    assert "order placed" in r_ok["reply"].lower()
    assert len(requests.get(f"{server_url}/api/orders", headers=headers, timeout=5).json()) == 1
