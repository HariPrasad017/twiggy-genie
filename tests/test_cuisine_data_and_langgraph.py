import json
from pathlib import Path
import requests
from langgraph.graph.state import CompiledStateGraph
from app.agent.intent_classifier import AgentIntent
from app.agent.langgraph_workflow import GENIE_GRAPH, build_genie_graph
from app.data.preprocessing import run_preprocessing
from app.data.validation import inspect_dataset
from app.database import db_session, init_db
from app.seed import seed_database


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


# --- PART 1: Cuisine Recognition & Strict Filtering ---

def test_cuisine_western_under_500_no_unrelated_dishes(server_url):
    token = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=1000)
    res = _chat(server_url, token, "I want Western cuisine under Rs.500")
    assert res["recommended_dishes"] == []
    reply_l = res["reply"].lower()
    for bad in ("rasmalai", "fruit custard", "idli sambar", "medu vada"):
        assert bad not in reply_l
    assert "western" in reply_l


def test_cuisine_japanese_dishes_no_unrelated_dishes(server_url):
    token = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=1000)
    res = _chat(server_url, token, "Japanese dishes")
    assert res["recommended_dishes"] == []
    reply_l = res["reply"].lower()
    for bad in ("rasmalai", "gulab jamun", "idli sambar", "medu vada"):
        assert bad not in reply_l
    assert "japanese" in reply_l


def test_cuisine_japanese_followup_preserves_japanese_constraint(server_url):
    token = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=1000)
    r1 = _chat(server_url, token, "Japanese dishes")
    cid = r1["conversation_id"]
    r2 = _chat(server_url, token, "Under ₹500", conv_id=cid)
    assert r2["recommended_dishes"] == []
    assert "japanese" in r2["reply"].lower()
    r3 = _chat(server_url, token, "Only vegetarian", conv_id=cid)
    assert r3["recommended_dishes"] == []
    assert "japanese" in r3["reply"].lower()


def test_cuisine_chinese_under_700_enforces_both(server_url):
    token = _eval_token(server_url, diet="veg", city="Bengaluru", budget=1000)
    res = _chat(server_url, token, "I want Chinese cuisine under Rs.700")
    assert res["recommended_dishes"]
    for d in res["recommended_dishes"]:
        assert d["price"] <= 700
        assert d["veg_type"] == "veg"


def test_cuisine_italian_continental_japanese_desserts_western_veg_and_typos(server_url):
    token = _eval_token(server_url, diet="veg", city="Bengaluru", budget=800)
    for prompt, expected_word in [
        ("Italian food without peanuts", "italian"),
        ("Continental food", "continental"),
        ("Japanese desserts", "japanese"),
        ("Western vegetarian dishes", "western"),
        ("japaneese food", "japanese"),
        ("westren cuisine", "western"),
    ]:
        res = _chat(server_url, token, prompt)
        assert res["recommended_dishes"] == []
        assert expected_word in res["reply"].lower()

    # Misspelled Chinese still resolves to Chinese
    res_ch = _chat(server_url, token, "chineese food")
    assert res_ch["recommended_dishes"]


def test_cuisine_indian_and_western_after_no_peanuts(server_url):
    token = _eval_token(server_url, diet="veg", city="Bengaluru", budget=600)
    r_ind = _chat(server_url, token, "Indian food")
    assert r_ind["recommended_dishes"]

    r1 = _chat(server_url, token, "Show me dishes without peanuts")
    r2 = _chat(server_url, token, "What about Western cuisine?", conv_id=r1["conversation_id"])
    assert r2["recommended_dishes"] == []
    assert "western" in r2["reply"].lower()


# --- PART 2: Dataset Validation & Preprocessing ---

