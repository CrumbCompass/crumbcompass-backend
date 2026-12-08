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
        self.clients_created = 0

    async def request(self, method, path, *, token=None, json=None, params=None):
        self.calls.append({"method": method, "path": path, "token": token, "json": json, "params": params})
        status, body = self.responses.get((method, path), (200, {}))
        return httpx.Response(status, json=body)

    def new_client(self):
        fake = self
        fake.clients_created += 1

        class _Auth:
            def sign_in_with_password(self, creds):
                if fake.valid_passwords.get(creds["email"]) != creds["password"]:
                    raise Exception("Invalid login credentials")

                class _U:
                    id, email, user_metadata = "uuid", creds["email"], {}

                class _S:
                    access_token, refresh_token = "new-access", "new-refresh"

                class _R:
                    user, session = _U(), _S()

                return _R()

        class _Client:
            auth = _Auth()

        return _Client()


@pytest.fixture
def gotrue(monkeypatch):
    fake = FakeGoTrue()
    monkeypatch.setattr(auth_client, "_client", object())  # "configured"
    monkeypatch.setattr(auth_client, "_auth_request", fake.request)
    monkeypatch.setattr(auth_client, "_new_client", fake.new_client)
    return fake


# ---------------------------------------------------------------- change password (C-2)

def _maja_id(db):
    from app.models import User
    return db.query(User).filter(User.email == "maja.l@example.dk").one().id


def test_change_password_updates_the_callers_own_session(client, as_user, gotrue, db):
    r = client.post(
        f"{API}/users/{_maja_id(db)}/change-password",
        json={"current_password": "old-password", "new_password": "new-password-123"},
        headers=AUTH,
    )
    assert r.status_code == 200, r.text
    update = [c for c in gotrue.calls if c["path"] == "/user"]
    assert update == [{
        "method": "PUT", "path": "/user", "token": TOKEN,
        "json": {"password": "new-password-123"}, "params": None,
    }]


def test_change_password_wrong_current_password_is_400(client, as_user, gotrue, db):
    r = client.post(
        f"{API}/users/{_maja_id(db)}/change-password",
        json={"current_password": "guess", "new_password": "new-password-123"},
        headers=AUTH,
    )
    assert r.status_code == 400
    assert not [c for c in gotrue.calls if c["path"] == "/user"]


@pytest.mark.parametrize("body", [
    {"current_password": "old-password", "new_password": "short"},
    {"new_password": "new-password-123"},
    {"currentPassword": "old-password", "newPassword": "new-password-123"},
])
def test_change_password_bad_body_is_422(client, as_user, gotrue, db, body):
    r = client.post(f"{API}/users/{_maja_id(db)}/change-password", json=body, headers=AUTH)
    assert r.status_code == 422


def test_change_password_same_password_is_400(client, as_user, gotrue, db):
    r = client.post(
        f"{API}/users/{_maja_id(db)}/change-password",
        json={"current_password": "old-password", "new_password": "old-password"},
        headers=AUTH,
    )
    assert r.status_code == 400


def test_cannot_change_someone_elses_password(client, as_user, gotrue, db):
    from app.models import User
    other = db.query(User).filter(User.email == "thomas.r@example.dk").one().id
    r = client.post(
        f"{API}/users/{other}/change-password",
        json={"current_password": "old-password", "new_password": "new-password-123"},
        headers=AUTH,
    )
    assert r.status_code == 403
    assert not gotrue.calls


def test_change_password_supabase_rejection_is_400_not_500(client, as_user, gotrue, db):
    gotrue.responses[("PUT", "/user")] = (422, {"msg": "Password is too weak"})
    r = client.post(
        f"{API}/users/{_maja_id(db)}/change-password",
        json={"current_password": "old-password", "new_password": "new-password-123"},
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

def test_every_sign_in_uses_a_fresh_client(client, gotrue):
    for _ in range(2):
        client.post(f"{API}/auth/login", json={"email": "maja.l@example.dk", "password": "old-password"})
    assert gotrue.clients_created == 2


def test_shared_client_never_persists_sessions():
    """The real factory must build clients that keep no session between calls."""
    import inspect
    src = inspect.getsource(type(auth_client)._new_client)
    assert "persist_session=False" in src
    assert "auto_refresh_token=False" in src
