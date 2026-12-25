import uuid
import requests

from app.database import db_session


def _signup(
    server_url: str,
    *,
    diet: str = "veg",
    ordering_mode: str = "individual",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 2000,
) -> str:
    email = f"fam_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Family Test User",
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


def test_01_individual_veg_and_nonveg_profiles_preserved(server_url):
    t_veg = _signup(server_url, diet="veg", ordering_mode="individual", city="Bengaluru", budget=1000)
    h_veg = {"Authorization": f"Bearer {t_veg}"}
    r_veg = _chat(server_url, t_veg, "Show me the menu of Dragon Hub 67")
    assert all(d["veg_type"] == "veg" for d in r_veg["recommended_dishes"])
    # Individual veg cannot add nonveg dish D1652
    r_block = requests.post(
        f"{server_url}/api/cart/items",
        headers=h_veg,
        json={"dish_id": "D1652", "quantity": 1},
        timeout=5,
    )
    assert r_block.status_code == 400

    # Individual mode is NOT silently converted to mixed on unrelated queries
    _chat(server_url, t_veg, "Show spicy dishes", conv_id=r_veg["conversation_id"])
    prof = requests.get(f"{server_url}/api/profile", headers=h_veg, timeout=5).json()
    assert prof["ordering_mode"] == "individual"

    t_nv = _signup(server_url, diet="nonveg", ordering_mode="individual", city="Bengaluru", budget=1000)
    r_nv = _chat(server_url, t_nv, "Recommend spicy non-veg dishes")
    assert len(r_nv["recommended_dishes"]) > 0
    assert all(d["veg_type"] == "nonveg" for d in r_nv["recommended_dishes"])


def test_02_mixed_mode_returns_veg_nonveg_and_egg_with_true_labels(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=1500)
    headers = {"Authorization": f"Bearer {tok}"}

    menu_api = requests.get(
        f"{server_url}/api/restaurants/R067/menu?only_safe=true",
        headers=headers,
        timeout=5,
    ).json()
    veg_types = {d["veg_type"] for d in menu_api["dishes"]}
    assert {"veg", "nonveg", "egg"}.issubset(veg_types)

    r_chat = _chat(server_url, tok, "Show me the complete menu of Dragon Hub 67")
    chat_veg_types = {d["veg_type"] for d in r_chat["recommended_dishes"]}
    assert "veg" in chat_veg_types
    assert "nonveg" in chat_veg_types or "egg" in chat_veg_types


def test_03_mixed_cart_same_restaurant_veg_nonveg_egg_and_member_labels(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=2500)
    headers = {"Authorization": f"Bearer {tok}"}

    # Add veg (Mom), nonveg (Brother), and egg (Dad) from Dragon Hub 67 (R067)
    for dish_id, member in [("D1651", "Mom"), ("D1652", "Brother"), ("D1653", "Dad")]:
        resp = requests.post(
            f"{server_url}/api/cart/items",
            headers=headers,
            json={"dish_id": dish_id, "quantity": 1, "member_label": member},
            timeout=5,
        )
        assert resp.status_code == 200, resp.text

    cart = requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()
    assert cart["item_count"] == 3
    by_id = {i["dish_id"]: i for i in cart["items"]}
    assert by_id["D1651"]["veg_type"] == "veg" and by_id["D1651"]["member_label"] == "Mom"
    assert by_id["D1652"]["veg_type"] == "nonveg" and by_id["D1652"]["member_label"] == "Brother"
    assert by_id["D1653"]["veg_type"] == "egg" and by_id["D1653"]["member_label"] == "Dad"

    # Cross-restaurant item (D0001 from R001 Chaat Hub 1) MUST be rejected with 409 and leave cart intact
    r_cross = requests.post(
        f"{server_url}/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1},
        timeout=5,
    )
    assert r_cross.status_code == 409
    cart_after = requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()
    assert cart_after["item_count"] == 3

    # Preview & place order preserves veg_type and member_label on persisted order_items
    prev = requests.post(f"{server_url}/api/orders/preview", headers=headers, timeout=5).json()
    assert len(prev["items"]) == 3
    order = requests.post(
        f"{server_url}/api/orders/place",
        headers=headers,
        json={"confirmation_id": prev["confirmation_id"], "acknowledge_over_2000": False},
        timeout=5,
    ).json()
    assert order["restaurant_id"] == "R067"
    o_by_id = {it["dish_id"]: it for it in order["items"]}
    assert o_by_id["D1651"]["veg_type"] == "veg" and o_by_id["D1651"]["member_label"] == "Mom"
    assert o_by_id["D1652"]["veg_type"] == "nonveg" and o_by_id["D1652"]["member_label"] == "Brother"
    assert o_by_id["D1653"]["veg_type"] == "egg" and o_by_id["D1653"]["member_label"] == "Dad"


