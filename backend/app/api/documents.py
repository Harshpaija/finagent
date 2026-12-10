import logging

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import Document, DocumentChunk, User
from app.rag import qdrant_store
from app.rag.ingestion import process_document
from app.schemas import ChunkOut, DocumentOut
from app.services.document_service import remove_file, save_upload

router = APIRouter(prefix="/documents", tags=["documents"])
log = logging.getLogger(__name__)


def _owned(db: Session, user: User, doc_id: str) -> Document:
    doc = db.get(Document, doc_id)
    if not doc or doc.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED)
async def upload(background: BackgroundTasks, file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = await save_upload(db, user, file)
    background.add_task(process_document, doc.id)
    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(search: str | None = Query(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc())
    if search:
        stmt = stmt.where(Document.filename.ilike(f"%{search}%"))
    return db.scalars(stmt).all()


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _owned(db, user, doc_id)


@router.get("/{doc_id}/chunks", response_model=list[ChunkOut])
def get_chunks(doc_id: str, page: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _owned(db, user, doc_id)
    stmt = select(DocumentChunk).where(DocumentChunk.document_id == doc_id).order_by(DocumentChunk.chunk_index)
    if page is not None:
        stmt = stmt.where(DocumentChunk.page_number == page)
    return [ChunkOut(id=c.id, chunk_index=c.chunk_index, page_number=c.page_number, section=c.section, content=c.content) for c in db.scalars(stmt.limit(500))]


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _owned(db, user, doc_id)
    try:
        qdrant_store.delete_document(doc.id)
    except Exception as e:  # noqa: BLE001 - don't block deletion on a vector-store outage
        log.warning("Qdrant delete failed for %s: %s", doc.id, e)
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
    remove_file(doc)
    db.delete(doc)
    db.commit()
