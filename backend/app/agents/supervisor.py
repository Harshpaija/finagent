"""Supervisor: routes only. It plans which agents run and never answers the question."""
import logging
import re

from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from app.agents.common import agent_step, format_history, get_emit
from app.agents.observability import trace_span
from app.agents.prompts import SUPERVISOR_SYSTEM
from app.agents.state import AgentState
from app.llm.provider import get_llm
from app.llm.structured import structured_complete
from app.rag.retrieval import list_user_documents

log = logging.getLogger(__name__)


class Plan(BaseModel):
    needs_retrieval: bool = True
    needs_calculation: bool = False
    needs_research: bool = False
    is_comparison: bool = False
    out_of_scope: bool = False
    entities: list[str] = Field(default_factory=list)
    years: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)
    resolved_query: str = ""
    sub_queries: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)


_CALC_RE = re.compile(r"\b(percent(age)?|growth|grew|cagr|increase[sd]?|decrease[sd]?|decline[sd]?|change|difference|margin|ratio|average|total|sum|how much (more|less)|times)\b", re.I)
_RESEARCH_RE = re.compile(r"\b(external|macro|economic|industry|market conditions|news|competitors?|outside the (company|documents?)|regulat\w+ environment)\b", re.I)
_SCOPE_RE = re.compile(r"(stock|share) price|price target|will .*(rise|fall|go up|go down)|should i (buy|sell|invest)|(buy|sell) (this|the) stock|investment (advice|recommendation)|predict .*(price|stock)", re.I)
_COMPARE_RE = re.compile(r"\b(compare|comparison|versus|vs\.?|than|between .* and)\b", re.I)
_YEAR_RE = re.compile(r"\b(?:FY\s?)?(20\d{2})\b", re.I)


def heuristic_plan(query: str, history: list[dict]) -> Plan:
    resolved = query
    if history and len(query.split()) < 8:
        last_user = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
        if last_user:
            resolved = f"{last_user} (follow-up: {query})"
    years = sorted(set(_YEAR_RE.findall(resolved)))
    calc = bool(_CALC_RE.search(query))
    return Plan(
        needs_retrieval=True,
        needs_calculation=calc,
        needs_research=bool(_RESEARCH_RE.search(query)),
        is_comparison=bool(_COMPARE_RE.search(query)),
        out_of_scope=bool(_SCOPE_RE.search(query)),
        years=years,
        resolved_query=resolved,
        sub_queries=[resolved],
        steps=["retrieval"] + (["calculation"] if calc else []) + ["verification"],
    )


async def make_plan(query: str, history: list[dict], summary: str | None, user_id: str) -> Plan:
    docs = await list_user_documents(user_id)
    doc_list = "\n".join(f"- {d['filename']} ({d.get('metadata', {})})" for d in docs[:30]) or "(none)"
    user = f"Available documents:\n{doc_list}\n\nConversation so far:\n{format_history(history, summary) or '(none)'}\n\nUser question: {query}"
    try:
        plan = await structured_complete(get_llm(), [{"role": "system", "content": SUPERVISOR_SYSTEM}, {"role": "user", "content": user}], Plan)
    except Exception as e:  # noqa: BLE001
        log.warning("Supervisor LLM failed (%s); using heuristic plan", e)
        return heuristic_plan(query, history)
    # Deterministic safety net: the scope rule must hold even if the LLM misses it.
    if _SCOPE_RE.search(query):
        plan.out_of_scope = True
    if not plan.resolved_query.strip():
        plan.resolved_query = query
    if not plan.sub_queries:
        plan.sub_queries = [plan.resolved_query]
    plan.sub_queries = plan.sub_queries[:4]
    return plan


async def supervisor_node(state: AgentState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    async with agent_step(emit, "supervisor", "Analysing query") as step:
        with trace_span("supervisor"):
            plan = await make_plan(state["query"], state.get("history", []), state.get("history_summary"), state["user_id"])
        route = [s for s, on in (("retrieval", plan.needs_retrieval), ("calculation", plan.needs_calculation), ("research", plan.needs_research)) if on]
        step.detail = "Query analyzed — plan: " + " → ".join(route + ["verification"]) if not plan.out_of_scope else "Request is outside document-analysis scope"
    return {
        "plan": plan.model_dump(),
        "route": ",".join(route),
        "resolved_query": plan.resolved_query,
        "sub_queries": plan.sub_queries,
        "iteration": 0,
        "evidence": [],
        "retrieved_documents": [],
        "calculations": [],
        "external_sources": [],
    }


def after_supervisor(state: AgentState) -> str:
    plan = state["plan"]
    if plan.get("out_of_scope"):
        return "response"
    if plan.get("needs_retrieval", True) or plan.get("needs_calculation"):
        return "retrieval"
    return "research" if plan.get("needs_research") else "response"


def after_retrieval(state: AgentState) -> str:
    plan = state["plan"]
    if plan.get("needs_calculation") and state.get("evidence"):
        return "calculation"
    return "research" if plan.get("needs_research") and state.get("iteration", 0) == 0 else "response"


def after_calculation(state: AgentState) -> str:
    return "research" if state["plan"].get("needs_research") and state.get("iteration", 0) == 0 else "response"
