import requests


def _eval_token(server_url: str, diet="veg", allergens=None, city="Bengaluru", budget=800) -> str:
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


def test_01_chinese_cuisine_discovery(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    res = _chat(server_url, t, "Chinese")
    assert res["intent"] == "CUISINE_DISCOVERY"
    assert "chinese" in res["reply"].lower()
    assert len(res["recommended_dishes"]) >= 1
    assert _cart(server_url, t)["item_count"] == 0


def test_02_south_indian_dishes_cuisine_discovery(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    res = _chat(server_url, t, "South Indian dishes")
    assert res["intent"] == "CUISINE_DISCOVERY"
    assert "south indian" in res["reply"].lower()
    assert len(res["recommended_dishes"]) >= 1
    assert _cart(server_url, t)["item_count"] == 0


def test_03_meat_categories_food_category_discovery(server_url):
    # Non-veg user sees grounded Bengaluru meat/nonveg category summary (no dish cards);
    # veg user gets safe dietary explanation.
    t_nv = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=800)
    res_nv = _chat(server_url, t_nv, "Meat categories")
    assert res_nv["intent"] == "FOOD_CATEGORY_DISCOVERY"
    assert res_nv["presentation"] == "category_summary"
    assert (res_nv.get("recommended_dishes") or []) == []
    assert "chicken" in res_nv["reply"].lower()
    assert "currently unavailable in bengaluru" in res_nv["reply"].lower()
    assert _cart(server_url, t_nv)["item_count"] == 0

    t_v = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    res_v = _chat(server_url, t_v, "Meat categories")
    assert res_v["intent"] == "FOOD_CATEGORY_DISCOVERY"
    assert "veg" in res_v["reply"].lower()
    assert _cart(server_url, t_v)["item_count"] == 0


def test_04_sambar_dish_search(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    res = _chat(server_url, t, "Sambar")
    assert res["intent"] == "DISH_SEARCH"
    assert "sambar" in res["reply"].lower()
    assert any("sambar" in d["name"].lower() for d in res["recommended_dishes"])
    assert _cart(server_url, t)["item_count"] == 0


def test_05_idli_dish_search(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    res = _chat(server_url, t, "Idli")
    assert res["intent"] == "DISH_SEARCH"
    assert "idli" in res["reply"].lower()
    assert any("idli" in d["name"].lower() for d in res["recommended_dishes"])
    assert _cart(server_url, t)["item_count"] == 0


def test_06_briyani_spelling_normalization(server_url):
    t = _eval_token(server_url, diet="nonveg", city="Hyderabad", budget=800)
    res = _chat(server_url, t, "Briyani")
    assert res["intent"] == "DISH_SEARCH"
    assert "biryani" in res["reply"].lower()
    assert any("biryani" in d["name"].lower() for d in res["recommended_dishes"])
    assert _cart(server_url, t)["item_count"] == 0


def test_07_biryani_actual_dataset_search(server_url):
    t = _eval_token(server_url, diet="nonveg", city="Hyderabad", budget=800)
    res = _chat(server_url, t, "Biryani")
    assert res["intent"] == "DISH_SEARCH"
    assert any("biryani" in d["name"].lower() for d in res["recommended_dishes"])
    assert _cart(server_url, t)["item_count"] == 0


def test_08_dosa_repeated_twice_consistent(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    r1 = _chat(server_url, t, "Dosa")
    r2 = _chat(server_url, t, "Dosa", conv_id=r1["conversation_id"])
    assert r1["intent"] == "DISH_SEARCH"
    assert r2["intent"] == "DISH_SEARCH"
    assert any("dosa" in d["name"].lower() for d in r1["recommended_dishes"])
    assert any("dosa" in d["name"].lower() for d in r2["recommended_dishes"])
    assert _cart(server_url, t)["item_count"] == 0


def test_09_chinese_under_500_cuisine_and_budget(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=1000)
    res = _chat(server_url, t, "Chinese under ₹500")
    assert res["intent"] == "CUISINE_DISCOVERY"
    assert len(res["recommended_dishes"]) >= 1
    assert all(d["price"] <= 500 for d in res["recommended_dishes"])
    assert _cart(server_url, t)["item_count"] == 0


def test_10_spicy_chinese_vegetarian_under_300_multiple_constraints(server_url):
    t = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=1000)
    res = _chat(server_url, t, "Spicy Chinese vegetarian under ₹300")
    assert res["intent"] == "CUISINE_DISCOVERY"
    for d in res["recommended_dishes"]:
        assert d["price"] <= 300
        assert d["spice_level"] >= 3
    assert _cart(server_url, t)["item_count"] == 0


def test_11_no_peanuts_allergen_filtering(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    res = _chat(server_url, t, "No peanuts")
    assert res["intent"] == "ALLERGEN_FILTER_SEARCH"
    for d in res["recommended_dishes"]:
        assert "peanut" not in d["allergens"]
    assert _cart(server_url, t)["item_count"] == 0


def test_12_followup_under_300_preserves_cuisine_context(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=1000)
    r1 = _chat(server_url, t, "Chinese")
    assert r1["intent"] == "CUISINE_DISCOVERY"
    r2 = _chat(server_url, t, "Under ₹300", conv_id=r1["conversation_id"])
    assert r2["intent"] == "PRICE_FILTER_SEARCH"
    assert "chinese" in r2["reply"].lower()
    assert all(d["price"] <= 300 for d in r2["recommended_dishes"])
    assert _cart(server_url, t)["item_count"] == 0


def test_13_followup_tell_me_about_second_one(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    r1 = _chat(server_url, t, "Chinese")
    assert len(r1["recommended_dishes"]) >= 2
    second_dish = r1["recommended_dishes"][1]["name"]
    r2 = _chat(server_url, t, "Tell me about the second one", conv_id=r1["conversation_id"])
    assert r2["intent"] == "CLARIFICATION"
    assert second_dish in r2["reply"]
    assert _cart(server_url, t)["item_count"] == 0


def test_14_followup_add_it_adds_only_referenced_dish(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    r1 = _chat(server_url, t, "Dosa")
    first_dish = r1["recommended_dishes"][0]["name"]
    r2 = _chat(server_url, t, "Add it", conv_id=r1["conversation_id"])
    assert r2["intent"] == "ADD_TO_CART"
    cart = _cart(server_url, t)
    assert cart["item_count"] == 1
    assert cart["items"][0]["dish_name"] == first_dish


def test_15_jk_graceful_clarification(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    res = _chat(server_url, t, "JK")
    assert res["intent"] == "CLARIFICATION"
    assert "no problem" in res["reply"].lower()
    assert _cart(server_url, t)["item_count"] == 0


def test_16_no_results_accurate_explanation(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    res = _chat(server_url, t, "Italian restaurants")
    assert res["intent"] == "CUISINE_DISCOVERY"
    assert "italian" in res["reply"].lower()
    assert "does not include" in res["reply"].lower()
    assert _cart(server_url, t)["item_count"] == 0


def test_17_discovery_zero_unsolicited_cart_mutations(server_url):
    t = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    for msg in ["Chinese", "South Indian dishes", "Sambar", "Idli", "Dosa", "No peanuts"]:
        res = _chat(server_url, t, msg)
        assert not any(tc["tool"] == "add_to_cart" for tc in res["tool_calls"])
    assert _cart(server_url, t)["item_count"] == 0
