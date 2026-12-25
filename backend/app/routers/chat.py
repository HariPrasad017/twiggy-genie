import json
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from app.agent.context_manager import reconstruct_message_presentation
from app.agent.genie_agent import run_agent_turn, stream_agent_turn
from app.database import DBConnection, get_db
from app.models import User
from app.schemas import ChatRequest, ConversationOut
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/api", tags=["Genie AI Agent"])


@router.post("/chat")
def chat(
    req: ChatRequest,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return run_agent_turn(
        conn,
        user,
        req.message,
        conversation_id=req.conversation_id,
        acknowledge_over_2000=req.acknowledge_over_2000,
    )


@router.post("/chat/stream")
async def chat_stream(
    req: ChatRequest,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    return StreamingResponse(
        stream_agent_turn(
            conn,
            user,
            req.message,
            conversation_id=req.conversation_id,
            acknowledge_over_2000=req.acknowledge_over_2000,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    rows = conn.execute(
        "SELECT id, title, created_at, updated_at FROM conversations WHERE user_id = ? ORDER BY updated_at DESC",
        (user.id,),
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/conversations/{conversation_id}/messages")
def get_conversation_messages(
    conversation_id: str,
    user: User = Depends(get_current_user),
    conn: DBConnection = Depends(get_db),
):
    conv = conn.execute(
        "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
        (conversation_id, user.id),
    ).fetchone()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    rows = conn.execute(
        "SELECT id, role, content, tool_calls, created_at FROM messages WHERE conversation_id = ? ORDER BY created_at ASC, id ASC",
        (conversation_id,),
    ).fetchall()
    out = []
    for r in rows:
        tcs = json.loads(r["tool_calls"] or "[]")
        item: dict = {
            "id": r["id"],
            "role": r["role"],
            "content": r["content"],
            "tool_calls": tcs,
            "created_at": r["created_at"],
        }
        if r["role"] == "assistant":
            item.update(reconstruct_message_presentation(r["content"] or "", tcs))
        out.append(item)
    return out
