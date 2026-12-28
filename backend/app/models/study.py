"""Background jobs, searchable passages, quiz cards and daily usage."""
from datetime import datetime, timezone

from sqlalchemy import (
    JSON, Boolean, Column, Date, DateTime, ForeignKey, Index, Integer, String, Text, text,
)

from app.database import Base


def now():
    return datetime.now(timezone.utc)


def document_key():
    return Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)


class Job(Base):
    """One request to write (part of) a study pack: queued -> running -> done or failed."""
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True)
    document_id = document_key()
    status = Column(String, nullable=False, default="queued")
    sections = Column(JSON, nullable=False)              # what was asked for
    written = Column(JSON, nullable=False, default=list)  # what is finished so far
    created_at = Column(DateTime, nullable=False, default=now)
    finished_at = Column(DateTime)

    __table_args__ = (
        Index("jobs_by_document", "document_id", "id"),
        # The database itself allows only one unfinished job per document
        Index("one_active_job", "document_id", unique=True,
              sqlite_where=text("status IN ('queued', 'running')")),
    )


class Passage(Base):
    __tablename__ = "passages"

    id = Column(Integer, primary_key=True)
    document_id = document_key()
    page = Column(Integer)  # empty when the page isn't known
    text = Column(Text, nullable=False)

    __table_args__ = (Index("passages_by_document", "document_id"),)


class Card(Base):
    """A quiz question, and when to ask it again."""
    __tablename__ = "cards"

    id = Column(Integer, primary_key=True)
    document_id = document_key()
    question = Column(Text, nullable=False)
    options = Column(JSON, nullable=False)
    answer = Column(Integer, nullable=False)  # position of the right option
    explanation = Column(Text, nullable=False, default="")
    box = Column(Integer, nullable=False, default=0)
    due_on = Column(Date)  # empty until it is answered for the first time

    __table_args__ = (Index("cards_by_document", "document_id", "due_on"),)


class Review(Base):
    """One answer to one question."""
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True)
    card_id = Column(Integer, ForeignKey("cards.id", ondelete="CASCADE"), nullable=False, index=True)
    correct = Column(Boolean, nullable=False)
    answered_on = Column(Date, nullable=False)


class Usage(Base):
    __tablename__ = "usage"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day = Column(Date, primary_key=True)
    kind = Column(String, primary_key=True)
    count = Column(Integer, nullable=False)
