"""Qdrant access with user-level metadata filtering."""
import threading
import uuid

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.core.config import settings
from app.utils.retry import sync_retry

_client: QdrantClient | None = None
_lock = threading.Lock()
_ready = False


def get_client() -> QdrantClient:
    global _client
    with _lock:
        if _client is None:
            if settings.QDRANT_URL == ":memory:":
                _client = QdrantClient(":memory:")
            else:
                _client = QdrantClient(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY, timeout=30)
        return _client


def set_client(client: QdrantClient | None) -> None:
    global _client, _ready
    _client, _ready = client, False


def point_id(chunk_id: str) -> str:
    return str(uuid.UUID(chunk_id))


@sync_retry(attempts=3)
def ensure_collection(dim: int | None = None) -> None:
    global _ready
    if _ready:
        return
    c = get_client()
    name = settings.QDRANT_COLLECTION
    existing = {col.name for col in c.get_collections().collections}
    if name not in existing:
        c.create_collection(name, vectors_config=qm.VectorParams(size=dim or settings.EMBEDDING_DIM, distance=qm.Distance.COSINE))
    for field in ("user_id", "document_id"):
        try:
            c.create_payload_index(name, field, qm.PayloadSchemaType.KEYWORD)
        except Exception:
            pass
    _ready = True


def _filter(user_id: str, document_ids: list[str] | None) -> qm.Filter:
    must = [qm.FieldCondition(key="user_id", match=qm.MatchValue(value=user_id))]
    if document_ids:
        must.append(qm.FieldCondition(key="document_id", match=qm.MatchAny(any=document_ids)))
    return qm.Filter(must=must)


@sync_retry(attempts=3)
def upsert_chunks(chunks: list[dict], vectors: list[list[float]]) -> None:
    ensure_collection(len(vectors[0]) if vectors else None)
    points = [
        qm.PointStruct(
            id=point_id(c["id"]),
            vector=v,
            payload={
                "chunk_id": c["id"],
                "document_id": c["document_id"],
                "user_id": c["user_id"],
                "document_name": c["document_name"],
                "page": c["page_number"],
                "section": c.get("section"),
                "chunk_index": c["chunk_index"],
                "content": c["content"],
            },
        )
        for c, v in zip(chunks, vectors)
    ]
    c = get_client()
    for i in range(0, len(points), 128):
        c.upsert(settings.QDRANT_COLLECTION, points=points[i : i + 128])


@sync_retry(attempts=3)
def search(vector: list[float], user_id: str, document_ids: list[str] | None, limit: int) -> list[dict]:
    ensure_collection(len(vector))
    c = get_client()
    flt = _filter(user_id, document_ids)
    if hasattr(c, "query_points"):
        hits = c.query_points(settings.QDRANT_COLLECTION, query=vector, query_filter=flt, limit=limit, with_payload=True).points
    else:  # older client
        hits = c.search(settings.QDRANT_COLLECTION, query_vector=vector, query_filter=flt, limit=limit, with_payload=True)
    return [{**h.payload, "dense_score": float(h.score)} for h in hits]


@sync_retry(attempts=3)
def delete_document(document_id: str) -> None:
    ensure_collection()
    get_client().delete(
        settings.QDRANT_COLLECTION,
        points_selector=qm.FilterSelector(filter=qm.Filter(must=[qm.FieldCondition(key="document_id", match=qm.MatchValue(value=document_id))])),
    )
