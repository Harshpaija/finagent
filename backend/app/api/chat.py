from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import Conversation, Message, User
from app.schemas import ChatRequest, ChatResponse, FeedbackRequest
from app.services.chat_service import chat_events, chat_sse

router = APIRouter(prefix="/chat", tags=["chat"])
SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


@router.post("/stream")
async def stream_post(body: ChatRequest, user: User = Depends(get_current_user)):
    return StreamingResponse(chat_sse(user.id, body.query, body.conversation_id, body.document_ids), media_type="text/event-stream", headers=SSE_HEADERS)


@router.get("/stream")
async def stream_get(
    query: str = Query(..., min_length=1, max_length=4000),
    conversation_id: str | None = None,
    document_ids: str | None = None,
    user: User = Depends(get_current_user),
):
    ids = [d for d in (document_ids or "").split(",") if d] or None
    return StreamingResponse(chat_sse(user.id, query, conversation_id, ids), media_type="text/event-stream", headers=SSE_HEADERS)


@router.post("", response_model=ChatResponse)
async def chat(body: ChatRequest, user: User = Depends(get_current_user)):
    conv_id, answer, citations, done = "", "", [], {}
    async for ev in chat_events(user.id, body.query, body.conversation_id, body.document_ids):
        t = ev["type"]
        if t == "conversation":
            conv_id = ev["conversation_id"]
        elif t == "citations":
            citations = ev["citations"]
        elif t == "error":
            raise HTTPException(502, ev["message"])
        elif t == "done":
            done, answer = ev, ev["answer"]
    return ChatResponse(
        conversation_id=conv_id,
        message_id=done.get("message_id", ""),
        answer=answer,
        citations=citations,
        iterations=done.get("iterations", 1),
        latency_ms=done.get("latency_ms", 0),
    )


@router.post("/feedback")
def feedback(body: FeedbackRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    msg = db.get(Message, body.message_id)
    conv = db.get(Conversation, msg.conversation_id) if msg else None
    if not msg or not conv or conv.user_id != user.id:
        raise HTTPException(404, "Message not found")
    msg.feedback = body.rating
    db.commit()
    return {"ok": True}
