import uuid

import requests

from app.agent.langgraph_workflow import _find_restaurant_ids_with_dishes
from app.database import db_session


def _signup(
    server_url: str,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Pune",
    budget: int = 500,
) -> str:
    email = f"csl_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Scoped Lookup User",
            "password": "Password123!",
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "default_budget": budget,
        },
        timeout=5,
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _chat(server_url: str, token: str, message: str, conv_id: str | None = None) -> dict:
    r = requests.post(
        f"{server_url}/api/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": message, "conversation_id": conv_id},
        timeout=20,
    )
    assert r.status_code == 200, r.text
    return r.json()


def _get_cart(server_url: str, token: str) -> dict:
    r = requests.get(
        f"{server_url}/api/cart",
        headers={"Authorization": f"Bearer {token}"},
        timeout=5,
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_pune_paneer_biryani_zero_matches_no_get_menu_scan(server_url):
    token = _signup(server_url, diet="veg", city="Pune", budget=400)
    resp = _chat(server_url, token, "order 10 paneer biryanis for the office")
    tool_calls = resp.get("tool_calls") or []
    get_menu_calls = [tc for tc in tool_calls if tc.get("tool") == "get_menu"]
    add_calls = [tc for tc in tool_calls if tc.get("tool") == "add_to_cart"]

    assert len(get_menu_calls) == 0, f"Expected 0 get_menu calls, got {len(get_menu_calls)}"
    assert len(add_calls) == 0
    assert "paneer biryani" in resp["reply"].lower() or "no matching" in resp["reply"].lower()
    cart = _get_cart(server_url, token)
    assert cart["item_count"] == 0
    assert cart["total"] == 0.0


def test_chennai_fish_scoped_lookup_returns_eligible_open_restaurants(server_url):
    with db_session() as conn:
        matched_rids = _find_restaurant_ids_with_dishes(
            conn,
            "Chennai",
            ["fish"],
            match_all=True,
            diet="nonveg",
        )
        assert len(matched_rids) > 0
        for rid in matched_rids:
            row = conn.execute(
                "SELECT city, is_open FROM restaurants WHERE id = ?",
                (rid,),
            ).fetchone()
            assert row is not None
            assert row["city"].lower() == "chennai"
            assert bool(row["is_open"]) is True
            dish_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM dishes WHERE restaurant_id = ? AND LOWER(name) LIKE '%fish%' AND veg_type = 'nonveg'",
                (rid,),
            ).fetchone()
            assert dish_row["cnt"] > 0

    token = _signup(server_url, diet="nonveg", city="Chennai", budget=800)
    resp = _chat(server_url, token, "show me fish dishes")
    assert len(resp.get("recommended_dishes") or []) > 0
    assert all("fish" in d["name"].lower() for d in resp["recommended_dishes"])
    cart = _get_cart(server_url, token)
    assert cart["item_count"] == 0


def test_bengaluru_mutton_honest_empty_result_without_get_menu_scan(server_url):
    token = _signup(server_url, diet="nonveg", city="Bengaluru", budget=800)
    resp = _chat(server_url, token, "add mutton biryani to my cart")
    tool_calls = resp.get("tool_calls") or []
    get_menu_calls = [tc for tc in tool_calls if tc.get("tool") == "get_menu"]
    assert len(get_menu_calls) == 0, f"Expected 0 get_menu calls, got {len(get_menu_calls)}"
    assert "no matching" in resp["reply"].lower() or "couldn't find" in resp["reply"].lower()
    cart = _get_cart(server_url, token)
    assert cart["item_count"] == 0


def test_scoped_lookup_restaurant_dish_association_integrity(server_url):
    with db_session() as conn:
        matched_rids = _find_restaurant_ids_with_dishes(
            conn,
            "Chennai",
            ["chicken"],
            match_all=True,
        )
        assert len(matched_rids) == len(set(matched_rids))
        assert len(matched_rids) > 0

        token = _signup(server_url, diet="nonveg", city="Chennai", budget=1000)
        resp = _chat(server_url, token, "show me chicken dishes")
        dishes = resp.get("recommended_dishes") or []
        assert len(dishes) > 0
        seen_ids = set()
        for d in dishes:
            assert d["id"] not in seen_ids
            seen_ids.add(d["id"])
            row = conn.execute(
                "SELECT d.restaurant_id, r.name AS restaurant_name, r.city, r.is_open "
                "FROM dishes d JOIN restaurants r ON d.restaurant_id = r.id WHERE d.id = ?",
                (d["id"],),
            ).fetchone()
            assert row is not None
            assert row["restaurant_id"] == d["restaurant_id"]
            assert row["restaurant_name"] == d["restaurant_name"]
            assert row["city"].lower() == "chennai"
            assert bool(row["is_open"]) is True


def test_scoped_lookup_respects_diet_and_allergen_exclusions(server_url):
    with db_session() as conn:
        veg_fish = _find_restaurant_ids_with_dishes(
            conn,
            "Chennai",
            ["fish"],
            match_all=True,
            diet="veg",
        )
        assert veg_fish == []

        nonveg_excl_chicken = _find_restaurant_ids_with_dishes(
            conn,
            "Chennai",
            ["chicken"],
            match_all=True,
            excluded_dishes={"chicken"},
        )
        assert nonveg_excl_chicken == []

    # Allergen-restricted user ordering a dish with that allergen cannot add it to cart
    token_veg = _signup(server_url, diet="veg", allergens=["peanut"], city="Chennai", budget=800)
    resp = _chat(server_url, token_veg, "add fish curry to my cart")
    assert _get_cart(server_url, token_veg)["item_count"] == 0
    assert len([tc for tc in (resp.get("tool_calls") or []) if tc.get("tool") == "add_to_cart"]) == 0


def test_discovery_does_not_mutate_cart(server_url):
    token = _signup(server_url, diet="nonveg", city="Chennai", budget=800)
    r1 = _chat(server_url, token, "find spicy chicken dishes under 500")
    assert len(r1.get("recommended_dishes") or []) > 0
    assert not any(tc.get("tool") in ("add_to_cart", "preview_order", "place_order") for tc in (r1.get("tool_calls") or []))
    assert _get_cart(server_url, token)["item_count"] == 0


def test_high_value_order_requires_over_2000_ack(server_url):
    token = _signup(server_url, diet="nonveg", city="Chennai", budget=5000)
    resp = _chat(server_url, token, "order 10 chicken biryani")
    cid = resp["conversation_id"]
    tool_calls = resp.get("tool_calls") or []
    preview_calls = [tc for tc in tool_calls if tc.get("tool") == "preview_order" and not tc.get("is_error")]
    assert len(preview_calls) == 1
    preview = preview_calls[0]["result"]
    assert preview["total"] > 2000
    assert preview["requires_over_2000_ack"] is True
    assert "2,000" in resp["reply"] or "2000" in resp["reply"]

    # Confirming without explicit >2000 ack must NOT place the order
    resp2 = _chat(server_url, token, "yes", conv_id=cid)
    assert not any(tc.get("tool") == "place_order" and not tc.get("is_error") for tc in (resp2.get("tool_calls") or []))
    assert "2,000" in resp2["reply"] or "2000" in resp2["reply"]

    # Confirming with explicit >2000 acknowledgement succeeds
    resp3 = _chat(server_url, token, "yes, I acknowledge the order is over 2000", conv_id=cid)
    place_calls = [tc for tc in (resp3.get("tool_calls") or []) if tc.get("tool") == "place_order" and not tc.get("is_error")]
    assert len(place_calls) == 1
