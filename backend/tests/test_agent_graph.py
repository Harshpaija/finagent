"""Routing + stateful corrective-retrieval loop tests with a scripted LLM and stubbed retrieval."""
import json

import pytest

from app.agents import graph as graph_mod
from app.agents import retrieval_agent, supervisor
from app.agents.supervisor import after_calculation, after_retrieval, after_supervisor, heuristic_plan
from app.core.config import settings

EVIDENCE = [{"chunk_id": "c1", "document_id": "d1", "document": "report.pdf", "page": 42, "section": "Income", "content": "Revenue was 21,400 million in FY2025.", "score": 0.9}]


@pytest.fixture
def stub_retrieval(monkeypatch):
    calls = []

    async def fake_retrieve(query, user_id, document_ids=None, top_k=None, top_n=None):
        calls.append(query)
        return [dict(e) for e in EVIDENCE]

    async def fake_docs(user_id):
        return [{"id": "d1", "filename": "report.pdf", "page_count": 100, "metadata": {}}]

    monkeypatch.setattr(retrieval_agent, "retrieve", fake_retrieve)
    monkeypatch.setattr(retrieval_agent, "list_user_documents", fake_docs)
    monkeypatch.setattr(supervisor, "list_user_documents", fake_docs)
    return calls


async def run(query="What was revenue in FY2025?", history=None):
    events = []
    async for ev in graph_mod.stream_chat(user_id="u1", conversation_id="c", query=query, document_ids=None, history=history or [], history_summary=None):
        events.append(ev)
    return events


def test_heuristic_routing():
    p = heuristic_plan("What was the percentage increase in revenue between FY2023 and FY2025?", [])
    assert p.needs_calculation and p.years == ["2023", "2025"]
    assert heuristic_plan("What will the company's stock price be next year?", []).out_of_scope
    assert heuristic_plan("What external economic factors hurt margins?", []).needs_research


def test_followup_is_resolved_from_history():
    p = heuristic_plan("What about 2025?", [{"role": "user", "content": "What was Apple's revenue in 2024?"}, {"role": "assistant", "content": "$X"}])
    assert "Apple" in p.resolved_query and "2025" in p.resolved_query


def test_conditional_edges():
    base = {"plan": {"needs_retrieval": True}, "evidence": [{"x": 1}], "iteration": 0}
    assert after_supervisor(base) == "retrieval"
    assert after_supervisor({"plan": {"out_of_scope": True}}) == "response"
    assert after_retrieval({**base, "plan": {"needs_calculation": True}}) == "calculation"
    assert after_retrieval(base) == "response"
    assert after_calculation({**base, "plan": {"needs_research": True}}) == "research"
    assert graph_mod.after_verification({"verification_result": {"recommendation": "PASS"}, "iteration": 0}) == "finalize"
    assert graph_mod.after_verification({"verification_result": {"recommendation": "FAIL"}, "iteration": 0}) == "rewrite"
    assert graph_mod.after_verification({"verification_result": {"recommendation": "FAIL"}, "iteration": settings.MAX_ITERATIONS - 1}) == "finalize"


async def test_happy_path_streams_status_tokens_citations(fake_llm, stub_retrieval):
    events = await run()
    types = [e["type"] for e in events]
    assert types[0] == "agent_status" and types[-1] == "done"
    agents = [e["agent"] for e in events if e["type"] == "agent_status" and e["status"] == "completed"]
    assert agents == ["supervisor", "retrieval", "response", "verification", "finalize"]
    assert "citations" in types and "token" in types
    done = events[-1]
    assert "21,400" in done["answer"] and done["iterations"] == 1 and done["tokens"] > 0
    assert len(stub_retrieval) == 1


async def test_corrective_loop_is_bounded_and_adds_caveat(fake_llm, stub_retrieval):
    fake_llm.responses["You are FinAgent"] = "Revenue was $21,400 million [report, p.99]."  # citation never matches
    events = await run()
    done = events[-1]
    assert done["type"] == "done" and done["iterations"] == settings.MAX_ITERATIONS
    assert len(stub_retrieval) == settings.MAX_ITERATIONS
    assert "could not be fully verified" in done["answer"]


async def test_loop_recovers_when_second_draft_passes(fake_llm, stub_retrieval):
    drafts = iter(["Revenue was $21,400 million [report, p.99].", "Revenue was $21,400 million [report, p.42]."])
    original = fake_llm._complete

    async def scripted(messages, temperature, json_mode):
        if "You are FinAgent" in messages[0]["content"]:
            from app.llm.provider import LLMResult

            return LLMResult(next(drafts), 1, 1, "fake")
        return await original(messages, temperature, json_mode)

    fake_llm._complete = scripted
    done = (await run())[-1]
    assert done["iterations"] == 2 and "could not be fully verified" not in done["answer"]


async def test_out_of_scope_is_refused_without_retrieval(fake_llm, stub_retrieval):
    fake_llm.responses["routing supervisor"] = json.dumps({"out_of_scope": True, "resolved_query": "stock price next year?"})
    done = (await run("What will the company's stock price be next year?"))[-1]
    assert "can't help" in done["answer"] and stub_retrieval == []


async def test_no_evidence_abstains(fake_llm, monkeypatch):
    async def empty(*a, **k):
        return []

    async def docs(u):
        return []

    monkeypatch.setattr(retrieval_agent, "retrieve", empty)
    monkeypatch.setattr(retrieval_agent, "list_user_documents", docs)
    monkeypatch.setattr(supervisor, "list_user_documents", docs)
    done = (await run())[-1]
    assert "sufficient evidence" in done["answer"] and done["iterations"] == 1
