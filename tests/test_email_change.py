"""
C-8: profiles are linked to their Supabase Auth user by id, so an email change
can't lock anyone out. GoTrue is faked; nothing leaves the process.
"""
import httpx
import pytest

from app.core.config import settings
from app.core.security import auth_client
from app.models import User
from tests.conftest import _Auth

API = "/api/v1"
TOKEN = "token-of-maja"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
MAJA = "maja.l@example.dk"
MAJA_UUID = "11111111-1111-1111-1111-111111111111"
NEW = "maja.new@example.dk"


class FakeGoTrue:
    """Answers the GoTrue calls these tests make and records them."""

    def __init__(self):
        self.calls = []
        self.secure_email_change = True  # Supabase's default
        self.responses = {}  # (method, path) -> (status, json), overrides the defaults
        self.sign_in_user = {"id": MAJA_UUID, "email": MAJA, "user_metadata": {}}

    async def request(self, method, path, *, token=None, json=None, params=None, api_key=None):
        self.calls.append({"method": method, "path": path, "token": token, "json": json, "api_key": api_key})
        if (method, path) in self.responses:
            status, body = self.responses[(method, path)]
            return httpx.Response(status, json=body)
        if (method, path) == ("PUT", "/user"):
            if self.secure_email_change:
                body = {"id": MAJA_UUID, "email": MAJA, "new_email": json["email"]}
            else:
                body = {"id": MAJA_UUID, "email": json["email"]}
            return httpx.Response(200, json=body)
        if method == "PUT" and path.startswith("/admin/users/"):
            return httpx.Response(200, json={"id": path.rsplit("/", 1)[1], "email": json["email"]})
        if (method, path) == ("POST", "/token"):
            return httpx.Response(200, json={
                "access_token": "a", "refresh_token": "r", "user": self.sign_in_user,
            })
        if (method, path) == ("POST", "/signup"):
            return httpx.Response(200, json={
                "access_token": "a", "refresh_token": "r",
                "user": {"id": "uuid-signup", "email": json["email"], "user_metadata": {}},
            })
        if (method, path) == ("POST", "/admin/users"):
            return httpx.Response(200, json={"id": "uuid-admin-created", "email": json["email"], "user_metadata": {}})
        return httpx.Response(200, json={})

    def paths(self):
        return [(c["method"], c["path"]) for c in self.calls]


@pytest.fixture
def gotrue(monkeypatch):
    fake = FakeGoTrue()
    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_test")
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setattr(auth_client, "_auth_request", fake.request)
    return fake


def _profile(db, email):
    db.expire_all()
    return db.query(User).filter(User.email == email).first()


def _link(db, email, uuid):
    user = _profile(db, email)
    user.supabase_user_id = uuid
    db.commit()
    return user


@pytest.fixture
def as_maja():
    _Auth.email, _Auth.supabase_id = MAJA, MAJA_UUID


# ---------------------------------------------------------------- linking profiles

def test_first_request_links_an_older_profile_by_email(client, as_maja, db):
    assert _profile(db, MAJA).supabase_user_id is None
    assert client.get(f"{API}/auth/profile").status_code == 200
    assert _profile(db, MAJA).supabase_user_id == MAJA_UUID


def test_confirmed_email_change_keeps_the_same_profile(client, db):
    """The C-8 bug: Supabase has the new email, our row the old one."""
    maja_id = _link(db, MAJA, MAJA_UUID).id
    _Auth.email, _Auth.supabase_id = NEW, MAJA_UUID

    r = client.get(f"{API}/auth/profile")
    assert r.status_code == 200, r.text
    assert r.json()["id"] == maja_id
    assert r.json()["email"] == NEW  # synced from Supabase
    assert _profile(db, NEW).id == maja_id


def test_linked_profile_is_not_taken_over_by_another_login_with_its_email(client, db):
    _link(db, MAJA, MAJA_UUID)
    _Auth.email, _Auth.supabase_id = MAJA, "22222222-2222-2222-2222-222222222222"
    assert client.get(f"{API}/auth/profile").status_code == 404


