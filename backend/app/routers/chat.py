import os
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.crud import get_document_by_id
from app.database import get_db
from app.models.user import User
from app.routers.documents import stored_file_path
from app.services.openrouter_service import AIUnavailable, ask_document
from app.services.pdf_parser import PAGE_BREAK, extract_text_from_pdf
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


def document_pages(db: Session, document) -> tuple[list[str], bool]:
    """The document's text page by page, and whether the page numbers are known."""
    pages = (document.content or "").split(PAGE_BREAK)
    if len(pages) == (document.pages or 0):
        return pages, True

    # Uploaded before page breaks were stored: read the original PDF once more
    path = stored_file_path(document)
    if os.path.exists(path):
        try:
            data = extract_text_from_pdf(path)
        except Exception as e:
            print(f"Couldn't re-read document {document.id}: {e}")
        else:
            if data["text"].strip():
                document.content = data["text"]
                document.pages = data["pages"]
                db.commit()
                return data["text"].split(PAGE_BREAK), True

    return pages, False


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
