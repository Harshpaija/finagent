"""Provider-independent embedding service."""
import threading
from abc import ABC, abstractmethod

import httpx

from app.core.config import settings
from app.utils.retry import sync_retry


class EmbeddingProvider(ABC):
    dim: int

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


class HuggingFaceEmbeddings(EmbeddingProvider):
    QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name)
        self.dim = self.model.get_sentence_embedding_dimension()
        self._bge = "bge" in model_name.lower()

    def embed_documents(self, texts):
        return self.model.encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False).tolist()

    def embed_query(self, text):
        t = (self.QUERY_PREFIX + text) if self._bge else text
        return self.model.encode([t], normalize_embeddings=True, show_progress_bar=False)[0].tolist()


class OpenAIEmbeddings(EmbeddingProvider):
    def __init__(self, model_name: str):
        self.model = model_name if "text-embedding" in model_name else "text-embedding-3-small"
        self.dim = settings.EMBEDDING_DIM

    @sync_retry(attempts=3)
    def embed_documents(self, texts):
        out = []
        for i in range(0, len(texts), 96):
            r = httpx.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                json={"model": self.model, "input": texts[i : i + 96], "dimensions": self.dim},
                timeout=60,
            )
            r.raise_for_status()
            out += [d["embedding"] for d in r.json()["data"]]
        return out


_lock = threading.Lock()
_instance: EmbeddingProvider | None = None


def get_embedder() -> EmbeddingProvider:
    global _instance
    with _lock:
        if _instance is None:
            if settings.EMBEDDING_PROVIDER == "openai":
                _instance = OpenAIEmbeddings(settings.EMBEDDING_MODEL)
            else:
                _instance = HuggingFaceEmbeddings(settings.EMBEDDING_MODEL)
        return _instance


def set_embedder(embedder: EmbeddingProvider | None) -> None:
    """Test hook."""
    global _instance
    _instance = embedder
