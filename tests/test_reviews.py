"""Writing reviews: logged in and anonymous."""
import pytest
from fastapi import HTTPException

from app.main import app  # first: app.core.security has a circular import with app.api.deps
from app.core import security
from app.models.review_models import BakeryReview, ProductReview

API = "/api/v1"


def _bakery_id(client):
    return client.get(f"{API}/bakeries").json()[0]["id"]


def test_logged_in_user_can_review_bakery(client, as_user, db):
    from app.models import User

    me = db.query(User).filter(User.email == "maja.l@example.dk").one()
    r = client.post(
        f"{API}/reviews/bakery",
        json={"review": "Great buns", "overallRating": 9, "bakeryId": _bakery_id(client), "userId": 999},
    )
    assert r.status_code == 201, r.text
    assert r.json()["userId"] == me.id  # payload userId is ignored


def test_anonymous_bakery_review_has_no_user(client):
    r = client.post(
        f"{API}/reviews/bakery",
        json={"review": "Nice", "overallRating": 7, "bakeryId": _bakery_id(client)},
    )
    assert r.status_code == 201, r.text
    assert r.json()["userId"] is None


def test_rating_outside_1_to_10_is_rejected(client, as_user):
    r = client.post(
        f"{API}/reviews/bakery",
        json={"review": "Too good", "overallRating": 11, "bakeryId": _bakery_id(client)},
    )
    assert r.status_code == 422


def test_review_for_unknown_bakery_is_404(client, as_user):
    r = client.post(
        f"{API}/reviews/bakery",
        json={"review": "?", "overallRating": 5, "bakeryId": 99999},
    )
    assert r.status_code == 404


def test_logged_in_user_can_review_product(client, as_user):
    product_id = client.get(f"{API}/products").json()[0]["id"]
    r = client.post(
        f"{API}/reviews/product",
        json={"review": "Flaky", "overallRating": 8, "productId": product_id},
    )
    assert r.status_code == 201, r.text


@pytest.mark.parametrize("kind, item", [("bakery", {"bakeryId": 1}), ("product", {"productId": 1})])
def test_review_with_a_login_that_ended_is_refused_not_saved_without_author(client, db, monkeypatch, kind, item):
    async def ended(token):
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    monkeypatch.setattr(security.auth_client, "verify_token", ended)
    app.dependency_overrides.clear()  # the real login check
    model = BakeryReview if kind == "bakery" else ProductReview
    before = db.query(model).count()
    body = {**item, "overallRating": 8, "review": "Typed before the login ended."}

    response = client.post(f"/api/v1/reviews/{kind}", json=body, headers={"Authorization": "Bearer old"})

    assert response.status_code == 401
    assert db.query(model).count() == before
    # Without any login it is still a guest review
    assert client.post(f"/api/v1/reviews/{kind}", json=body).status_code == 201
