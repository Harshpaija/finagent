from collections import Counter, defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AgentRun, Conversation, Document, Message


def compute_analytics(db: Session, user_id: str) -> dict:
    conv_ids = select(Conversation.id).where(Conversation.user_id == user_id)
    docs = db.scalar(select(func.count()).select_from(Document).where(Document.user_id == user_id)) or 0
    convs = db.scalar(select(func.count()).select_from(Conversation).where(Conversation.user_id == user_id)) or 0
    msgs = db.scalar(select(func.count()).select_from(Message).where(Message.conversation_id.in_(conv_ids))) or 0
    queries = db.scalar(select(func.count()).select_from(Message).where(Message.conversation_id.in_(conv_ids), Message.role == "user")) or 0

    runs = db.scalars(select(AgentRun).where(AgentRun.user_id == user_id)).all()
    by_agent: dict[str, list[float]] = defaultdict(list)
    for r in runs:
        by_agent[r.agent_name].append(r.latency)
    agent_stats = [{"agent": a, "count": len(v), "avg_latency_ms": round(sum(v) / len(v) * 1000, 1)} for a, v in sorted(by_agent.items())]
    # mean end-to-end time per query ≈ total agent time / number of answered queries
    answered = sum(1 for r in runs if r.agent_name == "finalize")
    avg_latency = round(sum(r.latency for r in runs) / answered * 1000, 1) if answered else None

    day_counts: Counter = Counter()
    for (created,) in db.execute(select(Message.created_at).where(Message.conversation_id.in_(conv_ids), Message.role == "user")):
        day_counts[created.date().isoformat()] += 1

    status_counts = dict(Counter(s for (s,) in db.execute(select(Document.processing_status).where(Document.user_id == user_id))))
    return {
        "totals": {"documents": docs, "conversations": convs, "messages": msgs, "queries": queries},
        "avg_latency_ms": avg_latency,
        "agent_stats": agent_stats,
        "daily_queries": [{"date": d, "count": c} for d, c in sorted(day_counts.items())],
        "token_usage": [],  # populated once per-message token accounting is persisted
        "document_status": status_counts,
    }
