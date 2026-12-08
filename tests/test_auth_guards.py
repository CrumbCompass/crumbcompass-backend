"""Write routes must reject anonymous and non-admin callers."""
import pytest

API = "/api/v1"

ADMIN_WRITES = [
    ("post", "/bakeries", {"name": "X", "zipCode": "2200", "streetName": "A", "streetNumber": "1"}),
    ("delete", "/bakeries/1", None),
    ("post", "/categories", {"name": "Cakes"}),
    ("patch", "/categories/1", {"name": "Cakes"}),
    ("delete", "/categories/1", None),
    ("get", "/users", None),
    ("delete", "/users/2", None),  # someone else's account (user 1 is the logged-in user)
]


@pytest.mark.parametrize("method,path,body", ADMIN_WRITES)
def test_admin_routes_reject_anonymous(client, method, path, body):
    r = client.request(method, API + path, json=body)
    assert r.status_code in (401, 403), f"{method} {path} -> {r.status_code}"


@pytest.mark.parametrize("method,path,body", ADMIN_WRITES)
def test_admin_routes_reject_regular_user(client, as_user, method, path, body):
    r = client.request(method, API + path, json=body)
    assert r.status_code == 403, f"{method} {path} -> {r.status_code}"


def test_profile_requires_login(client):
    assert client.get(f"{API}/auth/profile").status_code in (401, 403)


def test_profile_returns_logged_in_user(client, as_user):
    r = client.get(f"{API}/auth/profile")
    assert r.status_code == 200
    assert r.json()["email"] == "maja.l@example.dk"


def test_admin_can_list_users(client, as_admin):
    r = client.get(f"{API}/users")
    assert r.status_code == 200
    assert any(u["email"] == "admin@example.dk" for u in r.json())
