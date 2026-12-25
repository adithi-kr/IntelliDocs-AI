import os
import shutil
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import MAX_UPLOAD_MB, UPLOAD_DIR
from app.core.deps import get_current_user
from app.crud import create_document
from app.database import get_db
from app.models.user import User
from app.routers.documents import missing_sections, serialize, stored_file_path
from app.services.openrouter_service import SECTIONS, generate_study_pack
from app.services.pdf_parser import extract_text_from_pdf

router = APIRouter(tags=["upload"])


def safe_filename(name: str) -> str:
    """Drop any folder part and keep the name short enough for the disk."""
    stem, extension = os.path.splitext(os.path.basename(name).strip())
    return stem.encode()[:200].decode(errors="ignore") + extension


# A plain `def` (not `async def`) so FastAPI runs this in a worker thread —
# the AI calls below are blocking and would otherwise freeze the whole server.
@router.post("/upload", status_code=201)
def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    filename = safe_filename(file.filename or "")

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported.")

    temp_path = os.path.join(UPLOAD_DIR, f"tmp_{uuid.uuid4().hex}.pdf")

    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        if os.path.getsize(temp_path) > MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(400, f"File is larger than {MAX_UPLOAD_MB} MB.")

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

        pack = generate_study_pack(text)

        document = create_document(
            db,
            {
                "user_id": user.id,
                "filename": filename,
                **pack,
                "pages": pages,
                "content": text,
            },
        )

        # Store as "<id>_<name>" so two uploads with the same name never clash
        os.replace(temp_path, stored_file_path(document))

        missing = len(missing_sections(document))
        ai_status = (
            "ok" if not missing else "offline" if missing == len(SECTIONS) else "partial"
        )

        return {
            "document": serialize(document),
            "ai_status": ai_status,
        }

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)
