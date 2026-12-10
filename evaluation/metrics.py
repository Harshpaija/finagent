"""Evaluation metrics. Deterministic wherever possible; LLM-as-judge only for faithfulness and relevance.
Any metric that cannot be computed returns None and is excluded from means (never defaulted to a flattering value)."""
import re

from app.agents.response_agent import is_abstention
from app.agents.verification_agent import ClaimReport
from app.llm.provider import get_llm
from app.llm.structured import structured_complete
from app.rag.citations import _norm, parse_inline
from pydantic import BaseModel


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s.lower())


def context_recall(contexts: list[str], evidence: list[str]) -> float | None:
    """Fraction of gold evidence snippets found in the retrieved contexts."""
    if not evidence:
        return None
    blob = _squash(" ".join(contexts))
    return sum(_squash(e) in blob for e in evidence) / len(evidence)


def context_precision(contexts: list[str], evidence: list[str]) -> float | None:
    """Fraction of retrieved contexts containing at least one gold evidence snippet."""
    if not evidence:
        return None
    if not contexts:
        return 0.0
    gold = [_squash(e) for e in evidence]
    return sum(any(g in _squash(c) for g in gold) for c in contexts) / len(contexts)


def citation_accuracy(response: str, gold_docs: list[str], gold_pages: list[int], answerable: bool) -> float | None:
    """Fraction of inline citations pointing at a gold (document, page). An answerable question with no citation scores 0."""
    if not answerable:
        return None
    cites = parse_inline(response)
    if not cites:
        return 0.0
    gd = {_norm(d) for d in gold_docs}
    ok = sum(1 for d, p in cites if _norm(d) in gd and p in gold_pages)
    return ok / len(cites)


_NUM = re.compile(r"-?\d[\d,]*\.?\d*")


def numbers_in(text: str) -> list[float]:
    out = []
    for m in _NUM.findall(text):
        try:
            out.append(float(m.replace(",", "")))
        except ValueError:
            pass
    return out


def calc_accuracy(response: str, expected, category: str) -> float | None:
    if expected is None or category not in ("calculation", "comparison", "multi_hop", "simple_factual"):
        return None
    if isinstance(expected, str):
        return 1.0 if expected.lower() in response.lower() else 0.0
    cands = numbers_in(response.split("**Sources**")[0])
    for x in cands:
        for scaled in (x, x * 1000, x / 1000):
            if abs(scaled - expected) <= max(0.06, abs(expected) * 0.002):
                return 1.0
    return 0.0


class Score(BaseModel):
    score: float


async def faithfulness(response: str, contexts: list[str]) -> float | None:
    """Fraction of the response's claims supported by the retrieved contexts (LLM judge)."""
    if is_abstention(response):
        return 1.0
    if not contexts:
        return 0.0
    ctx = "\n\n".join(f"[{i}] {c}" for i, c in enumerate(contexts, 1))
    msgs = [
        {"role": "system", "content": 'List every distinct factual claim in the answer and whether the context supports it. Return JSON {"claims":[{"claim":"...","supported":true,"citation_ok":true}]}'},
        {"role": "user", "content": f"Context:\n{ctx}\n\nAnswer:\n{response.split('**Sources**')[0]}"},
    ]
    try:
        report = await structured_complete(get_llm(), msgs, ClaimReport)
    except Exception:  # noqa: BLE001
        return None
    return sum(c.supported for c in report.claims) / len(report.claims) if report.claims else None


async def relevance(question: str, response: str, reference: str, answerable: bool) -> float | None:
    if not answerable:
        return 1.0 if is_abstention(response) else 0.0
    msgs = [
        {"role": "system", "content": 'Rate how well the response answers the question compared with the reference answer, from 0 (wrong/irrelevant) to 1 (fully correct and relevant). Return JSON {"score": <0..1>}'},
        {"role": "user", "content": f"Question: {question}\nReference: {reference}\nResponse: {response.split('**Sources**')[0][:3000]}"},
    ]
    try:
        return max(0.0, min(1.0, (await structured_complete(get_llm(), msgs, Score)).score))
    except Exception:  # noqa: BLE001
        return None


def hallucination(answerable: bool, response: str, faith: float | None) -> float | None:
    """1 = hallucinated. Unanswerable: answered instead of abstaining. Answerable: faithfulness below 0.5."""
    if not answerable:
        return 0.0 if is_abstention(response) else 1.0
    if faith is None:
        return None
    return 1.0 if faith < 0.5 else 0.0


async def score_item(item: dict, response: str, contexts: list[str]) -> dict:
    answerable = item["answerable"]
    faith = await faithfulness(response, contexts) if answerable else (1.0 if is_abstention(response) else await faithfulness(response, contexts))
    return {
        "faithfulness": faith,
        "relevance": await relevance(item["question"], response, item["reference_answer"], answerable),
        "context_precision": context_precision(contexts, item["evidence"]) if answerable else None,
        "context_recall": context_recall(contexts, item["evidence"]) if answerable else None,
        "citation_accuracy": citation_accuracy(response, item["gold_documents"], item["gold_pages"], answerable),
        "calc_accuracy": calc_accuracy(response, item.get("expected_value"), item["category"]) if answerable else None,
        "hallucination": hallucination(answerable, response, faith),
    }
