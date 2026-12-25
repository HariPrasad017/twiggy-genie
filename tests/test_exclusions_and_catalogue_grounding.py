import uuid
import requests

INDIAN_CUISINES = {"South Indian", "North Indian", "Biryani", "Street Food"}


def _signup(server_url: str, diet: str, allergens: list[str], city: str, budget: int) -> str:
    email = f"excl_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Exclusion Audit User",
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


def test_conversation_a_fish_veg_chicken_exclude_chicken_mutton(server_url):
    token = _signup(server_url, diet="nonveg", allergens=[], city="Bengaluru", budget=500)

    # 1. Fish in Bengaluru (0 open fish dishes in catalogue) -> honest empty result
    r1 = _chat(server_url, token, "show me the fish dishes")
    cid = r1["conversation_id"]
    assert r1["presentation"] == "clarification"
    assert r1["recommended_dishes"] == []

    # 2. Spicy veg under 500 -> must NOT repeat fish error; returns spicy veg <= 500
    r2 = _chat(server_url, token, "I want spicy naan veg dish under 500", conv_id=cid)
    assert r2["presentation"] == "dish_recommendations"
    assert len(r2["recommended_dishes"]) > 0
    for d in r2["recommended_dishes"]:
        assert d["veg_type"] == "veg"
        assert d["spice_level"] >= 3
        assert d["price"] <= 500

    # 3. Fish -> chicken replacement
    r3 = _chat(server_url, token, "Okay then I don't want fish I want chicken", conv_id=cid)
    assert r3["presentation"] == "dish_recommendations"
    assert len(r3["recommended_dishes"]) > 0
    assert all("chicken" in d["name"].lower() and "fish" not in d["name"].lower() for d in r3["recommended_dishes"])

    # 4 & 5. Non-veg other than chicken -> ZERO chicken results
    for phrase in (
        "Okay in non-veg dishes suggest me other than chicken",
        "Suggest me the non-veg dishes other than chicken",
        "Anything except chicken",
        "Without chicken",
    ):
        rx = _chat(server_url, token, phrase, conv_id=cid)
        assert rx["recommended_dishes"], f"Expected non-chicken nonveg options for: {phrase}"
        for d in rx["recommended_dishes"]:
            assert d["veg_type"] == "nonveg"
            assert "chicken" not in d["name"].lower(), f"Chicken leaked for '{phrase}': {d}"

    # 6. Mutton in Bengaluru (0 open mutton dishes) -> honest empty result
    r6 = _chat(server_url, token, "Show me the dish in mutton", conv_id=cid)
    assert r6["presentation"] == "clarification"
    assert r6["recommended_dishes"] == []


def test_conversation_b_indian_exclusion_and_cuisine_switches(server_url):
    token = _signup(server_url, diet="veg", allergens=[], city="Bengaluru", budget=500)

    r1 = _chat(server_url, token, "I want very spicy veg dish")
    cid = r1["conversation_id"]
    assert all(d["veg_type"] == "veg" and d["spice_level"] >= 3 for d in r1["recommended_dishes"])

    r2 = _chat(server_url, token, "I want South Indian dishes", conv_id=cid)
    assert r2["applied_filters"]["cuisine"] == "South Indian"

    r3 = _chat(server_url, token, "I want Chinese dishes", conv_id=cid)
    assert r3["applied_filters"]["cuisine"] == "Chinese"

    for phrase in (
        "I want dishes other than Indian dishes",
        "Can't you understand I don't want Indian dishes I want other than Indian research suggest me anything more spicy",
    ):
        rx = _chat(server_url, token, phrase, conv_id=cid)
        assert rx["presentation"] == "dish_recommendations"
        assert len(rx["recommended_dishes"]) > 0
        # Verify every dish's restaurant cuisine in tool calls is NOT in INDIAN_CUISINES
        rest_cuisines = {}
        for tc in rx.get("tool_calls") or []:
            if tc["tool"] == "get_menu" and not tc["is_error"]:
                rest = tc["result"]["restaurant"]
                rest_cuisines[rest["id"]] = rest["cuisine"]
        for d in rx["recommended_dishes"]:
            assert rest_cuisines.get(d["restaurant_id"]) not in INDIAN_CUISINES, f"Indian dish leaked: {d}"


def test_fish_and_mutton_succeed_in_chennai_and_budget_override(server_url):
    # Profile budget is ₹5000; explicit ₹500 request must override it
    token = _signup(server_url, diet="nonveg", allergens=[], city="Chennai", budget=5000)

    r_fish = _chat(server_url, token, "Show me fish dishes under ₹500")
    assert r_fish["presentation"] == "dish_recommendations"
    assert len(r_fish["recommended_dishes"]) > 0
    assert all("fish" in d["name"].lower() and d["price"] <= 500 for d in r_fish["recommended_dishes"])
    assert r_fish["applied_filters"]["max_price"] == 500.0

    r_mutton = _chat(server_url, token, "Show me mutton dishes under ₹500", conv_id=r_fish["conversation_id"])
    assert r_mutton["presentation"] == "dish_recommendations"
    assert len(r_mutton["recommended_dishes"]) > 0
    assert all("mutton" in d["name"].lower() and d["price"] <= 500 for d in r_mutton["recommended_dishes"])
