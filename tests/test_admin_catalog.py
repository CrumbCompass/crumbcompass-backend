"""
Admin writes for bakeries, products, categories and subcategories, sent with the
payloads the web admin pages build (src/components/admin/*Modal.jsx and
src/viewmodels/admin/*). Anonymous/non-admin rejection is in test_auth_guards.py.
"""
from app.models import BakeryReview, Product, ProductReview

API = "/api/v1"

# AdminBakeryModal sends "" for empty optional fields
BAKERY = {"name": "Test Bageri", "zipCode": "2200", "streetName": "Jaegersborggade",
          "streetNumber": "12", "imageUrl": "", "websiteUrl": ""}


# ---------------------------------------------------------------- bakeries

def test_admin_creates_bakery(client, as_admin):
    r = client.post(f"{API}/bakeries", json=BAKERY)
    assert r.status_code == 201, r.text
    bakery = r.json()
    assert bakery["name"] == "Test Bageri"
    assert bakery["zipCode"] == "2200"
    assert client.get(f"{API}/bakeries/{bakery['id']}").status_code == 200


def test_bakery_with_bad_zip_code_is_422(client, as_admin):
    assert client.post(f"{API}/bakeries", json={**BAKERY, "zipCode": "22"}).status_code == 422


def test_bakery_website_must_be_http(client, as_admin):
    for bad in ("javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,x", "example.com"):
        assert client.post(f"{API}/bakeries", json={**BAKERY, "websiteUrl": bad}).status_code == 422
    bakery_id = client.get(f"{API}/bakeries").json()[0]["id"]
    assert client.patch(f"{API}/bakeries/{bakery_id}", json={"websiteUrl": "javascript:alert(1)"}).status_code == 422
    assert client.patch(f"{API}/bakeries/{bakery_id}", json={"websiteUrl": "https://juno.dk"}).status_code == 200
    assert client.patch(f"{API}/bakeries/{bakery_id}", json={"websiteUrl": ""}).status_code == 200


def test_admin_updates_bakery(client, as_admin):
    bakery_id = client.get(f"{API}/bakeries").json()[0]["id"]
    r = client.patch(f"{API}/bakeries/{bakery_id}", json={**BAKERY, "name": "Renamed"})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Renamed"
    assert client.get(f"{API}/bakeries/{bakery_id}").json()["name"] == "Renamed"


def test_update_unknown_bakery_is_404(client, as_admin):
    assert client.patch(f"{API}/bakeries/99999", json=BAKERY).status_code == 404


def test_admin_deletes_bakery_with_its_products_and_reviews(client, as_admin, db):
    bakery_id = client.get(f"{API}/bakeries").json()[0]["id"]
    assert db.query(Product).filter(Product.bakery_id == bakery_id).count() > 0

    assert client.delete(f"{API}/bakeries/{bakery_id}").status_code == 204
    assert client.get(f"{API}/bakeries/{bakery_id}").status_code == 404
    assert db.query(Product).filter(Product.bakery_id == bakery_id).count() == 0
    assert db.query(BakeryReview).filter(BakeryReview.bakery_id == bakery_id).count() == 0


def test_delete_unknown_bakery_is_404(client, as_admin):
    assert client.delete(f"{API}/bakeries/99999").status_code == 404


# ---------------------------------------------------------------- products

def _category_with_subcategory(client):
    sub = client.get(f"{API}/categories/subcategories/all").json()[0]
    return sub["categoryId"], sub["id"]


def test_admin_creates_product(client, as_admin):
    bakery_id = client.get(f"{API}/bakeries").json()[0]["id"]
    category_id, sub_id = _category_with_subcategory(client)
    # useAdminProductViewModel strips id on create
    r = client.post(f"{API}/products", json={
        "name": "Test bun", "bakeryId": bakery_id, "categoryId": category_id,
        "subcategoryId": sub_id, "imageUrl": "",
    })
    assert r.status_code == 201, r.text
    product = r.json()
    assert product["bakeryId"] == bakery_id
    assert product["subcategoryId"] == sub_id
    assert client.get(f"{API}/products/{product['id']}").status_code == 200


def test_product_without_category_is_allowed(client, as_admin):
    bakery_id = client.get(f"{API}/bakeries").json()[0]["id"]
    r = client.post(f"{API}/products", json={
        "name": "Plain loaf", "bakeryId": bakery_id, "categoryId": None, "subcategoryId": None, "imageUrl": "",
    })
    assert r.status_code == 201, r.text


def test_product_for_unknown_bakery_is_404(client, as_admin):
    r = client.post(f"{API}/products", json={"name": "Ghost", "bakeryId": 99999})
    assert r.status_code == 404


