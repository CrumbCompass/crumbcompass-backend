"""
Session calls to Supabase: change password (C-2), refresh (C-5), forgot password,
logout, and the per-request rule (C-4). GoTrue is faked; nothing leaves the process.
"""
import httpx
import pytest

from app.core.security import auth_client

API = "/api/v1"
TOKEN = "token-of-maja"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class FakeGoTrue:
    """Records GoTrue REST calls and sign-ins; answers with preset responses."""

    def __init__(self):
        self.calls = []
        self.responses = {}  # (method, path) -> (status, json)
        self.valid_passwords = {"maja.l@example.dk": "old-password"}
        self.sign_ins = 0
        self.unconfirmed = set()

    async def request(self, method, path, *, token=None, json=None, params=None):
        self.calls.append({"method": method, "path": path, "token": token, "json": json, "params": params})
        if (method, path) == ("POST", "/token") and (params or {}).get("grant_type") == "password":
            self.sign_ins += 1
            if self.valid_passwords.get(json["email"]) != json["password"]:
                return httpx.Response(400, json={"error_description": "Invalid login credentials"})
            if json["email"] in self.unconfirmed:
                return httpx.Response(400, json={"code": 400, "error_code": "email_not_confirmed", "msg": "Email not confirmed"})
            return httpx.Response(200, json={
                "access_token": "new-access", "refresh_token": "new-refresh",
                "user": {"id": "uuid", "email": json["email"], "user_metadata": {}},
            })
        status, body = self.responses.get((method, path), (200, {}))
        return httpx.Response(status, json=body)


@pytest.fixture
def gotrue(monkeypatch):
    fake = FakeGoTrue()
    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")  # "configured"
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_test")
    monkeypatch.setattr(auth_client, "_auth_request", fake.request)
    return fake


# ---------------------------------------------------------------- change password (C-2)

def _maja_id(db):
    from app.models import User
    return db.query(User).filter(User.email == "maja.l@example.dk").one().id


def test_change_password_updates_the_callers_own_session(client, as_user, gotrue, db):
    r = client.post(
        f"{API}/users/{_maja_id(db)}/change-password",
        json={"current_password": "old-password", "new_password": "New-password-123"},
        headers=AUTH,
    )
    assert r.status_code == 200, r.text
    update = [c for c in gotrue.calls if c["path"] == "/user"]
    assert update == [{
        "method": "PUT", "path": "/user", "token": TOKEN,
        "json": {"password": "New-password-123"}, "params": None,
    }]


def test_change_password_wrong_current_password_is_400(client, as_user, gotrue, db):
    r = client.post(
        f"{API}/users/{_maja_id(db)}/change-password",
        json={"current_password": "guess", "new_password": "New-password-123"},
        headers=AUTH,
    )
    assert r.status_code == 400
    assert not [c for c in gotrue.calls if c["path"] == "/user"]


@pytest.mark.parametrize("body", [
    {"current_password": "old-password", "new_password": "short"},
    {"new_password": "New-password-123"},
    {"currentPassword": "old-password", "newPassword": "New-password-123"},
])
def test_change_password_bad_body_is_422(client, as_user, gotrue, db, body):
    r = client.post(f"{API}/users/{_maja_id(db)}/change-password", json=body, headers=AUTH)
    assert r.status_code == 422


def test_change_password_same_password_is_400(client, as_user, gotrue, db):
    r = client.post(
        f"{API}/users/{_maja_id(db)}/change-password",
        json={"current_password": "Old-passw0rd!", "new_password": "Old-passw0rd!"},
        headers=AUTH,
    )
    assert r.status_code == 400


def test_cannot_change_someone_elses_password(client, as_user, gotrue, db):
    from app.models import User
    other = db.query(User).filter(User.email == "thomas.r@example.dk").one().id
    r = client.post(
        f"{API}/users/{other}/change-password",
        json={"current_password": "old-password", "new_password": "New-password-123"},
        headers=AUTH,
    )
    assert r.status_code == 403
    assert not gotrue.calls


def test_change_password_supabase_rejection_is_400_not_500(client, as_user, gotrue, db):
    gotrue.responses[("PUT", "/user")] = (422, {"msg": "Password is too weak"})
    r = client.post(
        f"{API}/users/{_maja_id(db)}/change-password",
        json={"current_password": "old-password", "new_password": "New-password-123"},
        headers=AUTH,
    )
    assert r.status_code == 400
    assert "too weak" in r.json()["detail"]


# ---------------------------------------------------------------- refresh (C-5)

