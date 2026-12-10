"""Research agent: controlled web search for external context, always labelled as external evidence."""
from langchain_core.runnables import RunnableConfig

from app.agents.common import agent_step, get_emit
from app.agents.observability import trace_span
from app.agents.state import AgentState
from app.tools.web_search import web_search


async def research_node(state: AgentState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    async with agent_step(emit, "research", "Checking external sources") as step:
        query = state.get("resolved_query") or state["query"]
        plan = state.get("plan", {})
        entities = " ".join(plan.get("entities", [])[:2])
        with trace_span("research") as info:
            sources = await web_search(f"{entities} {query}".strip())
            info["results"] = len(sources)
        for s in sources:
            s["external"] = True
        step.detail = f"{len(sources)} external sources checked" if sources else "No external sources available"
    return {"external_sources": sources}
