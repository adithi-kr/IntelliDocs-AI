from app.database import SessionLocal
from app.models import Document
from app.services.retrieval import (
    MAX_PASSAGES,
    clean_citations,
    find_passages,
    make_passages,
)

PAGES = [f"Filler text about subject number {n}. " * 40 for n in range(1, 41)]
PAGES[29] = "Deadlock needs mutual exclusion, hold and wait, no preemption and circular wait. " * 10


def ask(client, user, document_id, question="What is a stack?", **extra):
    return client.post(
        f"/documents/{document_id}/chat", headers=user, json={"question": question, **extra}
    )


def test_finds_the_right_page_in_a_long_document():
    found = find_passages(PAGES, "What are the conditions for a deadlock?")
    assert 30 in {p["page"] for p in found}
    assert len(found) <= MAX_PASSAGES


def test_follow_up_uses_the_previous_question():
    found = find_passages(PAGES, "Explain more", "What is a deadlock?")
    assert 30 in {p["page"] for p in found}


def test_broad_question_looks_across_the_document():
    pages = [p["page"] for p in find_passages(PAGES, "Summarize this document")]
    assert pages[0] == 1 and pages[-1] == 40
    assert pages == sorted(pages)


def test_passages_keep_all_the_text():
    words = " ".join(f"w{i}" for i in range(2000))
    joined = " ".join(p["text"] for p in make_passages([words]))
    assert set(words.split()) <= set(joined.split())


def test_citations_are_tidied_and_invented_pages_removed():
    answer, pages = clean_citations("A (page 2). B [p. 99]. C [pp. 3-5]. D [p. 2, p. 4].", {2, 3, 4})
    assert answer == "A [p. 2]. B. C [p. 3, 4]. D [p. 2, 4]."
    assert pages == [2, 3, 4]


def test_ordinary_brackets_are_left_alone():
    text = "Use f(p) and (people 5) or [10]."
    assert clean_citations(text, {5, 10}) == (text, [])


def test_answer_comes_with_its_source_passage(client, user, upload):
    body = ask(client, user, upload().json()["document"]["id"]).json()
    assert body["sources"][0]["page"] == 1
    assert "last in first out" in body["sources"][0]["passages"][0]


def test_blank_question_is_rejected(client, user, upload, ai):
    document_id = upload().json()["document"]["id"]
    ai.prompts.clear()
    assert ask(client, user, document_id, "   ").status_code == 422
    assert ai.prompts == []


def test_ai_failure_is_an_error_not_an_answer(client, user, upload, ai):
    document_id = upload().json()["document"]["id"]
    ai.fail = lambda prompt: True
    assert ask(client, user, document_id).status_code == 503


def test_page_numbers_are_recovered_for_older_documents(client, user, upload, ai):
    document_id = upload(pages=("Page one text", "A queue is first in first out")).json()["document"]["id"]
    with SessionLocal() as db:
        document = db.get(Document, document_id)
        document.content = document.content.replace("\f", "\n")
        db.commit()

    ai.chat_answer = "First in, first out [p. 2]."
    body = ask(client, user, document_id, "What is a queue?").json()
    assert [s["page"] for s in body["sources"]] == [2]


def test_word_endings_do_not_matter():
    pages = [f"Filler text about subject number {n}. " * 40 for n in range(1, 41)]
    pages[11] = "The scheduler decides how a query is locked. " * 10
    for question in ("scheduling queries", "locking query"):
        assert find_passages(pages, question)[0]["page"] <= 12
        assert 12 in {p["page"] for p in find_passages(pages, question)}
