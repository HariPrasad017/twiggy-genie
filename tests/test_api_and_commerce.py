import time
import uuid
import requests


def test_health_and_dataset_seeded(server_url):
    resp = requests.get(f"{server_url}/health", timeout=5)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["restaurants"] == 120
    assert data["dishes"] == 3000


def test_signup_login_and_profile(server_url):
    email = f"alice_{uuid.uuid4().hex[:8]}@example.com"
    signup_resp = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Alice",
            "password": "securepassword123",
            "diet": "veg",
            "allergens": ["peanuts"],
            "city": "Bengaluru",
            "default_budget": 450,
        },
        timeout=5,
    )
    assert signup_resp.status_code == 200
    token = signup_resp.json()["access_token"]

    login_resp = requests.post(
        f"{server_url}/api/auth/login",
        json={"email": email, "password": "securepassword123"},
        timeout=5,
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["access_token"]

    prof = requests.get(
        f"{server_url}/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        timeout=5,
    ).json()
    assert prof["diet"] == "veg"
    assert prof["allergens"] == ["peanut"]
    assert prof["city"] == "Bengaluru"

    updated = requests.put(
        f"{server_url}/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"city": "Mumbai", "default_budget": 700},
        timeout=5,
    ).json()
    assert updated["city"] == "Mumbai"
    assert updated["default_budget"] == 700


def test_eval_token_and_restaurant_filters(server_url):
    tok_resp = requests.post(
        f"{server_url}/api/eval/token",
        json={"diet": "jain", "allergens": ["dairy"], "city": "Mumbai", "budget": 500},
        timeout=5,
    )
    assert tok_resp.status_code == 200
    token = tok_resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    rests = requests.get(
        f"{server_url}/api/restaurants",
        params={"city": "Mumbai", "jain_friendly": True, "max_eta": 60},
        headers=headers,
        timeout=5,
    ).json()
    assert len(rests) > 0
    assert all(r["city"] == "Mumbai" and r["is_open"] for r in rests)
    assert all(r["estimated_eta_minutes"] >= 10 for r in rests)


def test_commerce_order_lifecycle_and_cancellation(server_url):
    token = requests.post(
        f"{server_url}/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        timeout=5,
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Add D0001 (Mysore Masala Dosa, veg, R001)
    cart = requests.post(
        f"{server_url}/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1},
        timeout=5,
    ).json()
    assert cart["item_count"] == 1
    assert cart["total"] > 0

    preview = requests.post(f"{server_url}/api/orders/preview", headers=headers, timeout=5).json()
    assert "confirmation_id" in preview

    order = requests.post(
        f"{server_url}/api/orders/place",
        headers=headers,
        json={"confirmation_id": preview["confirmation_id"], "acknowledge_over_2000": False},
        timeout=5,
    ).json()
    assert order["status"] == "PLACED"
    assert len(order["status_history"]) >= 1

    # Cancel eligible PLACED order
    cancelled = requests.post(
        f"{server_url}/api/orders/{order['order_id']}/cancel",
        headers=headers,
        json={"reason": "Changed mind"},
        timeout=5,
    ).json()
    assert cancelled["status"] == "CANCELLED"

    # Place another order and verify background simulator advances it
    requests.post(
        f"{server_url}/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1},
        timeout=5,
    )
    preview2 = requests.post(f"{server_url}/api/orders/preview", headers=headers, timeout=5).json()
    order2 = requests.post(
        f"{server_url}/api/orders/place",
        headers=headers,
        json={"confirmation_id": preview2["confirmation_id"]},
        timeout=5,
    ).json()
    time.sleep(2.6)
    tracked = requests.get(
        f"{server_url}/api/orders/{order2['order_id']}",
        headers=headers,
        timeout=5,
    ).json()
    assert tracked["status"] in ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
