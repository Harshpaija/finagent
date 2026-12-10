"""Ingestion pipeline: load -> clean -> metadata -> chunk -> embed -> Qdrant -> PostgreSQL."""
import logging
import re

from app.database.session import SessionLocal
from app.models import Document, DocumentChunk
from app.rag import qdrant_store
from app.rag.chunking import chunk_pages
from app.rag.embeddings import get_embedder
from app.rag.loaders import DocumentLoadError, load_document

log = logging.getLogger(__name__)

_FY_RE = re.compile(r"(?:fiscal\s+year|FY)\s*['’]?\s*(20\d{2}|\d{2})", re.I)
_COMPANY_RE = re.compile(r"^\s*([A-Z][A-Za-z0-9&.,' -]{2,60}(?:Inc\.?|Corp\.?|Corporation|Ltd\.?|Limited|PLC|Co\.?|Company|Group))", re.M)


def clean_text(text: str) -> str:
    text = text.replace(" ", " ").replace("​", "")
    text = re.sub(r"-\n(?=[a-z])", "", text)  # de-hyphenate line wraps
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text)


def extract_metadata(pages: list[dict], filename: str) -> dict:
    head = "\n".join(p["text"] for p in pages[:3])
    meta: dict = {}
    m = _COMPANY_RE.search(head)
    if m:
        meta["company"] = m.group(1).strip()
    years = sorted({y if len(y) == 4 else "20" + y for y in _FY_RE.findall(head)})
    if not years:
        years = sorted(set(re.findall(r"\b(20\d{2})\b", filename + " " + head[:1500])))[-3:]
    if years:
        meta["fiscal_years"] = years
    return meta


def _set_status(doc_id: str, status: str, **fields) -> None:
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        if doc:
            doc.processing_status = status
            for k, v in fields.items():
                setattr(doc, k, v)
            db.commit()


def process_document(doc_id: str) -> None:
    """Run the full pipeline (blocking; invoked from a background task)."""
    try:
        with SessionLocal() as db:
            doc = db.get(Document, doc_id)
            if not doc:
                return
            path, ftype, fname, user_id = doc.storage_path, doc.file_type, doc.filename, doc.user_id

        _set_status(doc_id, "Processing")
        pages = load_document(path, ftype)
        for p in pages:
            p["text"] = clean_text(p["text"])
        meta = extract_metadata(pages, fname)
        _set_status(doc_id, "Chunking", page_count=len(pages), doc_metadata=meta)

        chunks = chunk_pages(pages, document_id=doc_id, document_name=fname)
        if not chunks:
            raise DocumentLoadError("No usable text chunks were produced")

        _set_status(doc_id, "Embedding")
        vectors = get_embedder().embed_documents([c["content"] for c in chunks])

        _set_status(doc_id, "Indexing")
        rows = [
            DocumentChunk(
                document_id=doc_id,
                user_id=user_id,
                chunk_index=c["chunk_index"],
                page_number=c["page_number"],
                section=c["section"],
                content=c["content"],
                chunk_metadata={**c["metadata"], **meta},
            )
            for c in chunks
        ]
        with SessionLocal() as db:
            db.add_all(rows)
            db.commit()
            payload = [
                {
                    "id": r.id,
                    "document_id": doc_id,
                    "user_id": user_id,
                    "document_name": fname,
                    "page_number": r.page_number,
                    "section": r.section,
                    "chunk_index": r.chunk_index,
                    "content": r.content,
                }
                for r in rows
            ]
        qdrant_store.upsert_chunks(payload, vectors)
        _set_status(doc_id, "Ready", error_message=None)
    except DocumentLoadError as e:
        log.warning("Document %s rejected: %s", doc_id, e)
        _set_status(doc_id, "Failed", error_message=str(e))
    except Exception as e:  # noqa: BLE001
        log.exception("Document %s failed", doc_id)
        _set_status(doc_id, "Failed", error_message=f"{type(e).__name__}: {e}"[:500])
