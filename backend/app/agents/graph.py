"""LangGraph orchestration: supervisor -> retrieval -> (calculation) -> (research) -> response -> verification
with a bounded corrective-retrieval loop (MAX_ITERATIONS)."""
import asyncio
import json
import logging
import re
import time
from typing import AsyncIterator

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from app.agents.calculation_agent import calculation_node
from app.agents.common import agent_step, get_emit
from app.agents.observability import end_trace, start_trace, trace_span
from app.agents.prompts import CORRECTIVE_REWRITE_SYSTEM
from app.agents.research_agent import research_node
from app.agents.response_agent import is_abstention, response_node
from app.agents.retrieval_agent import retrieval_node
from app.agents.state import AgentState
from app.agents.supervisor import after_calculation, after_retrieval, after_supervisor, supervisor_node
from app.agents.verification_agent import verification_node
from app.core.config import settings
from app.llm.provider import get_llm, token_usage
from app.llm.structured import structured_complete
from app.rag.citations import build_citations

log = logging.getLogger(__name__)


class RewriteOut(BaseModel):
    queries: list[str] = Field(default_factory=list)


async def rewrite_node(state: AgentState, config: RunnableConfig) -> dict:
    """Corrective step: bump the iteration counter and produce new queries from the verifier's feedback."""
    emit = get_emit(config)
    iteration = state.get("iteration", 0) + 1
    async with agent_step(emit, "retrieval", f"Rewriting query (attempt {iteration + 1} of {settings.MAX_ITERATIONS})") as step:
        issues = state.get("verification_result", {}).get("reason", "")
        tried = state.get("sub_queries", [])
        queries: list[str] = []
        try:
            msgs = [
                {"role": "system", "content": CORRECTIVE_REWRITE_SYSTEM},
                {"role": "user", "content": json.dumps({"question": state.get("resolved_query") or state["query"], "issues": issues, "already_tried": tried})},
            ]
            queries = (await structured_complete(get_llm(), msgs, RewriteOut)).queries[:3]
        except Exception as e:  # noqa: BLE001
            log.warning("corrective rewrite failed: %s", e)
        if not queries:
            base = state.get("resolved_query") or state["query"]
            queries = [f"{base} {' '.join(state.get('plan', {}).get('metrics', []))} table financial statements".strip()]
        step.detail = f"Retrying with {len(queries)} new query(ies)"
    return {"iteration": iteration, "sub_queries": queries}


def after_verification(state: AgentState) -> str:
    if state["verification_result"].get("recommendation") == "PASS":
        return "finalize"
    if state.get("iteration", 0) + 1 >= settings.MAX_ITERATIONS:
        return "finalize"
    return "rewrite"


_CAVEAT = (
    "\n\n> **Note:** this answer could not be fully verified against the uploaded documents after "
    f"{settings.MAX_ITERATIONS} attempts. Treat the following as unverified: "
)


async def finalize_node(state: AgentState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    async with agent_step(emit, "finalize", "Finalising answer") as step:
        answer = state.get("draft_answer", "")
        ver = state.get("verification_result", {})
        if ver.get("recommendation") == "FAIL" and not is_abstention(answer):
            problems = ver.get("reason", "some claims").replace("\n", " ")
            answer += _CAVEAT + problems[:500]
        evidence = state.get("evidence", [])
        if evidence and not is_abstention(answer):
            await emit({"type": "citations", "citations": build_citations(evidence)})
        for piece in re.findall(r"\S+\s*|\n", answer):
            await emit({"type": "token", "content": piece})
            await asyncio.sleep(0)
        step.detail = "Final answer generated"
    return {"final_answer": answer}


def build_graph():
    g = StateGraph(AgentState)
    g.add_node("supervisor", supervisor_node)
    g.add_node("retrieval", retrieval_node)
    g.add_node("calculation", calculation_node)
    g.add_node("research", research_node)
    g.add_node("response", response_node)
    g.add_node("verification", verification_node)
    g.add_node("rewrite", rewrite_node)
    g.add_node("finalize", finalize_node)

    g.set_entry_point("supervisor")
    g.add_conditional_edges("supervisor", after_supervisor, {"retrieval": "retrieval", "research": "research", "response": "response"})
    g.add_conditional_edges("retrieval", after_retrieval, {"calculation": "calculation", "research": "research", "response": "response"})
    g.add_conditional_edges("calculation", after_calculation, {"research": "research", "response": "response"})
    g.add_edge("research", "response")
    g.add_edge("response", "verification")
    g.add_conditional_edges("verification", after_verification, {"finalize": "finalize", "rewrite": "rewrite"})
    g.add_edge("rewrite", "retrieval")
    g.add_edge("finalize", END)
    return g.compile()


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


async def stream_chat(
    *,
    user_id: str,
    conversation_id: str,
    query: str,
    document_ids: list[str] | None,
    history: list[dict],
    history_summary: str | None,
) -> AsyncIterator[dict]:
    queue: asyncio.Queue = asyncio.Queue()
    usage: dict = {"tokens": 0}
    token_usage.set(usage)
    t0 = time.perf_counter()
    trace = start_trace("chat", user_id, query, conversation_id=conversation_id)

    async def emit(event: dict) -> None:
        await queue.put(event)

    state: AgentState = {
        "query": query,
        "conversation_id": conversation_id,
        "user_id": user_id,
        "document_ids": document_ids or None,
        "history": history,
        "history_summary": history_summary,
        "iteration": 0,
    }

    async def run() -> AgentState:
        try:
            return await get_graph().ainvoke(state, config={"configurable": {"emit": emit}, "recursion_limit": 50})
        finally:
            await queue.put(None)

    task = asyncio.create_task(run())
    try:
        while (event := await queue.get()) is not None:
            yield event
        final = await task
        answer = final.get("final_answer", "")
        end_trace(trace, answer, iterations=final.get("iteration", 0) + 1, tokens=usage["tokens"])
        yield {
            "type": "done",
            "answer": answer,
            "iterations": final.get("iteration", 0) + 1,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "tokens": usage["tokens"],
        }
    except Exception as e:  # noqa: BLE001  -- never raise out of the generator
        log.exception("graph run failed")
        end_trace(trace, "", error=str(e)[:200])
        yield {"type": "error", "message": f"The analysis failed: {type(e).__name__}. Please try again."}
    finally:
        if not task.done():
            task.cancel()
