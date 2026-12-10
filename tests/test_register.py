"""
Sign-up (POST /auth/register), with the payload the web sends from
useSignUpViewModel / UserContext. GoTrue is faked; nothing leaves the process.
"""
import httpx
import pytest

from app.core.security import auth_client
from app.models import User

API = "/api/v1"
WEB_BODY = {"username": "newbaker", "email": "new.baker@example.dk", "password": "a-good-password", "profilePicture": 1}


class FakeSignUp:
    def __init__(self):
        self.calls = []
        # Email confirmation off: GoTrue answers with a session
        self.response = (200, {
            "access_token": "access-1", "refresh_token": "refresh-1",
            "user": {"id": "uuid-1", "email": WEB_BODY["email"], "user_metadata": {}},
        })

    async def request(self, method, path, *, token=None, json=None, params=None, **_):
        self.calls.append({"method": method, "path": path, "json": json})
        status, body = self.response
        return httpx.Response(status, json=body)


@pytest.fixture
def gotrue(monkeypatch):
    fake = FakeSignUp()
    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_test")
    monkeypatch.setattr(auth_client, "_auth_request", fake.request)
    return fake


def test_register_creates_login_and_profile(client, gotrue, db):
    r = client.post(f"{API}/auth/register", json=WEB_BODY)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["access_token"] == "access-1"
    assert body["refresh_token"] == "refresh-1"
    assert body["user"]["username"] == "newbaker"
    assert body["user"]["isAdmin"] is False

    assert gotrue.calls == [{
        "method": "POST", "path": "/signup",
        "json": {"email": WEB_BODY["email"], "password": WEB_BODY["password"], "data": {"username": "newbaker"}},
    }]
    assert db.query(User).filter(User.email == WEB_BODY["email"]).one().username == "newbaker"


def test_register_ignores_is_admin_in_payload(client, gotrue, db):
    r = client.post(f"{API}/auth/register", json={**WEB_BODY, "isAdmin": True})
    assert r.status_code == 201, r.text
    assert db.query(User).filter(User.email == WEB_BODY["email"]).one().is_admin is False


def test_register_with_email_confirmation_on_returns_no_tokens(client, gotrue):
    gotrue.response = (200, {"id": "uuid-1", "email": WEB_BODY["email"], "user_metadata": {}})
    r = client.post(f"{API}/auth/register", json=WEB_BODY)
    assert r.status_code == 201, r.text
    assert r.json()["access_token"] is None


@pytest.mark.parametrize("field,value", [("username", "maja_l"), ("email", "maja.l@example.dk")])
def test_register_taken_username_or_email_is_409_before_supabase(client, gotrue, field, value):
    r = client.post(f"{API}/auth/register", json={**WEB_BODY, field: value})
    assert r.status_code == 409, r.text
    assert gotrue.calls == []


def test_register_email_already_in_supabase_is_409(client, gotrue, db):
    gotrue.response = (422, {"msg": "User already registered"})
    r = client.post(f"{API}/auth/register", json=WEB_BODY)
    assert r.status_code == 409, r.text
    assert db.query(User).filter(User.email == WEB_BODY["email"]).first() is None


def test_register_invalid_email_is_422(client, gotrue):
    assert client.post(f"{API}/auth/register", json={**WEB_BODY, "email": "nope"}).status_code == 422
