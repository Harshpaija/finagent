"""Citation helpers: build citation payloads, parse inline [Doc, p.N] markers, validate against evidence."""
import re

INLINE_RE = re.compile(r"\[([^\[\]]+?),\s*p\.?\s*(\d+)\]")
INDEX_RE = re.compile(r"\[(\d+)\]")


def build_citations(evidence: list[dict]) -> list[dict]:
    return [
        {
            "index": i,
            "document_id": e.get("document_id", ""),
            "document": e.get("document", ""),
            "page": e.get("page", 0),
            "content": e.get("content", ""),
            "score": float(e.get("score", 0.0)),
        }
        for i, e in enumerate(evidence, 1)
    ]


def parse_inline(text: str) -> list[tuple[str, int]]:
    return [(m.group(1).strip(), int(m.group(2))) for m in INLINE_RE.finditer(text or "")]


def _norm(name: str) -> str:
    return re.sub(r"\.(pdf|txt|docx)$", "", name.strip().lower()).replace("_", " ").replace("-", " ")


def validate_inline(text: str, evidence: list[dict]) -> list[str]:
    """Return a list of error strings for inline citations that match no evidence chunk."""
    valid = {(_norm(e.get("document", "")), int(e.get("page", 0))) for e in evidence}
    errors = []
    for doc, page in parse_inline(text):
        if (_norm(doc), page) not in valid:
            errors.append(f"[{doc}, p.{page}] does not match any retrieved evidence")
    return errors


def sources_markdown(evidence: list[dict], answer: str = "") -> str:
    used = {(_norm(d), p) for d, p in parse_inline(answer)}
    seen, lines = set(), []
    for e in evidence:
        key = (e.get("document", ""), e.get("page", 0))
        if key in seen or (used and (_norm(key[0]), key[1]) not in used):
            continue
        seen.add(key)
        lines.append(f"{len(lines) + 1}. {key[0]} — Page {key[1]}")
    return "**Sources**\n\n" + "\n".join(lines) if lines else ""
