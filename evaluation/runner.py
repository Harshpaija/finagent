"""Runs the benchmark against the baseline RAG and/or the multi-agent system.

CLI:  python -m evaluation.runner --system both --limit 50 --user-id <uid> [--document-ids a,b] [--out results.json]
API:  await run_evaluation("both", limit, user_id=...)
Env:  EVAL_USER_ID, EVAL_DOCUMENT_IDS (comma separated) as defaults.
"""
import argparse
import asyncio
import json
import os
import time
import uuid
from datetime import datetime
from pathlib import Path

from evaluation.dataset import load_benchmark, stratified
from evaluation.metrics import score_item

METRIC_KEYS = ["faithfulness", "relevance", "context_precision", "context_recall", "citation_accuracy", "calc_accuracy"]
CONCURRENCY = 2


def _mean(vals):
    vals = [v for v in vals if v is not None]
    return round(sum(vals) / len(vals), 4) if vals else None


async def _run_baseline(item: dict, user_id: str, doc_ids: list[str] | None) -> dict:
    from app.agents.baseline import run_baseline

    r = await run_baseline(user_id=user_id, query=item["question"], document_ids=doc_ids)
    return {"response": r["answer"], "contexts": r["contexts"], "latency": r["latency_ms"] / 1000, "tokens": r["tokens"]}


async def _run_multi_agent(item: dict, user_id: str, doc_ids: list[str] | None) -> dict:
    from app.agents.graph import get_graph
    from app.llm.provider import token_usage

    usage = {"tokens": 0}
    token_usage.set(usage)
    t0 = time.perf_counter()
    state = {"query": item["question"], "conversation_id": "eval", "user_id": user_id, "document_ids": doc_ids, "history": [], "history_summary": None, "iteration": 0}
    final = await get_graph().ainvoke(state, config={"recursion_limit": 50})
    return {
        "response": final.get("final_answer", ""),
        "contexts": [e["content"] for e in final.get("evidence", [])],
        "latency": time.perf_counter() - t0,
        "tokens": usage["tokens"],
    }


async def _evaluate_one(system: str, item: dict, user_id: str, doc_ids, sem: asyncio.Semaphore) -> dict:
    async with sem:
        try:
            out = await (_run_baseline if system == "baseline" else _run_multi_agent)(item, user_id, doc_ids)
            scores = await score_item(item, out["response"], out["contexts"])
        except Exception as e:  # noqa: BLE001 - a failed question counts as a failed answer, not a skipped one
            out = {"response": f"[error: {type(e).__name__}: {e}]", "contexts": [], "latency": None, "tokens": None}
            scores = {k: None for k in METRIC_KEYS + ["hallucination"]}
            scores["faithfulness"] = scores["relevance"] = 0.0
    return {"query": item["question"], "system": system, "category": item["category"], "response": out["response"], "latency": out["latency"], "tokens": out["tokens"], **scores}


def summarise(rows: list[dict]) -> dict:
    s = {k: _mean([r[k] for r in rows]) for k in METRIC_KEYS}
    s["hallucination_rate"] = _mean([r["hallucination"] for r in rows])
    s["avg_latency"] = _mean([r["latency"] for r in rows])
    s["avg_tokens"] = _mean([r["tokens"] for r in rows])
    s["n"] = len(rows)
    return s


async def run_evaluation(system: str = "both", limit: int | None = None, user_id: str | None = None, document_ids: list[str] | None = None) -> dict:
    user_id = user_id or os.environ.get("EVAL_USER_ID")
    if not user_id:
        raise ValueError("user_id (or EVAL_USER_ID) is required: the evaluation runs against that user's ingested documents")
    if document_ids is None and os.environ.get("EVAL_DOCUMENT_IDS"):
        document_ids = [d for d in os.environ["EVAL_DOCUMENT_IDS"].split(",") if d]
    systems = ["baseline", "multi_agent"] if system == "both" else [system]
    items = stratified(load_benchmark(), limit)
    sem = asyncio.Semaphore(CONCURRENCY)
    per_question = []
    for sysname in systems:
        per_question += await asyncio.gather(*(_evaluate_one(sysname, it, user_id, document_ids, sem) for it in items))
    return {
        "run_id": uuid.uuid4().hex[:12],
        "created_at": datetime.utcnow().isoformat(),
        "n_questions": len(items),
        "systems": {s: summarise([r for r in per_question if r["system"] == s]) for s in systems},
        "per_question": per_question,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", default="both", choices=["baseline", "multi_agent", "both"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--user-id")
    ap.add_argument("--document-ids")
    ap.add_argument("--out")
    a = ap.parse_args()
    result = asyncio.run(run_evaluation(a.system, a.limit, a.user_id, a.document_ids.split(",") if a.document_ids else None))
    from evaluation.report import to_markdown

    out = Path(a.out or Path(__file__).parent / "results" / f"{datetime.now():%Y%m%d_%H%M%S}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    md = to_markdown(result)
    out.with_suffix(".md").write_text(md, encoding="utf-8")
    print(md)
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
