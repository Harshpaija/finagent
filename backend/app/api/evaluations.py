"""Evaluation endpoints. Metrics are aggregated from rows produced by real benchmark runs — never invented."""
import logging
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import Evaluation, User
from app.schemas import EvaluationRunRequest

router = APIRouter(prefix="/evaluations", tags=["evaluations"])
log = logging.getLogger(__name__)
METRICS = ["faithfulness", "relevance", "context_precision", "context_recall", "citation_accuracy", "calc_accuracy"]


def _mean(vals):
    vals = [v for v in vals if v is not None]
    return round(sum(vals) / len(vals), 4) if vals else None


def aggregate(rows: list[Evaluation]) -> dict:
    by_system: dict[str, list[Evaluation]] = defaultdict(list)
    for r in rows:
        by_system[r.system].append(r)
    out = {}
    for system, rs in by_system.items():
        m = {k: _mean([getattr(r, k) for r in rs]) for k in METRICS}
        m["hallucination_rate"] = _mean([r.hallucination for r in rs])
        m["avg_latency"] = _mean([r.latency for r in rs])
        m["avg_tokens"] = _mean([r.tokens for r in rs])
        m["n"] = len(rs)
        out[system] = m
    return out


def _row_out(r: Evaluation) -> dict:
    return {c.name: getattr(r, c.name) for c in Evaluation.__table__.columns}


@router.post("/run")
async def run(body: EvaluationRunRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        from evaluation.runner import run_evaluation
    except ImportError as e:
        raise HTTPException(500, f"Evaluation package not available: {e}") from e
    result = await run_evaluation(body.system, body.limit, user_id=user.id)
    for q in result["per_question"]:
        db.add(
            Evaluation(
                run_id=result["run_id"],
                system=q["system"],
                category=q.get("category"),
                query=q["query"],
                response=q.get("response", ""),
                faithfulness=q.get("faithfulness"),
                relevance=q.get("relevance"),
                context_precision=q.get("context_precision"),
                context_recall=q.get("context_recall"),
                citation_accuracy=q.get("citation_accuracy"),
                calc_accuracy=q.get("calc_accuracy"),
                hallucination=q.get("hallucination"),
                latency=q.get("latency"),
                tokens=q.get("tokens"),
            )
        )
    db.commit()
    return {"run_id": result["run_id"], "systems": result["systems"]}


@router.get("")
def list_evaluations(run_id: str | None = None, limit: int = 500, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    stmt = select(Evaluation).order_by(Evaluation.created_at.desc()).limit(min(limit, 2000))
    if run_id:
        stmt = stmt.where(Evaluation.run_id == run_id)
    return [_row_out(r) for r in db.scalars(stmt)]


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.scalars(select(Evaluation).order_by(Evaluation.created_at)).all()
    runs: dict[str, list[Evaluation]] = defaultdict(list)
    for r in rows:
        runs[r.run_id].append(r)
    out = [{"run_id": rid, "created_at": rs[0].created_at, "systems": aggregate(rs)} for rid, rs in runs.items()]
    out.sort(key=lambda x: x["created_at"])
    return {"runs": out, "latest": out[-1] if out else None}
