import logging
from unittest.mock import MagicMock, patch
import pytest
import requests

from app.agent.langgraph_workflow import (
    GENIE_GRAPH,
    _compact_tool_result_for_llm,
    _openai_tools_schema,
)
from app.agent.llm_provider import (
    GROQ_CHAT_COMPLETIONS_URL,
    _parse_groq_retry_after,
    _request_exceeds_tpm_limit,
    call_llm_with_tools,
    clear_groq_cooldown,
)
from app.config import get_settings
from app.database import db_session
from app.models import new_uuid, utcnow_iso
from app.schemas import EvalTokenRequest
from app.services.auth_service import create_eval_user_and_token


def _mock_http_error(status_code: int, body: str, headers: dict[str, str] | None = None) -> requests.Response:
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.text = body
    resp.headers = headers or {}
    err = requests.HTTPError(f"{status_code} Error", response=resp)
    resp.raise_for_status.side_effect = err
    return resp


def _mock_ok_response(content: str = "Here are safe options.", tool_calls: list | None = None) -> requests.Response:
    resp = MagicMock(spec=requests.Response)
    resp.raise_for_status.return_value = None
    resp.json.return_value = {
        "choices": [{"message": {"content": content, "tool_calls": tool_calls or []}}],
        "usage": {"total_tokens": 120},
    }
    return resp


@pytest.mark.parametrize(
    ("status_code", "body", "expected_category"),
    [
        (401, '{"error":{"message":"Invalid API Key","type":"invalid_request_error","code":"invalid_api_key"}}', "authentication_error"),
        (403, '{"error":{"message":"Permission denied for org","type":"permission_error"}}', "permission_error"),
        (404, '{"error":{"message":"The model `llama-3.3-70b-versatile` does not exist or you do not have access to it.","code":"model_not_found"}}', "invalid_model"),
        (429, '{"error":{"message":"Rate limit reached for model `openai/gpt-oss-120b` on tokens per minute (TPM): Limit 8000, Used 5000, Requested 4200. Please try again in 1.2s.","code":"rate_limit_exceeded"}}', "rate_limit"),
        (429, '{"error":{"message":"You exceeded your current quota, please check your plan and billing details.","code":"insufficient_quota"}}', "quota_exceeded"),
        (400, '{"error":{"message":"Invalid schema for function parameters","type":"invalid_request_error"}}', "malformed_request"),
    ],
)
def test_groq_http_error_classification_and_safe_logging(monkeypatch, caplog, status_code, body, expected_category):
    clear_groq_cooldown()
    dummy_secret = "gsk_super_secret_test_token_123456"
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", dummy_secret)
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_MAX_RETRIES", "0")
    get_settings.cache_clear()
    try:
        mock_resp = _mock_http_error(status_code, body)
        with caplog.at_level(logging.WARNING, logger="app.agent.llm_provider"):
            with patch("app.agent.llm_provider.requests.post", return_value=mock_resp):
                out = call_llm_with_tools([{"role": "user", "content": "Find dosa"}], [], "sys")

        assert out["provider"] == "fallback"
        assert out["fallback_reason"] == f"groq_http_error:{expected_category}:{status_code}"

        log_text = caplog.text
        assert expected_category in log_text
        assert f"status={status_code}" in log_text
        assert f"endpoint={GROQ_CHAT_COMPLETIONS_URL}" in log_text
        assert "model=openai/gpt-oss-120b" in log_text
        assert dummy_secret not in log_text
        assert "Authorization" not in log_text
    finally:
        get_settings.cache_clear()


def test_groq_error_logging_redacts_api_key_if_echoed_in_body(monkeypatch, caplog):
    clear_groq_cooldown()
    dummy_secret = "gsk_echoed_secret_987654321"
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", dummy_secret)
    get_settings.cache_clear()
    try:
        echoed_body = f'{{"error":{{"message":"Bad key Bearer {dummy_secret} ({dummy_secret})"}}}}'
        mock_resp = _mock_http_error(401, echoed_body)
        with caplog.at_level(logging.WARNING, logger="app.agent.llm_provider"):
            with patch("app.agent.llm_provider.requests.post", return_value=mock_resp):
                out = call_llm_with_tools([{"role": "user", "content": "hi"}], [], "sys")

        assert out["provider"] == "fallback"
        assert dummy_secret not in caplog.text
        assert "[REDACTED]" in caplog.text
    finally:
        get_settings.cache_clear()


