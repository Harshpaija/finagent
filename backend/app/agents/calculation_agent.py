"""Calculation agent: the LLM extracts numbers (with quotes); deterministic Python tools do the arithmetic."""
import logging
import re

from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from app.agents.common import agent_step, get_emit
from app.agents.observability import trace_span
from app.agents.prompts import CALC_EXTRACT_SYSTEM
from app.agents.state import AgentState
from app.llm.provider import get_llm
from app.llm.structured import structured_complete
from app.tools.financial_tools import run_operation
from app.utils.sanitize import wrap_untrusted_context

log = logging.getLogger(__name__)


class Quote(BaseModel):
    value: float
    text: str = ""
    source: int = 0


class CalcSpec(BaseModel):
    label: str = ""
    operation: str
    inputs: dict = Field(default_factory=dict)
    quotes: list[Quote] = Field(default_factory=list)
    unit: str = ""


class CalcPlan(BaseModel):
    calculations: list[CalcSpec] = Field(default_factory=list)


def _digits(s: str) -> str:
    return re.sub(r"[^\d.]", "", s)


def quote_in_evidence(quote: Quote, evidence: list[dict]) -> bool:
    """The quoted figure must literally appear in the cited evidence chunk."""
    if not (1 <= quote.source <= len(evidence)):
        return False
    target = _digits(quote.text) or _digits(f"{quote.value:g}")
    if not target:
        return False
    return target in _digits(evidence[quote.source - 1]["content"].replace(",", ""))


def execute_specs(specs: list[CalcSpec], evidence: list[dict]) -> list[dict]:
    out = []
    for spec in specs:
        try:
            res = run_operation(spec.operation, spec.inputs, spec.label)
        except (ValueError, TypeError) as e:
            out.append({"label": spec.label, "operation": spec.operation, "inputs": spec.inputs, "error": str(e), "verified_inputs": False, "sources": []})
            continue
        grounded = bool(spec.quotes) and all(quote_in_evidence(q, evidence) for q in spec.quotes)
        res.unit = spec.unit or res.unit
        res.sources = [
            {"index": q.source, "document": evidence[q.source - 1]["document"], "page": evidence[q.source - 1]["page"], "text": q.text}
            for q in spec.quotes
            if 1 <= q.source <= len(evidence)
        ]
        d = res.as_dict()
        d["verified_inputs"] = grounded
        out.append(d)
    return out


async def calculation_node(state: AgentState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    evidence = state.get("evidence", [])
    async with agent_step(emit, "calculation", "Extracting figures and computing") as step:
        results: list[dict] = []
        with trace_span("calculation", evidence=len(evidence)) as info:
            if evidence:
                ctx = "\n\n".join(f"[Evidence {i}] ({e['document']}, p.{e['page']})\n{e['content']}" for i, e in enumerate(evidence, 1))
                msgs = [
                    {"role": "system", "content": CALC_EXTRACT_SYSTEM},
                    {"role": "user", "content": f"Question: {state.get('resolved_query') or state['query']}\n\n{wrap_untrusted_context([])}\n{ctx}"},
                ]
                try:
                    plan = await structured_complete(get_llm(), msgs, CalcPlan)
                    results = execute_specs(plan.calculations, evidence)
                except Exception as e:  # noqa: BLE001
                    log.warning("calculation extraction failed: %s", e)
                    info["error"] = str(e)[:200]
            info["count"] = len(results)
        ok = [r for r in results if "error" not in r]
        step.detail = f"{len(ok)} calculation(s) completed" if ok else "No computable figures found"
        if results:
            await emit({"type": "calculation", "results": results})
    return {"calculations": results}
