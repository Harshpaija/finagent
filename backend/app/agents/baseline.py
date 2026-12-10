"""Baseline RAG: retrieve -> one LLM call -> answer. Used for the baseline-vs-multi-agent comparison."""
import time

from app.agents.prompts import BASELINE_SYSTEM
from app.llm.provider import get_llm, token_usage
from app.rag.citations import build_citations
from app.rag.retrieval import retrieve
from app.utils.sanitize import wrap_untrusted_context


async def run_baseline(*, user_id: str, query: str, document_ids: list[str] | None = None) -> dict:
    usage: dict = {"tokens": 0}
    token_usage.set(usage)
    t0 = time.perf_counter()
    evidence = await retrieve(query, user_id, document_ids)
    msgs = [
        {"role": "system", "content": BASELINE_SYSTEM},
        {"role": "user", "content": f"{wrap_untrusted_context(evidence)}\n\nQuestion: {query}"},
    ]
    res = await get_llm().complete(msgs, temperature=0.1)
    return {
        "answer": res.text.strip(),
        "contexts": [e["content"] for e in evidence],
        "evidence": evidence,
        "citations": build_citations(evidence),
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "tokens": usage["tokens"],
    }
