import hashlib
import json
import math
import os
import re
import tempfile

_TMP = tempfile.mkdtemp(prefix="finagent_test_")
os.environ.update(
    DATABASE_URL=f"sqlite:///{_TMP}/test.db",
    QDRANT_URL=":memory:",
    UPLOAD_DIR=f"{_TMP}/uploads",
    RATE_LIMIT_PER_MINUTE="100000",
    JWT_SECRET="test-secret",
    LLM_PROVIDER="ollama",
)

import pytest  # noqa: E402

from app.llm.provider import LLMProvider, LLMResult, set_llm  # noqa: E402
from app.rag import embeddings, reranking  # noqa: E402


class HashEmbedder(embeddings.EmbeddingProvider):
    """Deterministic bag-of-words embedder so retrieval tests need no model download."""

    dim = 384

    def embed_documents(self, texts):
        out = []
        for t in texts:
            v = [0.0] * self.dim
            for tok in re.findall(r"[a-z0-9]+", t.lower()):
                v[int(hashlib.md5(tok.encode()).hexdigest(), 16) % self.dim] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out


class FakeLLM(LLMProvider):
    """Scripted LLM dispatching on the system prompt. Override `responses` per test."""

    name = "fake"

    def __init__(self, responses: dict | None = None):
        super().__init__("fake")
        self.calls: list[str] = []
        self.responses = {
            "routing supervisor": json.dumps({"needs_retrieval": True, "resolved_query": "What was revenue in FY2025?", "sub_queries": ["revenue FY2025"], "entities": [], "metrics": ["revenue"]}),
            "Rewrite the user's question into a concise": "revenue FY2025 consolidated statements of income",
            "A previous answer attempt failed": json.dumps({"queries": ["total revenue fiscal 2025 income statement"]}),
            "extract numbers for financial": json.dumps({"calculations": []}),
            "You are FinAgent": "Revenue was $21,400 million in FY2025 [report, p.42].",
            "strict fact-checker": json.dumps({"claims": [{"claim": "Revenue was 21,400 million", "supported": True, "citation_ok": True}]}),
        }
        if responses:
            self.responses.update(responses)

    async def _complete(self, messages, temperature, json_mode):
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        for marker, out in self.responses.items():
            if marker in system:
                self.calls.append(marker)
                return LLMResult(out, 10, 5, "fake")
        raise AssertionError(f"FakeLLM: no scripted response for: {system[:120]}")

    async def _stream(self, messages, temperature):
        yield (await self._complete(messages, temperature, False)).text


@pytest.fixture(autouse=True)
def _fakes():
    embeddings.set_embedder(HashEmbedder())
    reranking._failed = True  # force the lexical reranker
    yield
    embeddings.set_embedder(None)
    set_llm(None)


@pytest.fixture
def fake_llm():
    llm = FakeLLM()
    set_llm(llm)
    return llm
