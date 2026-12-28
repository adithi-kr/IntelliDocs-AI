from sqlalchemy import func, select
from sqlalchemy.orm import Session, load_only

from app.models import Document
from app.models.user import User

# A document's text and notes can be 100,000s of characters, so lists skip them
LIST_COLUMNS = (
    Document.id, Document.filename, Document.category, Document.subject,
    Document.summary, Document.tags, Document.pages,
)


def list_documents(
    db: Session, user_id: int, keyword: str = "", subject: str = "", limit: int = 50, offset: int = 0
):
    """One page of documents, newest first, and how many there are in total."""
    query = select(Document).where(Document.user_id == user_id)
    if subject:
        query = query.where(func.coalesce(Document.subject, "General") == subject)
    if keyword:
        query = query.where(
            Document.filename.icontains(keyword, autoescape=True)
            | Document.category.icontains(keyword, autoescape=True)
            | Document.subject.icontains(keyword, autoescape=True)
            | Document.tags.icontains(keyword, autoescape=True)
        )
    total = db.scalar(select(func.count()).select_from(query.with_only_columns(Document.id).subquery()))
    page = db.scalars(
        query.options(load_only(*LIST_COLUMNS)).order_by(Document.id.desc()).limit(limit).offset(offset)
    ).all()
    return page, total


def list_subjects(db: Session, user_id: int) -> list[str]:
    subject = func.coalesce(Document.subject, "General")
    return list(db.scalars(
        select(subject).where(Document.user_id == user_id).group_by(subject).order_by(func.lower(subject))
    ))


def count_documents(db: Session, user_id: int) -> dict:
    """The dashboard totals, in one query."""
    row = db.execute(
        select(
            func.count(Document.id),
            func.count(Document.subject.distinct()),
            func.count(Document.category.distinct()),
            func.coalesce(func.sum(Document.pages), 0),
        ).where(Document.user_id == user_id)
    ).one()
    return dict(zip(("documents", "subjects", "categories", "pages"), row))


def get_document_by_id(db: Session, document_id: int, user_id: int):
    return (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == user_id)
        .first()
    )


def get_user_by_email(db: Session, email: str):
    return db.query(User).filter(User.email == email).first()


def create_user(db: Session, username: str, email: str, password: str):
    user = User(username=username, email=email, password=password)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
