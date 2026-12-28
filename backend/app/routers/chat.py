from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.crud import get_document_by_id
from app.database import get_db
from app.models.user import User
from app.services.limits import use_one
from app.services.openrouter_service import AIUnavailable, ask_document
from app.services.passages import document_pages
from app.services.retrieval import find_passages

router = APIRouter(tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["user", "ai", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    history: list[ChatMessage] = []


@router.post("/documents/{document_id}/chat")
def chat_with_document(
    document_id: int,
    request: ChatRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    document = get_document_by_id(db, document_id, user.id)
    if not document:
        raise HTTPException(404, "Document not found.")

    use_one(db, user.id, "questions")

    # Keep the last few turns only, so long chats don't blow the prompt size
    recent = request.history[-10:]
    conversation = "".join(
        f"{'User' if m.role == 'user' else 'Assistant'}: {m.content[:3000]}\n"
        for m in recent
    )
    previous_question = next(
        (m.content for m in reversed(recent) if m.role == "user"), ""
    )

    pages, numbered = document_pages(db, document)
    passages = find_passages(pages, request.question, previous_question, numbered)
    overview = "\n\n".join(filter(None, [document.summary, document.key_points]))

    try:
        answer, cited = ask_document(
            passages, overview[:4000], request.question, conversation
        )
    except AIUnavailable:
        raise HTTPException(503, "The AI tutor isn't responding. Please try again in a minute.")

    return {
        "document_id": document_id,
        "answer": answer,
        "sources": [
            {"page": page, "passages": [p["text"] for p in passages if p["page"] == page]}
            for page in cited
        ],
    }
