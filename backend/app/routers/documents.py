import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.config import DOWNLOAD_DIR
from app.core.deps import get_current_user
from app.crud import (
    count_documents,
    get_document_by_id,
    list_documents,
    list_subjects,
)
from app.database import get_db
from app.models import Card, User
from app.services.jobs import add_job, latest_job, serialize_job
from app.services.limits import use_one
from app.services.openrouter_service import SECTIONS, coverage_note
from app.services.passages import search_passages, stored_file_path
from app.services.pdf_generator import generate_notes_pdf

router = APIRouter(tags=["documents"])


def missing_sections(document) -> list[str]:
    """Study pack sections the AI hasn't managed to write yet."""
    return [name for name in SECTIONS if not (getattr(document, name) or "").strip()]


def serialize(document) -> dict:
    return {
        "id": document.id,
        "filename": document.filename,
        "category": document.category,
        "subject": document.subject,
        "summary": document.summary,
        "tags": document.tags,
        "pages": document.pages or 0,
    }


def serialize_full(db: Session, document) -> dict:
    cards = db.scalars(select(Card).where(Card.document_id == document.id).order_by(Card.id))
    return {
        **serialize(document),
        "notes": document.notes,
        "key_points": document.key_points,
        "viva_questions": document.viva_questions,
        "mcqs": document.mcqs,
        "missing_sections": missing_sections(document),
        "coverage_note": coverage_note(len(document.content or "")),
        "job": serialize_job(latest_job(db, document.id)),
        # Without the answers: the server marks them
        "quiz": [{"id": c.id, "question": c.question, "options": c.options} for c in cards],
    }


def get_owned_document(document_id: int, db: Session, user: User):
    document = get_document_by_id(db, document_id, user.id)
    if not document:
        raise HTTPException(404, "Document not found.")
    return document


@router.get("/documents")
def get_documents(
    q: str = Query("", max_length=200),
    subject: str = Query("", max_length=200),
    limit: int = Query(24, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    page, total = list_documents(db, user.id, q.strip(), subject, limit, offset)
    return {
        "items": [serialize(d) for d in page],
        "total": total,
        "subjects": list_subjects(db, user.id),
    }


@router.get("/documents/{document_id}")
def get_single_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return serialize_full(db, get_owned_document(document_id, db, user))


@router.get("/search")
def search(
    q: str = Query(..., min_length=2, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Search the text inside all of the user's PDFs."""
    return search_passages(db, user.id, q)


@router.delete("/documents/{document_id}")
def remove_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    document = get_owned_document(document_id, db, user)

    file_path = stored_file_path(document)
    if os.path.exists(file_path):
        os.remove(file_path)

    # The database removes its jobs, passages, cards and reviews with it
    db.delete(document)
    db.commit()
    return {"message": "Document deleted successfully"}


@router.post("/documents/{document_id}/regenerate", status_code=202)
def regenerate_document(
    document_id: int,
    everything: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Queue the missing sections again, or the whole pack with ?everything=true."""
    document = get_owned_document(document_id, db, user)
    sections = SECTIONS if everything else missing_sections(document)
    job = latest_job(db, document.id)

    if sections and not (job and serialize_job(job)["active"]):
        use_one(db, user.id, "study_packs")
        add_job(db, document.id, sections)

    return serialize_full(db, document)


@router.get("/documents/{document_id}/download-notes")
def download_notes(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    document = get_owned_document(document_id, db, user)

    base_name = os.path.splitext(document.filename)[0]
    output_path = os.path.join(DOWNLOAD_DIR, f"{uuid.uuid4().hex}.pdf")

    generate_notes_pdf(document, output_path)

    return FileResponse(
        output_path,
        media_type="application/pdf",
        filename=f"{base_name}_notes.pdf",
        # don't leave copies of people's notes on the server
        background=BackgroundTask(os.remove, output_path),
    )


@router.get("/dashboard-stats")
def dashboard_stats(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return count_documents(db, user.id)
