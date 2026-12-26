"""
GDPR: a user deletes their own account and downloads their own data.
The login provider is faked, with real logins in it; nothing leaves the process.
"""
import httpx
import pytest

from app.core.config import settings
from app.core.security import auth_client
from app.models import BakeryReview, Product, ProductReview, User
from tests.conftest import USER_EMAIL, _Auth

API = "/api/v1"
MAJA_ID = "11111111-1111-1111-1111-111111111111"
PASSWORD = "Maja-passw0rd"
THOMAS = "thomas.r@example.dk"


class FakeLogins:
    """The provider's list of logins: sign-in works until the login is deleted."""

    def __init__(self):
        self.users = {MAJA_ID: (USER_EMAIL, PASSWORD)}
        self.delete_answers = []  # answers to give before really deleting: a status, or "lost" = done, but no answer
        self.deletes = 0

    async def request(self, method, path, *, token=None, json=None, params=None, api_key=None):
        if (method, path) == ("POST", "/token"):
            for uid, login in self.users.items():
                if login == (json["email"], json["password"]):
                    user = {"id": uid, "email": json["email"], "user_metadata": {}}
                    return httpx.Response(200, json={"access_token": "a", "refresh_token": "r", "user": user})
            return httpx.Response(400, json={"error_code": "invalid_credentials", "msg": "Invalid login credentials"})
        if method == "DELETE" and path.startswith("/admin/users/"):
            self.deletes += 1
            answer = self.delete_answers.pop(0) if self.delete_answers else None
            if isinstance(answer, int):
                return httpx.Response(answer, json={"msg": "no"})
            found = self.users.pop(path.rsplit("/", 1)[1], None)
            if answer == "lost":
                raise httpx.ReadTimeout("no answer")
            return httpx.Response(200 if found else 404, json={})
        raise AssertionError(f"unexpected call {method} {path}")


@pytest.fixture
def logins(monkeypatch):
    fake = FakeLogins()
    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_test")
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setattr(auth_client, "_auth_request", fake.request)
    return fake


@pytest.fixture
def maja(db, logins):
    """Maja is logged in and has written reviews of both kinds, one of them hidden."""
    _Auth.email, _Auth.auth_id = USER_EMAIL, MAJA_ID
    user = db.query(User).filter(User.email == USER_EMAIL).one()
    user.auth_user_id = MAJA_ID
    product_id = db.query(Product.id).first()[0]
    db.add(ProductReview("Kold kanelsnegl, æøå", 4, 4, None, None, user.id, product_id))
    hidden = ProductReview("Held for an admin", 1, None, None, None, user.id, product_id)
    hidden.status = "pending"
    db.add(hidden)
    db.commit()
    return user.id


def _reviews(db, user_id):
    db.expire_all()
    return [db.query(m).filter(m.user_id == user_id).count() for m in (BakeryReview, ProductReview)]


def _delete(client, user_id, password=PASSWORD):
    return client.post(f"{API}/users/{user_id}/delete-account", json={"current_password": password})


def _login(client):
    return client.post(f"{API}/auth/login", json={"email": USER_EMAIL, "password": PASSWORD})


# ---------------------------------------------------------------- deletion

def test_deleting_the_account_removes_login_profile_and_reviews(client, maja, db):
    assert min(_reviews(db, maja)) > 0
    total = db.query(BakeryReview).count()
    own = _reviews(db, maja)[0]
    assert _login(client).status_code == 200

    assert _delete(client, maja).status_code == 204

    assert _reviews(db, maja) == [0, 0]
    assert db.query(BakeryReview).count() == total - own  # gone, not kept without a name
    assert db.query(User).filter(User.email == USER_EMAIL).first() is None
    assert _login(client).status_code == 401
    assert db.query(User).filter(User.email == USER_EMAIL).first() is None  # and no new empty profile
    assert client.get(f"{API}/auth/profile").status_code == 404  # an access token that is still valid


