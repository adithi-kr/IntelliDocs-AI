"""Quiz questions: checking what the AI wrote, and deciding when to ask again."""
from datetime import timedelta

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import Card, Document, Review

MIN_QUESTIONS = 4

# Leitner boxes: each right answer moves a question to the next box, which waits
# longer. A wrong answer sends it back to the first box.
WAIT_DAYS = [1, 3, 7, 14, 30]


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=5, max_length=1000)
    options: list[str] = Field(min_length=4, max_length=4)
    answer: str
    explanation: str = Field(default="", max_length=2000)

    @field_validator("options")
    @classmethod
    def options_differ(cls, options):
        # Models sometimes add the letter themselves
        options = [
            o[2:].strip() if o[:2].upper() in (f"{letter})", f"{letter}.") else o
            for letter, o in zip("ABCD", options)
        ]
        if not all(options) or len({o.casefold() for o in options}) < 4:
            raise ValueError("needs four different options")
        return options

    @model_validator(mode="after")
    def answer_is_an_option(self):
        letter = self.answer.strip("(). ").upper()
        if letter not in ("A", "B", "C", "D"):
            matches = [i for i, o in enumerate(self.options) if o.casefold() == self.answer.casefold()]
            if not matches:
                raise ValueError("the answer isn't one of the options")
            letter = "ABCD"[matches[0]]
        self.answer = letter
        return self


def valid_questions(data) -> list[Question]:
    """The usable questions from the AI's JSON. Broken ones are dropped."""
    items = data.get("questions") if isinstance(data, dict) else data
    questions, seen = [], set()
    for item in items if isinstance(items, list) else []:
        try:
            question = Question.model_validate(item)
        except ValidationError:
            continue
        if question.question.casefold() not in seen:
            seen.add(question.question.casefold())
            questions.append(question)
    return questions[:15]


def as_text(questions: list[Question]) -> str:
    """Plain text version, used in the PDF download."""
    return "\n\n".join(
        f"{i}. {q.question}\n"
        + "\n".join(f"{letter}) {o}" for letter, o in zip("ABCD", q.options))
        + f"\nCorrect Answer: {q.answer}"
        for i, q in enumerate(questions, 1)
    )


def replace_cards(db: Session, document_id: int, questions: list[Question]):
    db.query(Card).filter(Card.document_id == document_id).delete()
    db.add_all(
        Card(document_id=document_id, question=q.question, options=q.options,
             answer="ABCD".index(q.answer), explanation=q.explanation)
        for q in questions
    )


def record_answer(db: Session, card: Card, choice: int, day) -> bool:
    """Save an answer and move the card to its next box."""
    correct = choice == card.answer
    if not correct:
        card.box = 0
        card.due_on = day + timedelta(days=WAIT_DAYS[0])
    elif card.due_on is None or card.due_on <= day:
        # Only when it was due, so repeating it all evening doesn't count as remembering
        card.due_on = day + timedelta(days=WAIT_DAYS[card.box])
        card.box = min(card.box + 1, len(WAIT_DAYS) - 1)
    db.add(Review(card_id=card.id, correct=correct, answered_on=day))
    db.commit()
    return correct


def due_cards(user_id: int, day):
    return (
        select(Card, Document.filename)
        .join(Document, Document.id == Card.document_id)
        .where(Document.user_id == user_id, Card.due_on <= day)
        .order_by(Card.box, Card.due_on, Card.id)  # weakest first
    )


def accuracy_by_document(db: Session, user_id: int) -> list[dict]:
    right = func.sum(case((Review.correct, 1), else_=0))
    rows = db.execute(
        select(Document.id, Document.filename, func.count().label("answers"), right.label("right"))
        .join(Card, Card.document_id == Document.id)
        .join(Review, Review.card_id == Card.id)
        .where(Document.user_id == user_id)
        .group_by(Document.id)
        .order_by(right * 1.0 / func.count())
    )
    return [
        {"document_id": r.id, "filename": r.filename, "answers": r.answers,
         "percent": round(100 * r.right / r.answers)}
        for r in rows
    ]