def test_product_subcategory_from_another_category_is_400(client, as_admin):
    bakery_id = client.get(f"{API}/bakeries").json()[0]["id"]
    category_id, sub_id = _category_with_subcategory(client)
    other = next(c["id"] for c in client.get(f"{API}/categories").json() if c["id"] != category_id)
    r = client.post(f"{API}/products", json={
        "name": "Mismatch", "bakeryId": bakery_id, "categoryId": other, "subcategoryId": sub_id,
    })
    assert r.status_code == 400, r.text


def test_admin_updates_product_with_full_form_payload(client, as_admin):
    product = client.get(f"{API}/products").json()[0]
    # On edit the web sends the whole form, including id
    r = client.patch(f"{API}/products/{product['id']}", json={
        "id": product["id"], "name": "Renamed bun", "bakeryId": product["bakeryId"],
        "categoryId": None, "subcategoryId": None, "imageUrl": product.get("imageUrl") or "",
    })
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Renamed bun"
    assert r.json()["id"] == product["id"]
    assert r.json()["categoryId"] is None


def test_update_unknown_product_is_404(client, as_admin):
    assert client.patch(f"{API}/products/99999", json={"name": "x"}).status_code == 404


def test_admin_deletes_product_with_its_reviews(client, as_admin, db):
    product_id = client.get(f"{API}/reviews/product").json()[0]["productId"]
    assert client.delete(f"{API}/products/{product_id}").status_code == 204
    assert client.get(f"{API}/products/{product_id}").status_code == 404
    assert db.query(ProductReview).filter(ProductReview.product_id == product_id).count() == 0


def test_delete_unknown_product_is_404(client, as_admin):
    assert client.delete(f"{API}/products/99999").status_code == 404


# ---------------------------------------------------------------- categories

def test_admin_deletes_category_and_its_subcategories(client, as_admin):
    category_id, sub_id = _category_with_subcategory(client)
    assert client.delete(f"{API}/categories/{category_id}").status_code == 204
    assert client.get(f"{API}/categories/{category_id}").status_code == 404
    assert client.get(f"{API}/categories/subcategories/{sub_id}").status_code == 404
    # Products that used it still list
    assert client.get(f"{API}/products").status_code == 200


def test_delete_unknown_category_is_404(client, as_admin):
    assert client.delete(f"{API}/categories/99999").status_code == 404


# ---------------------------------------------------------------- subcategories

def test_get_subcategory_by_id(client):
    sub = client.get(f"{API}/categories/subcategories/all").json()[0]
    r = client.get(f"{API}/categories/subcategories/{sub['id']}")
    assert r.status_code == 200
    assert r.json()["name"] == sub["name"]


def test_unknown_subcategory_is_404(client):
    assert client.get(f"{API}/categories/subcategories/99999").status_code == 404


def test_admin_creates_renames_and_deletes_subcategory(client, as_admin):
    category_id = client.get(f"{API}/categories").json()[0]["id"]
    # useAdminCategoryManager sends {name, categoryId}
    r = client.post(f"{API}/categories/subcategories", json={"name": "Test sub", "categoryId": category_id})
    assert r.status_code == 201, r.text
    sub_id = r.json()["id"]
    assert r.json()["categoryId"] == category_id

    r = client.patch(f"{API}/categories/subcategories/{sub_id}", json={"name": "Renamed sub", "categoryId": category_id})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Renamed sub"

    assert client.delete(f"{API}/categories/subcategories/{sub_id}").status_code == 204
    assert client.get(f"{API}/categories/subcategories/{sub_id}").status_code == 404


def test_subcategory_for_unknown_category_is_404(client, as_admin):
    r = client.post(f"{API}/categories/subcategories", json={"name": "Orphan", "categoryId": 99999})
    assert r.status_code == 404


def test_subcategory_writes_need_admin(client, as_user):
    sub = client.get(f"{API}/categories/subcategories/all").json()[0]
    assert client.post(f"{API}/categories/subcategories", json={"name": "x", "categoryId": sub["categoryId"]}).status_code == 403
    assert client.patch(f"{API}/categories/subcategories/{sub['id']}", json={"name": "x"}).status_code == 403
    assert client.delete(f"{API}/categories/subcategories/{sub['id']}").status_code == 403


def test_product_writes_need_admin(client, as_user):
    product = client.get(f"{API}/products").json()[0]
    assert client.post(f"{API}/products", json={"name": "x", "bakeryId": product["bakeryId"]}).status_code == 403
    assert client.patch(f"{API}/products/{product['id']}", json={"name": "x"}).status_code == 403
    assert client.delete(f"{API}/products/{product['id']}").status_code == 403
    assert client.patch(f"{API}/bakeries/{product['bakeryId']}", json={"name": "x"}).status_code == 403
