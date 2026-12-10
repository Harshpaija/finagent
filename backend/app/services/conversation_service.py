import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Conversation, Message, User

log = logging.getLogger(__name__)
RECENT_KEEP = 6


def get_owned(db: Session, user_id: str, conversation_id: str) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if not conv or conv.user_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return conv


def title_from_query(query: str) -> str:
    t = " ".join(query.split())
    return (t[:57] + "…") if len(t) > 58 else t


async def build_history(conv: Conversation, messages: list[Message]) -> tuple[list[dict], str | None]:
    """Recent turns verbatim; older turns folded into a rolling LLM summary (bounded context)."""
    hist = [{"role": m.role, "content": m.content} for m in messages]
    if len(hist) <= settings.HISTORY_SUMMARY_THRESHOLD:
        return hist, conv.summary
    older, recent = hist[:-RECENT_KEEP], hist[-RECENT_KEEP:]
    if conv.summary and len(older) - conv.summary_upto < 4:
        return recent, conv.summary
    try:
        from app.llm.provider import get_llm

        transcript = "\n".join(f"{m['role']}: {m['content'][:500]}" for m in older[conv.summary_upto :])
        prior = f"Existing summary:\n{conv.summary}\n\n" if conv.summary else ""
        res = await get_llm().complete(
            [
                {"role": "system", "content": "Summarise this conversation about financial documents in under 150 words. Keep companies, metrics, fiscal years and key figures."},
                {"role": "user", "content": f"{prior}New messages:\n{transcript}"},
            ]
        )
        conv.summary, conv.summary_upto = res.text.strip(), len(older)
    except Exception as e:  # noqa: BLE001
        log.warning("history summarisation failed: %s", e)
    return recent, conv.summary
