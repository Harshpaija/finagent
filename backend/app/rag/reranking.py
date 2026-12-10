"""Cross-encoder reranking with a lexical-overlap fallback if the model is unavailable."""
import logging
import math
import threading

from app.core.config import settings
from app.rag.hybrid_search import tokenize

log = logging.getLogger(__name__)
_model = None
_failed = False
_lock = threading.Lock()


def _get_model():
    global _model, _failed
    with _lock:
        if _model is None and not _failed:
            try:
                from sentence_transformers import CrossEncoder

                _model = CrossEncoder(settings.RERANKER_MODEL)
            except Exception as e:
                log.warning("Cross-encoder unavailable (%s); using lexical reranker", e)
                _failed = True
        return _model


def lexical_score(query: str, text: str) -> float:
    q, t = set(tokenize(query)), set(tokenize(text))
    return len(q & t) / len(q) if q else 0.0


def rerank(query: str, candidates: list[dict], top_n: int) -> list[dict]:
    if not candidates:
        return []
    model = _get_model()
    if model is not None:
        raw = model.predict([(query, c["content"]) for c in candidates])
        scores = [1 / (1 + math.exp(-float(s))) for s in raw]
    else:
        scores = [0.7 * lexical_score(query, c["content"]) + 0.3 * c.get("score", 0.0) for c in candidates]
    ranked = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)[:top_n]
    return [{**c, "retrieval_score": c.get("score", 0.0), "score": round(float(s), 4)} for c, s in ranked]
