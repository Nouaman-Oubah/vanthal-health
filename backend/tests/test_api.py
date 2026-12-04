import pytest

READ_ENDPOINTS = [
    "/api/analytics/overview", "/api/analytics/revenue-trend", "/api/analytics/top-products",
    "/api/analytics/by-category", "/api/analytics/top-clients", "/api/analytics/by-city",
    "/api/analytics/sales-reps", "/api/analytics/partners", "/api/analytics/patients",
    "/api/inventory", "/api/inventory?status=low", "/api/inventory/lots?expiring_within=60",
    "/api/products", "/api/partners", "/api/clients", "/api/patients?q=a", "/api/employees",
    "/api/employees?filter=department:Sales", "/api/clients?filter=active:false",
    "/api/sales-orders", "/api/purchase-orders?late_only=true", "/api/lookups", "/api/search?q=gluc",
]


def test_requires_login(client):
    assert client.get("/api/products").status_code == 401


def test_wrong_password(client):
    assert client.post("/api/auth/login", json={"username": "admin", "password": "nope"}).status_code == 401


@pytest.mark.parametrize("url", READ_ENDPOINTS)
def test_read_endpoints(client, auth, url):
    r = client.get(url, headers=auth)
    assert r.status_code == 200, r.text


def test_overview_has_numbers(client, auth):
    d = client.get("/api/analytics/overview", headers=auth).json()
    assert d["current"]["revenue"] > 0
    assert d["inventory"]["low_stock_products"] > 0


def test_lot_trace_reaches_patients(client, auth):
    hist = client.get("/api/patients/1/history", headers=auth).json()
    pid = 1
    while not hist:
        pid += 1
        hist = client.get(f"/api/patients/{pid}/history", headers=auth).json()
    t = client.get(f"/api/trace/{hist[0]['lot_number']}", headers=auth).json()
    assert t["clients"] and any(p["id"] == pid for p in t["patients"])


def test_partner_crud(client, auth):
    body = dict(name="Test Partner", kind="Importer", country="Morocco", city="Rabat", contact_name="X",
                email="x@example.com", phone="1", payment_terms_days=30, lead_time_days=5, rating=4, active=True)
    r = client.post("/api/partners", headers=auth, json=body)
    assert r.status_code == 201
    pid = r.json()["id"]
    assert client.patch(f"/api/partners/{pid}", headers=auth, json={"rating": 3.5}).json()["rating"] == 3.5
    assert client.post("/api/partners", headers=auth, json=body).status_code == 409
    assert client.delete(f"/api/partners/{pid}", headers=auth).status_code == 204
    # partner 1 has products and orders -> cannot be hard-deleted
    assert client.delete("/api/partners/1", headers=auth).status_code == 409


def test_receive_purchase_order(client, auth):
    po = client.get("/api/purchase-orders?status=Ordered&page_size=1", headers=auth).json()["items"][0]
    assert client.post(f"/api/purchase-orders/{po['id']}/receive", headers=auth).json()["status"] == "Received"
    assert client.post(f"/api/purchase-orders/{po['id']}/receive", headers=auth).status_code == 409


def test_signing_key_persists_without_env(monkeypatch):
    from app import auth, main
    from app.db import SessionLocal
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with SessionLocal() as db:
        main._load_secret_key(db)
    first = auth.SECRET_KEY
    auth.SECRET_KEY = "something-else"          # simulate a fresh process
    with SessionLocal() as db:
        main._load_secret_key(db)
    assert auth.SECRET_KEY == first
