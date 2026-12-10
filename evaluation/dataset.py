import json
from collections import defaultdict
from pathlib import Path

BENCHMARK = Path(__file__).parent / "datasets" / "benchmark.jsonl"


def load_benchmark(path: Path = BENCHMARK) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"{path} not found — run `python evaluation/build_dataset.py`")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def stratified(rows: list[dict], limit: int | None) -> list[dict]:
    """Take `limit` rows keeping the category mix (round-robin over categories)."""
    if not limit or limit >= len(rows):
        return rows
    groups = defaultdict(list)
    for r in rows:
        groups[r["category"]].append(r)
    out, i = [], 0
    while len(out) < limit:
        progressed = False
        for g in groups.values():
            if i < len(g) and len(out) < limit:
                out.append(g[i])
                progressed = True
        if not progressed:
            break
        i += 1
    return out
