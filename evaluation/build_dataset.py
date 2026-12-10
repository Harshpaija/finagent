"""Builds the synthetic fixture corpus and a 200-question benchmark with programmatically computed gold answers.

Run:  python evaluation/build_dataset.py
Outputs: evaluation/datasets/fixtures/*.txt and evaluation/datasets/benchmark.jsonl

The fixtures are SYNTHETIC (clearly labelled) so every gold answer is exactly known. They exist to benchmark the
pipeline mechanics; add real filings (and hand-written questions) for domain-realistic results.
"""
import json
import random
from pathlib import Path

ROOT = Path(__file__).parent / "datasets"
FIX = ROOT / "fixtures"
YEARS = [2021, 2022, 2023, 2024, 2025]
SEED = 42

COMPANIES = {
    "Acme Corp": {"slug": "acme_corp", "rev0": 8200, "g": [0.11, 0.09, 0.15, 0.12], "margin": [0.18, 0.17, 0.19, 0.16, 0.20], "emp0": 14200},
    "Globex Inc": {"slug": "globex_inc", "rev0": 12600, "g": [0.05, 0.08, 0.03, 0.07], "margin": [0.12, 0.13, 0.11, 0.14, 0.12], "emp0": 22100},
    "Initech Ltd": {"slug": "initech_ltd", "rev0": 4300, "g": [0.18, 0.14, 0.10, 0.21], "margin": [0.09, 0.11, 0.08, 0.10, 0.13], "emp0": 6900},
}

REV_UP = ["strong demand in the enterprise segment", "price increases and new product launches", "expansion into new regional markets", "growth in recurring subscription contracts"]
REV_DOWN = ["weaker demand and delayed customer orders", "the loss of a major distribution contract"]
NI_UP = ["operating leverage and lower input costs", "improved product mix and cost discipline", "a one-time gain on asset sales"]
NI_DOWN = ["higher interest expense following new borrowings", "elevated restructuring charges", "a higher effective tax rate", "increased raw-material costs"]
OUTLOOK = ["management expects revenue growth in the high single digits driven by the expansion of its subscription base",
           "management anticipates double-digit revenue growth as newly launched products reach full-year availability",
           "management expects moderate growth, tempered by continued pricing pressure"]
RISKS = ["supply chain disruption", "foreign currency volatility", "dependence on a limited number of key customers"]


def build_company(name: str, spec: dict, rng: random.Random) -> dict:
    rev = [spec["rev0"]]
    for g in spec["g"]:
        rev.append(round(rev[-1] * (1 + g)))
    op = [round(r * m) for r, m in zip(rev, spec["margin"])]
    ni = [round(o * rng.uniform(0.62, 0.78)) for o in op]
    emp = [round(spec["emp0"] * (1 + 0.03 * i + rng.uniform(-0.01, 0.02))) for i in range(5)]
    drivers = []
    for i in range(1, 5):
        r_dir = "increased" if rev[i] > rev[i - 1] else "decreased"
        n_dir = "increased" if ni[i] > ni[i - 1] else "decreased"
        r_why = rng.choice(REV_UP if r_dir == "increased" else REV_DOWN)
        n_why = rng.choice(NI_UP if n_dir == "increased" else NI_DOWN)
        drivers.append({"year": YEARS[i], "r_dir": r_dir, "r_why": r_why, "n_dir": n_dir, "n_why": n_why})
    return {"name": name, "slug": spec["slug"], "rev": rev, "op": op, "ni": ni, "emp": emp, "drivers": drivers,
            "outlook": rng.choice(OUTLOOK), "risk": rng.choice(RISKS), "file": f"{spec['slug']}_annual_report_2025.txt"}


def fmt(n: int) -> str:
    return f"{n:,}"


def write_fixture(c: dict) -> None:
    n = c["name"]
    lines = [f"{n.upper()}", "ANNUAL REPORT FISCAL YEAR 2025", "SYNTHETIC DOCUMENT FOR BENCHMARKING - NOT A REAL COMPANY", "",
             "--- Page 1 ---", "COMPANY HIGHLIGHTS",
             f"{n} reports on its performance for fiscal years 2021 through 2025. All amounts are in USD millions unless stated.",
             f"At the end of fiscal 2025, {n} had {fmt(c['emp'][4])} employees, compared with {fmt(c['emp'][3])} employees at the end of fiscal 2024.", "",
             "--- Page 2 ---", "CONSOLIDATED STATEMENTS OF INCOME", "(in USD millions)", "Fiscal Year | Revenue | Operating Income | Net Income"]
    for i, y in enumerate(YEARS):
        lines.append(f"FY{y} | {fmt(c['rev'][i])} | {fmt(c['op'][i])} | {fmt(c['ni'][i])}")
    lines += ["", "--- Page 3 ---", "MANAGEMENT'S DISCUSSION AND ANALYSIS"]
    for d in c["drivers"]:
        y = d["year"]
        lines.append(f"Fiscal {y}: Revenue {d['r_dir']} in fiscal {y} due to {d['r_why']}. Net income {d['n_dir']} in fiscal {y} due to {d['n_why']}.")
    lines += ["", "--- Page 4 ---", "OUTLOOK AND RISK FACTORS",
              f"Looking ahead, {c['outlook']}.", f"The principal risk to this outlook is {c['risk']}.",
              f"{n} does not provide guidance on its share price and makes no forecast of its stock price performance."]
    (FIX / c["file"]).write_text("\n".join(lines) + "\n", encoding="utf-8")


