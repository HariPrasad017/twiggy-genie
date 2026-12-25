import uuid
import requests

from app.agent.intent_classifier import AgentIntent
from app.agent.nlu_parser import parse_user_query


def _signup(server_url: str, diet: str, allergens: list[str], city: str, budget: int) -> str:
    email = f"ic_reg_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "IC Regression User",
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


def test_exact_chennai_nonveg_customer_failure_fixed(server_url):
    """Exact Section 1 reproduction: Chennai, nonveg, peanut allergy, ₹500 budget."""
    token = _signup(server_url, diet="nonveg", allergens=["peanut"], city="Chennai", budget=500)

    # Turn 1
    r1 = _chat(server_url, token, "Suggest me non-vegetarian meals under 500.")
    conv_id = r1["conversation_id"]
    assert r1["presentation"] == "dish_recommendations"
    assert r1["applied_filters"]["city"] == "Chennai"
    assert r1["applied_filters"]["diet"] == "nonveg"
    assert r1["applied_filters"]["max_price"] == 500.0
    assert "peanut" in r1["applied_filters"]["allergens_excluded"]
    assert len(r1["recommended_dishes"]) > 0
    for d in r1["recommended_dishes"]:
        assert d["veg_type"] == "nonveg"
        assert d["price"] <= 500
        assert d["allergen_info_complete"] is not False
        assert "peanut" not in [a.lower() for a in d["allergens"]]

    # Turn 2: "I just want the meals, not the restaurant detail."
    r2 = _chat(server_url, token, "I just want the meals, not the restaurant detail.", conv_id=conv_id)
    assert r2["presentation"] == "dish_recommendations"
    assert r2["applied_filters"]["city"] == "Chennai"
    assert r2["applied_filters"]["diet"] == "nonveg"
    assert r2["applied_filters"]["max_price"] == 500.0
    assert len(r2["recommended_dishes"]) > 0
    for d in r2["recommended_dishes"]:
        assert d["veg_type"] == "nonveg", f"Unexpected veg dish leaked into nonveg follow-up: {d}"
        assert d["price"] <= 500
        assert d["allergen_info_complete"] is not False

    # Turn 3: meta-question must NOT switch diet to veg
    r3 = _chat(
        server_url,
        token,
        "Before I asked for naan with dairy meals, why are you suggesting me veg?",
        conv_id=conv_id,
    )
    assert r3["intent"] == "CLARIFICATION"
    assert r3["recommended_dishes"] == []
    assert "Chennai" in r3["reply"]
    assert "nonveg" in r3["reply"]
    assert "500" in r3["reply"]
    assert "peanut" in r3["reply"]

    # Turn 4: "Nonveg."
    r4 = _chat(server_url, token, "Nonveg.", conv_id=conv_id)
    assert r4["presentation"] == "dish_recommendations"
    assert r4["applied_filters"]["city"] == "Chennai"
    assert r4["applied_filters"]["diet"] == "nonveg"
    assert r4["applied_filters"]["max_price"] == 500.0
    assert len(r4["recommended_dishes"]) > 0
    for d in r4["recommended_dishes"]:
        assert d["veg_type"] == "nonveg"
        assert d["price"] <= 500


def test_spicy_chicken_exclude_biryani_second_open_add_cart(server_url):
    token = _signup(server_url, diet="nonveg", allergens=["peanut"], city="Chennai", budget=500)

    r1 = _chat(server_url, token, "Find spicy chicken under ₹500.")
    conv_id = r1["conversation_id"]
    assert r1["presentation"] == "dish_recommendations"
    assert len(r1["recommended_dishes"]) >= 2
    for d in r1["recommended_dishes"]:
        assert d["veg_type"] == "nonveg"
        assert d["price"] <= 500
        assert d["spice_level"] >= 3

    r2 = _chat(server_url, token, "Exclude biryani.", conv_id=conv_id)
    assert r2["presentation"] == "dish_recommendations"
    assert len(r2["recommended_dishes"]) >= 2
    for d in r2["recommended_dishes"]:
        assert "biryani" not in d["name"].lower()
        assert d["price"] <= 500
    second = r2["recommended_dishes"][1]

    r3 = _chat(server_url, token, "Show the second one.", conv_id=conv_id)
    assert second["name"] in r3["reply"]
    assert second["restaurant_name"] in r3["reply"]

    r4 = _chat(server_url, token, "Is that restaurant open?", conv_id=conv_id)
    assert "open" in r4["reply"].lower()

    r5 = _chat(server_url, token, "Add that dish.", conv_id=conv_id)
    assert r5["presentation"] == "cart_summary"
    cart = requests.get(f"{server_url}/api/cart", headers={"Authorization": f"Bearer {token}"}, timeout=5).json()
    assert cart["item_count"] == 1
    assert cart["items"][0]["dish_id"] == second["id"]

    r6 = _chat(server_url, token, "Show my cart.", conv_id=conv_id)
    assert r6["presentation"] == "cart_summary"
    assert second["name"] in r6["reply"]


def test_typos_and_restaurant_dish_association(server_url):
    p_typo = parse_user_query("Suggest nonvegetarian males under 500")
    assert p_typo.diet == "nonveg"
    assert p_typo.max_price == 500.0

    token = _signup(server_url, diet="nonveg", allergens=[], city="Chennai", budget=500)
    r = _chat(server_url, token, "Suggest nonvegetarian males under 500")
    assert r["presentation"] == "dish_recommendations"
    assert len(r["recommended_dishes"]) > 0
    menu_map = {}
    for tc in r.get("tool_calls") or []:
        if tc["tool"] == "get_menu" and not tc["is_error"]:
            rest = tc["result"]["restaurant"]
            for d in tc["result"]["dishes"]:
                menu_map[d["id"]] = (rest["id"], rest["name"])
    for card in r["recommended_dishes"]:
        assert card["id"] in menu_map
        assert menu_map[card["id"]] == (card["restaurant_id"], card["restaurant_name"])