def test_email_sync_skips_an_address_another_profile_has(client, db):
    _link(db, MAJA, MAJA_UUID)
    _Auth.email, _Auth.supabase_id = "thomas.r@example.dk", MAJA_UUID
    r = client.get(f"{API}/auth/profile")
    assert r.status_code == 200
    assert r.json()["email"] == MAJA


def test_login_after_email_change_finds_the_profile_without_a_duplicate(client, gotrue, db):
    maja_id = _link(db, MAJA, MAJA_UUID).id
    count = db.query(User).count()
    gotrue.sign_in_user = {"id": MAJA_UUID, "email": NEW, "user_metadata": {}}

    r = client.post(f"{API}/auth/login", json={"email": NEW, "password": "pw"})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["id"] == maja_id
    assert r.json()["user"]["email"] == NEW
    db.expire_all()
    assert db.query(User).count() == count


def test_login_links_an_older_profile(client, gotrue, db):
    assert client.post(f"{API}/auth/login", json={"email": MAJA, "password": "pw"}).status_code == 200
    assert _profile(db, MAJA).supabase_user_id == MAJA_UUID


def test_login_auto_created_profile_is_linked(client, gotrue, db):
    gotrue.sign_in_user = {"id": "uuid-new", "email": "only.in.supabase@example.dk", "user_metadata": {}}
    r = client.post(f"{API}/auth/login", json={"email": "only.in.supabase@example.dk", "password": "pw"})
    assert r.status_code == 200, r.text
    assert _profile(db, "only.in.supabase@example.dk").supabase_user_id == "uuid-new"


def test_register_and_admin_create_store_the_supabase_id(client, gotrue, db):
    r = client.post(f"{API}/auth/register",
                    json={"username": "newbie", "email": "newbie@example.dk", "password": "a-good-password"})
    assert r.status_code == 201, r.text
    assert _profile(db, "newbie@example.dk").supabase_user_id == "uuid-signup"

    _Auth.email = "admin@example.dk"
    r = client.post(f"{API}/users", json={"username": "made", "email": "made@example.dk", "password": "a-good-password"})
    assert r.status_code == 201, r.text
    assert _profile(db, "made@example.dk").supabase_user_id == "uuid-admin-created"


# ---------------------------------------------------------------- changing your own email

def _patch_self(client, db, body, headers=AUTH):
    return client.patch(f"{API}/users/{_profile(db, MAJA).id}", json=body, headers=headers)


def test_own_email_change_waits_for_confirmation(client, as_maja, gotrue, db):
    r = _patch_self(client, db, {"username": "maja_l", "email": NEW})
    assert r.status_code == 200, r.text
    assert r.json()["email"] == MAJA
    assert r.json()["pendingEmail"] == NEW
    assert _profile(db, MAJA) is not None  # unchanged until confirmed
    put = [c for c in gotrue.calls if c["path"] == "/user"]
    assert put == [{"method": "PUT", "path": "/user", "token": TOKEN, "json": {"email": NEW}, "api_key": None}]

    # Maja clicks the link: Supabase now says NEW, and she is still herself
    _Auth.email = NEW
    r = client.get(f"{API}/auth/profile")
    assert r.status_code == 200, r.text
    assert r.json()["email"] == NEW


def test_own_email_change_without_confirmation_applies_at_once(client, as_maja, gotrue, db):
    gotrue.secure_email_change = False
    r = _patch_self(client, db, {"email": NEW})
    assert r.status_code == 200, r.text
    assert r.json()["email"] == NEW
    assert r.json()["pendingEmail"] is None
    assert _profile(db, NEW) is not None