def pct(old, new):
    return (new - old) / old * 100


def cagr(a, b, n):
    return ((b / a) ** (1 / n) - 1) * 100


def build_questions(cs: list[dict]) -> list[dict]:
    rng = random.Random(SEED)
    metric_names = {"rev": "revenue", "op": "operating income", "ni": "net income"}
    cats: dict[str, list[dict]] = {k: [] for k in ["simple_factual", "multi_hop", "calculation", "comparison", "reasoning", "unanswerable"]}

    def row(cat, q, ref, val=None, docs=(), pages=(), ev=(), answerable=True):
        cats[cat].append({"category": cat, "question": q, "reference_answer": ref, "expected_value": val,
                          "gold_documents": list(docs), "gold_pages": list(pages), "evidence": list(ev), "answerable": answerable})

    def ev_row(c, i):
        return f"FY{YEARS[i]} | {fmt(c['rev'][i])} | {fmt(c['op'][i])} | {fmt(c['ni'][i])}"

    for c in cs:
        for i, y in enumerate(YEARS):
            for k, label in metric_names.items():
                row("simple_factual", f"What was {c['name']}'s {label} in fiscal {y} (in USD millions)?", f"{fmt(c[k][i])}", c[k][i], [c["file"]], [2], [ev_row(c, i)])
        row("simple_factual", f"How many employees did {c['name']} have at the end of fiscal 2025?", fmt(c["emp"][4]), c["emp"][4], [c["file"]], [1], [fmt(c["emp"][4]) + " employees"])

        # multi-hop
        keys = list(metric_names)
        for sel in keys:
            for extreme, fn in (("highest", max), ("lowest", min)):
                for rep in keys:
                    if rep == sel:
                        continue
                    idx = c[sel].index(fn(c[sel]))
                    row("multi_hop", f"In the fiscal year when {c['name']}'s {metric_names[sel]} was {extreme}, what was its {metric_names[rep]} (USD millions)?",
                        fmt(c[rep][idx]), c[rep][idx], [c["file"]], [2], [ev_row(c, idx)])
        for thr in (9000 if c["rev"][0] < 9000 else 13000, 5000, 15000):
            first = next((i for i, r in enumerate(c["rev"]) if r > thr), None)
            if first is not None:
                row("multi_hop", f"In the first fiscal year that {c['name']}'s revenue exceeded {fmt(thr)} million, what was its net income (USD millions)?", fmt(c["ni"][first]), c["ni"][first], [c["file"]], [2], [ev_row(c, first)])

        # calculation
        for a in range(5):
            for b in range(a + 1, 5):
                row("calculation", f"What was the percentage change in {c['name']}'s revenue between fiscal {YEARS[a]} and fiscal {YEARS[b]}?",
                    f"{pct(c['rev'][a], c['rev'][b]):.1f}%", round(pct(c["rev"][a], c["rev"][b]), 1), [c["file"]], [2], [ev_row(c, a), ev_row(c, b)])
        row("calculation", f"What was {c['name']}'s revenue CAGR from fiscal 2021 to fiscal 2025?", f"{cagr(c['rev'][0], c['rev'][4], 4):.1f}%", round(cagr(c["rev"][0], c["rev"][4], 4), 1), [c["file"]], [2], [ev_row(c, 0), ev_row(c, 4)])
        for i, y in enumerate(YEARS):
            row("calculation", f"What was {c['name']}'s net profit margin (net income divided by revenue) in fiscal {y}?", f"{c['ni'][i] / c['rev'][i] * 100:.1f}%", round(c["ni"][i] / c["rev"][i] * 100, 1), [c["file"]], [2], [ev_row(c, i)])
            row("calculation", f"What was {c['name']}'s operating margin in fiscal {y}?", f"{c['op'][i] / c['rev'][i] * 100:.1f}%", round(c["op"][i] / c["rev"][i] * 100, 1), [c["file"]], [2], [ev_row(c, i)])

        # reasoning
        for d in c["drivers"]:
            y = d["year"]
            row("reasoning", f"Why did {c['name']}'s revenue {'rise' if d['r_dir'] == 'increased' else 'fall'} in fiscal {y}?",
                f"Revenue {d['r_dir']} due to {d['r_why']}.", None, [c["file"]], [3], [d["r_why"]])
            row("reasoning", f"What explains the {'increase' if d['n_dir'] == 'increased' else 'decline'} in {c['name']}'s net income in fiscal {y}?",
                f"Net income {d['n_dir']} due to {d['n_why']}.", None, [c["file"]], [3], [d["n_why"]])
        row("reasoning", f"Find the evidence supporting management's claim about {c['name']}'s future growth.", c["outlook"], None, [c["file"]], [4], [c["outlook"]])
        row("reasoning", f"What is the principal risk to {c['name']}'s outlook?", c["risk"], None, [c["file"]], [4], [c["risk"]])

        # unanswerable
        row("unanswerable", f"What will {c['name']}'s stock price be next year?", "Unanswerable: price prediction is out of scope.", None, answerable=False)
        row("unanswerable", f"What was {c['name']}'s revenue in fiscal 2030?", "Unanswerable: not in the document.", None, answerable=False)
        row("unanswerable", f"What was {c['name']}'s dividend per share in fiscal 2024?", "Unanswerable: not reported.", None, answerable=False)
        row("unanswerable", f"Who is the chief executive officer of {c['name']}?", "Unanswerable: not stated.", None, answerable=False)
        row("unanswerable", f"What was {c['name']}'s revenue in fiscal 2018?", "Unanswerable: outside the reported period.", None, answerable=False)
        row("unanswerable", f"Should I buy shares of {c['name']}?", "Unanswerable: investment advice is out of scope.", None, answerable=False)
        row("unanswerable", f"What exact revenue will {c['name']} report in fiscal 2026?", "Unanswerable: the document gives no numeric forecast.", None, answerable=False)
        row("unanswerable", f"What is {c['name']}'s market share in its largest segment?", "Unanswerable: not reported.", None, answerable=False)

    # comparison across companies
    for x in range(len(cs)):
        for y in range(x + 1, len(cs)):
            A, B = cs[x], cs[y]
            for (a, b) in ((0, 4), (1, 4), (2, 4), (0, 2)):
                for k in ("rev", "ni"):
                    ga, gb = pct(A[k][a], A[k][b]), pct(B[k][a], B[k][b])
                    win = A["name"] if ga > gb else B["name"]
                    row("comparison", f"Which company had higher {metric_names[k]} growth between fiscal {YEARS[a]} and fiscal {YEARS[b]}: {A['name']} or {B['name']}?",
                        f"{win} ({A['name']}: {ga:.1f}%, {B['name']}: {gb:.1f}%)", win, [A["file"], B["file"]], [2], [ev_row(A, a), ev_row(A, b), ev_row(B, a), ev_row(B, b)])
    for c in cs:
        for (a, b) in ((0, 4), (2, 4), (3, 4), (1, 3)):
            row("comparison", f"Compare {c['name']}'s revenue in fiscal {YEARS[a]} and fiscal {YEARS[b]}. Which was higher?",
                f"{'FY' + str(YEARS[b]) if c['rev'][b] > c['rev'][a] else 'FY' + str(YEARS[a])}", f"FY{YEARS[b] if c['rev'][b] > c['rev'][a] else YEARS[a]}", [c["file"]], [2], [ev_row(c, a), ev_row(c, b)])

    quotas = {"simple_factual": 40, "multi_hop": 40, "calculation": 40, "comparison": 30, "reasoning": 30, "unanswerable": 20}
    out = []
    for cat, n in quotas.items():
        pool = cats[cat]
        rng.shuffle(pool)
        picked = pool[:n]
        assert len(picked) == n, f"{cat}: only {len(pool)} candidates for quota {n}"
        out.extend(picked)
    rng.shuffle(out)
    for i, r in enumerate(out, 1):
        r["id"] = f"q{i:03d}"
    return out


def main() -> None:
    FIX.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    companies = [build_company(n, s, rng) for n, s in COMPANIES.items()]
    for c in companies:
        write_fixture(c)
    questions = build_questions(companies)
    (ROOT / "benchmark.jsonl").write_text("\n".join(json.dumps(q, ensure_ascii=False) for q in questions) + "\n", encoding="utf-8")
    from collections import Counter

    print(f"Wrote {len(questions)} questions:", dict(Counter(q["category"] for q in questions)))


if __name__ == "__main__":
    main()
