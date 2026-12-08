"""Category admin routes, including duplicate-name handling (C-7)."""
API = "/api/v1"


def test_admin_can_create_and_rename_category(client, as_admin):
    r = client.post(f"{API}/categories", json={"name": "Cakes"})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r = client.patch(f"{API}/categories/{cid}", json={"name": "Layer cakes"})
    assert r.status_code == 200
    assert r.json()["name"] == "Layer cakes"


def test_rename_to_existing_name_is_409(client, as_admin):
    first, second = client.get(f"{API}/categories").json()[:2]
    r = client.patch(f"{API}/categories/{second['id']}", json={"name": first["name"]})
    assert r.status_code == 409, r.text
    assert first["name"] in r.json()["detail"]
    # The category is unchanged and the API still works afterwards
    assert client.get(f"{API}/categories/{second['id']}").json()["name"] == second["name"]


def test_create_with_existing_name_is_409(client, as_admin):
    existing = client.get(f"{API}/categories").json()[0]["name"]
    r = client.post(f"{API}/categories", json={"name": existing})
    assert r.status_code == 409, r.text


def test_duplicate_subcategory_in_same_category_is_409(client, as_admin):
    sub = client.get(f"{API}/categories/subcategories/all").json()[0]
    r = client.post(
        f"{API}/categories/subcategories",
        json={"name": sub["name"], "categoryId": sub["categoryId"]},
    )
    assert r.status_code == 409, r.text
