import json
import uuid
import requests


def _signup(
    server_url: str,
    *,
    diet: str = "veg",
    ordering_mode: str = "individual",
    city: str = "Bengaluru",
    budget: int = 1000,
) -> str:
    email = f"cp_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Persistence User",
            "password": "Password123!",
            "diet": diet,
            "ordering_mode": ordering_mode,
            "allergens": [],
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


def test_conversation_persistence_restore_cards_and_followup_ordinal(server_url):
    tok = _signup(server_url, diet="veg", ordering_mode="mixed", city="Bengaluru", budget=1500)
    headers = {"Authorization": f"Bearer {tok}"}

    r1 = _chat(server_url, tok, "Show me the menu of Dragon Hub 67")
    cid = r1["conversation_id"]
    assert len(r1["recommended_dishes"]) >= 2
    expected_second = r1["recommended_dishes"][1]

    r2 = _chat(server_url, tok, "Which one is cheaper?", conv_id=cid)
    assert r2["conversation_id"] == cid

    # Simulate browser refresh: fetch conversation list & messages from PostgreSQL
    convs = requests.get(f"{server_url}/api/conversations", headers=headers, timeout=5).json()
    assert len(convs) == 1
    assert convs[0]["id"] == cid

    msgs = requests.get(f"{server_url}/api/conversations/{cid}/messages", headers=headers, timeout=5).json()
    assert len(msgs) == 4  # 2 user + 2 assistant, zero duplicates
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
    assert msgs[1]["presentation"] == "restaurant_menu"
    assert len(msgs[1]["recommended_dishes"]) >= 2
    assert msgs[1]["recommended_dishes"][1]["id"] == expected_second["id"]

    # Reading again does not duplicate messages
    msgs_again = requests.get(f"{server_url}/api/conversations/{cid}/messages", headers=headers, timeout=5).json()
    assert len(msgs_again) == 4

    # Ordering mode remains preserved
    prof = requests.get(f"{server_url}/api/profile", headers=headers, timeout=5).json()
    assert prof["ordering_mode"] == "mixed"

    # Follow-up ordinal selection after restoration resolves the exact second dish
    r3 = _chat(server_url, tok, "Add the second dish to the cart", conv_id=cid)
    assert r3["conversation_id"] == cid
    cart = requests.get(f"{server_url}/api/cart", headers=headers, timeout=5).json()
    assert cart["item_count"] == 1
    assert cart["items"][0]["dish_id"] == expected_second["id"]


def test_sse_stream_persists_conversation_and_messages(server_url):
    tok = _signup(server_url, diet="veg", city="Bengaluru", budget=1000)
    headers = {"Authorization": f"Bearer {tok}"}

    with requests.post(
        f"{server_url}/api/chat/stream",
        headers=headers,
        json={"message": "Show me the menu of Sweet Corner 85"},
        stream=True,
        timeout=20,
    ) as resp:
        assert resp.status_code == 200
        done_payload = None
        for line in resp.iter_lines(decode_unicode=True):
            if line and line.startswith("data:"):
                data = json.loads(line[5:].strip())
                if "reply" in data and "conversation_id" in data:
                    done_payload = data
        assert done_payload is not None
        cid = done_payload["conversation_id"]

    convs = requests.get(f"{server_url}/api/conversations", headers=headers, timeout=5).json()
    assert any(c["id"] == cid for c in convs)
    msgs = requests.get(f"{server_url}/api/conversations/{cid}/messages", headers=headers, timeout=5).json()
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["role"] == "assistant"
    assert len(msgs[1]["recommended_dishes"]) > 0


def test_conversation_ownership_isolation_between_users(server_url):
    tok_a = _signup(server_url, diet="veg", city="Bengaluru")
    tok_b = _signup(server_url, diet="nonveg", city="Bengaluru")

    r_a = _chat(server_url, tok_a, "Show me the menu of Sweet Corner 85")
    cid_a = r_a["conversation_id"]

    # User B cannot list or read User A's conversation
    convs_b = requests.get(
        f"{server_url}/api/conversations",
        headers={"Authorization": f"Bearer {tok_b}"},
        timeout=5,
    ).json()
    assert all(c["id"] != cid_a for c in convs_b)

    r_b_read = requests.get(
        f"{server_url}/api/conversations/{cid_a}/messages",
        headers={"Authorization": f"Bearer {tok_b}"},
        timeout=5,
    )
    assert r_b_read.status_code == 404

    # User B sending cid_a creates their own separate conversation rather than hijacking User A's
    r_b_chat = _chat(server_url, tok_b, "hello", conv_id=cid_a)
    assert r_b_chat["conversation_id"] != cid_a

    # User A's conversation remains untouched with only 2 messages
    msgs_a = requests.get(
        f"{server_url}/api/conversations/{cid_a}/messages",
        headers={"Authorization": f"Bearer {tok_a}"},
        timeout=5,
    ).json()
    assert len(msgs_a) == 2
