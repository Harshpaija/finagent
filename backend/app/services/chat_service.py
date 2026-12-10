"""Chat orchestration: persists messages/agent runs around the LangGraph stream and emits SSE frames."""
import json
import logging
import time
from typing import AsyncIterator

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models import AgentRun, Conversation, Document, Message
from app.services.conversation_service import build_history, title_from_query

log = logging.getLogger(__name__)


def sse(event: dict) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"


async def chat_events(user_id: str, query: str, conversation_id: str | None, document_ids: list[str] | None) -> AsyncIterator[dict]:
    """Yields event dicts (conversation, agent_status, token, citations, ..., done|error)."""
    from app.agents.graph import stream_chat  # local import keeps API import light

    answer_parts: list[str] = []
    citations: list[dict] = []
    running: dict[str, float] = {}
    final_answer = ""
    conv_id = ""
    try:
        with SessionLocal() as db:
            if conversation_id:
                conv = db.get(Conversation, conversation_id)
                if not conv or conv.user_id != user_id:
                    yield {"type": "error", "message": "Conversation not found"}
                    return
            else:
                conv = Conversation(user_id=user_id, title=title_from_query(query))
                db.add(conv)
                db.commit()
            if conv.title == "New conversation":
                conv.title = title_from_query(query)
            conv_id = conv.id
            prior = list(conv.messages)
            history, summary = await build_history(conv, prior)
            if document_ids:  # only the caller's own documents may be searched
                owned = set(db.scalars(select(Document.id).where(Document.user_id == user_id, Document.id.in_(document_ids))))
                document_ids = [d for d in document_ids if d in owned]
            db.add(Message(conversation_id=conv_id, role="user", content=query))
            db.commit()

        yield {"type": "conversation", "conversation_id": conv_id}

        async for ev in stream_chat(
            user_id=user_id,
            conversation_id=conv_id,
            query=query,
            document_ids=document_ids,
            history=history,
            history_summary=summary,
        ):
            t = ev.get("type")
            if t == "token":
                answer_parts.append(ev["content"])
            elif t == "citations":
                citations = ev["citations"]
            elif t == "agent_status":
                agent = ev["agent"]
                if ev["status"] == "running":
                    running[agent] = time.perf_counter()
                elif ev["status"] in ("completed", "failed"):
                    started = running.pop(agent, None)
                    with SessionLocal() as db:
                        db.add(
                            AgentRun(
                                conversation_id=conv_id,
                                user_id=user_id,
                                agent_name=agent,
                                status=ev["status"],
                                input=query[:2000],
                                output=ev.get("detail", "")[:2000],
                                latency=(time.perf_counter() - started) if started else (ev.get("latency_ms", 0) / 1000),
                            )
                        )
                        db.commit()
            elif t == "done":
                final_answer = ev.get("answer") or "".join(answer_parts)
                with SessionLocal() as db:
                    msg = Message(conversation_id=conv_id, role="assistant", content=final_answer, citations=citations)
                    db.add(msg)
                    c = db.get(Conversation, conv_id)
                    if c is not None and summary is not None:
                        c.summary = summary
                    db.commit()
                    ev = {**ev, "message_id": msg.id, "conversation_id": conv_id}
            yield ev
    except Exception as e:  # noqa: BLE001
        log.exception("chat failed")
        yield {"type": "error", "message": f"Chat failed: {type(e).__name__}"}


async def chat_sse(user_id: str, query: str, conversation_id: str | None, document_ids: list[str] | None) -> AsyncIterator[str]:
    async for ev in chat_events(user_id, query, conversation_id, document_ids):
        yield sse(ev)
    yield "data: [DONE]\n\n"
