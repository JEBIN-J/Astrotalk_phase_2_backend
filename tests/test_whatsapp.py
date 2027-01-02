"""WhatsApp numbers shared by app users, and messages to them."""
import pytest

from app.core.config import Config
from app.services import whatsapp_service
from tests.test_usage_tracking import admin, app  # noqa: F401

DEVICE = {"X-Device-Id": "b" * 32, "X-App-Platform": "android"}


@pytest.fixture
def share(app):
    def put(phone="98765 43210", agreed=True, headers=DEVICE):
        return app.test_client().put("/api/v1/usage/whatsapp", json={"phone": phone, "agreed": agreed}, headers=headers)
    return put


def test_number_needs_agreement_and_can_be_removed(app, admin, share):
    assert share(agreed=False).status_code == 400
    assert share(headers={}).status_code == 400
    for wrong in ("", "12345", "+91123", "abc", "1234567890"):
        assert share(wrong).status_code == 400, wrong
    assert admin.get("/api/v1/admin/users").json == []
    assert share().json == {"phone": "+919876543210"}
    assert share("+1 (202) 555-0123").json == {"phone": "+12025550123"}
    user, = admin.get("/api/v1/admin/users").json
    assert user["phone"] == "+12025550123"
    assert app.test_client().delete("/api/v1/usage/whatsapp", headers=DEVICE).status_code == 200
    assert admin.get("/api/v1/admin/users").json[0]["phone"] is None
    assert admin.post(f"/api/v1/admin/users/{user['id']}/whatsapp", json={"message": "Hello"}).status_code == 404


def test_without_business_account_gives_a_link(admin, share):
    share()
    url = "/api/v1/admin/users/1/whatsapp"
    assert admin.post(url, json={"message": " "}).status_code == 400
    assert admin.post(url, json=["x"]).status_code == 400
    sent = admin.post(url, json={"message": "Hi & नमस्ते\nbye"}).json
    assert sent["status"] == "opened" and sent["url"].startswith("https://wa.me/919876543210?text=Hi%20%26%20")
    assert [(m["sender"], m["status"]) for m in admin.get(url).json] == [("AstroTalk", "opened")]
    for _ in range(whatsapp_service.PER_USER_PER_DAY - 1):
        assert admin.post(url, json={"message": "Hello"}).status_code == 200
    assert admin.post(url, json={"message": "Hello"}).status_code == 400


def test_business_account_sends_template(admin, share, monkeypatch):
    share()
    for key, value in (("TOKEN", "t0ken"), ("PHONE_ID", "555"), ("TEMPLATE", "note")):
        monkeypatch.setattr(Config, "WHATSAPP_" + key, value)
    calls = []

    class Reply:
        ok, status_code = True, 200
        def json(self): return {"error": {"message": "Template paused"}}

    monkeypatch.setattr(whatsapp_service.requests, "post", lambda url, **kw: calls.append((url, kw)) or Reply())
    assert admin.post("/api/v1/admin/users/1/whatsapp", json={"message": "Line one\nline  two"}).json == {"status": "sent"}
    url, sent = calls[0]
    assert url.endswith("/555/messages") and sent["json"]["to"] == "919876543210"
    values = [p["text"] for p in sent["json"]["template"]["components"][0]["parameters"]]
    assert values == ["there", "AstroTalk", "Line one line two"]
    Reply.ok = False
    failed = admin.post("/api/v1/admin/users/1/whatsapp", json={"message": "Hello"})
    assert failed.status_code == 502 and "Template paused" in failed.json["detail"]


def test_astrologers_need_login_and_see_masked_numbers(app, admin, share):
    share()
    client = app.test_client()
    assert client.get("/api/v1/astrologers/contacts").status_code == 401
    assert client.post("/api/v1/astrologers/contacts/1/whatsapp", json={"message": "Hello"}).status_code == 401
    assert client.post("/api/v1/admin/users/1/whatsapp", json={"message": "Hello"}).status_code == 401
    made = admin.post("/api/v1/admin/astrologers", json={
        "name": "Ravi", "phone": "+919000000001", "email": "ravi@example.com", "password": "stars-2026",
        "specialties": ["Tarot"], "languages": ["Tamil"], "experience": 1, "price": 5})
    assert made.status_code == 201, made.json
    token = client.post("/api/v1/astrologers/login", json={"email": "ravi@example.com", "password": "stars-2026"}).json["access_token"]
    auth = {"Authorization": "Bearer " + token}
    listed = client.get("/api/v1/astrologers/contacts", headers=auth)
    assert listed.json["automatic"] is False and listed.json["contacts"][0]["phone"] == "•••• 3210"
    assert "9876543210" not in listed.text
    assert client.post("/api/v1/astrologers/contacts/1/whatsapp", json={"message": "Hello"}, headers=auth).json["status"] == "opened"
    assert admin.get("/api/v1/admin/users/1/whatsapp").json[0]["sender"] == "Ravi"


def test_whatsapp_page_is_in_the_sidebar(app, admin):
    assert 'href="/whatsapp"' in admin.get("/").text
    assert admin.get("/whatsapp").status_code == 200
    assert app.test_client().get("/whatsapp").headers["Location"] == "/login"
