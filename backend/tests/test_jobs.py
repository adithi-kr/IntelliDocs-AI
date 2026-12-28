import httpx
import pytest
from openai import APIStatusError, APITimeoutError
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Job
from app.services import jobs
from app.services import openrouter_service as ai_service


def get(client, user, document_id):
    return client.get(f"/documents/{document_id}", headers=user).json()


def test_upload_answers_before_the_ai_starts(client, user, upload, ai):
    body = upload(finish=False).json()
    assert ai.prompts == []
    assert body["job"]["status"] == "queued" and body["job"]["active"]
    assert len(get(client, user, body["document"]["id"])["missing_sections"]) == 5
    jobs.run_next_job()


def test_sections_are_saved_one_by_one(client, user, upload, monkeypatch):
    document_id = upload(finish=False).json()["document"]["id"]
    seen = []

    def slowly(_text, _sections):
        yield "notes", {"notes": "Done first"}
        seen.append(get(client, user, document_id))
        yield "key_points", {"key_points": "Done second"}

    monkeypatch.setattr(jobs, "write_sections", slowly)
    jobs.run_next_job()
    assert seen[0]["notes"] == "Done first" and not seen[0]["key_points"]
    assert seen[0]["job"]["status"] == "running" and seen[0]["job"]["written"] == ["notes"]


def test_restart_carries_on_with_what_is_missing(client, user, upload, ai, monkeypatch):
    document_id = upload(finish=False).json()["document"]["id"]

    def stops_halfway(_text, _sections):
        yield "notes", {"notes": "Written before the crash"}
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(jobs, "write_sections", stops_halfway)
        with pytest.raises(KeyboardInterrupt):
            jobs.run_next_job()
    assert get(client, user, document_id)["job"]["status"] == "running"

    with SessionLocal() as db:
        jobs.recover_jobs(db)
    jobs.run_next_job()
    document = get(client, user, document_id)
    assert document["job"]["status"] == "done"
    assert document["notes"] == "Written before the crash"
    assert not any("study notes" in p for p in ai.prompts)


def test_only_failed_sections_are_retried(client, user, upload, ai):
    ai.fail = lambda prompt: "viva" in prompt
    document_id = upload().json()["document"]["id"]
    document = get(client, user, document_id)
    assert document["job"]["status"] == "failed"
    assert document["missing_sections"] == ["viva_questions"]

    ai.fail = lambda prompt: False
    ai.prompts.clear()
    assert client.post(f"/documents/{document_id}/regenerate", headers=user).status_code == 202
    jobs.run_next_job()
    assert get(client, user, document_id)["missing_sections"] == []
    assert len(ai.prompts) == 1


def test_failed_rebuild_keeps_the_old_pack(client, user, upload, ai):
    document_id = upload().json()["document"]["id"]
    ai.fail = lambda prompt: True
    client.post(f"/documents/{document_id}/regenerate?everything=true", headers=user)
    jobs.run_next_job()
    document = get(client, user, document_id)
    assert document["job"]["status"] == "failed"
    assert document["notes"] == "Generated text" and len(document["quiz"]) == 5


def test_pressing_the_button_twice_makes_one_job(client, user, upload):
    document_id = upload().json()["document"]["id"]
    for _ in range(3):
        client.post(f"/documents/{document_id}/regenerate?everything=true", headers=user)
    with SessionLocal() as db:
        found = db.scalars(select(Job).where(Job.document_id == document_id)).all()
        assert [j.status for j in found] == ["done", "queued"]
        # even if two requests get past the first check at the same moment
        assert jobs.add_job(db, document_id, ["notes"]).id == found[-1].id
    jobs.run_next_job()


def test_document_deleted_while_writing(client, user, upload, monkeypatch):
    document_id = upload(finish=False).json()["document"]["id"]

    def delete_first(_text, _sections):
        client.delete(f"/documents/{document_id}", headers=user)
        yield "notes", {"notes": "Too late"}

    monkeypatch.setattr(jobs, "write_sections", delete_first)
    assert jobs.run_next_job() is True
    assert jobs.run_next_job() is False


def api_error(status):
    response = httpx.Response(status, request=httpx.Request("POST", "http://ai"))
    return APIStatusError("error", response=response, body=None)


@pytest.mark.parametrize("error,tries", [
    (api_error(429), 3), (api_error(503), 3), (api_error(401), 1),
    (APITimeoutError(request=httpx.Request("POST", "http://ai")), 3),
])
def test_only_temporary_errors_are_tried_again(monkeypatch, error, tries):
    calls, pauses = [], []

    def create(**_):
        calls.append(1)
        raise error

    monkeypatch.setattr(ai_service.client.chat.completions, "create", create)
    monkeypatch.setattr(ai_service.time, "sleep", pauses.append)
    assert ai_service.generate("hi") == ""
    assert len(calls) == tries
    assert pauses == [3, 10][:tries - 1]
