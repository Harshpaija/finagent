"""Full retrieval pipeline: dense + keyword -> fusion -> metadata filter -> rerank."""
import asyncio

from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.models import Document
from app.rag.hybrid_search import hybrid_search
from app.rag.reranking import rerank


def _retrieve_sync(query: str, user_id: str, document_ids: list[str] | None, top_k: int, top_n: int) -> list[dict]:
    candidates = hybrid_search(query, user_id, document_ids, top_k)
    return rerank(query, candidates, top_n)


async def retrieve(
    query: str,
    user_id: str,
    document_ids: list[str] | None = None,
    top_k: int | None = None,
    top_n: int | None = None,
) -> list[dict]:
    return await asyncio.to_thread(
        _retrieve_sync, query, user_id, document_ids, top_k or settings.RETRIEVAL_TOP_K, top_n or settings.RERANK_TOP_N
    )


def _list_sync(user_id: str) -> list[dict]:
    with SessionLocal() as db:
        rows = db.execute(select(Document).where(Document.user_id == user_id, Document.processing_status == "Ready")).scalars().all()
        return [
            {"id": d.id, "filename": d.filename, "page_count": d.page_count, "metadata": d.doc_metadata or {}} for d in rows
        ]


async def list_user_documents(user_id: str) -> list[dict]:
    return await asyncio.to_thread(_list_sync, user_id)
