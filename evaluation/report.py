"""Markdown report: baseline vs multi-agent, overall and per category."""
from collections import defaultdict

ROWS = [
    ("faithfulness", "Faithfulness", True),
    ("relevance", "Answer relevance", True),
    ("context_precision", "Context precision", True),
    ("context_recall", "Context recall", True),
    ("citation_accuracy", "Citation accuracy", True),
    ("calc_accuracy", "Answer/calculation accuracy", True),
    ("hallucination_rate", "Hallucination rate", True),
    ("avg_latency", "Avg latency (s)", False),
    ("avg_tokens", "Avg tokens / query", False),
]


def _fmt(v, pct: bool) -> str:
    if v is None:
        return "n/a"
    return f"{v * 100:.1f}%" if pct else f"{v:.2f}" if v < 100 else f"{v:,.0f}"


def to_markdown(result: dict) -> str:
    systems = result["systems"]
    names = list(systems)
    out = [f"## Evaluation run `{result['run_id']}` ({result.get('n_questions', '?')} questions)", "", "| Metric | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for key, label, pct in ROWS:
        out.append(f"| {label} | " + " | ".join(_fmt(systems[n].get(key), pct) for n in names) + " |")
    out += ["", "### Accuracy by category (answer correctness for numeric/entity answers; relevance otherwise)", "", "| Category | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    by = defaultdict(lambda: defaultdict(list))
    for r in result["per_question"]:
        v = r["calc_accuracy"] if r["calc_accuracy"] is not None else r["relevance"]
        if v is not None:
            by[r["category"]][r["system"]].append(v)
    for cat in sorted(by):
        out.append(f"| {cat} | " + " | ".join(_fmt(sum(by[cat][n]) / len(by[cat][n]) if by[cat][n] else None, True) for n in names) + " |")
    return "\n".join(out) + "\n"