def test_dataset_preprocessing_handles_corruption_and_is_idempotent(tmp_path):
    src = tmp_path / "src"
    out = tmp_path / "out"
    src.mkdir()

    restaurants = [
        {
            "id": " R001 ",
            "name": "  Spice   Garden  ",
            "city": "Bengaluru",
            "cuisine": "south indian",
            "description": "Fresh food",
            "lat": 12.97,
            "lng": 77.59,
            "rating": 4.5,
            "open_hours": "09:00-22:00",
            "is_open": True,
            "price_band": 2,
        },
        {
            "id": "R001",  # duplicate ID
            "name": "Duplicate Rest",
            "city": "Bengaluru",
            "cuisine": "Chinese",
            "description": "Dup",
            "lat": 12.97,
            "lng": 77.59,
            "rating": 4.0,
            "open_hours": "09:00-22:00",
            "is_open": True,
            "price_band": 2,
        },
    ]
    dishes = [
        {"id": "D0001", "restaurant_id": "R001", "name": "  Masala   Dosa ", "veg_type": "Vegetarian", "jain_friendly": False, "spice_level": 2, "allergens": ["Peanuts"], "price": 120, "prep_minutes": 10, "rating": 4.4},
        {"id": "D0002", "restaurant_id": "R999", "name": "Orphan Dish", "veg_type": "veg", "jain_friendly": False, "spice_level": 1, "allergens": [], "price": 100, "prep_minutes": 10, "rating": 4.0},
        {"id": "D0003", "restaurant_id": "R001", "name": "", "veg_type": "veg", "jain_friendly": False, "spice_level": 1, "allergens": [], "price": 100, "prep_minutes": 10, "rating": 4.0},
        {"id": "D0004", "restaurant_id": "R001", "name": "Negative Price", "veg_type": "veg", "jain_friendly": False, "spice_level": 1, "allergens": [], "price": -50, "prep_minutes": 10, "rating": 4.0},
        {"id": "D0005", "restaurant_id": "R001", "name": "Incomplete Allergens", "veg_type": "veg", "jain_friendly": True, "spice_level": 1, "allergens": [], "price": 80, "prep_minutes": None, "rating": 4.2},
    ]
    (src / "restaurants.json").write_text(json.dumps(restaurants), encoding="utf-8")
    (src / "dishes.json").write_text(json.dumps(dishes), encoding="utf-8")
    (src / "intents.json").write_text("[]", encoding="utf-8")
    (src / "restaurants.csv").write_text("id,name,city,cuisine,open_hours\nR001,Spice Garden,Bengaluru,South Indian,09:00-22:00\n", encoding="utf-8")
    (src / "dishes.csv").write_text("id,restaurant_id,name,allergens\nD0001,R001,Masala Dosa,peanut\n", encoding="utf-8")

    res1 = run_preprocessing(source_dir=src, output_dir=out, write_reports=True)
    assert res1["after_counts"]["restaurants"] == 1
    assert res1["after_counts"]["dishes"] == 2
    assert res1["quarantined"]["restaurants"] == 1
    assert res1["quarantined"]["dishes"] == 3

    cleaned_d = json.loads((out / "dishes_cleaned.json").read_text(encoding="utf-8"))
    assert cleaned_d[0]["name"] == "Masala Dosa"
    assert cleaned_d[0]["veg_type"] == "veg"
    assert cleaned_d[0]["allergens"] == ["peanut"]
    assert cleaned_d[1]["allergen_info_complete"] is False

    # Idempotent second run
    res2 = run_preprocessing(source_dir=src, output_dir=out, write_reports=True)
    assert res2["after_counts"] == res1["after_counts"]


def test_real_dataset_quality_and_db_seeding():
    import os

    root = Path(__file__).resolve().parent.parent
    qr = inspect_dataset(root)
    assert qr["files"]["restaurants.json"]["total_records"] == 120
    assert qr["files"]["dishes.json"]["total_records"] == 3000
    assert qr["foreign_keys"]["orphan_dish_count"] == 0
    assert qr["cross_file_consistency"]["restaurant_mismatch_count"] == 0
    assert qr["cross_file_consistency"]["dish_mismatch_count"] == 0

    db_url = os.environ["TEST_DATABASE_URL"]
    init_db(db_url)
    with db_session(db_url) as conn:
        db_name = conn.execute("SELECT current_database() AS db").fetchone()["db"]
        assert db_name == "twiggy_genie_test"
        s1 = seed_database(conn)
        assert s1["restaurants"] == 120
        assert s1["dishes"] == 3000
        s2 = seed_database(conn)
        assert s2["seeded"] == 0


# --- PART 3: Genuine LangGraph StateGraph Tests ---

def test_langgraph_compiled_and_routing_paths(server_url):
    assert isinstance(GENIE_GRAPH, CompiledStateGraph)
    g = build_genie_graph()
    assert isinstance(g, CompiledStateGraph)

    token = _eval_token(server_url, diet="nonveg", city="Bengaluru", budget=800)

    # 1. Restaurant-specific menu routes directly to menu_retrieval without restaurant_search
    r_menu = _chat(server_url, token, "Show me the menu for Sweet Corner 85")
    assert "input_validation" in r_menu["execution_trace"]
    assert "menu_retrieval" in r_menu["execution_trace"]
    assert "restaurant_search" not in r_menu["execution_trace"]

    # 2. Cuisine discovery routes through restaurant_search -> menu_retrieval -> recommendation_filtering -> safety_validation
    r_cui = _chat(server_url, token, "Chinese")
    assert "restaurant_search" in r_cui["execution_trace"]
    assert "recommendation_filtering" in r_cui["execution_trace"]
    assert "safety_validation" in r_cui["execution_trace"]

    # 3. Cart route skips restaurant_search and menu_retrieval
    r_cart = _chat(server_url, token, "Show my cart")
    assert "cart_management" in r_cart["execution_trace"]
    assert "restaurant_search" not in r_cart["execution_trace"]
