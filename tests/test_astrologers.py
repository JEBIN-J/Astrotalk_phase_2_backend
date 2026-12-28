"""Adding and managing astrologers from the admin panel."""
import pytest

from app import create_app
from app.core.config import Config

URL = "/api/v1/admin/astrologers"
RAVI = {"name": " Ravi Kumar ", "phone": "+91 98765-43210", "email": "", "specialties": ["Tarot", "Vedic Astrology"],
        "languages": ["Tamil"], "experience": "12", "price": "25", "about": "", "photo": "", "active": True}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "USAGE_DB_PATH", str(tmp_path / "usage.db"))
    monkeypatch.setattr(Config, "ADMIN_PASSWORD", "s3cret")
    return create_app()


@pytest.fixture
def admin(app):
    client = app.test_client()
    client.post("/api/v1/admin/login", json={"username": "admin", "password": "s3cret"})
    return client


def test_needs_login(app):
    client = app.test_client()
    assert client.get("/astrologers").headers["Location"] == "/login"
    assert client.get(URL).status_code == client.post(URL, json=RAVI).status_code == 401
    assert client.put(URL + "/1", json=RAVI).status_code == client.delete(URL + "/1").status_code == 401


def test_add_edit_delete(admin):
    assert admin.get("/astrologers").status_code == 200
    assert admin.post(URL, json=RAVI).status_code == 201
    a, = admin.get(URL).json
    assert (a["name"], a["phone"], a["experience"], a["price"], a["active"]) == ("Ravi Kumar", "+919876543210", 12, 25, True)
    assert a["specialties"] == ["Vedic Astrology", "Tarot"]

    # What the page sends for "Hide": the listed record with one change.
    assert admin.put(f"{URL}/{a['id']}", json={**a, "active": False, "price": 30}).status_code == 200
    assert [(x["active"], x["price"]) for x in admin.get(URL).json] == [(False, 30)]

    assert admin.delete(f"{URL}/{a['id']}").status_code == 200
    assert admin.get(URL).json == []
    assert admin.delete(f"{URL}/{a['id']}").status_code == admin.put(f"{URL}/{a['id']}", json=RAVI).status_code == 404


def test_same_phone_twice(admin):
    admin.post(URL, json=RAVI)
    r = admin.post(URL, json={**RAVI, "phone": "+919876543210"})
    assert r.status_code == 400 and "already" in r.json["message"]


@pytest.mark.parametrize("wrong", [
    {"name": " "}, {"phone": "12"}, {"email": "x"}, {"specialties": []}, {"languages": ["Klingon"]}, {"specialties": [["Tarot"]]},
    {"experience": "-1"}, {"price": "2.5"}, {"price": ""}, {"photo": "https://example.com/a.jpg"},
    {"photo": "data:image/svg+xml;base64,AAAA"}, {"photo": "data:image/png;base64," + "A" * 300_000}])
def test_wrong_details_are_refused(admin, wrong):
    r = admin.post(URL, json={**RAVI, **wrong})
    assert r.status_code == 400 and r.json["message"]
    assert admin.get(URL).json == []


def test_missing_body(admin):
    assert admin.post(URL).status_code == 400


def test_app_sees_active_astrologers_without_contacts(app, admin):
    admin.post(URL, json=RAVI)
    admin.post(URL, json={**RAVI, "name": "Hidden", "phone": "9000000001", "active": False})
    a, = app.test_client().get("/api/v1/astrologers").json
    assert a["name"] == "Ravi Kumar" and not {"phone", "email", "active"} & set(a)


def test_feedback_reaches_admin(app, admin):
    phone, send = app.test_client(), "/api/v1/usage/feedback"
    headers = {"X-Device-Id": "a" * 32}
    assert phone.get("/api/v1/admin/feedback").status_code == 401
    phone.post("/api/v1/usage/event", json={"section": "Tarot", "profile": {"name": "Asha"}}, headers=headers)
    assert phone.post(send, json={"message": "Good app"}).status_code == 400
    assert phone.post(send, json={"message": " "}, headers=headers).status_code == 400
    assert phone.post(send, json={"message": "Good app"}, headers=headers).status_code == 201
    f, = admin.get("/api/v1/admin/feedback").json
    assert (f["user"], f["message"]) == ("Asha", "Good app")
    codes = [phone.post(send, json={"message": "again"}, headers=headers).status_code for _ in range(10)]
    assert codes == [201] * 9 + [429]
