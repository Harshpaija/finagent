"""Hybrid retrieval: dense (Qdrant) + keyword (BM25) with weighted score fusion."""
import re

from rank_bm25 import BM25Okapi
from sqlalchemy import select

from app.core.config import settings
from app.database.session import SessionLocal
from app.models import Document, DocumentChunk
from app.rag import qdrant_store
from app.rag.embeddings import get_embedder

_TOKEN_RE = re.compile(r"[a-z0-9$%.]+")
STOPWORDS = {"the", "a", "an", "of", "in", "and", "to", "is", "was", "for", "on", "what", "how", "did", "by", "at", "as", "its", "it"}


def tokenize(text: str) -> list[str]:
    return [t.strip(".") for t in _TOKEN_RE.findall(text.lower()) if t.strip(".") and t not in STOPWORDS]


def minmax(scores: dict[str, float]) -> dict[str, float]:
    if not scores:
        return {}
    lo, hi = min(scores.values()), max(scores.values())
    if hi - lo < 1e-12:
        return {k: 1.0 if hi > 0 else 0.0 for k in scores}
    return {k: (v - lo) / (hi - lo) for k, v in scores.items()}


def fuse(dense: dict[str, float], keyword: dict[str, float], alpha: float | None = None, beta: float | None = None) -> dict[str, float]:
    """final = alpha * norm(dense) + beta * norm(keyword)."""
    alpha = settings.HYBRID_ALPHA if alpha is None else alpha
    beta = settings.HYBRID_BETA if beta is None else beta
    d, k = minmax(dense), minmax(keyword)
    return {cid: alpha * d.get(cid, 0.0) + beta * k.get(cid, 0.0) for cid in set(d) | set(k)}


def bm25_search(query: str, user_id: str, document_ids: list[str] | None, limit: int) -> list[dict]:
    with SessionLocal() as db:
        stmt = (
            select(DocumentChunk, Document.filename)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(DocumentChunk.user_id == user_id, Document.processing_status == "Ready")
        )
        if document_ids:
            stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))
        rows = db.execute(stmt).all()
    if not rows:
        return []
    corpus = [tokenize(c.content) for c, _ in rows]
    q = tokenize(query)
    if not q:
        return []
    scores = BM25Okapi(corpus).get_scores(q)
    ranked = sorted(range(len(rows)), key=lambda i: scores[i], reverse=True)[:limit]
    out = []
    for i in ranked:
        if scores[i] <= 0:
            continue
        c, fname = rows[i]
        out.append(
            {
                "chunk_id": c.id,
                "document_id": c.document_id,
                "document_name": fname,
                "page": c.page_number,
                "section": c.section,
                "content": c.content,
                "keyword_score": float(scores[i]),
            }
        )
    return out


def hybrid_search(query: str, user_id: str, document_ids: list[str] | None, top_k: int) -> list[dict]:
    vec = get_embedder().embed_query(query)
    try:
        dense_hits = qdrant_store.search(vec, user_id, document_ids, top_k)
    except Exception:  # Qdrant outage: degrade to keyword-only rather than failing the request
        dense_hits = []
    kw_hits = bm25_search(query, user_id, document_ids, top_k)

    by_id: dict[str, dict] = {}
    dense_scores, kw_scores = {}, {}
    for h in dense_hits:
        by_id[h["chunk_id"]] = {**h}
        dense_scores[h["chunk_id"]] = h["dense_score"]
    for h in kw_hits:
        by_id.setdefault(h["chunk_id"], {**h})
        kw_scores[h["chunk_id"]] = h["keyword_score"]
    fused = fuse(dense_scores, kw_scores)
    results = []
    for cid, score in sorted(fused.items(), key=lambda x: x[1], reverse=True)[:top_k]:
        item = by_id[cid]
        results.append(
            {
                "chunk_id": cid,
                "document_id": item["document_id"],
                "document": item.get("document_name", ""),
                "page": item.get("page", 1),
                "section": item.get("section"),
                "content": item["content"],
                "score": score,
                "dense_score": dense_scores.get(cid, 0.0),
                "keyword_score": kw_scores.get(cid, 0.0),
            }
        )
    return results
