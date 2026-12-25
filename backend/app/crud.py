from sqlalchemy.orm import Session

from app.models import Document
from app.models.user import User


def create_document(db: Session, data: dict):
    document = Document(
        user_id=data["user_id"],
        filename=data["filename"],
        category=data["category"],
        subject=data["subject"],
        summary=data["summary"],
        notes=data["notes"],
        key_points=data["key_points"],
        viva_questions=data["viva_questions"],
        mcqs=data["mcqs"],
        tags=",".join(data["tags"]),
        pages=data["pages"],
        content=data["content"],
    )

    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def update_study_pack(db: Session, document, pack: dict):
    """Save newly generated sections. Failed (empty) ones never replace old text."""
    if pack.get("summary"):
        document.summary = pack["summary"]
        document.category = pack["category"]
        document.subject = pack["subject"]
        document.tags = ",".join(pack["tags"])

    for name in ("notes", "key_points", "viva_questions", "mcqs"):
        if pack.get(name):
            setattr(document, name, pack[name])

    db.commit()
    db.refresh(document)
    return document


def get_documents(db: Session, user_id: int):
    return (
        db.query(Document)
        .filter(Document.user_id == user_id)
        .order_by(Document.id.desc())
        .all()
    )


def get_document_by_id(db: Session, document_id: int, user_id: int):
    return (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == user_id)
        .first()
    )


def search_documents(db: Session, keyword: str, user_id: int):
    return (
        db.query(Document)
        .filter(Document.user_id == user_id)
        .filter(
            Document.filename.icontains(keyword, autoescape=True)
            | Document.category.icontains(keyword, autoescape=True)
            | Document.subject.icontains(keyword, autoescape=True)
            | Document.tags.icontains(keyword, autoescape=True)
        )
        .order_by(Document.id.desc())
        .all()
    )


def delete_document(db: Session, document):
    db.delete(document)
    db.commit()


def get_user_by_email(db: Session, email: str):
    return db.query(User).filter(User.email == email).first()


def create_user(db: Session, username: str, email: str, password: str):
    user = User(username=username, email=email, password=password)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
