"""The text of a document, page by page, and search across all of a user's PDFs."""
import os
import re

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import UPLOAD_DIR
from app.models import Document, Passage
from app.services.pdf_parser import PAGE_BREAK, extract_text_from_pdf
from app.services.retrieval import make_passages


def stored_file_path(document) -> str:
    """Where the original upload for a document lives on disk."""
    return os.path.join(UPLOAD_DIR, f"{document.id}_{document.filename}")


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


def index_document(db: Session, document):
    """Make a document's text searchable."""
    pages, numbered = document_pages(db, document)
    db.add_all(
        Passage(document_id=document.id, page=p["page"], text=p["text"])
        for p in make_passages(pages, numbered)
    )
    db.commit()


def index_missing(db: Session):
    """Index documents uploaded before search inside PDFs existed."""
    missing = db.scalars(
        select(Document).where(~select(Passage.id).where(Passage.document_id == Document.id).exists())
    ).all()
    for document in missing:
        index_document(db, document)


# Marks around matching words. The page turns them into highlights itself, so
# text from a PDF is never treated as HTML.
START, END = "\x02", "\x03"

SEARCH = text(
    """
    SELECT p.document_id, d.filename, p.page,
           snippet(passages_fts, 0, :start, :end, '…', 28) AS snippet
    FROM passages_fts
    JOIN passages p ON p.id = passages_fts.rowid
    JOIN documents d ON d.id = p.document_id
    WHERE passages_fts MATCH :query AND d.user_id = :user_id
    ORDER BY bm25(passages_fts) LIMIT :limit
    """
)


def search_passages(db: Session, user_id: int, keyword: str, limit: int = 10) -> list[dict]:
    words = re.findall(r"[^\W_]+", keyword)[:10]
    if not words:
        return []
    # Quoting each word keeps FTS5 from reading words like OR and NOT as commands.
    # The * lets the last word match while it is still being typed.
    query = " ".join(f'"{w}"' for w in words) + "*"

    results, seen = [], set()
    rows = db.execute(SEARCH, {
        "query": query, "user_id": user_id, "limit": limit * 3, "start": START, "end": END,
    })
    for row in rows.mappings():
        # Passages overlap, so the same page can match twice
        place = (row["document_id"], row["page"])
        if row["page"] and place in seen:
            continue
        seen.add(place)
        parts = re.split(f"{START}(.*?){END}", " ".join(row["snippet"].split()))
        results.append({
            "document_id": row["document_id"],
            "filename": row["filename"],
            "page": row["page"],
            # every second part is a matching word
            "snippet": [{"text": t, "match": i % 2 == 1} for i, t in enumerate(parts) if t],
        })
    return results[:limit]
