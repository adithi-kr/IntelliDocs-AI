from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db, today
from app.models import Card, Document, User
from app.services.quiz import accuracy_by_document, due_cards, record_answer

router = APIRouter(tags=["revision"])


class Answer(BaseModel):
    choice: int = Field(ge=0, le=3)


@router.post("/cards/{card_id}/answer")
def answer_card(
    card_id: int,
    answer: Answer,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Mark an answer and plan when to ask the question again."""
    card = db.scalars(
        select(Card).join(Document, Document.id == Card.document_id)
        .where(Card.id == card_id, Document.user_id == user.id)
    ).first()
    if not card:
        raise HTTPException(404, "Question not found.")

    day = today()
    correct = record_answer(db, card, answer.choice, day)
    return {
        "correct": correct,
        "answer": card.answer,
        "explanation": card.explanation,
        "again_in_days": (card.due_on - day).days,
    }


@router.get("/revision")
def revision(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Questions due today across all documents, weakest first."""
    due = due_cards(user.id, today())
    return {
        "due": db.scalar(select(func.count()).select_from(due.with_only_columns(Card.id).order_by(None).subquery())),
        "cards": [
            {"id": card.id, "question": card.question, "options": card.options,
             "document_id": card.document_id, "filename": filename}
            for card, filename in db.execute(due.limit(20))
        ],
        "accuracy": accuracy_by_document(db, user.id),
    }
