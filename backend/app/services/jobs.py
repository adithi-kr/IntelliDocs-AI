"""Writes study packs in the background.

Jobs live in the database, not in memory, so nothing is lost if the server
stops: on the next start, unfinished jobs go back in the queue and carry on with
the sections that are still missing. This assumes one server process.
"""
import threading

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import JOB_WORKERS
from app.database import SessionLocal
from app.models import Document, Job
from app.models.study import now
from app.services.openrouter_service import write_sections
from app.services.quiz import replace_cards

ACTIVE = ("queued", "running")

_wake = threading.Event()
_stop = threading.Event()


def latest_job(db: Session, document_id: int) -> Job | None:
    return db.scalars(
        select(Job).where(Job.document_id == document_id).order_by(Job.id.desc()).limit(1)
    ).first()


def add_job(db: Session, document_id: int, sections) -> Job:
    """Queue a job. If the document already has an unfinished one, return that."""
    job = Job(document_id=document_id, sections=list(sections))
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return latest_job(db, document_id)
    _wake.set()
    return job


def claim_job(db: Session) -> Job | None:
    """Take the oldest queued job. Two workers can never take the same one."""
    while True:
        job_id = db.scalars(
            select(Job.id).where(Job.status == "queued").order_by(Job.id).limit(1)
        ).first()
        if job_id is None:
            return None
        taken = db.execute(
            update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running")
        ).rowcount
        db.commit()
        if taken:
            return db.get(Job, job_id, populate_existing=True)


def save_section(db: Session, job_id: int, name: str, fields: dict) -> bool:
    """Save one finished section. False if the document was deleted meanwhile."""
    job = db.get(Job, job_id, populate_existing=True)
    document = db.get(Document, job.document_id, populate_existing=True) if job else None
    if not document:
        return False
    questions = fields.pop("questions", None)
    if questions:
        replace_cards(db, document.id, questions)
    for field, value in fields.items():
        setattr(document, field, value)
    job.written = [*job.written, name]
    db.commit()
    return True


def run_next_job() -> bool:
    """Do one job. Returns False when there is nothing to do."""
    with SessionLocal() as db:
        job = claim_job(db)
        if job is None:
            return False
        job_id, document_id = job.id, job.document_id
        left = [s for s in job.sections if s not in job.written]
        document = db.get(Document, document_id)
        if document is None:  # deleted a moment ago
            return True
        content = document.content or ""
        db.rollback()  # don't hold the database while the AI is writing

        try:
            for name, fields in write_sections(content, left):
                if fields and not save_section(db, job_id, name, fields):
                    return True
        except Exception as e:
            db.rollback()
            print(f"Job {job_id} stopped: {e!r}")

        job = db.get(Job, job_id, populate_existing=True)
        if job:
            job.status = "done" if set(job.sections) <= set(job.written) else "failed"
            job.finished_at = now()
            db.commit()
        return True


def recover_jobs(db: Session):
    """Jobs that were running when the server stopped go back in the queue."""
    db.execute(update(Job).where(Job.status == "running").values(status="queued"))
    db.commit()


def _work():
    while not _stop.is_set():
        try:
            if run_next_job():
                continue
        except Exception as e:
            print(f"Worker error: {e!r}")
        _wake.clear()
        _wake.wait(timeout=5)


def start_workers():
    with SessionLocal() as db:
        recover_jobs(db)
    _stop.clear()
    for number in range(JOB_WORKERS):
        threading.Thread(target=_work, name=f"study-pack-{number}", daemon=True).start()


def stop_workers():
    _stop.set()
    _wake.set()


def serialize_job(job: Job | None) -> dict | None:
    if job is None:
        return None
    return {
        "status": job.status,
        "active": job.status in ACTIVE,
        "sections": job.sections,
        "written": job.written,
    }