def test_refresh_returns_new_tokens(client, gotrue):
    gotrue.responses[("POST", "/token")] = (200, {
        "access_token": "a2", "refresh_token": "r2", "expires_in": 3600, "token_type": "bearer",
    })
    r = client.post(f"{API}/auth/refresh", json={"refresh_token": "r1"})
    assert r.status_code == 200, r.text
    assert r.json()["access_token"] == "a2"
    assert r.json()["refresh_token"] == "r2"
    call = gotrue.calls[-1]
    assert call["params"] == {"grant_type": "refresh_token"}
    assert call["json"] == {"refresh_token": "r1"}


def test_refresh_with_bad_token_is_401(client, gotrue):
    gotrue.responses[("POST", "/token")] = (400, {"error_description": "Invalid Refresh Token"})
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": "used"}).status_code == 401


def test_refresh_without_body_is_422(client, gotrue):
    assert client.post(f"{API}/auth/refresh", json={}).status_code == 422


# ---------------------------------------------------------------- forgot password, logout

@pytest.mark.parametrize("status", [200, 400])
def test_forgot_password_always_answers_the_same(client, gotrue, status):
    gotrue.responses[("POST", "/recover")] = (status, {})
    r = client.post(f"{API}/auth/forgot-password", json={"email": "someone@example.dk"})
    assert r.status_code == 200
    assert "If an account exists" in r.json()["message"]
    assert gotrue.calls[-1]["json"] == {"email": "someone@example.dk"}


def test_forgot_password_rejects_invalid_email(client, gotrue):
    assert client.post(f"{API}/auth/forgot-password", json={"email": "nope"}).status_code == 422


def test_logout_revokes_this_session(client, as_user, gotrue):
    r = client.post(f"{API}/auth/logout", headers=AUTH)
    assert r.status_code == 200
    assert gotrue.calls[-1]["path"] == "/logout"
    assert gotrue.calls[-1]["token"] == TOKEN


# ---------------------------------------------------------------- per-request rule (C-4)

def test_sign_in_carries_no_shared_session(client, gotrue):
    for _ in range(2):
        r = client.post(f"{API}/auth/login", json={"email": "maja.l@example.dk", "password": "old-password"})
        assert r.status_code == 200
    assert gotrue.sign_ins == 2
    assert all(c["token"] is None for c in gotrue.calls if c["path"] == "/token")


def test_wrong_password_login_is_401(client, gotrue):
    r = client.post(f"{API}/auth/login", json={"email": "maja.l@example.dk", "password": "nope"})
    assert r.status_code == 401


# ---------------------------------------------------------------- API key headers (new Supabase keys)

@pytest.fixture
def wire(monkeypatch):
    """Capture the real HTTP requests _auth_request sends."""
    import app.core.supabase_auth as sec
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"id": "uuid", "email": "maja.l@example.dk"})

    real = httpx.AsyncClient
    monkeypatch.setattr(sec.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_abc")
    return seen


@pytest.mark.anyio
async def test_project_key_goes_only_in_apikey_header(wire):
    await auth_client._auth_request("POST", "/recover", json={"email": "a@b.dk"})
    req = wire[-1]
    assert req.headers["apikey"] == "sb_publishable_abc"
    assert "authorization" not in req.headers  # new keys are rejected in Authorization
    assert str(req.url) == "https://example.supabase.co/auth/v1/recover"


@pytest.mark.anyio
async def test_user_token_goes_in_authorization(wire):
    result = await auth_client.update_password("user-jwt", "New-password-123")
    req = wire[-1]
    assert req.headers["authorization"] == "Bearer user-jwt"
    assert req.headers["apikey"] == "sb_publishable_abc"
    assert result["user"]["id"] == "uuid"


# ---------------------------------------------------------------- login before confirming the email

def test_login_before_email_confirmation_says_so(client, gotrue):
    gotrue.unconfirmed.add("maja.l@example.dk")
    r = client.post(f"{API}/auth/login", json={"email": "maja.l@example.dk", "password": "old-password"})
    assert r.status_code == 403
    assert "Email not confirmed" in r.json()["detail"]


def test_login_wrong_password_stays_generic_for_unconfirmed(client, gotrue):
    gotrue.unconfirmed.add("maja.l@example.dk")
    r = client.post(f"{API}/auth/login", json={"email": "maja.l@example.dk", "password": "guess"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid credentials"


def test_change_password_weak_new_password_is_422(client, as_user, gotrue, db):
    r = client.post(
        f"{API}/users/{_maja_id(db)}/change-password",
        json={"current_password": "old-password", "new_password": "croissants"},
        headers=AUTH,
    )
    assert r.status_code == 422
