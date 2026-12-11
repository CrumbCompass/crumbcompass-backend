"""
Editing and deleting reviews (PATCH/DELETE /reviews/bakery/{id} and
/reviews/product/{id}): the profile page (own reviews) and the admin review
pages, which send the whole form including userId and bakeryId/productId.
"""
import pytest

from app.models import BakeryReview, ProductReview, User

API = "/api/v1"
KINDS = {
    "bakery": (BakeryReview, {"serviceRating": 8, "priceRating": 7, "atmosphereRating": 9, "locationRating": 6}),
    "product": (ProductReview, {"tasteRating": 8, "priceRating": 7, "presentationRating": 9}),
}


def _user(db, email):
    return db.query(User).filter(User.email == email).one()


def _review_of(db, kind, email):
    model, _ = KINDS[kind]
    return db.query(model).filter(model.user_id == _user(db, email).id).first()


@pytest.mark.parametrize("kind", KINDS)
def test_owner_edits_own_review(client, as_user, db, kind):
    review = _review_of(db, kind, "maja.l@example.dk")
    r = client.patch(f"{API}/reviews/{kind}/{review.id}", json={"review": "Changed my mind", "overallRating": 4})
    assert r.status_code == 200, r.text
    assert r.json()["review"] == "Changed my mind"
    assert r.json()["overallRating"] == 4


@pytest.mark.parametrize("kind", KINDS)
def test_cannot_edit_someone_elses_review(client, as_user, db, kind):
    review = _review_of(db, kind, "thomas.r@example.dk")
    r = client.patch(f"{API}/reviews/{kind}/{review.id}", json={"review": "Hijacked"})
    assert r.status_code == 403


@pytest.mark.parametrize("kind", KINDS)
def test_admin_edits_review_with_full_form_payload(client, as_admin, db, kind):
    model, sub_ratings = KINDS[kind]
    review = _review_of(db, kind, "thomas.r@example.dk")
    target = "bakeryId" if kind == "bakery" else "productId"
    target_id = review.bakery_id if kind == "bakery" else review.product_id
    r = client.patch(f"{API}/reviews/{kind}/{review.id}", json={
        "review": "Edited by admin", "overallRating": 5, **sub_ratings,
        "userId": review.user_id, target: target_id,
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["review"] == "Edited by admin"
    assert body["userId"] == review.user_id  # author is unchanged


@pytest.mark.parametrize("kind", KINDS)
def test_rating_out_of_range_on_edit_is_422(client, as_user, db, kind):
    review = _review_of(db, kind, "maja.l@example.dk")
    assert client.patch(f"{API}/reviews/{kind}/{review.id}", json={"overallRating": 0}).status_code == 422


@pytest.mark.parametrize("kind", KINDS)
def test_edit_requires_login(client, db, kind):
    review = _review_of(db, kind, "maja.l@example.dk")
    assert client.patch(f"{API}/reviews/{kind}/{review.id}", json={"review": "x"}).status_code == 401


@pytest.mark.parametrize("kind", KINDS)
def test_edit_unknown_review_is_404(client, as_admin, kind):
    assert client.patch(f"{API}/reviews/{kind}/99999", json={"review": "x"}).status_code == 404


@pytest.mark.parametrize("kind", KINDS)
def test_owner_deletes_own_review(client, as_user, db, kind):
    model, _ = KINDS[kind]
    review_id = _review_of(db, kind, "maja.l@example.dk").id
    assert client.delete(f"{API}/reviews/{kind}/{review_id}").status_code == 204
    db.expire_all()
    assert db.get(model, review_id) is None


@pytest.mark.parametrize("kind", KINDS)
def test_cannot_delete_someone_elses_review(client, as_user, db, kind):
    review = _review_of(db, kind, "thomas.r@example.dk")
    assert client.delete(f"{API}/reviews/{kind}/{review.id}").status_code == 403


@pytest.mark.parametrize("kind", KINDS)
def test_delete_requires_login(client, db, kind):
    review = _review_of(db, kind, "maja.l@example.dk")
    assert client.delete(f"{API}/reviews/{kind}/{review.id}").status_code == 401


def test_admin_deletes_anonymous_review(client, as_admin, db):
    bakery_id = client.get(f"{API}/bakeries").json()[0]["id"]
    review = BakeryReview(review="Anon", overall_rating=6, service_rating=None, price_rating=None,
                          atmosphere_rating=None, location_rating=None, bakery_id=bakery_id, user_id=None)
    db.add(review)
    db.commit()
    assert client.delete(f"{API}/reviews/bakery/{review.id}").status_code == 204


@pytest.mark.parametrize("kind", KINDS)
def test_delete_unknown_review_is_404(client, as_admin, kind):
    assert client.delete(f"{API}/reviews/{kind}/99999").status_code == 404


def test_create_product_review_with_sub_ratings(client, as_user):
    product_id = client.get(f"{API}/products").json()[0]["id"]
    r = client.post(f"{API}/reviews/product", json={
        "review": "Lovely", "overallRating": 9, "productId": product_id, **KINDS["product"][1],
    })
    assert r.status_code == 201, r.text
    assert r.json()["tasteRating"] == 8
