import uuid
import requests

from app.agent.context_manager import CONTEXT_MANAGER
from app.agent.intent_classifier import AgentIntent
from app.agent.nlu_parser import parse_user_query
from app.database import db_session
from app.models import new_uuid, utcnow_iso
from app.schemas import EvalTokenRequest
from app.services.auth_service import create_eval_user_and_token
from app.services.guardrails import normalize_allergen


def _signup(server_url: str, diet: str = "nonveg", allergens=None, city: str = "Bengaluru", budget: int = 500) -> str:
    email = f"audit_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Audit Tester",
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


def test_canonical_allergen_normalization_variants():
    for variant in ("peanut", "peanuts", "Peanut", "P nut", "p_nut", "pnut", "groundnut"):
        assert normalize_allergen(variant) == "peanut"


def test_nonveg_diet_consistency_and_negative_biryani_exclusion(server_url):
    token = _signup(server_url, diet="nonveg", allergens=[], city="Bengaluru", budget=500)

    r1 = _chat(server_url, token, "Find spicy nonveg meals under ₹300.")
    conv_id = r1["conversation_id"]
    assert r1["presentation"] == "dish_recommendations"
    assert len(r1["recommended_dishes"]) > 0
    for d in r1["recommended_dishes"]:
        assert d["veg_type"] == "nonveg"
        assert d["price"] <= 300

    # Exclude biryani and follow up
    r2 = _chat(server_url, token, "No biryani.", conv_id=conv_id)
    for d in r2["recommended_dishes"]:
        assert "biryani" not in d["name"].lower()

    r3 = _chat(server_url, token, "Show me something else.", conv_id=conv_id)
    for d in r3["recommended_dishes"]:
        assert "biryani" not in d["name"].lower()


def test_order_tracking_natural_phrasings():
    for phrase in (
        "Track my order.",
        "Track the order.",
        "What is the current status of order?",
        "What is my order status?",
        "Where is my food?",
        "Has my order been delivered?",
        "Check my latest order.",
    ):
        assert parse_user_query(phrase).intent == AgentIntent.ORDER_TRACKING, f"Failed: {phrase}"


def test_negative_exclusion_phrasings():
    for phrase in (
        "No biryani.",
        "Other than biryani.",
        "Don't show biryani again.",
        "Anything except biryani.",
    ):
        p = parse_user_query(phrase, has_prior_search=True)
        assert "biryani" in p.excluded_dishes or "Biryani" in p.excluded_cuisines, f"Failed: {phrase}"


def test_full_menu_intent_and_context_cross_user_isolation(server_url):
    p = parse_user_query("Show me the full menu of Desi Kitchen 74.")
    assert p.is_full_menu is True
    assert p.intent == AgentIntent.MENU_DISCOVERY
    assert p.restaurant_name == "Desi Kitchen 74"

    # Cross-user isolation check on CONTEXT_MANAGER
    with db_session() as conn:
        u1, _ = create_eval_user_and_token(conn, EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru"))
        u2, _ = create_eval_user_and_token(conn, EvalTokenRequest(diet="nonveg", allergens=[], city="Mumbai"))
        conv_id = new_uuid()
        now = utcnow_iso()
        conn.execute(
            "INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (conv_id, u1.id, "U1 Conv", now, now),
        )
        conn.execute(
            "INSERT INTO messages (id, conversation_id, role, content, tool_calls, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (new_uuid(), conv_id, "user", "No biryani. Find Chinese food.", "[]", now),
        )
        conn.commit()

        ctx_u1 = CONTEXT_MANAGER.load(conn, u1.id, conv_id)
        ctx_u2 = CONTEXT_MANAGER.load(conn, u2.id, conv_id)
        assert "biryani" in ctx_u1.excluded_dishes
        assert ctx_u2.excluded_dishes == set()
        assert ctx_u2.last_search_cuisine is None
