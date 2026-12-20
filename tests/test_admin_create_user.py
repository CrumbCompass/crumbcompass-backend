"""
Admin "Create user" (C-1): POST /users creates the Supabase Auth login with the
secret key, then the profile. GoTrue is faked; nothing leaves the process.
"""
import httpx
import pytest

from app.core.config import settings
from app.core.security import auth_client
from app.models import User

API = "/api/v1"
SECRET = "sb_secret_test"
BODY = {
    "username": "newbaker",
    "email": "new.baker@example.dk",
    "password": "A-good-passw0rd",
    "profilePicture": 3,
    "isAdmin": False,
}


class FakeAdminGoTrue:
    def __init__(self):
        self.calls = []
        self.create_response = (200, {"id": "new-uuid", "email": BODY["email"], "user_metadata": {}})

    async def request(self, method, path, *, token=None, json=None, params=None, api_key=None):
        self.calls.append({"method": method, "path": path, "token": token, "json": json, "api_key": api_key})
        if (method, path) == ("POST", "/admin/users"):
            status, body = self.create_response
            return httpx.Response(status, json=body)
        return httpx.Response(200, json={})


@pytest.fixture
def gotrue(monkeypatch):
    fake = FakeAdminGoTrue()
    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_test")
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", SECRET)
    monkeypatch.setattr(auth_client, "_auth_request", fake.request)
    return fake


def test_admin_creates_a_confirmed_user_with_the_secret_key(client, as_admin, gotrue, db):
    r = client.post(f"{API}/users", json=BODY)
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["username"] == "newbaker"
    assert data["email"] == "new.baker@example.dk"
    assert data["profilePicture"] == 3
    assert "password" not in data and "password_hash" not in data

    assert gotrue.calls == [{
        "method": "POST", "path": "/admin/users", "token": None, "api_key": SECRET,
        "json": {
            "email": "new.baker@example.dk", "password": "A-good-passw0rd",
            "email_confirm": True, "user_metadata": {"username": "newbaker"},
        },
    }]
    user = db.query(User).filter(User.email == "new.baker@example.dk").one()
    assert user.is_admin is False
    assert user.password_hash == ""


def test_trailing_slash_works_too(client, as_admin, gotrue):
    assert client.post(f"{API}/users/", json=BODY).status_code == 201


def test_admin_can_create_an_admin(client, as_admin, gotrue, db):
    r = client.post(f"{API}/users", json={**BODY, "isAdmin": True})
    assert r.status_code == 201, r.text
    assert db.query(User).filter(User.email == BODY["email"]).one().is_admin is True


def test_non_admin_gets_403_and_nothing_is_created(client, as_user, gotrue, db):
    r = client.post(f"{API}/users", json={**BODY, "isAdmin": True})
    assert r.status_code == 403
    assert gotrue.calls == []
    assert db.query(User).filter(User.email == BODY["email"]).first() is None


def test_anonymous_gets_401(client, gotrue):
    assert client.post(f"{API}/users", json=BODY).status_code == 401
    assert gotrue.calls == []


def test_taken_username_is_409_before_calling_supabase(client, as_admin, gotrue, db):
    existing = db.query(User).first()
    r = client.post(f"{API}/users", json={**BODY, "username": existing.username})
    assert r.status_code == 409
    assert gotrue.calls == []


def test_taken_email_is_409_before_calling_supabase(client, as_admin, gotrue):
    r = client.post(f"{API}/users", json={**BODY, "email": "maja.l@example.dk"})
    assert r.status_code == 409
    assert gotrue.calls == []


def test_email_already_in_supabase_auth_is_409(client, as_admin, gotrue, db):
    gotrue.create_response = (422, {"code": "email_exists", "msg": "A user with this email address has already been registered"})
    r = client.post(f"{API}/users", json=BODY)
    assert r.status_code == 409
    assert db.query(User).filter(User.email == BODY["email"]).first() is None


def test_supabase_rejection_is_400_with_its_message(client, as_admin, gotrue):
    gotrue.create_response = (422, {"code": "weak_password", "msg": "Password is known to be weak"})
    r = client.post(f"{API}/users", json=BODY)
    assert r.status_code == 400
    assert "weak" in r.json()["detail"]


def test_refused_secret_key_is_503(client, as_admin, gotrue):
    gotrue.create_response = (401, {"message": "Invalid API key"})
    assert client.post(f"{API}/users", json=BODY).status_code == 503


def test_missing_secret_key_is_503_without_calling_supabase(client, as_admin, gotrue, monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "")
    r = client.post(f"{API}/users", json=BODY)
    assert r.status_code == 503
    assert "SUPABASE_SECRET_KEY" in r.json()["detail"]
    assert gotrue.calls == []


@pytest.mark.parametrize("change", [
    {"password": "short"},
    {"username": "x" * 25},
    {"username": ""},
    {"email": "not-an-email"},
    {"profilePicture": 0},
])
def test_invalid_body_is_422_without_calling_supabase(client, as_admin, gotrue, change):
    assert client.post(f"{API}/users", json={**BODY, **change}).status_code == 422
    assert gotrue.calls == []


def test_profile_save_failure_deletes_the_supabase_login(client, as_admin, gotrue, monkeypatch):
    from sqlalchemy.orm import Session

    def boom(self):
        raise RuntimeError("db down")

    monkeypatch.setattr(Session, "commit", boom)
    r = client.post(f"{API}/users", json=BODY)
    assert r.status_code == 500
    assert gotrue.calls[-1]["method"] == "DELETE"
    assert gotrue.calls[-1]["path"] == "/admin/users/new-uuid"
    assert gotrue.calls[-1]["api_key"] == SECRET


def test_user_responses_report_admin_and_picture_from_the_db(client, as_admin, gotrue):
    # Before C-1, UserResponse ignored is_admin/profile_picture and always said false/1.
    client.post(f"{API}/users", json={**BODY, "isAdmin": True})
    users = {u["email"]: u for u in client.get(f"{API}/users").json()}
    assert users["admin@example.dk"]["isAdmin"] is True
    assert users["new.baker@example.dk"]["isAdmin"] is True
    assert users["new.baker@example.dk"]["profilePicture"] == 3
    assert users["maja.l@example.dk"]["isAdmin"] is False
    assert client.get(f"{API}/auth/profile").json()["isAdmin"] is True
