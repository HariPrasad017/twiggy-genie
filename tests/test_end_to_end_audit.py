from unittest.mock import MagicMock, patch
import requests

from app.agent.langgraph_workflow import GENIE_GRAPH, _summarize_tool_trace
from app.agent.llm_provider import call_llm_with_tools, clear_groq_cooldown
from app.config import get_settings
from app.database import db_session
from app.models import new_uuid, utcnow_iso
from app.schemas import EvalTokenRequest
from app.services.auth_service import create_eval_user_and_token


def _run_turn(conn, user, conv_id, message):
    return GENIE_GRAPH.invoke(
        {
            "user_id": user.id,
            "conversation_id": conv_id,
            "current_message": message,
            "acknowledge_over_2000": False,
        },
        config={
            "configurable": {
                "thread_id": f"{user.id}:{conv_id}",
                "conn": conn,
                "user": user,
                "read_cache": {},
            },
            "recursion_limit": 25,
        },
    )


def test_peanut_request_shows_applied_filter_sources():
    with db_session() as conn:
        user, _ = create_eval_user_and_token(
            conn,
            EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=988),
        )
        conv_id = new_uuid()
        now = utcnow_iso()
        conn.execute(
            "INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (conv_id, user.id, "Filter Sources Test", now, now),
        )
        conn.commit()

        state = _run_turn(conn, user, conv_id, "Find meals without peanuts")
        reply = state["final_response"]
        assert "Applied filters:" in reply
        assert "peanut (requested)" in reply
        assert "diet: nonveg (saved profile)" in reply
        assert "988" in reply and "saved profile" in reply


def test_menu_retrieval_bounded_and_no_duplicate_menu_calls():
    with db_session() as conn:
        user, _ = create_eval_user_and_token(
            conn,
            EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500),
        )
        conv_id = new_uuid()
        now = utcnow_iso()
        conn.execute(
            "INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (conv_id, user.id, "Menu Bound Test", now, now),
        )
        conn.commit()

        state = _run_turn(conn, user, conv_id, "Suggest spicy dishes")
        menu_calls = [tc for tc in (state.get("tool_calls") or []) if tc["tool"] == "get_menu"]
        rids = [tc["arguments"]["restaurant_id"] for tc in menu_calls]
        assert len(rids) == len(set(rids)), "Duplicate get_menu calls within a single turn"
        assert len(menu_calls) <= 5


def test_deterministic_intents_skip_llm_calls(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_dummy")
    get_settings.cache_clear()
    try:
        with patch("app.agent.langgraph_workflow.call_llm_with_tools") as mock_llm:
            with db_session() as conn:
                user, _ = create_eval_user_and_token(
                    conn,
                    EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=500),
                )
                conv_id = new_uuid()
                now = utcnow_iso()
                conn.execute(
                    "INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                    (conv_id, user.id, "Skip LLM Test", now, now),
                )
                conn.commit()

                for msg in ("hi", "show my cart", "where is my order?", "jk"):
                    _run_turn(conn, user, conv_id, msg)
                assert mock_llm.call_count == 0
    finally:
        get_settings.cache_clear()


def test_summarize_tool_trace_never_returns_bare_done():
    assert _summarize_tool_trace([]) != "Done."
    assert "restaurant" in _summarize_tool_trace(
        [{"tool": "search_restaurants", "is_error": False, "result": {"restaurants": [{"id": "R001"}]}}]
    ).lower()
    assert "cart" in _summarize_tool_trace(
        [{"tool": "add_to_cart", "is_error": False, "result": {"item_count": 1, "total": 250.0}}]
    ).lower()


def test_groq_cooldown_prevents_repeated_429_hammering(monkeypatch):
    clear_groq_cooldown()
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_dummy")
    monkeypatch.setenv("GROQ_MAX_RETRIES", "0")
    get_settings.cache_clear()
    try:
        resp = MagicMock(spec=requests.Response)
        resp.status_code = 429
        resp.headers = {"Retry-After": "9"}
        resp.text = '{"error":{"message":"Rate limit reached on tokens per minute (TPM): Limit 8000, Used 6000, Requested 3000.","code":"rate_limit_exceeded"}}'
        resp.raise_for_status.side_effect = requests.HTTPError("429", response=resp)

        with patch("app.agent.llm_provider.requests.post", return_value=resp) as mock_post:
            out1 = call_llm_with_tools([{"role": "user", "content": "one"}], [], "sys")
            out2 = call_llm_with_tools([{"role": "user", "content": "two"}], [], "sys")

        assert out1["provider"] == "fallback"
        assert out2["provider"] == "fallback"
        assert "rate_limit_cooldown" in (out2.get("fallback_reason") or "")
        assert mock_post.call_count == 1
    finally:
        clear_groq_cooldown()
        get_settings.cache_clear()