@pytest.mark.parametrize("email", [MAJA, "Maja.L@Example.dk"])
def test_unchanged_email_does_not_call_supabase(client, as_maja, gotrue, db, email):
    r = _patch_self(client, db, {"username": "maja_l", "email": email})
    assert r.status_code == 200, r.text
    assert r.json()["pendingEmail"] is None
    assert gotrue.calls == []


def test_email_another_profile_has_is_409_before_supabase(client, as_maja, gotrue, db):
    assert _patch_self(client, db, {"email": "Thomas.R@example.dk"}).status_code == 409
    assert gotrue.calls == []


def test_email_supabase_already_has_is_409(client, as_maja, gotrue, db):
    gotrue.responses[("PUT", "/user")] = (422, {"msg": "A user with this email address has already been registered"})
    assert _patch_self(client, db, {"email": NEW}).status_code == 409
    assert _profile(db, MAJA) is not None


def test_expired_session_on_email_change_is_401(client, as_maja, gotrue, db):
    gotrue.responses[("PUT", "/user")] = (401, {"msg": "invalid JWT"})
    assert _patch_self(client, db, {"email": NEW}).status_code == 401


def test_supabase_rate_limit_is_429(client, as_maja, gotrue, db):
    gotrue.responses[("PUT", "/user")] = (429, {"msg": "email rate limit exceeded"})
    assert _patch_self(client, db, {"email": NEW}).status_code == 429


def test_own_email_change_needs_the_bearer_token(client, as_maja, gotrue, db):
    assert _patch_self(client, db, {"email": NEW}, headers={}).status_code == 401
    assert gotrue.calls == []


def test_other_fields_are_not_saved_when_the_email_change_fails(client, as_maja, gotrue, db):
    gotrue.responses[("PUT", "/user")] = (400, {"msg": "Unable to validate email address"})
    assert _patch_self(client, db, {"username": "renamed", "email": NEW}).status_code == 400
    assert _profile(db, MAJA).username == "maja_l"


def test_taken_username_is_409(client, as_maja, gotrue, db):
    assert _patch_self(client, db, {"username": "thomas_r"}).status_code == 409


# ---------------------------------------------------------------- admin changes someone's email

def test_admin_changes_a_linked_users_email_at_once(client, as_admin, gotrue, db):
    maja = _link(db, MAJA, MAJA_UUID)
    r = client.patch(f"{API}/users/{maja.id}", json={"username": "maja_l", "email": NEW, "profilePicture": 2})
    assert r.status_code == 200, r.text
    assert r.json()["email"] == NEW
    assert r.json()["pendingEmail"] is None
    assert gotrue.calls == [{
        "method": "PUT", "path": f"/admin/users/{MAJA_UUID}", "token": None,
        "json": {"email": NEW, "email_confirm": True}, "api_key": "sb_secret_test",
    }]

    # Maja's next request (Supabase now says NEW) still finds her
    _Auth.email, _Auth.supabase_id = NEW, MAJA_UUID
    assert client.get(f"{API}/auth/profile").json()["id"] == maja.id


def test_admin_cannot_change_an_unlinked_users_email(client, as_admin, gotrue, db):
    r = client.patch(f"{API}/users/{_profile(db, MAJA).id}", json={"email": NEW})
    assert r.status_code == 409
    assert "linked" in r.json()["detail"]
    assert gotrue.calls == []


def test_admin_change_for_a_missing_supabase_user_is_404(client, as_admin, gotrue, db):
    maja = _link(db, MAJA, MAJA_UUID)
    gotrue.responses[("PUT", f"/admin/users/{MAJA_UUID}")] = (404, {"msg": "User not found"})
    assert client.patch(f"{API}/users/{maja.id}", json={"email": NEW}).status_code == 404
    assert _profile(db, MAJA) is not None


def test_admin_change_without_secret_key_is_503(client, as_admin, gotrue, db, monkeypatch):
    maja = _link(db, MAJA, MAJA_UUID)
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "")
    assert client.patch(f"{API}/users/{maja.id}", json={"email": NEW}).status_code == 503
    assert gotrue.calls == []
