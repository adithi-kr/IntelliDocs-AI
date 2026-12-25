import os

import pytest

from app.config import DOWNLOAD_DIR
from app.services import openrouter_service as ai_service


def test_upload_creates_full_study_pack(client, user, upload):
    body = upload().json()
    assert body["ai_status"] == "ok"
    document = client.get(f"/documents/{body['document']['id']}", headers=user).json()
    assert document["subject"] == "DSA"
    assert document["tags"] == "a,b"
    assert document["missing_sections"] == []


@pytest.mark.parametrize("name,data", [("a.txt", b"hello"), ("a.pdf", b"%PDF-1.4 junk")])
def test_bad_files_are_rejected(upload, name, data):
    assert upload(name=name, data=data).status_code == 400


def test_very_long_filename_is_shortened(upload):
    response = upload(name="é" * 240 + ".pdf")
    assert response.status_code == 201
    assert len(response.json()["document"]["filename"].encode()) <= 204


def test_only_failed_sections_are_retried(client, user, upload, ai):
    ai.fail = lambda prompt: "MCQs" in prompt
    body = upload().json()
    assert body["ai_status"] == "partial"
    url = f"/documents/{body['document']['id']}"
    assert client.get(url, headers=user).json()["missing_sections"] == ["mcqs"]

    ai.fail = lambda prompt: False
    ai.prompts.clear()
    document = client.post(f"{url}/regenerate", headers=user).json()
    assert document["missing_sections"] == []
    assert len(ai.prompts) == 1


def test_failed_rebuild_keeps_the_old_pack(client, user, upload, ai):
    url = f"/documents/{upload().json()['document']['id']}"
    ai.fail = lambda prompt: True
    response = client.post(f"{url}/regenerate?everything=true", headers=user)
    assert response.status_code == 503
    assert client.get(url, headers=user).json()["notes"] == "Generated text"


def test_offline_ai_still_saves_the_document(client, user, upload, ai):
    ai.fail = lambda prompt: True
    body = upload().json()
    assert body["ai_status"] == "offline"
    assert client.get(f"/documents/{body['document']['id']}", headers=user).status_code == 200


def test_notes_cover_a_long_document_to_the_end(ai):
    text = "START " + "filler " * 14_000 + "THE-END"
    ai_service.generate_study_pack(text, ["notes", "mcqs"])
    notes = [p for p in ai.prompts if "study notes" in p]
    assert len(notes) == 3
    assert "START" in notes[0] or any("START" in p for p in notes)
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


def test_search_treats_percent_as_a_normal_character(client, user, upload):
    upload()
    assert client.get("/search", params={"keyword": "%"}, headers=user).json() == []
    assert len(client.get("/search", params={"keyword": "NOTES"}, headers=user).json()) == 1
