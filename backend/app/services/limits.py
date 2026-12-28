"""Daily AI limits per user."""
from fastapi import HTTPException
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.config import DAILY_LIMITS
from app.database import today
from app.models import Usage

MESSAGES = {
    "study_packs": "You've reached today's limit of {} study packs. Please come back tomorrow.",
    "questions": "You've reached today's limit of {} questions. Please come back tomorrow.",
}


def use_one(db: Session, user_id: int, kind: str):
    """Count one use, or refuse it with a 429 error.

    Checking and counting happen in one statement, so requests sent at the same
    moment can't slip past the limit together.
    """
    limit = DAILY_LIMITS[kind]
    counted = 0
    if limit > 0:
        row = insert(Usage).values(user_id=user_id, day=today(), kind=kind, count=1)
        counted = db.execute(
            row.on_conflict_do_update(
                index_elements=["user_id", "day", "kind"],
                set_={"count": Usage.count + 1},
                where=Usage.count < limit,
            )
        ).rowcount
    db.commit()
    if not counted:
        raise HTTPException(429, MESSAGES[kind].format(limit))