def test_retry_after_and_tpm_limit_parsing():
    r_hdr = _mock_http_error(429, "{}", headers={"Retry-After": "2.5"})
    assert _parse_groq_retry_after(r_hdr, "{}") == 2.5
    assert _parse_groq_retry_after(None, "Please try again in 450ms.") == 0.45
    assert _parse_groq_retry_after(None, "Please try again in 3.2s.") == 3.2
    assert _request_exceeds_tpm_limit("Limit 8000, Used 0, Requested 9200") is True
    assert _request_exceeds_tpm_limit("Limit 8000, Used 4500, Requested 4000") is False


def test_transient_429_retries_bounded_and_succeeds(monkeypatch):
    clear_groq_cooldown()
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_dummy_key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_MAX_RETRIES", "2")
    monkeypatch.setenv("GROQ_MAX_COMPLETION_TOKENS", "450")
    get_settings.cache_clear()
    try:
        tpm_429 = _mock_http_error(
            429,
            '{"error":{"message":"Rate limit reached on tokens per minute (TPM): Limit 8000, Used 5000, Requested 3500. Please try again in 0.2s.","code":"rate_limit_exceeded"}}',
        )
        ok = _mock_ok_response("Dosa options ready.")
        with patch("app.agent.llm_provider.time.sleep") as mock_sleep:
            with patch("app.agent.llm_provider.requests.post", side_effect=[tpm_429, ok]) as mock_post:
                out = call_llm_with_tools([{"role": "user", "content": "Show dosa"}], [], "sys")

        assert out["provider"] == "groq"
        assert out["content"] == "Dosa options ready."
        assert mock_post.call_count == 2
        assert mock_sleep.call_count == 1
        sent_json = mock_post.call_args.kwargs["json"]
        assert sent_json["max_completion_tokens"] == 450
    finally:
        get_settings.cache_clear()


def test_request_exceeding_tpm_budget_does_not_retry_and_no_duplicate_tool_calls(monkeypatch):
    clear_groq_cooldown()
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_dummy_key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_MAX_RETRIES", "2")
    get_settings.cache_clear()
    try:
        oversized_429 = _mock_http_error(
            429,
            '{"error":{"message":"Rate limit reached on tokens per minute (TPM): Limit 8000, Used 0, Requested 8500.","code":"rate_limit_exceeded"}}',
        )
        with patch("app.agent.llm_provider.time.sleep") as mock_sleep:
            with patch("app.agent.llm_provider.requests.post", return_value=oversized_429) as mock_post:
                out = call_llm_with_tools([{"role": "user", "content": "hi"}], [], "sys")

        assert out["provider"] == "fallback"
        assert out["fallback_reason"] == "groq_http_error:rate_limit:429"
        assert mock_post.call_count == 1
        assert mock_sleep.call_count == 0
    finally:
        get_settings.cache_clear()


def test_history_truncation_and_compact_tool_outputs(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fallback")
    get_settings.cache_clear()
    try:
        with db_session() as conn:
            user, _ = create_eval_user_and_token(
                conn, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=500)
            )
            conv_id = new_uuid()
            now = utcnow_iso()
            conn.execute(
                "INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (conv_id, user.id, "History Truncation", now, now),
            )
            for idx in range(10):
                role = "user" if idx % 2 == 0 else "assistant"
                content = f"msg-{idx} " + ("x" * 600 if role == "assistant" else "short")
                conn.execute(
                    "INSERT INTO messages (id, conversation_id, role, content, tool_calls, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (new_uuid(), conv_id, role, content, "[]", f"2026-12-24T10:00:{idx:02d}+00:00"),
                )
            conn.commit()

            state = GENIE_GRAPH.invoke(
                {
                    "user_id": user.id,
                    "conversation_id": conv_id,
                    "current_message": "Show me dosa",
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
            hist = state["conversation_history"]
            assert len(hist) <= 6
            for msg in hist:
                if msg["role"] == "assistant":
                    assert len(msg["content"]) <= 403

        compact_menu = _compact_tool_result_for_llm(
            "get_menu",
            {
                "restaurant": {"id": "R001", "name": "Test", "cuisine": "South Indian", "description": "long" * 100},
                "dishes": [{"id": f"D{i}", "name": f"Dish {i}", "price": 100, "veg_type": "veg", "jain_friendly": True, "spice_level": 2, "safety_ok": True} for i in range(25)],
            },
        )
        assert len(compact_menu["safe_dishes"]) == 10
        assert "description" not in compact_menu["restaurant"]
        assert len(_openai_tools_schema({"search_restaurants", "get_menu"})) == 2
    finally:
        get_settings.cache_clear()
