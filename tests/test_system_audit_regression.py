import uuid
from unittest.mock import MagicMock, patch
import requests
from app.agent.genie_agent import DESSERT_DISH_BASES, _dish_base_name, run_agent_turn
from app.agent.intent_classifier import AgentIntent
from app.config import get_settings
from app.database import db_session


def _eval_token(server_url: str, diet: str = "veg", allergens=None, city: str = "Bengaluru", budget: float = 500) -> str:
    r = requests.post(
        f"{server_url}/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
        timeout=5,
    )
    assert r.status_code == 200
    return r.json()["token"]


def _chat(server_url: str, token: str, msg: str, conv_id: str | None = None) -> dict:
    r = requests.post(
        f"{server_url}/api/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": msg, "conversation_id": conv_id},
        timeout=10,
    )
    assert r.status_code == 200
    return r.json()


def _cart(server_url: str, token: str) -> dict:
    return requests.get(f"{server_url}/api/cart", headers={"Authorization": f"Bearer {token}"}, timeout=5).json()


def test_01_sweet_corner_85_menu_exact_isolation(server_url):
    token = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=1000)
    res = _chat(server_url, token, "Show me the menu for Sweet Corner 85")
    assert res["intent"] == AgentIntent.MENU_DISCOVERY.value
    assert "Sweet Corner 85" in res["reply"]
    assert "Chaat Hub 1" not in res["reply"]
    tools = [t["tool"] for t in res["tool_calls"]]
    assert "get_menu" in tools
    assert "search_restaurants" not in tools
    for t in res["tool_calls"]:
        if t["tool"] == "get_menu":
            assert t["arguments"]["restaurant_id"] == "R085"
    assert _cart(server_url, token)["item_count"] == 0


def test_02_unmatched_restaurant_does_not_substitute_other_restaurant(server_url):
    token = _eval_token(server_url, diet="veg", city="Bengaluru", budget=500)
    res = _chat(server_url, token, "Show me the menu for Moonbeam Bistro 999")
    assert "Moonbeam Bistro 999" in res["reply"] or "couldn't find" in res["reply"].lower()
    assert "Chaat Hub" not in res["reply"]
    assert res["recommended_dishes"] == []


def test_03_south_indian_dessert_never_returns_savoury_dishes(server_url):
    token = _eval_token(server_url, diet="veg", city="Bengaluru", budget=500)
    res = _chat(server_url, token, "I want sweet dessert in South Indian style")
    reply_l = res["reply"].lower()
    for forbidden in ("medu vada", "masala dosa", "idli sambar", "rava upma", "lemon rice"):
        assert forbidden not in reply_l
    assert res["recommended_dishes"] == []
    assert "dessert" in reply_l


def test_04_more_desserts_returns_only_actual_desserts(server_url):
    token = _eval_token(server_url, diet="veg", city="Bengaluru", budget=500)
    res = _chat(server_url, token, "Show me more desserts")
    assert res["recommended_dishes"], "Expected actual dessert recommendations"
    for d in res["recommended_dishes"]:
        assert _dish_base_name(d["name"]) in DESSERT_DISH_BASES
    assert _cart(server_url, token)["item_count"] == 0


def test_05_beverage_request_never_returns_solid_food(server_url):
    token = _eval_token(server_url, diet="veg", city="Bengaluru", budget=500)
    res = _chat(server_url, token, "I want a cold beverage")
    assert res["recommended_dishes"] == []
    assert "beverage" in res["reply"].lower() or "drink" in res["reply"].lower()


def test_06_meat_varieties_respects_diet_and_shows_categories(server_url):
    veg_tok = _eval_token(server_url, diet="veg", city="Bengaluru", budget=500)
    veg_res = _chat(server_url, veg_tok, "Meat varieties")
    assert "veg" in veg_res["reply"].lower()
    assert veg_res["recommended_dishes"] == []

    nv_tok = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=800)
    nv_res = _chat(server_url, nv_tok, "Meat varieties")
    assert "chicken" in nv_res["reply"].lower()
    assert "mutton" in nv_res["reply"].lower()
    assert "seafood" in nv_res["reply"].lower()
    assert _cart(server_url, nv_tok)["item_count"] == 0


def test_07_spicy_vegetarian_dinner_under_300_multi_constraints(server_url):
    token = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=1000)
    res = _chat(server_url, token, "Show me spicy vegetarian dinner under ₹300")
    assert res["recommended_dishes"], "Expected spicy vegetarian dishes under 300"
    for d in res["recommended_dishes"]:
        assert d["veg_type"] == "veg"
        assert d["spice_level"] >= 3
        assert d["price"] <= 300
    assert _cart(server_url, token)["item_count"] == 0


