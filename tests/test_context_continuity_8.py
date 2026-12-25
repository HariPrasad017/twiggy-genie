import uuid
import requests


def _signup(server_url: str, diet: str = "veg", allergens=None, city: str = "Bengaluru", budget: int = 500) -> str:
    email = f"cc_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Context Continuity User",
            "password": "Password123!",
            "diet": diet,
            "allergens": allergens or [],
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


def test_01_dosa_then_give_me_the_dishes_preserves_dosa(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=500)
    r1 = _chat(server_url, token, "dosa")
    cid = r1["conversation_id"]
    assert r1["presentation"] == "dish_recommendations"
    assert len(r1["recommended_dishes"]) > 0
    assert all("dosa" in d["name"].lower() for d in r1["recommended_dishes"])

    r2 = _chat(server_url, token, "give me the dishes", conv_id=cid)
    assert r2["presentation"] == "dish_recommendations"
    assert len(r2["recommended_dishes"]) > 0
    assert all("dosa" in d["name"].lower() for d in r2["recommended_dishes"])
    assert all(d["veg_type"] == "veg" and d["price"] <= 500 for d in r2["recommended_dishes"])


def test_02_spicy_nonveg_chicken_under_500_then_give_me_the_dishes(server_url):
    token = _signup(server_url, diet="nonveg", allergens=["peanut"], city="Chennai", budget=800)
    r1 = _chat(server_url, token, "spicy non-veg chicken under ₹500")
    cid = r1["conversation_id"]
    assert r1["presentation"] == "dish_recommendations"
    assert len(r1["recommended_dishes"]) > 0

    r2 = _chat(server_url, token, "give me the dishes", conv_id=cid)
    assert r2["presentation"] == "dish_recommendations"
    assert len(r2["recommended_dishes"]) > 0
    assert r2["applied_filters"]["diet"] == "nonveg"
    assert r2["applied_filters"]["max_price"] == 500.0
    for d in r2["recommended_dishes"]:
        assert d["veg_type"] == "nonveg"
        assert "chicken" in d["name"].lower()
        assert d["spice_level"] >= 3
        assert d["price"] <= 500
        assert d["allergen_info_complete"] is not False
        assert "peanut" not in [a.lower() for a in d["allergens"]]


def test_03_south_indian_then_give_me_the_dishes_preserves_cuisine(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=500)
    r1 = _chat(server_url, token, "show South Indian dishes")
    cid = r1["conversation_id"]
    assert r1["presentation"] == "dish_recommendations"
    assert r1["applied_filters"]["cuisine"] == "South Indian"

    r2 = _chat(server_url, token, "give me the dishes", conv_id=cid)
    assert r2["presentation"] == "dish_recommendations"
    assert r2["applied_filters"]["cuisine"] == "South Indian"
    assert len(r2["recommended_dishes"]) > 0


def test_04_dosa_then_show_me_more_dishes_no_duplicates(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=500)
    r1 = _chat(server_url, token, "dosa")
    cid = r1["conversation_id"]
    first_ids = {d["id"] for d in r1["recommended_dishes"]}
    assert len(first_ids) > 0

    r2 = _chat(server_url, token, "show me more dishes", conv_id=cid)
    assert r2["presentation"] == "dish_recommendations"
    second_ids = {d["id"] for d in r2["recommended_dishes"]}
    assert len(second_ids) > 0
    assert all("dosa" in d["name"].lower() for d in r2["recommended_dishes"])
    assert first_ids.isdisjoint(second_ids), f"Duplicate dosa IDs: {first_ids & second_ids}"


def test_05_dosa_then_show_biryani_switches_dish(server_url):
    token = _signup(server_url, diet="nonveg", city="Chennai", budget=500)
    r1 = _chat(server_url, token, "dosa")
    cid = r1["conversation_id"]
    assert len(r1["recommended_dishes"]) > 0

    r2 = _chat(server_url, token, "show biryani", conv_id=cid)
    assert r2["presentation"] == "dish_recommendations"
    assert len(r2["recommended_dishes"]) > 0
    assert all("biryani" in d["name"].lower() for d in r2["recommended_dishes"])


def test_06_dosa_then_show_me_restaurants_switches_presentation(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=500)
    r1 = _chat(server_url, token, "dosa")
    cid = r1["conversation_id"]
    assert r1["presentation"] == "dish_recommendations"

    r2 = _chat(server_url, token, "show me restaurants", conv_id=cid)
    assert r2["presentation"] == "restaurant_recommendations"
    assert len(r2["recommended_restaurants"]) > 0


def test_07_dosa_then_exclude_masala_dosa(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=500)
    r1 = _chat(server_url, token, "dosa")
    cid = r1["conversation_id"]
    assert len(r1["recommended_dishes"]) > 0

    r2 = _chat(server_url, token, "exclude masala dosa", conv_id=cid)
    assert r2["presentation"] in ("dish_recommendations", "clarification")
    for d in r2["recommended_dishes"]:
        assert "masala dosa" not in d["name"].lower()
        assert "dosa" in d["name"].lower()


def test_08_no_active_search_give_me_the_dishes_asks_clarification(server_url):
    token = _signup(server_url, diet="veg", city="Bengaluru", budget=500)
    r = _chat(server_url, token, "give me the dishes")
    assert r["intent"] == "CLARIFICATION"
    assert r["presentation"] == "clarification"
    assert r["recommended_dishes"] == []
    assert "active dish search" in r["reply"].lower() or "which dish" in r["reply"].lower()
