"""Page-aware document loaders. Every loader returns [{"page": int, "text": str}]."""
import re
from pathlib import Path

PAGE_MARKER_RE = re.compile(r"^\s*-{2,}\s*Page\s+(\d+)\s*-{2,}\s*$", re.IGNORECASE | re.MULTILINE)
SYNTHETIC_PAGE_CHARS = 3000


class DocumentLoadError(ValueError):
    pass


def load_pdf(path: str) -> list[dict]:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as e:
                raise DocumentLoadError("PDF is password protected") from e
        pages = [{"page": i + 1, "text": (p.extract_text() or "")} for i, p in enumerate(reader.pages)]
    except DocumentLoadError:
        raise
    except (PyPdfError, Exception) as e:  # corrupted file
        raise DocumentLoadError(f"Could not read PDF: {e}") from e
    return pages


def _paginate(text: str) -> list[dict]:
    """Split plain text into pages using '--- Page N ---' markers, form feeds, or fixed-size windows."""
    markers = list(PAGE_MARKER_RE.finditer(text))
    if markers:
        pages = []
        for i, m in enumerate(markers):
            end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
            pages.append({"page": int(m.group(1)), "text": text[m.end():end].strip()})
        return pages
    if "\f" in text:
        return [{"page": i + 1, "text": t} for i, t in enumerate(text.split("\f"))]
    pages, buf, n = [], "", 1
    for para in re.split(r"\n\s*\n", text):
        if buf and len(buf) + len(para) > SYNTHETIC_PAGE_CHARS:
            pages.append({"page": n, "text": buf.strip()})
            n, buf = n + 1, ""
        buf += para + "\n\n"
    if buf.strip():
        pages.append({"page": n, "text": buf.strip()})
    return pages


def load_txt(path: str) -> list[dict]:
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    return _paginate(text)


def load_docx(path: str) -> list[dict]:
    import docx

    try:
        d = docx.Document(path)
    except Exception as e:
        raise DocumentLoadError(f"Could not read DOCX: {e}") from e
    lines = [p.text for p in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            lines.append(" | ".join(c.text.strip() for c in row.cells))
    return _paginate("\n\n".join(lines))


LOADERS = {"pdf": load_pdf, "txt": load_txt, "docx": load_docx}


def load_document(path: str, file_type: str) -> list[dict]:
    loader = LOADERS.get(file_type.lower())
    if not loader:
        raise DocumentLoadError(f"Unsupported file type: {file_type}")
    pages = loader(path)
    if not any(p["text"].strip() for p in pages):
        raise DocumentLoadError("Document contains no extractable text (scanned PDFs need OCR)")
    return pages
