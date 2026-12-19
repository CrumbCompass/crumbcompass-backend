"""
Setting a new password from a reset link (POST /auth/reset-password).
GoTrue and token checks are faked; nothing leaves the process.
"""
import time

import httpx
import jwt
import pytest
from fastapi import HTTPException

from app.core.security import auth_client

API = "/api/v1"
RESET_TOKEN = "token-from-reset-link"
NEW_PASSWORD = "brand-new-password"  # noqa: S105 - test value


def _claims(*methods):
    now = int(time.time())
    return {"sub": "uuid", "email": "maja.l@example.dk", "amr": [{"method": m, "timestamp": now} for m in methods]}


class FakeGoTrue:
    def __init__(self):
        self.calls = []
        self.responses = {}  # (method, path) -> (status, json)

    async def request(self, method, path, *, token=None, json=None, params=None):
        self.calls.append({"method": method, "path": path, "token": token, "json": json, "params": params})
        status, body = self.responses.get((method, path), (200, {"id": "uuid", "email": "maja.l@example.dk"}))
        return httpx.Response(status, json=body)


@pytest.fixture
def gotrue(monkeypatch):
    fake = FakeGoTrue()
    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_test")
    monkeypatch.setattr(auth_client, "_auth_request", fake.request)
    return fake


def _token_claims(monkeypatch, claims):
    async def verify(token):
        if isinstance(claims, Exception):
            raise claims
        return claims
    monkeypatch.setattr(auth_client, "_verify_locally", verify)


def _reset(client, password=NEW_PASSWORD):
    return client.post(f"{API}/auth/reset-password", json={"access_token": RESET_TOKEN, "new_password": password})


@pytest.mark.parametrize("method", ["otp", "recovery"])
def test_reset_link_sets_the_password_and_ends_all_sessions(client, gotrue, monkeypatch, method):
    _token_claims(monkeypatch, _claims(method))
    r = _reset(client)
    assert r.status_code == 200, r.text
    assert gotrue.calls[0] == {
        "method": "PUT", "path": "/user", "token": RESET_TOKEN,
        "json": {"password": "brand-new-password"}, "params": None,
    }
    assert gotrue.calls[1]["path"] == "/logout"
    assert gotrue.calls[1]["params"] == {"scope": "global"}


def test_token_from_a_password_login_is_refused(client, gotrue, monkeypatch):
    _token_claims(monkeypatch, _claims("password"))
    r = _reset(client)
    assert r.status_code == 400
    assert "not a password reset link" in r.json()["detail"]
    assert gotrue.calls == []


def test_token_without_amr_is_refused(client, gotrue, monkeypatch):
    _token_claims(monkeypatch, {"sub": "uuid"})
    assert _reset(client).status_code == 400
    assert gotrue.calls == []


def test_expired_link_is_401(client, gotrue, monkeypatch):
    _token_claims(monkeypatch, HTTPException(status_code=401, detail="Invalid or expired token"))
    assert _reset(client).status_code == 401
    assert gotrue.calls == []


def test_legacy_token_is_checked_by_supabase_first(client, gotrue, monkeypatch):
    _token_claims(monkeypatch, None)
    legacy = jwt.encode(_claims("otp"), "legacy-secret-for-tests-only-32bytes", algorithm="HS256")
    r = client.post(f"{API}/auth/reset-password", json={"access_token": legacy, "new_password": "brand-new-password"})
    assert r.status_code == 200, r.text
    assert [c["method"] + " " + c["path"] for c in gotrue.calls] == ["GET /user", "PUT /user", "POST /logout"]


def test_legacy_token_supabase_rejects_is_401(client, gotrue, monkeypatch):
    _token_claims(monkeypatch, None)
    gotrue.responses[("GET", "/user")] = (401, {"msg": "invalid JWT"})
    assert _reset(client).status_code == 401
    assert [c["path"] for c in gotrue.calls] == ["/user"]


def test_password_supabase_rejects_is_400(client, gotrue, monkeypatch):
    _token_claims(monkeypatch, _claims("otp"))
    gotrue.responses[("PUT", "/user")] = (422, {"msg": "New password should be different from the old password."})
    r = _reset(client)
    assert r.status_code == 400
    assert "different from the old password" in r.json()["detail"]


def test_short_password_is_422(client, gotrue):
    assert _reset(client, password="short").status_code == 422
