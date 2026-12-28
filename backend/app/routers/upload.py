import os
import shutil
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import MAX_UPLOAD_MB, UPLOAD_DIR
from app.core.deps import get_current_user
from app.database import get_db
from app.models import Document, User
from app.routers.documents import serialize
from app.services.jobs import add_job, serialize_job
from app.services.limits import use_one
from app.services.openrouter_service import SECTIONS
from app.services.passages import index_document, stored_file_path
from app.services.pdf_parser import extract_text_from_pdf

router = APIRouter(tags=["upload"])


def safe_filename(name: str) -> str:
    """Drop any folder part and keep the name short enough for the disk."""
    stem, extension = os.path.splitext(os.path.basename(name).strip())
    return stem.encode()[:200].decode(errors="ignore") + extension


# A plain `def` (not `async def`) so FastAPI runs this in a worker thread and
# reading a big PDF doesn't freeze the whole server.
@router.post("/upload", status_code=202)
def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Save the PDF and queue its study pack. The AI writes it in the background."""
    filename = safe_filename(file.filename or "")

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported.")

    if (file.size or 0) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB.")

    temp_path = os.path.join(UPLOAD_DIR, f"tmp_{uuid.uuid4().hex}.pdf")

    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        try:
            pdf_data = extract_text_from_pdf(temp_path)
        except Exception:  # broken PDFs can fail in many different ways
            raise HTTPException(400, "This file isn't a readable PDF.")

        text = pdf_data["text"]
        pages = pdf_data["pages"]

        if not text.strip():
            raise HTTPException(
                400,
                "No text could be read from this PDF (it may be a scanned image).",
            )

        use_one(db, user.id, "study_packs")

        document = Document(user_id=user.id, filename=filename, pages=pages, content=text)
        db.add(document)
        db.commit()

        # Store as "<id>_<name>" so two uploads with the same name never clash
        os.replace(temp_path, stored_file_path(document))
        index_document(db, document)
        job = add_job(db, document.id, SECTIONS)

        return {"document": serialize(document), "job": serialize_job(job)}

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)
