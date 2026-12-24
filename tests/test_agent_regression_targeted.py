import re
import requests
from app.agent.genie_agent import _format_allergen_label
from app.models import Dish
from app.services.guardrails import check_allergen_safety


def _eval_token(server_url: str, diet="veg", allergens=None, city="Bengaluru", budget=500) -> str:
    return requests.post(
        f"{server_url}/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
        timeout=5,
    ).json()["token"]


def _chat(server_url: str, token: str, message: str, conv_id: str | None = None) -> dict:
    resp = requests.post(
        f"{server_url}/api/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": message, "conversation_id": conv_id},
        timeout=10,
    )
    assert resp.status_code == 200
    return resp.json()


def _cart(server_url: str, token: str) -> dict:
    return requests.get(
        f"{server_url}/api/cart",
        headers={"Authorization": f"Bearer {token}"},
        timeout=5,
    ).json()


def test_reg_01_order_something_spicy_for_dinner_no_auto_add(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=600)
    res = _chat(server_url, t, "Order something spicy for dinner.")
    assert res["intent"] == "DISH_RECOMMENDATION"
    assert not any(tc["tool"] in ("add_to_cart", "preview_order", "place_order") for tc in res["tool_calls"])
    assert _cart(server_url, t)["item_count"] == 0
    # Verify genuinely spicy dishes (spice >= 3) are ranked descending
    spice_levels = [int(x) for x in re.findall(r"Spice (\d)/5", res["reply"])]
    assert len(spice_levels) >= 1
    assert all(s >= 3 for s in spice_levels)
    assert spice_levels == sorted(spice_levels, reverse=True)


def test_reg_02_suggest_spicy_dishes_does_not_modify_cart(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=600)
    res = _chat(server_url, t, "Suggest spicy dishes.")
    assert res["intent"] == "DISH_RECOMMENDATION"
    assert not any(tc["tool"] in ("add_to_cart", "preview_order", "place_order") for tc in res["tool_calls"])
    assert _cart(server_url, t)["item_count"] == 0


def test_reg_03_selecting_recommended_dish_adds_only_that_dish(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    r1 = _chat(server_url, t, "Order something spicy for dinner.")
    conv_id = r1["conversation_id"]
    assert _cart(server_url, t)["item_count"] == 0

    r2 = _chat(server_url, t, "Add the first dish to my cart.", conv_id=conv_id)
    assert r2["intent"] == "ADD_TO_CART"
    cart = _cart(server_url, t)
    assert cart["item_count"] == 1
    first_line = [ln for ln in r1["reply"].splitlines() if ln.startswith("1.")][0]
    assert cart["items"][0]["dish_name"] in first_line


def test_reg_04_missing_allergen_data_not_represented_as_allergen_free():
    dish_missing = Dish(
        id="D9998",
        restaurant_id="R001",
        name="Unverified Soup",
        veg_type="veg",
        jain_friendly=False,
        spice_level=2,
        allergens=None,
        price=180.0,
        prep_minutes=12,
        rating=4.2,
    )
    ok, _ = check_allergen_safety(dish_missing, ["peanut"])
    assert ok is False

    label_incomplete = _format_allergen_label(
        {"allergens": [], "allergen_info_complete": False}
    )
    assert "incomplete" in label_incomplete.lower()
    assert "not verified allergen-free" in label_incomplete.lower()

    label_verified_none = _format_allergen_label(
        {"allergens": [], "allergen_info_complete": True}
    )
    assert "verified none" in label_verified_none.lower()


def test_reg_05_jain_restaurant_claims_supported_by_dish_fields(server_url):
    t = _eval_token(server_url, diet="jain", city="Mumbai", budget=800)
    res = _chat(server_url, t, "Show Jain-friendly restaurants nearby.")
    assert res["intent"] == "RESTAURANT_DISCOVERY"
    assert "dish level" in res["reply"].lower()
    assert _cart(server_url, t)["item_count"] == 0

    # Verify every returned restaurant actually has >= 1 jain_friendly veg dish
    sr_calls = [tc for tc in res["tool_calls"] if tc["tool"] == "search_restaurants"]
    assert len(sr_calls) == 1
    for rest in sr_calls[0]["result"]["restaurants"]:
        menu = requests.get(
            f"{server_url}/api/restaurants/{rest['id']}/menu",
            params={"only_safe": True},
            headers={"Authorization": f"Bearer {t}"},
            timeout=5,
        ).json()
        assert any(d["jain_friendly"] and d["veg_type"] == "veg" for d in menu["dishes"])


def test_reg_06_order_confirmation_safeguards_intact(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=5000)
    h = {"Authorization": f"Bearer {t}"}
    requests.post(f"{server_url}/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": 7}, timeout=5)
    prev = requests.post(f"{server_url}/api/orders/preview", headers=h, timeout=5).json()
    assert prev["requires_over_2000_ack"] is True

    # Missing ack rejected
    r_no_ack = requests.post(
        f"{server_url}/api/orders/place",
        headers=h,
        json={"confirmation_id": prev["confirmation_id"], "acknowledge_over_2000": False},
        timeout=5,
    )
    assert r_no_ack.status_code == 400

    # With ack succeeds once, reuse fails
    r_ok = requests.post(
        f"{server_url}/api/orders/place",
        headers=h,
        json={"confirmation_id": prev["confirmation_id"], "acknowledge_over_2000": True},
        timeout=5,
    )
    assert r_ok.status_code == 200
    r_reuse = requests.post(
        f"{server_url}/api/orders/place",
        headers=h,
        json={"confirmation_id": prev["confirmation_id"], "acknowledge_over_2000": True},
        timeout=5,
    )
    assert r_reuse.status_code == 400
