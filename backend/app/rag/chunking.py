"""Structure-aware chunking: page-aware, heading-aware, tables kept intact, sentence-aware splitting."""
import re

TARGET_CHARS = 800
MAX_CHARS = 1400
OVERLAP_CHARS = 120

_HEADING_RES = [
    re.compile(r"^(item\s+\d+[a-z]?\.?\s+.{3,80})$", re.I),
    re.compile(r"^(\d+(\.\d+)*\.?\s+[A-Z][^\n]{3,80})$"),
    re.compile(r"^([A-Z][A-Z0-9 ,&'\-/()]{4,80})$"),
    re.compile(r"^((consolidated|condensed)\s+.{3,60}(statements?|sheets?).{0,30})$", re.I),
    re.compile(r"^(management[’']?s discussion.{0,60})$", re.I),
]
_NUM_RE = re.compile(r"\(?\$?\d[\d,]*\.?\d*\)?%?")
_SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'])")


def is_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 90 or s.endswith((",", ";")) or (s.endswith(".") and not re.match(r"^(item\s+\d|\d+(\.\d+)*\.)", s, re.I)):
        return False
    if len(_NUM_RE.findall(s)) > 2:
        return False
    return any(r.match(s) for r in _HEADING_RES)


def is_table_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if "|" in s and s.count("|") >= 2:
        return True
    nums = _NUM_RE.findall(s)
    return len(nums) >= 3 or (len(nums) >= 2 and bool(re.search(r"\s{2,}|\t", s)))


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_RE.split(text) if s.strip()]


def _pack_sentences(text: str, target: int = TARGET_CHARS, overlap: int = OVERLAP_CHARS) -> list[str]:
    chunks, cur = [], ""
    for sent in _split_sentences(text):
        while len(sent) > MAX_CHARS:  # pathological long sentence
            if cur:
                chunks.append(cur.strip())
                cur = ""
            chunks.append(sent[:MAX_CHARS])
            sent = sent[MAX_CHARS - overlap:]
        if cur and len(cur) + len(sent) + 1 > target:
            chunks.append(cur.strip())
            tail = cur[-overlap:] if overlap else ""
            cur = (tail.split(" ", 1)[-1] + " ") if tail else ""
        cur += sent + " "
    if cur.strip():
        chunks.append(cur.strip())
    return chunks


def _blocks(page_text: str) -> list[tuple[str, str]]:
    """Yield ('heading'|'table'|'text', content) blocks for one page."""
    blocks: list[tuple[str, str]] = []
    buf: list[str] = []
    kind = "text"

    def flush():
        nonlocal buf
        if buf:
            blocks.append((kind, "\n".join(buf).strip()))
            buf = []

    for line in page_text.splitlines():
        if not line.strip():
            if kind == "text":
                flush()
            elif kind == "table":
                flush()
                kind = "text"
            continue
        if is_heading(line):
            flush()
            blocks.append(("heading", line.strip()))
            kind = "text"
        elif is_table_line(line):
            if kind != "table":
                flush()
                kind = "table"
            buf.append(line.rstrip())
        else:
            if kind == "table":
                flush()
                kind = "text"
            buf.append(line.strip())
    flush()
    return [b for b in blocks if b[1]]


def chunk_pages(pages: list[dict], document_id: str = "", document_name: str = "") -> list[dict]:
    """Return chunks: {document_id, page_number, section, chunk_index, content, metadata}."""
    chunks: list[dict] = []
    section = None
    for page in pages:
        pending_text = ""
        for kind, content in _blocks(page["text"]):
            if kind == "heading":
                section = content
                continue
            if kind == "table":
                if pending_text:
                    chunks.append(_mk(page, section, pending_text, "text"))
                    pending_text = ""
                header = f"[Table | section: {section}]\n" if section else "[Table]\n"
                if len(content) <= MAX_CHARS * 2:
                    chunks.append(_mk(page, section, header + content, "table"))
                else:  # very long table: split on row boundaries, repeat header row
                    rows = content.splitlines()
                    cur = []
                    for r in rows:
                        if sum(len(x) for x in cur) + len(r) > MAX_CHARS * 2 and cur:
                            chunks.append(_mk(page, section, header + "\n".join(cur), "table"))
                            cur = rows[:1]
                        cur.append(r)
                    if cur:
                        chunks.append(_mk(page, section, header + "\n".join(cur), "table"))
            else:
                pending_text += (" " if pending_text else "") + content
        if pending_text:
            for piece in _pack_sentences(pending_text):
                chunks.append(_mk(page, section, piece, "text"))
    for i, c in enumerate(chunks):
        c["chunk_index"] = i
        c["document_id"] = document_id
        c["metadata"]["document"] = document_name
    return [c for c in chunks if len(c["content"].strip()) >= 20]


def _mk(page: dict, section: str | None, content: str, kind: str) -> dict:
    return {
        "page_number": page["page"],
        "section": section,
        "content": content,
        "metadata": {"kind": kind},
    }
