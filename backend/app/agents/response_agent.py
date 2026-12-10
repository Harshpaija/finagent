"""Response agent: drafts the grounded, cited answer."""
import json

from langchain_core.runnables import RunnableConfig

from app.agents.common import agent_step, format_history, get_emit
from app.agents.observability import trace_span
from app.agents.prompts import ABSTAIN_NO_EVIDENCE, ABSTAIN_SCOPE, RESPONSE_SYSTEM
from app.agents.state import AgentState
from app.llm.provider import get_llm
from app.rag.citations import sources_markdown
from app.utils.sanitize import sanitize_untrusted, wrap_untrusted_context

ABSTAIN_MARKERS = ("don't have sufficient evidence", "do not have sufficient evidence", "insufficient evidence", "can't help with that request")


def is_abstention(text: str) -> bool:
    low = (text or "").lower()
    return any(m in low for m in ABSTAIN_MARKERS)


def build_messages(state: AgentState) -> list[dict]:
    evidence = state.get("evidence", [])
    parts = [wrap_untrusted_context(evidence)]
    calcs = [c for c in state.get("calculations", []) if "error" not in c]
    if calcs:
        parts.append("Deterministic calculation results (use verbatim):\n" + json.dumps(calcs, indent=1, default=str))
    ext = state.get("external_sources", [])
    if ext:
        parts.append(
            "External web sources (NOT from the uploaded documents; label as external):\n"
            + "\n".join(f"- {sanitize_untrusted(s['title'], 200)} <{s['url']}>: {s['snippet']}" for s in ext)
        )
    hist = format_history(state.get("history", []), state.get("history_summary"))
    feedback = state.get("verification_result", {})
    retry = ""
    if feedback and feedback.get("recommendation") == "FAIL":
        retry = "\n\nA previous draft failed verification for these reasons — fix them, remove unsupported claims:\n" + feedback.get("reason", "")
    head = f"Conversation context:\n{hist}\n\n" if hist else ""
    body = "\n\n".join(parts)
    user = f"{head}{body}\n\nQuestion: {state.get('resolved_query') or state['query']}{retry}"
    return [{"role": "system", "content": RESPONSE_SYSTEM}, {"role": "user", "content": user}]


async def response_node(state: AgentState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    async with agent_step(emit, "response", "Drafting answer") as step:
        if state.get("plan", {}).get("out_of_scope"):
            step.detail = "Declined out-of-scope request"
            return {"draft_answer": ABSTAIN_SCOPE}
        evidence = state.get("evidence", [])
        if not evidence and not state.get("external_sources"):
            step.detail = "No evidence found — abstaining"
            return {"draft_answer": ABSTAIN_NO_EVIDENCE}
        with trace_span("response_llm", evidence=len(evidence)):
            res = await get_llm().complete(build_messages(state), temperature=0.1)
        draft = res.text.strip()
        if evidence and not is_abstention(draft) and "**Sources**" not in draft:
            src = sources_markdown(evidence, draft)
            if src:
                draft = f"{draft}\n\n{src}"
        step.detail = "Draft answer generated"
    return {"draft_answer": draft}