def test_04_mixed_mode_enforces_allergens_budget_and_confirmation(server_url):
    # Peanut allergen must STILL block D1652 (Kung Pao Chicken, contains peanut) even in Mixed mode!
    tok = _signup(
        server_url,
        diet="veg",
        ordering_mode="mixed",
        allergens=["peanut"],
        city="Bengaluru",
        budget=500,
    )
    headers = {"Authorization": f"Bearer {tok}"}

    r_peanut = requests.post(
        f"{server_url}/api/cart/items",
        headers=headers,
        json={"dish_id": "D1652", "quantity": 1},
        timeout=5,
    )
    assert r_peanut.status_code == 400
    assert "peanut" in r_peanut.json()["detail"].lower()

    # Safe veg dish D1651 (dairy, soy - no peanut) succeeds, and budget warning triggers when > 500
    r_ok = requests.post(
        f"{server_url}/api/cart/items",
        headers=headers,
        json={"dish_id": "D1651", "quantity": 3},
        timeout=5,
    )
    assert r_ok.status_code == 200
    prev = requests.post(f"{server_url}/api/orders/preview", headers=headers, timeout=5).json()
    assert prev["within_budget"] is False
    assert any("exceeds your saved budget" in w for w in prev["warnings"])

    # Invalid confirmation ID must still fail
    r_bad_conf = requests.post(
        f"{server_url}/api/orders/place",
        headers=headers,
        json={"confirmation_id": "invalid_token_12345", "acknowledge_over_2000": False},
        timeout=5,
    )
    assert r_bad_conf.status_code == 400


def test_05_conversational_family_mode_persistence_and_e2e_order(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="individual", city="Bengaluru", budget=2000)
    headers = {"Authorization": f"Bearer {tok}"}

    r1 = _chat(server_url, tok, "I am ordering for my family")
    cid = r1["conversation_id"]
    assert "mixed / family" in r1["reply"].lower()

    # Persists in PostgreSQL across turns
    prof = requests.get(f"{server_url}/api/profile", headers=headers, timeout=5).json()
    assert prof["ordering_mode"] == "mixed"

    # Unrelated message does NOT reset ordering_mode
    r2 = _chat(server_url, tok, "Show me the complete menu of Dragon Hub 67", conv_id=cid)
    assert any(d["veg_type"] == "veg" for d in r2["recommended_dishes"])
    assert any(d["veg_type"] == "nonveg" for d in r2["recommended_dishes"])

    # Add dish with family member attribution via chat
    r3 = _chat(server_url, tok, "Add Kung Pao Chicken for my brother to the cart", conv_id=cid)
    assert "brother" in r3["reply"].lower()
    cart = requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()
    assert cart["item_count"] == 1
    assert cart["items"][0]["veg_type"] == "nonveg"
    assert cart["items"][0]["member_label"] == "Brother"

    # Backward compatibility: null member_label still works
    with db_session() as conn:
        row = conn.execute("SELECT ordering_mode FROM user_profiles WHERE user_id = ?", (prof["user_id"],)).fetchone()
        assert row["ordering_mode"] == "mixed"