def test_08_show_second_one_resolves_details_without_adding(server_url):
    token = _eval_token(server_url, diet="veg", city="Bengaluru", budget=600)
    r1 = _chat(server_url, token, "Chinese")
    assert len(r1["recommended_dishes"]) >= 2
    second_dish = r1["recommended_dishes"][1]

    r2 = _chat(server_url, token, "Show the second one", conv_id=r1["conversation_id"])
    assert r2["intent"] == AgentIntent.CLARIFICATION.value
    assert second_dish["name"] in r2["reply"]
    assert _cart(server_url, token)["item_count"] == 0


def test_09_conversation_a_chinese_veg_under_300_spicy_add_second(server_url):
    token = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=1000)
    r1 = _chat(server_url, token, "Show Chinese restaurants")
    cid = r1["conversation_id"]
    r2 = _chat(server_url, token, "Only vegetarian", conv_id=cid)
    assert all(d["veg_type"] == "veg" for d in r2["recommended_dishes"])
    r3 = _chat(server_url, token, "Under ₹300", conv_id=cid)
    assert all(d["price"] <= 300 for d in r3["recommended_dishes"])
    r4 = _chat(server_url, token, "Show spicy options", conv_id=cid)
    assert all(d["spice_level"] >= 3 for d in r4["recommended_dishes"])
    assert _cart(server_url, token)["item_count"] == 0
    if len(r4["recommended_dishes"]) >= 2:
        expected = r4["recommended_dishes"][1]
        _chat(server_url, token, "Add the second one", conv_id=cid)
        cart = _cart(server_url, token)
        assert cart["item_count"] == 1
        assert cart["items"][0]["dish_id"] == expected["id"]


def test_10_conversation_b_restaurant_scoped_followup(server_url):
    token = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=1000)
    r1 = _chat(server_url, token, "Show me Sweet Corner 85's menu")
    r2 = _chat(server_url, token, "Show desserts", conv_id=r1["conversation_id"])
    assert "Sweet Corner 85" in r2["reply"]
    assert r2["recommended_dishes"] == []


def test_11_conversation_c_preserves_peanut_exclusion_across_cuisine_switch(server_url):
    token = _eval_token(server_url, diet="veg", allergens=[], city="Bengaluru", budget=600)
    r1 = _chat(server_url, token, "Show dishes without peanuts")
    r2 = _chat(server_url, token, "What about Chinese?", conv_id=r1["conversation_id"])
    for d in r2["recommended_dishes"]:
        assert "peanut" not in [a.lower() for a in d.get("allergens", [])]
        assert d.get("allergen_info_complete", True) is True


def test_12_no_duplicate_identical_tool_calls_in_single_turn(server_url):
    token = _eval_token(server_url, diet="veg", city="Bengaluru", budget=500)
    res = _chat(server_url, token, "Chinese")
    seen = set()
    for tc in res["tool_calls"]:
        sig = (tc["tool"], repr(sorted(tc["arguments"].items())))
        assert sig not in seen, f"Duplicate identical tool call detected: {sig}"
        seen.add(sig)


def test_13_groq_provider_success_and_error_fallback(monkeypatch):
    from app.agent.llm_provider import call_llm_with_tools

    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_dummy_key_not_real")
    get_settings.cache_clear()
    try:
        # 1. Mock successful Groq response
        ok_resp = MagicMock()
        ok_resp.raise_for_status.return_value = None
        ok_resp.json.return_value = {
            "choices": [{"message": {"content": "Here are safe options.", "tool_calls": []}}],
            "usage": {"total_tokens": 100},
        }
        with patch("app.agent.llm_provider.requests.post", return_value=ok_resp):
            out = call_llm_with_tools([{"role": "user", "content": "hi"}], [], "sys")
        assert out["provider"] == "groq"
        assert out["content"] == "Here are safe options."

        # 2. Mock Groq failure -> safe fallback without raising
        with patch("app.agent.llm_provider.requests.post", side_effect=requests.Timeout("timed out")):
            out_fb = call_llm_with_tools([{"role": "user", "content": "hi"}], [], "sys")
        assert out_fb["provider"] == "fallback"
        assert "groq_error" in (out_fb.get("fallback_reason") or "")
    finally:
        get_settings.cache_clear()
