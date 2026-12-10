"""Verification agent: deterministic checks + LLM claim-support judging.
Confidence is derived from measurable signals, never from the LLM's self-reported confidence."""
import logging
import re

from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from app.agents.common import agent_step, get_emit
from app.agents.observability import trace_span
from app.agents.prompts import VERIFY_SYSTEM
from app.agents.response_agent import is_abstention
from app.agents.state import AgentState
from app.llm.provider import get_llm
from app.llm.structured import structured_complete
from app.rag.citations import INLINE_RE, validate_inline
from app.tools.financial_tools import run_operation
from app.utils.sanitize import wrap_untrusted_context

log = logging.getLogger(__name__)
PASS_CONFIDENCE = 0.5

_NUM_RE = re.compile(r"(?<![\w.])\$?\(?-?\d[\d,]*(?:\.\d+)?\)?%?")


class ClaimCheck(BaseModel):
    claim: str
    supported: bool = True
    citation_ok: bool = True
    note: str = ""


class ClaimReport(BaseModel):
    claims: list[ClaimCheck] = Field(default_factory=list)


def extract_numbers(text: str) -> list[float]:
    """Numbers in an answer, excluding citation markers, years, list indices and the Sources section."""
    text = text.split("**Sources**")[0]
    text = INLINE_RE.sub("", text)
    text = re.sub(r"\[\d+\]", "", text)
    text = re.sub(r"^\s*\d+\.\s", "", text, flags=re.M)
    nums = []
    for m in _NUM_RE.finditer(text):
        raw = m.group(0)
        digits = re.sub(r"[^\d.]", "", raw)
        if not digits or digits == ".":
            continue
        val = float(digits)
        if re.fullmatch(r"(19|20)\d{2}", digits) and "," not in raw and "$" not in raw:
            continue  # a year
        if val == 0:
            continue
        nums.append(val)
    return nums


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.06, abs(b) * 0.005)


def number_supported(x: float, evidence_nums: list[float], calc_values: list[float]) -> bool:
    for v in calc_values:
        if _close(x, abs(v)):
            return True
    for e in evidence_nums:
        for k in (0, 3, -3, 6, -6, 9, -9):  # "21.4 billion" vs "21,400" (millions)
            if _close(x * 10**k, e):
                return True
    return False


def numeric_check(answer: str, evidence: list[dict], calcs: list[dict]) -> tuple[float, list[str]]:
    ev_nums = [n for e in evidence for n in extract_numbers(e["content"])]
    calc_vals = []
    for c in calcs:
        if "error" in c:
            continue
        calc_vals.append(float(c["result"]))
        for v in (c.get("inputs") or {}).values():
            vals = v if isinstance(v, list) else [v]
            ev_nums.extend(abs(float(x)) for x in vals if isinstance(x, (int, float)))
    nums = extract_numbers(answer)
    if not nums:
        return 1.0, []
    bad = [f"{n:g}" for n in nums if not number_supported(n, ev_nums, calc_vals)]
    return 1 - len(bad) / len(nums), bad


def recheck_calculations(calcs: list[dict]) -> list[str]:
    errors = []
    for c in calcs:
        if "error" in c:
            errors.append(f"{c.get('label')}: {c['error']}")
            continue
        try:
            again = run_operation(c["operation"], c["inputs"], c.get("label", ""))
        except (ValueError, TypeError) as e:
            errors.append(f"{c.get('label')}: recomputation failed ({e})")
            continue
        if abs(again.value - float(c["result"])) > 1e-9 * max(1, abs(again.value)):
            errors.append(f"{c.get('label')}: stored result {c['result']} != recomputed {again.value}")
        if not c.get("verified_inputs", False):
            errors.append(f"{c.get('label')}: input figures not found verbatim in the cited evidence")
    return errors


