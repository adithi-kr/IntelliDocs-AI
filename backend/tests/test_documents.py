import os

import pytest
from sqlalchemy import event

from app.config import DOWNLOAD_DIR
from app.database import engine
from app.services import openrouter_service as ai_service


def test_upload_creates_full_study_pack(client, user, upload):
    response = upload()
    assert response.status_code == 202
    document = client.get(f"/documents/{response.json()['document']['id']}", headers=user).json()
    assert document["subject"] == "DSA"
    assert document["tags"] == "a,b"
    assert document["missing_sections"] == []
    assert document["job"]["status"] == "done"
    assert len(document["quiz"]) == 5


@pytest.mark.parametrize("name,data", [("a.txt", b"hello"), ("a.pdf", b"%PDF-1.4 junk")])
def test_bad_files_are_rejected(upload, name, data):
    assert upload(name=name, data=data).status_code == 400


def test_very_long_filename_is_shortened(upload):
    response = upload(name="é" * 240 + ".pdf")
    assert response.status_code == 202
    assert len(response.json()["document"]["filename"].encode()) <= 204


def test_notes_cover_a_long_document_to_the_end(ai):
    text = "START " + "filler " * 14_000 + "THE-END"
    written = dict(ai_service.write_sections(text, ["notes", "mcqs"]))
    assert set(written) == {"notes", "mcqs"}
    notes = [p for p in ai.prompts if "study notes" in p]
    assert len(notes) == 3
    assert any("START" in p for p in notes)
    assert any("THE-END" in p for p in notes)
    assert any("THE-END" in p for p in ai.prompts if "MCQs" in p)
    assert max(map(len, ai.prompts)) < 45_000
    assert ai_service.coverage_note(len(text))
    assert ai_service.coverage_note(21_000) == ""


def test_download_leaves_no_copy_on_the_server(client, user, upload):
    document_id = upload().json()["document"]["id"]
    response = client.get(f"/documents/{document_id}/download-notes", headers=user)
    assert response.content.startswith(b"%PDF")
    assert "notes_notes.pdf" in response.headers["content-disposition"]
    assert os.listdir(DOWNLOAD_DIR) == []


# ---------- Lists ----------

def test_list_is_paged_and_filtered(client, user, upload):
    for n in range(5):
        upload(name=f"chapter {n}.pdf")

    def titles(**params):
        body = client.get("/documents", params=params, headers=user).json()
        return [d["filename"] for d in body["items"]], body["total"]

    assert titles(limit=2) == (["chapter 4.pdf", "chapter 3.pdf"], 5)
    assert titles(limit=2, offset=4) == (["chapter 0.pdf"], 5)
    assert titles(q="CHAPTER 3") == (["chapter 3.pdf"], 1)
    assert titles(q="%") == ([], 0)
    assert titles(subject="DSA")[1] == 5
    assert titles(subject="Maths") == ([], 0)
    assert client.get("/documents", params={"limit": 1000}, headers=user).status_code == 422


def test_dashboard_totals(client, user, upload):
    assert client.get("/dashboard-stats", headers=user).json() == {
        "documents": 0, "subjects": 0, "categories": 0, "pages": 0}
    upload(pages=("one", "two"))
    upload()
    assert client.get("/dashboard-stats", headers=user).json() == {
        "documents": 2, "subjects": 1, "categories": 1, "pages": 3}


def test_lists_never_load_the_full_text(client, user, upload):
    upload()
    queries = []

    def record(_conn, _cursor, statement, *_):
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        client.get("/documents", headers=user)
        client.get("/dashboard-stats", headers=user)
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert queries
    assert not [q for q in queries if "documents.content" in q or "documents.notes" in q]


# ---------- Search inside PDFs ----------

def search(client, user, q):
    return client.get("/search", params={"q": q}, headers=user).json()


def test_search_finds_the_page_and_marks_the_words(client, user, upload):
    upload(pages=("Stacks and queues", "Deadlocks need circular wait"), name="os.pdf")
    [result] = search(client, user, "deadlock")
    assert (result["filename"], result["page"]) == ("os.pdf", 2)
    assert [s["text"] for s in result["snippet"] if s["match"]] == ["Deadlocks"]
    assert search(client, user, "circ")  # still typing
    assert search(client, user, "deadlock stacks") == []


def test_search_only_covers_your_own_documents(client, make_user, user, upload):
    upload(pages=("secret recipe",))
    assert search(client, make_user(), "secret") == []


@pytest.mark.parametrize("q", ['"', "a OR", "NEAR(", "x*", "%%", "NOT NOT", "text:stack", "-stack"])
def test_search_symbols_are_harmless(client, user, upload, q):
    upload()
    assert client.get("/search", params={"q": q}, headers=user).status_code in (200, 422)


def test_deleting_a_document_removes_everything(client, user, upload):
    document_id = upload().json()["document"]["id"]
    card = client.get(f"/documents/{document_id}", headers=user).json()["quiz"][0]
    client.post(f"/cards/{card['id']}/answer", json={"choice": 0}, headers=user)
    assert client.delete(f"/documents/{document_id}", headers=user).status_code == 200
    assert search(client, user, "stack") == []
    with engine.connect() as c:
        for table in ("passages", "cards", "jobs"):
            assert c.exec_driver_sql(
                f"SELECT COUNT(*) FROM {table} WHERE document_id = {document_id}").scalar() == 0
        assert c.exec_driver_sql(
            f"SELECT COUNT(*) FROM reviews WHERE card_id = {card['id']}").scalar() == 0
        c.exec_driver_sql("INSERT INTO passages_fts(passages_fts) VALUES('integrity-check')")


# ---------- Daily limits ----------

def test_daily_limits(client, user, upload, monkeypatch):
    monkeypatch.setattr("app.services.limits.DAILY_LIMITS", {"study_packs": 2, "questions": 1})
    codes = [upload().status_code for _ in range(3)]
    assert codes == [202, 202, 429]
    document_id = client.get("/documents", headers=user).json()["items"][0]["id"]
    ask = [client.post(f"/documents/{document_id}/chat", headers=user, json={"question": "What is a stack?"}).status_code
           for _ in range(2)]
    assert ask == [200, 429]


def test_unreadable_files_do_not_use_up_the_limit(upload, monkeypatch):
    monkeypatch.setattr("app.services.limits.DAILY_LIMITS", {"study_packs": 1, "questions": 1})
    assert upload(data=b"%PDF-1.4 junk").status_code == 400
    assert upload().status_code == 202
