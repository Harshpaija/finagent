import os
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Document, User

ALLOWED = {
    "pdf": {"application/pdf"},
    "txt": {"text/plain"},
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/zip"},
}
GENERIC_MIME = {"application/octet-stream", ""}
MAGIC = {"pdf": b"%PDF", "docx": b"PK"}


def safe_filename(name: str) -> str:
    name = os.path.basename(name or "upload")
    return re.sub(r"[^\w.\- ()]", "_", name)[:200] or "upload"


async def save_upload(db: Session, user: User, file: UploadFile) -> Document:
    filename = safe_filename(file.filename or "")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Unsupported file type. Upload PDF, TXT or DOCX.")
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED[ext] and mime not in GENERIC_MIME:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"MIME type {mime!r} does not match .{ext}")

    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds {settings.MAX_UPLOAD_MB} MB")
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File is empty")
    if ext in MAGIC and not data.startswith(MAGIC[ext]):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"File content is not a valid {ext.upper()}")
    if ext == "txt" and b"\x00" in data[:4096]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File content is not valid text")

    folder = Path(settings.UPLOAD_DIR) / user.id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.{ext}"
    path.write_bytes(data)

    doc = Document(user_id=user.id, filename=filename, file_type=ext, file_size=len(data), processing_status="Uploading", storage_path=str(path))
    db.add(doc)
    db.commit()
    return doc


def remove_file(doc: Document) -> None:
    try:
        if doc.storage_path:
            Path(doc.storage_path).unlink(missing_ok=True)
    except OSError:
        pass
