import os
import subprocess
import sys
import time

import jwt
import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_wrong_password_is_rejected(client):
    login = {"email": "wrong@example.com", "password": "secret123"}
    client.post("/register", json={"username": "Test", **login})
    assert client.post("/login", json={**login, "password": "nope"}).status_code == 401


def test_token_signed_with_old_public_key_is_rejected(client, user):
    user_id = client.get("/me", headers=user).json()["id"]
    forged = jwt.encode(
        {"sub": str(user_id), "exp": int(time.time()) + 999},
        "intellidocs_secret_key_change_me",
        algorithm="HS256",
    )
    assert client.get("/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


@pytest.mark.parametrize("key", ["", "short", "intellidocs_secret_key_change_me"])
def test_app_refuses_to_start_without_a_private_key(key):
    run = subprocess.run(
        [sys.executable, "-c", "import app.config"],
        cwd=BACKEND, env={**os.environ, "SECRET_KEY": key}, capture_output=True, text=True,
    )
    assert run.returncode != 0
    assert "SECRET_KEY" in run.stderr


def test_users_cannot_reach_each_others_documents(client, make_user, upload):
    document_id = upload().json()["document"]["id"]
    other = make_user()
    url = f"/documents/{document_id}"
    assert client.get(url, headers=other).status_code == 404
    assert client.delete(url, headers=other).status_code == 404
    assert client.post(f"{url}/regenerate", headers=other).status_code == 404
    assert client.get(f"{url}/download-notes", headers=other).status_code == 404
    assert client.post(f"{url}/chat", headers=other, json={"question": "Hi"}).status_code == 404
