import json
from datetime import timedelta

import pytest

from app.database import SessionLocal, today
from app.models import Card
from app.services.openrouter_service import parse_json
from app.services.quiz import WAIT_DAYS, record_answer, valid_questions

GOOD = {"question": "What is a stack?", "options": ["LIFO", "FIFO", "Tree", "Graph"], "answer": "A"}


@pytest.fixture
def quiz(client, user, upload):
    document_id = upload().json()["document"]["id"]
    return client.get(f"/documents/{document_id}", headers=user).json()["quiz"]


def answer(client, user, card, choice):
    return client.post(f"/cards/{card['id']}/answer", json={"choice": choice}, headers=user)


def make_due(card_id):
    with SessionLocal() as db:
        db.get(Card, card_id).due_on = today()
        db.commit()


@pytest.mark.parametrize("change", [
    {"options": ["a", "b", "c"]}, {"options": ["a", "a", "b", "c"]}, {"options": ["a", "", "b", "c"]},
    {"answer": "E"}, {"answer": ""}, {"answer": None}, {"question": ""}, {"options": "abcd"},
])
def test_broken_questions_are_dropped(change):
    assert len(valid_questions({"questions": [GOOD, {**GOOD, "question": "Another one?", **change}]})) == 1


def test_small_mistakes_are_fixed():
    [q] = valid_questions([{**GOOD, "options": ["A) LIFO", "B) FIFO", "C) Tree", "D) Graph"], "answer": "fifo"}])
    assert q.options == ["LIFO", "FIFO", "Tree", "Graph"] and q.answer == "B"


@pytest.mark.parametrize("data", [None, "text", {}, {"questions": None}, [1, None]])
def test_nonsense_gives_no_questions(data):
    assert valid_questions(data) == []


def test_json_is_found_inside_chatter():
    for reply in ('Sure! ```json\n[{"a": 1}]\n``` Enjoy', 'Sure! [{"a": 1}] Enjoy', '[{"a": 1}]'):
        assert parse_json(reply) == [{"a": 1}]


def test_unusable_quiz_can_be_retried(client, user, upload, ai):
    ai.quiz = json.dumps({"questions": [GOOD]})
    document_id = upload().json()["document"]["id"]
    document = client.get(f"/documents/{document_id}", headers=user).json()
    assert document["missing_sections"] == ["mcqs"]
    assert len([p for p in ai.prompts if "MCQs" in p]) == 2


def test_quiz_does_not_give_away_the_answers(quiz):
    assert set(quiz[0]) == {"id", "question", "options"}


def test_right_answers_wait_longer_each_time(quiz):
    day = today()
    with SessionLocal() as db:
        card = db.get(Card, quiz[0]["id"])
        waits = []
        for _ in range(7):
            record_answer(db, card, card.answer, day)
            waits.append((card.due_on - day).days)
            day = card.due_on
        assert waits == [*WAIT_DAYS, 30, 30]
        record_answer(db, card, 0, day)
        assert (card.due_on - day).days == 1 and card.box == 0


def test_repeating_on_the_same_day_does_not_count(quiz):
    day = today()
    with SessionLocal() as db:
        card = db.get(Card, quiz[0]["id"])
        for _ in range(3):
            record_answer(db, card, card.answer, day)
        assert card.due_on == day + timedelta(days=1)


def test_answers_are_marked_by_the_server(client, user, quiz):
    assert answer(client, user, quiz[0], 1).json() == {
        "correct": True, "answer": 1, "explanation": "It says so.", "again_in_days": 1}
    assert answer(client, user, quiz[1], 0).json()["correct"] is False
    assert answer(client, user, quiz[1], 4).status_code == 422


def test_others_cannot_answer_your_questions(client, make_user, quiz):
    assert answer(client, make_user(), quiz[0], 1).status_code == 404


def test_revision_shows_due_questions_weakest_first(client, user, quiz):
    assert client.get("/revision", headers=user).json() == {"due": 0, "cards": [], "accuracy": []}
    answer(client, user, quiz[0], 1)  # right
    answer(client, user, quiz[1], 0)  # wrong
    assert client.get("/revision", headers=user).json()["due"] == 0  # tomorrow
    make_due(quiz[0]["id"])
    make_due(quiz[1]["id"])
    body = client.get("/revision", headers=user).json()
    assert [c["id"] for c in body["cards"]] == [quiz[1]["id"], quiz[0]["id"]]
    assert body["accuracy"][0]["percent"] == 50