async def judge_claims(answer: str, evidence: list[dict]) -> ClaimReport | None:
    msgs = [
        {"role": "system", "content": VERIFY_SYSTEM},
        {"role": "user", "content": f"{wrap_untrusted_context(evidence)}\n\nAnswer to check:\n{answer.split('**Sources**')[0]}"},
    ]
    try:
        return await structured_complete(get_llm(), msgs, ClaimReport)
    except Exception as e:  # noqa: BLE001
        log.warning("claim judging unavailable: %s", e)
        return None


def compute_confidence(signals: dict[str, float | None]) -> float:
    vals = [v for v in signals.values() if v is not None]
    return round(sum(vals) / len(vals), 3) if vals else 0.0


async def verify(answer: str, evidence: list[dict], calcs: list[dict], external: list[dict]) -> dict:
    if is_abstention(answer):
        return {"verified": True, "confidence": 1.0, "unsupported_claims": [], "calculation_errors": [], "citation_errors": [], "unsupported_numbers": [], "recommendation": "PASS", "reason": "", "signals": {}, "abstained": True}

    citation_errors = validate_inline(answer, evidence)
    cited = len(INLINE_RE.findall(answer))
    citation_score = 1.0 if cited == 0 and not evidence else (1 - len(citation_errors) / cited if cited else 0.0)
    num_score, bad_numbers = numeric_check(answer, evidence, calcs)
    calc_errors = recheck_calculations(calcs)

    report = await judge_claims(answer, evidence) if evidence else None
    unsupported, claim_score, cite_claim_errors = [], None, []
    if report and report.claims:
        unsupported = [c.claim for c in report.claims if not c.supported]
        cite_claim_errors = [c.claim for c in report.claims if c.supported and not c.citation_ok]
        claim_score = sum(c.supported for c in report.claims) / len(report.claims)

    mean_score = sum(e.get("score", 0) for e in evidence) / len(evidence) if evidence else 0.0
    signals = {
        "supported_claims": claim_score,
        "citation_validity": citation_score,
        "numeric_grounding": num_score,
        "calculation_integrity": 1.0 if not calc_errors else 0.0,
        "evidence_strength": min(1.0, mean_score),
    }
    confidence = compute_confidence(signals)
    ext_only = not evidence and bool(external)
    problems = []
    if unsupported:
        problems.append("Unsupported claims: " + "; ".join(unsupported[:5]))
    if bad_numbers:
        problems.append("Numbers not found in evidence or calculations: " + ", ".join(bad_numbers[:8]))
    if calc_errors:
        problems.append("Calculation issues: " + "; ".join(calc_errors[:4]))
    if citation_errors or cite_claim_errors:
        problems.append("Citation issues: " + "; ".join((citation_errors + cite_claim_errors)[:4]))
    if evidence and cited == 0:
        problems.append("The answer has no inline citations")
    passed = not problems and (confidence >= PASS_CONFIDENCE or ext_only)
    return {
        "verified": passed,
        "confidence": confidence,
        "unsupported_claims": unsupported,
        "calculation_errors": calc_errors,
        "citation_errors": citation_errors + cite_claim_errors,
        "unsupported_numbers": bad_numbers,
        "recommendation": "PASS" if passed else "FAIL",
        "reason": "\n".join(problems) or ("Low evidence strength" if not passed else ""),
        "signals": {k: (round(v, 3) if v is not None else None) for k, v in signals.items()},
    }


async def verification_node(state: AgentState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    async with agent_step(emit, "verification", "Verifying evidence, citations and calculations") as step:
        with trace_span("verification") as info:
            result = await verify(state.get("draft_answer", ""), state.get("evidence", []), state.get("calculations", []), state.get("external_sources", []))
            info.update(recommendation=result["recommendation"], confidence=result["confidence"])
        step.detail = f"Evidence verified (confidence {result['confidence']:.0%})" if result["recommendation"] == "PASS" else "Verification failed — corrective retrieval needed"
    await emit({"type": "verification", "result": result})
    return {"verification_result": result}
