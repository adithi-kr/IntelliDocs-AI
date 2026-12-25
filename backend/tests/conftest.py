"""Tests use a temporary database and a fake AI, never your real data."""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="intellidocs-tests-")
os.environ.update(
    SECRET_KEY="test-only-key-" + "x" * 40,
    OPENROUTER_API_KEY="test",
    DATABASE_URL=f"sqlite:///{_tmp}/test.db",
    UPLOAD_DIR=f"{_tmp}/uploads",
    DOWNLOAD_DIR=f"{_tmp}/downloads",
)

import io  # noqa: E402
import itertools  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402

from app.main import app  # noqa: E402
from app.services import openrouter_service  # noqa: E402

_numbers = itertools.count(1)


class FakeAI:
    """Stands in for the AI: records prompts and fails on request."""

    def __init__(self):
        self.prompts = []
        self.fail = lambda prompt: False
        self.chat_answer = "Stacks are last in, first out [p. 1]."

    def __call__(self, prompt):
        self.prompts.append(prompt)
        if self.fail(prompt):
            return ""
        if "CURRENT QUESTION" in prompt:
            return self.chat_answer
        if "ONLY valid JSON" in prompt:
            return '```json\n{"summary":"About data","category":"CS","subject":"DSA","tags":["a","b"]}\n```'
        return "Generated text"


@pytest.fixture
def ai(monkeypatch):
    fake = FakeAI()
    monkeypatch.setattr(openrouter_service, "generate", fake)
    return fake


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def make_user(client):
    def make():
        login = {"email": f"user{next(_numbers)}@example.com", "password": "secret123"}
        assert client.post("/register", json={"username": "Test", **login}).status_code == 201
        token = client.post("/login", json=login).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}
    return make


@pytest.fixture
def user(make_user):
    return make_user()


def make_pdf(pages):
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for page in pages:
        y = 800
        for start in range(0, len(page), 90):
            pdf.drawString(40, y, page[start:start + 90])
            y -= 12
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


@pytest.fixture
def upload(client, user, ai):
    def send(pages=("A stack is last in first out.",), name="notes.pdf", data=None, headers=None):
        return client.post(
            "/upload",
            headers=headers or user,
            files={"file": (name, data or make_pdf(pages), "application/pdf")},
        )
    return send
