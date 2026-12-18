"""Public read routes the web client calls (src/services/*.js)."""
import pytest

API = "/api/v1"


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


@pytest.mark.parametrize(
    "path",
    [
        "/bakeries",
        "/bakeries/",
        "/bakeries/top?limit=5",
        "/bakeries/top?limit=4&includeStats=true",  # useHomeViewModel
        "/bakeries?limit=4&sort=rating",  # useHomeViewModel fallback
        "/products",
        "/products/",
        "/products/top?limit=5",
        "/categories",
        "/categories/",
        "/categories/subcategories/all",
        "/reviews/bakery",
        "/reviews/product",
    ],
)
def test_collection_routes_return_lists(client, path):
    r = client.get(API + path)
    assert r.status_code == 200, r.text
    body = r.json()
    assert isinstance(body, list)
    assert body, f"{path} returned no rows from seed data"


def test_bulk_bakery_stats(client):
    ids = ",".join(str(b["id"]) for b in client.get(f"{API}/bakeries").json()[:3])
    r = client.get(f"{API}/bakeries/stats", params={"ids": ids})
    assert r.status_code == 200, r.text


def test_bakery_detail_stats_and_products(client):
    bakery_id = client.get(f"{API}/bakeries").json()[0]["id"]
    assert client.get(f"{API}/bakeries/{bakery_id}").status_code == 200
    assert client.get(f"{API}/bakeries/{bakery_id}/stats").status_code == 200
    r = client.get(f"{API}/bakeries/{bakery_id}/products")
    assert r.status_code == 200
    assert isinstance(r.json()["products"], list)


def test_bakery_products_carry_category_names(client):
    """The Menu tab groups by category name (STATUS W-13)."""
    for bakery in client.get(f"{API}/bakeries").json():
        products = client.get(f"{API}/bakeries/{bakery['id']}/products").json()["products"]
        if products:
            break
    assert products, "seed data has no bakery with products"
    with_category = [p for p in products if p["category_id"] is not None]
    assert with_category
    for p in with_category:
        assert p["category"]["id"] == p["category_id"]
        assert p["category"]["name"]
    # The fields the endpoint returned before stay as they were.
    assert {"id", "name", "bakery_id", "category_id", "subcategory_id", "image_url"} <= set(products[0])


def test_unknown_bakery_is_404(client):
    assert client.get(f"{API}/bakeries/99999").status_code == 404


def test_bakery_search_filters_by_name(client):
    name = client.get(f"{API}/bakeries").json()[0]["name"]
    r = client.get(f"{API}/bakeries", params={"search": name[:4]})
    assert r.status_code == 200
    names = [b["name"] for b in r.json()]
    assert name in names
    assert all(name[:4].lower() in n.lower() for n in names)


def test_product_detail_stats_and_filters(client):
    product = client.get(f"{API}/products").json()[0]
    pid = product["id"]
    assert client.get(f"{API}/products/{pid}").status_code == 200
    assert client.get(f"{API}/products/{pid}/stats").status_code == 200

    category_id = client.get(f"{API}/categories").json()[0]["id"]
    assert client.get(f"{API}/products/category/{category_id}").status_code == 200
    sub_id = client.get(f"{API}/categories/subcategories/all").json()[0]["id"]
    assert client.get(f"{API}/products/subcategory/{sub_id}").status_code == 200


def test_product_search(client):
    name = client.get(f"{API}/products").json()[0]["name"]
    r = client.get(f"{API}/products/search/", params={"q": name[:4]})
    assert r.status_code == 200
    assert name in [p["name"] for p in r.json()]


def test_product_search_requires_two_characters(client):
    assert client.get(f"{API}/products/search/", params={"q": "a"}).status_code == 422


def test_category_detail_and_subcategories(client):
    category_id = client.get(f"{API}/categories").json()[0]["id"]
    assert client.get(f"{API}/categories/{category_id}").status_code == 200
    r = client.get(f"{API}/categories/{category_id}/subcategories")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_reviews_by_bakery_product_and_user(client, db):
    from app.models import User

    bakery_id = client.get(f"{API}/bakeries").json()[0]["id"]
    product_id = client.get(f"{API}/products").json()[0]["id"]
    user_id = db.query(User).filter(User.email == "maja.l@example.dk").one().id

    for path in (
        f"/reviews/bakery/bakery/{bakery_id}",
        f"/reviews/product/product/{product_id}",
        f"/reviews/bakery/user/{user_id}",
        f"/reviews/product/user/{user_id}",
    ):
        r = client.get(API + path)
        assert r.status_code == 200, path
        assert isinstance(r.json(), list)


def test_removed_flask_aliases_stay_gone(client):
    assert client.get("/bakeryreviews/create").status_code == 404
