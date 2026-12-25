import json
import uuid
import requests

from app.agent.langgraph_workflow import GENIE_GRAPH, _strip_raw_svg
from app.database import db_session
from app.models import new_uuid, utcnow_iso
from app.schemas import EvalTokenRequest
from app.services.auth_service import create_eval_user_and_token


def _signup_and_token(server_url: str, diet: str = "nonveg", allergens=None, city: str = "Bengaluru", budget: int = 500) -> str:
    email = f"pres_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Presentation Tester",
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


def _stream_chat(server_url: str, token: str, message: str, conv_id: str | None = None) -> dict:
    resp = requests.post(
        f"{server_url}/api/chat/stream",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": message, "conversation_id": conv_id},
        stream=True,
        timeout=20,
    )
    assert resp.status_code == 200
    current_event = "message"
    done_payload = None
    for raw_line in resp.iter_lines(decode_unicode=True):
        if raw_line is None:
            continue
        line = raw_line.strip()
        if line.startswith("event:"):
            current_event = line[6:].strip()
        elif line.startswith("data:") and current_event == "done":
            done_payload = json.loads(line[5:].strip())
    assert done_payload is not None, "Expected SSE done event"
    return done_payload


def test_strip_raw_svg_removes_literal_svg_artifacts():
    dirty = "Here are your dishes:\n<svg width='10'><path/></svg>\nsvg\nsvgsvg\n1. **Idli** — ₹80"
    cleaned = _strip_raw_svg(dirty)
    assert "<svg" not in cleaned.lower()
    assert "svgsvg" not in cleaned.lower()
    assert "Idli" in cleaned


def test_structured_presentation_dish_and_restaurant_flows(server_url):
    token = _signup_and_token(server_url, diet="nonveg", allergens=[], city="Bengaluru", budget=500)

    # 1. Peanut-free meals -> dish_recommendations with real dish cards
    d1 = _stream_chat(server_url, token, "Show me peanut-free meals.")
    conv_id = d1["conversation_id"]
    assert d1["presentation"] == "dish_recommendations"
    assert len(d1["recommended_dishes"]) > 0
    assert "peanut" in d1["applied_filters"]["allergens_requested"]
    assert all(dish["allergen_info_complete"] is not False for dish in d1["recommended_dishes"])

    # 2. Show me the dishes, not restaurants -> dish_recommendations (never restaurant_recommendations)
    d2 = _stream_chat(server_url, token, "Show me the dishes, not restaurants.", conv_id=conv_id)
    assert d2["presentation"] == "dish_recommendations"
    assert len(d2["recommended_dishes"]) > 0

    # 3. Give me more recommendations -> excludes previously shown IDs when alternatives exist
    prev_ids = {x["id"] for x in d2["recommended_dishes"]}
    d3 = _stream_chat(server_url, token, "Give me more recommendations.", conv_id=conv_id)
    assert d3["presentation"] == "dish_recommendations"
    if d3["recommended_dishes"]:
        new_ids = {x["id"] for x in d3["recommended_dishes"]}
        assert new_ids != prev_ids

    # 4. Show me restaurants -> restaurant_recommendations with structured restaurants
    d4 = _stream_chat(server_url, token, "Show me restaurants.", conv_id=conv_id)
    assert d4["presentation"] == "restaurant_recommendations"
    assert len(d4["recommended_restaurants"]) > 0

    # 5. Menu of Masala Cafe 68 -> restaurant_menu (or graceful closed message if closed)
    d5 = _stream_chat(server_url, token, "Menu of Masala Cafe 68.", conv_id=conv_id)
    assert "Masala Cafe 68" in d5["reply"]
    if d5["recommended_dishes"]:
        assert d5["presentation"] == "restaurant_menu"
        assert all(dish["restaurant_name"] == "Masala Cafe 68" for dish in d5["recommended_dishes"])


def test_nonveg_meals_under_300_returns_structured_dishes(server_url):
    token = _signup_and_token(server_url, diet="nonveg", allergens=[], city="Bengaluru", budget=600)
    done = _stream_chat(server_url, token, "Non-veg meals under ₹300.")
    assert done["presentation"] == "dish_recommendations"
    assert len(done["recommended_dishes"]) > 0
    for dish in done["recommended_dishes"]:
        assert dish["price"] <= 300
        assert dish["veg_type"] == "nonveg"