def test_a_wrong_password_deletes_nothing(client, maja, db, logins):
    before = _reviews(db, maja)
    r = _delete(client, maja, "Not-my-passw0rd")
    assert r.status_code == 400
    assert r.json()["detail"] == "Current password is incorrect"
    assert _reviews(db, maja) == before
    assert logins.deletes == 0


def test_when_the_login_cannot_be_deleted_nothing_is(client, maja, db, logins):
    before = _reviews(db, maja)
    logins.delete_answers = [500, 500]
    assert _delete(client, maja).status_code == 503
    assert _reviews(db, maja) == before
    assert db.get(User, maja) is not None
    assert _login(client).status_code == 200

    assert _delete(client, maja).status_code == 204  # and it works later


def test_a_lost_answer_from_the_provider_still_finishes(client, maja, db, logins):
    logins.delete_answers = ["lost"]
    assert _delete(client, maja).status_code == 204
    assert logins.deletes == 2
    assert db.query(User).filter(User.email == USER_EMAIL).first() is None


def test_nobody_deletes_someone_elses_account(client, maja, db, logins):
    thomas = db.query(User).filter(User.email == THOMAS).one().id
    assert _delete(client, thomas).status_code == 403
    assert client.delete(f"{API}/users/{thomas}").status_code == 403
    assert db.query(User).filter(User.id == thomas).count() == 1
    assert logins.deletes == 0


def test_the_route_without_a_password_is_for_admins(client, maja, db):
    assert client.delete(f"{API}/users/{maja}").status_code == 403
    assert db.query(User).filter(User.id == maja).count() == 1


def test_admin_delete_also_removes_the_login(client, maja, db, as_admin):
    _Auth.auth_id = None
    assert client.delete(f"{API}/users/{maja}").status_code == 204
    assert _reviews(db, maja) == [0, 0]
    assert _login(client).status_code == 401


def test_delete_and_export_need_a_login(client, db):
    uid = db.query(User).filter(User.email == USER_EMAIL).one().id
    assert _delete(client, uid).status_code == 401
    assert client.get(f"{API}/users/{uid}/export").status_code == 401


# ---------------------------------------------------------------- export

def test_export_has_the_profile_and_every_review(client, maja, db):
    db.query(BakeryReview).filter(BakeryReview.user_id == maja).first().review = None  # a score without words
    db.commit()
    bakery, product = _reviews(db, maja)

    r = client.get(f"{API}/users/{maja}/export")
    assert r.status_code == 200, r.text
    assert "attachment" in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "no-store"
    data = r.json()
    assert data["profile"]["email"] == USER_EMAIL
    assert "password" not in r.text and MAJA_ID not in r.text
    assert len(data["bakeryReviews"]) == bakery and len(data["productReviews"]) == product
    assert all(review["bakeryName"] for review in data["bakeryReviews"])
    by_text = {review["review"]: review for review in data["productReviews"]}
    assert by_text["Kold kanelsnegl, æøå"]["overallRating"] == 4
    assert by_text["Kold kanelsnegl, æøå"]["productName"]
    assert by_text["Held for an admin"]["status"] == "pending"


def test_export_is_only_your_own_data(client, maja, db, as_admin):
    _Auth.auth_id = None
    assert client.get(f"{API}/users/{maja}/export").status_code == 403  # also for an admin


# ---------------------------------------------------------------- limits

@pytest.mark.parametrize("setting, call", [
    ("RATE_LIMIT_ACCOUNT_DELETE", lambda client, uid: _delete(client, uid, "Not-my-passw0rd")),
    ("RATE_LIMIT_ACCOUNT_EXPORT", lambda client, uid: client.get(f"{API}/users/{uid}/export")),
])
def test_both_routes_are_limited_per_user(client, maja, monkeypatch, setting, call):
    monkeypatch.setattr(settings, setting, "1/hour")
    assert call(client, maja).status_code != 429
    assert call(client, maja).status_code == 429
