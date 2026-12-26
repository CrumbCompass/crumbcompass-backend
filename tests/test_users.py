"""
PATCH and DELETE /users/{id}: the profile page (own username/email) and the
admin user page (username, email, profilePicture; delete).
"""
from app.models import BakeryReview, User

API = "/api/v1"


def _id(db, email):
    return db.query(User).filter(User.email == email).one().id


def test_user_updates_own_profile(client, as_user, db):
    # useUserProfileViewModel sends {username, email}
    r = client.patch(f"{API}/users/{_id(db, 'maja.l@example.dk')}",
                     json={"username": "maja_new", "email": "maja.l@example.dk"})
    assert r.status_code == 200, r.text
    assert r.json()["username"] == "maja_new"
    assert client.get(f"{API}/auth/profile").json()["username"] == "maja_new"


def test_user_cannot_make_themselves_admin(client, as_user, db):
    uid = _id(db, "maja.l@example.dk")
    r = client.patch(f"{API}/users/{uid}", json={"isAdmin": True})
    assert r.status_code == 200, r.text
    assert r.json()["isAdmin"] is False
    db.expire_all()
    assert db.get(User, uid).is_admin is False


def test_user_cannot_edit_someone_else(client, as_user, db):
    r = client.patch(f"{API}/users/{_id(db, 'thomas.r@example.dk')}", json={"username": "hijacked"})
    assert r.status_code == 403


def test_admin_edits_user_with_form_payload(client, as_admin, db):
    # AdminUserModal (edit) sends {username, email, profilePicture}
    r = client.patch(f"{API}/users/{_id(db, 'thomas.r@example.dk')}",
                     json={"username": "thomas_r", "email": "thomas.r@example.dk", "profilePicture": 5})
    assert r.status_code == 200, r.text
    assert r.json()["profilePicture"] == 5


def test_update_with_invalid_email_is_422(client, as_user, db):
    r = client.patch(f"{API}/users/{_id(db, 'maja.l@example.dk')}", json={"email": "nope"})
    assert r.status_code == 422


def test_update_unknown_user_is_404(client, as_admin):
    assert client.patch(f"{API}/users/99999", json={"username": "x"}).status_code == 404


def test_update_requires_login(client, db):
    assert client.patch(f"{API}/users/{_id(db, 'maja.l@example.dk')}", json={"username": "x"}).status_code == 401


def test_admin_deletes_user_and_their_reviews(client, as_admin, db):
    uid = _id(db, "thomas.r@example.dk")
    assert db.query(BakeryReview).filter(BakeryReview.user_id == uid).count() > 0
    assert client.delete(f"{API}/users/{uid}").status_code == 204
    db.expire_all()
    assert db.get(User, uid) is None
    assert db.query(BakeryReview).filter(BakeryReview.user_id == uid).count() == 0
    assert all(u["id"] != uid for u in client.get(f"{API}/users").json())


def test_delete_unknown_user_is_404(client, as_admin):
    assert client.delete(f"{API}/users/99999").status_code == 404


def test_user_search_is_for_admins(client, as_admin):
    found = client.get(f"{API}/users/search", params={"q": "THOMAS"})
    assert found.status_code == 200, found.text
    assert [u["email"] for u in found.json()] == ["thomas.r@example.dk"]


def test_a_user_cannot_search_other_users(client, as_user):
    r = client.get(f"{API}/users/search", params={"q": "example"})
    assert r.status_code == 403
    assert "@" not in r.text
