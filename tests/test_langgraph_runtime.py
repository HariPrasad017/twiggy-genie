import json
import uuid
import requests
from langchain_core.runnables import RunnableConfig
from app.agent.langgraph_workflow import GENIE_GRAPH
from app.database import db_session
from app.models import new_uuid, utcnow_iso
from app.schemas import EvalTokenRequest
from app.services.auth_service import create_eval_user_and_token


def test_langgraph_compiled_graph_direct_execution():
    """Verify GENIE_GRAPH imports langchain_core.runnables.RunnableConfig and executes cleanly."""
    with db_session() as conn:
        user, _ = create_eval_user_and_token(
            conn,
            EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500),
        )
        conv_id = new_uuid()
        now = utcnow_iso()
        conn.execute(
            "INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (conv_id, user.id, "LangGraph Runtime Test", now, now),
        )
        conn.commit()

        config: RunnableConfig = {
            "configurable": {
                "thread_id": f"{user.id}:{conv_id}",
                "conn": conn,
                "user": user,
                "read_cache": {},
            },
            "recursion_limit": 25,
        }
        final_state = GENIE_GRAPH.invoke(
            {
                "user_id": user.id,
                "conversation_id": conv_id,
                "current_message": "Show me dosa",
                "acknowledge_over_2000": False,
            },
            config=config,
        )
        assert final_state["intent"] == "DISH_SEARCH"
        assert final_state["final_response"]
        assert "dosa" in final_state["final_response"].lower()
        assert isinstance(final_state.get("execution_trace"), list)
        assert len(final_state["execution_trace"]) > 0


def test_chat_stream_endpoint_with_authenticated_user(server_url):
    """Verify /api/chat/stream executes through LangGraph and streams SSE meta/tool_call/token/done."""
    email = f"lg_stream_{uuid.uuid4().hex[:8]}@example.com"
    signup = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Stream Tester",
            "password": "Password123!",
            "diet": "veg",
            "allergens": ["peanut"],
            "city": "Bengaluru",
            "default_budget": 500,
        },
        timeout=5,
    )
    assert signup.status_code == 200
    token = signup.json()["access_token"]

    resp = requests.post(
        f"{server_url}/api/chat/stream",
        headers={"Authorization": f"Bearer {token}"},
        json={"message": "Find Chinese dishes under 500"},
        stream=True,
        timeout=15,
    )
    assert resp.status_code == 200
    assert resp.headers.get("content-type", "").startswith("text/event-stream")

    events: list[tuple[str, dict]] = []
    current_event = "message"
    for raw_line in resp.iter_lines(decode_unicode=True):
        if raw_line is None:
            continue
        line = raw_line.strip()
        if line.startswith("event:"):
            current_event = line[6:].strip()
        elif line.startswith("data:"):
            payload = json.loads(line[5:].strip())
            events.append((current_event, payload))

    event_names = [e[0] for e in events]
    assert "meta" in event_names
    assert "token" in event_names
    assert "done" in event_names
    assert "error" not in event_names
    done_payload = [e[1] for e in events if e[0] == "done"][-1]
    assert done_payload["reply"]
    assert done_payload["conversation_id"]
