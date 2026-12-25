import uuid
import requests

from app.agent.nlu_parser import parse_user_query
from app.agent.intent_classifier import AgentIntent


def _signup(server_url: str, diet: str = "nonveg", allergens=None, city: str = "Bengaluru", budget: int = 1000) -> str:
    email = f"journey_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Journey User",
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


def test_full_end_to_end_customer_journey(server_url):
    token = _signup(server_url, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)

    # 1. Peanut-free non-veg food under ₹300
    r1 = _chat(server_url, token, "Find peanut-free non-veg food under ₹300.")
    conv_id = r1["conversation_id"]
    assert r1["presentation"] == "dish_recommendations"
    assert len(r1["recommended_dishes"]) > 0
    for d in r1["recommended_dishes"]:
        assert d["veg_type"] == "nonveg"
        assert d["price"] <= 300
        assert d["allergen_info_complete"] is not False
    first_dish = r1["recommended_dishes"][0]

    # 2. Details of first dish
    r2 = _chat(server_url, token, "Tell me more about the first dish.", conv_id=conv_id)
    assert first_dish["name"] in r2["reply"]

    # 3. Add two of those to my cart
    r3 = _chat(server_url, token, "Add two of those to my cart.", conv_id=conv_id)
    assert r3["presentation"] == "cart_summary"
    cart = requests.get(f"{server_url}/api/cart", headers={"Authorization": f"Bearer {token}"}, timeout=5).json()
    assert cart["item_count"] == 2
    assert cart["items"][0]["dish_id"] == first_dish["id"]

    # 4. Show me my cart
    r4 = _chat(server_url, token, "Show me my cart.", conv_id=conv_id)
    assert r4["presentation"] == "cart_summary"
    assert first_dish["name"] in r4["reply"]
    assert "2x" in r4["reply"]

    # 5. Remove one -> quantity becomes 1
    r5 = _chat(server_url, token, "Remove one.", conv_id=conv_id)
    assert "Quantity is now **1**" in r5["reply"]
    cart_after = requests.get(f"{server_url}/api/cart", headers={"Authorization": f"Bearer {token}"}, timeout=5).json()
    assert cart_after["item_count"] == 1

    # 6. Preview my order
    r6 = _chat(server_url, token, "Preview my order.", conv_id=conv_id)
    assert r6["presentation"] == "order_preview"
    assert "Confirmation ID:" in r6["reply"]

    # 7. Confirm & place order
    r7 = _chat(server_url, token, "Yes, place my order.", conv_id=conv_id)
    assert r7["presentation"] == "order_tracking"
    assert "Order placed!" in r7["reply"]

    # 8. Track my order
    r8 = _chat(server_url, token, "Track my order.", conv_id=conv_id)
    assert r8["presentation"] == "order_tracking"
    assert "PLACED" in r8["reply"] or "ACCEPTED" in r8["reply"]

    # 9. Cancel my order
    r9 = _chat(server_url, token, "Cancel my order.", conv_id=conv_id)
    assert "CANCELLED" in r9["reply"]


def test_clear_cart_and_explicit_city_override(server_url):
    token = _signup(server_url, diet="veg", allergens=[], city="Bengaluru", budget=500)

    # Explicit city override: user saved in Bengaluru asks for Mumbai restaurants
    r_mumbai = _chat(server_url, token, "Show me restaurants in Mumbai.")
    assert r_mumbai["presentation"] == "restaurant_recommendations"
    assert len(r_mumbai["recommended_restaurants"]) > 0
    assert all(r["city"] == "Mumbai" for r in r_mumbai["recommended_restaurants"])

    # Add an item then clear cart
    conv_id = r_mumbai["conversation_id"]
    _chat(server_url, token, "Add Idli Sambar to my cart.", conv_id=conv_id)
    r_clear = _chat(server_url, token, "Clear my cart.", conv_id=conv_id)
    assert "empty" in r_clear["reply"].lower()
    cart = requests.get(f"{server_url}/api/cart", headers={"Authorization": f"Bearer {token}"}, timeout=5).json()
    assert cart["item_count"] == 0


def test_hinglish_and_tamil_food_ordering_phrases():
    p1 = parse_user_query("Enakku dosa venum.")
    assert p1.intent == AgentIntent.DISH_SEARCH
    assert "dosa" in (p1.dish_name or "")

    p2 = parse_user_query("Oru chicken biryani add pannunga.")
    assert p2.intent == AgentIntent.ADD_TO_CART
    assert p2.quantity == 1

    p3 = parse_user_query("Peanut illama food kaamikka.")
    assert p3.intent == AgentIntent.ALLERGEN_FILTER_SEARCH
    assert "peanut" in p3.excluded_allergens

    p4 = parse_user_query("Spicy ah irukanum.")
    assert p4.intent == AgentIntent.SPICE_FILTER_SEARCH
    assert p4.spice_preference == "spicy"

    p5 = parse_user_query("₹300 kulla non veg meals venum.")
    assert p5.diet == "nonveg"
    assert p5.max_price == 300.0
