"""Retrieval agent: query rewriting, per-entity filtered hybrid search + rerank, evidence selection."""
import asyncio
import logging
import re

from langchain_core.runnables import RunnableConfig

from app.agents.common import agent_step, get_emit
from app.agents.observability import trace_span
from app.agents.prompts import REWRITE_SYSTEM
from app.agents.state import AgentState
from app.core.config import settings
from app.llm.provider import get_llm
from app.rag.retrieval import list_user_documents, retrieve

log = logging.getLogger(__name__)
MAX_EVIDENCE = 12


async def rewrite_query(query: str) -> str:
    try:
        res = await get_llm().complete([{"role": "system", "content": REWRITE_SYSTEM}, {"role": "user", "content": query}])
        text = res.text.strip().strip('"').splitlines()[0] if res.text.strip() else ""
        return text if 3 <= len(text) <= 300 else query
    except Exception as e:  # noqa: BLE001
        log.warning("query rewrite failed: %s", e)
        return query


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def match_documents(entity: str, docs: list[dict]) -> list[str]:
    """Map an entity (company name) to the user's documents via filename / extracted company metadata."""
    e = _norm(entity)
    if not e:
        return []
    ids = []
    for d in docs:
        hay = _norm(d["filename"]) + " " + _norm(str(d.get("metadata", {}).get("company", "")))
        if e in hay or any(tok and tok in hay for tok in e.split() if len(tok) > 3):
            ids.append(d["id"])
    return ids


def merge_evidence(existing: list[dict], new: list[dict], limit: int = MAX_EVIDENCE) -> list[dict]:
    by_id = {e["chunk_id"]: e for e in existing}
    for n in new:
        if n["chunk_id"] not in by_id or n["score"] > by_id[n["chunk_id"]]["score"]:
            by_id[n["chunk_id"]] = n
    return sorted(by_id.values(), key=lambda x: x["score"], reverse=True)[:limit]


async def retrieval_node(state: AgentState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    iteration = state.get("iteration", 0)
    async with agent_step(emit, "retrieval", "Retrieving evidence" if iteration == 0 else f"Corrective retrieval (attempt {iteration + 1})") as step:
        plan = state.get("plan", {})
        queries = state.get("sub_queries") or [state.get("resolved_query") or state["query"]]
        user_id, doc_ids = state["user_id"], state.get("document_ids")
        docs = await list_user_documents(user_id)

        with trace_span("retrieval", iteration=iteration, queries=len(queries)) as info:
            rewritten = list(await asyncio.gather(*(rewrite_query(q) for q in queries))) if iteration == 0 else list(queries)
            jobs = []
            entities = plan.get("entities") or []
            for q in rewritten:
                targets = None
                if plan.get("is_comparison") and entities:
                    for ent in entities:
                        matched = match_documents(ent, docs)
                        if matched and (not doc_ids or set(matched) & set(doc_ids)):
                            scoped = [m for m in matched if not doc_ids or m in doc_ids]
                            jobs.append(retrieve(f"{ent} {q}", user_id, scoped, top_n=settings.RERANK_TOP_N))
                    targets = True
                if not targets:
                    jobs.append(retrieve(q, user_id, doc_ids, top_n=settings.RERANK_TOP_N))
            results = await asyncio.gather(*jobs, return_exceptions=True)
            new = []
            for r in results:
                if isinstance(r, Exception):
                    log.warning("retrieval job failed: %s", r)
                    continue
                new.extend(r)
            info["candidates"] = len(new)
            info["top_scores"] = [round(n["score"], 3) for n in sorted(new, key=lambda x: -x["score"])[:5]]

        evidence = merge_evidence(state.get("evidence", []), new)
        step.detail = f"{len(evidence)} evidence chunks found"
    return {"evidence": evidence, "retrieved_documents": evidence, "sub_queries": rewritten}
