import uuid
import requests


def _signup(server_url: str, diet: str, allergens: list[str], city: str, budget: int) -> str:
    email = f"acc_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Acceptance User",
            "password": "Password123!",
            "diet": diet,
            "allergens": allergens,
            "city": city,
            "default_budget": budget,
        },
        timeout=5,
    )
    assert r.status_code == 200
    return r.json()["access_token"]


def _chat(server_url: str, token: str, message: str, conv_id: str | None = None) -> dict:
    r = requests.post(
        f"{server_url}/api/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": message, "conversation_id": conv_id},
        timeout=20,
    )
    assert r.status_code == 200
    return r.json()


def test_veg_acceptance_session_full_matrix(server_url):
    token = _signup(server_url, diet="veg", allergens=[], city="Bengaluru", budget=500)

    # 1. biryani in Bengaluru -> honest empty result (dataset has 0 biryani in open Bengaluru restaurants)
    r1 = _chat(server_url, token, "biryani")
    cid = r1["conversation_id"]
    assert r1["intent"] == "DISH_SEARCH"
    assert r1["presentation"] == "clarification"
    assert r1["recommended_dishes"] == []

    # 2. dosa -> dosa dishes only, no restaurant cards
    r2 = _chat(server_url, token, "dosa", conv_id=cid)
    assert r2["presentation"] == "dish_recommendations"
    assert len(r2["recommended_dishes"]) > 0
    for d in r2["recommended_dishes"]:
        assert d["veg_type"] == "veg"
        assert "dosa" in d["name"].lower()
        assert d["price"] <= 500

    # 3. I want dosa not paratha -> zero paratha results
    r3 = _chat(server_url, token, "I want dosa not paratha", conv_id=cid)
    assert r3["presentation"] == "dish_recommendations"
    for d in r3["recommended_dishes"]:
        assert "paratha" not in d["name"].lower()
        assert d["veg_type"] == "veg"

    # 4. show me North Indian dishes -> North Indian veg dishes
    r4 = _chat(server_url, token, "show me North Indian dishes", conv_id=cid)
    assert r4["presentation"] == "dish_recommendations"
    ids_first = {d["id"] for d in r4["recommended_dishes"]}
    assert len(ids_first) > 0
    assert all(d["veg_type"] == "veg" and d["price"] <= 500 for d in r4["recommended_dishes"])

    # 5. more North Indian dishes -> different dishes, zero overlap
    r5 = _chat(server_url, token, "more North Indian dishes", conv_id=cid)
    assert r5["presentation"] == "dish_recommendations"
    ids_second = {d["id"] for d in r5["recommended_dishes"]}
    assert len(ids_second) > 0
    assert ids_first.isdisjoint(ids_second), f"Duplicate dishes returned: {ids_first & ids_second}"

    # 6. give me the menu of Chaat House 49 -> accurate restaurant association
    r6 = _chat(server_url, token, "give me the menu of Chaat House 49", conv_id=cid)
    assert r6["presentation"] == "restaurant_menu"
    assert len(r6["recommended_dishes"]) > 0
    assert all(d["restaurant_name"] == "Chaat House 49" and d["veg_type"] == "veg" for d in r6["recommended_dishes"])


def test_nonveg_acceptance_session_strict_diet_isolation(server_url):
    token = _signup(server_url, diet="nonveg", allergens=[], city="Chennai", budget=500)

    r1 = _chat(server_url, token, "I want to eat spicy non-veg meal")
    cid = r1["conversation_id"]
    assert r1["presentation"] == "dish_recommendations"
    assert len(r1["recommended_dishes"]) > 0
    assert all(d["veg_type"] == "nonveg" and d["price"] <= 500 for d in r1["recommended_dishes"])

    # biryani preserves nonveg -> zero veg/paneer biryani
    r2 = _chat(server_url, token, "biryani", conv_id=cid)
    assert r2["presentation"] == "dish_recommendations"
    assert len(r2["recommended_dishes"]) > 0
    for d in r2["recommended_dishes"]:
        assert d["veg_type"] == "nonveg", f"Veg dish leaked into nonveg biryani: {d}"
        assert "biryani" in d["name"].lower()
        assert d["price"] <= 500

    # menu of Tadka Cafe 73 in nonveg context -> zero paneer/jeera rice
    r3 = _chat(server_url, token, "show me the menu of Tadka Cafe 73", conv_id=cid)
    assert r3["presentation"] == "restaurant_menu"
    assert len(r3["recommended_dishes"]) > 0
    for d in r3["recommended_dishes"]:
        assert d["restaurant_name"] == "Tadka Cafe 73"
        assert d["veg_type"] == "nonveg", f"Veg dish leaked into nonveg menu: {d}"
