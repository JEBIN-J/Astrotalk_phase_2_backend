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
    assert share().json == {"phone": "+919876543210", "verified": False}
    assert share("+1 (202) 555-0123").json == {"phone": "+12025550123", "verified": False}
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


@pytest.fixture
def firebase(monkeypatch):
    """Signs tokens like Google does, with our own key in place of Google's."""
    import datetime as dt
    import json
    import time

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from google.auth import crypt, jwt
    from google.oauth2 import id_token

    def pair():
        key, name = rsa.generate_private_key(public_exponent=65537, key_size=2048), x509.Name([])
        now = dt.datetime.now(dt.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
                .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=1)).sign(key, hashes.SHA256()))
        pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption())
        return crypt.RSASigner.from_string(pem, "k1"), cert.public_bytes(serialization.Encoding.PEM).decode()

    (google, cert), (stranger, _) = pair(), pair()
    monkeypatch.setattr(id_token, "_fetch_certs", lambda request, url: {"k1": cert})
    monkeypatch.setattr(Config, "FIREBASE_PROJECT_ID", "astro-test")

    def token(phone="+919876543210", forged=False, **changes):
        now = int(time.time())
        claims = {"iss": "https://securetoken.google.com/astro-test", "aud": "astro-test", "sub": "u1",
                  "iat": now - 5, "exp": now + 3600, "phone_number": phone, **changes}
        return jwt.encode(stranger if forged else google, {k: v for k, v in claims.items() if v is not None}).decode()
    return token


def verify(app, token, device=DEVICE):
    return app.test_client().put("/api/v1/usage/whatsapp", json={"id_token": token, "agreed": True}, headers=device)


def test_with_firebase_only_a_proven_number_is_saved(app, admin, share, firebase):
    assert share().status_code == 400  # typed, not proven
    bad = {"forged": firebase(forged=True), "expired": firebase(iat=1000, exp=2000), "other project": firebase(aud="other"),
           "other issuer": firebase(iss="https://evil.example"), "no phone": firebase(None), "junk": "a.b.c", "list": ["x"], "empty": ""}
    for why, token in bad.items():
        assert verify(app, token).status_code == 400, why
    assert admin.get("/api/v1/admin/users").json == []
    assert verify(app, firebase()).json == {"phone": "+919876543210", "verified": True}
    user, = admin.get("/api/v1/admin/users").json
    assert user["phone"] == "+919876543210" and user["phone_verified"] is True
    assert whatsapp_service.contacts()[0]["verified"] is True
    app.test_client().delete("/api/v1/usage/whatsapp", headers=DEVICE)
    user, = admin.get("/api/v1/admin/users").json
    assert user["phone"] is None and user["phone_verified"] is False


def test_server_problems_are_not_blamed_on_the_user(app, firebase, monkeypatch):
    from google.auth import exceptions
    from google.oauth2 import id_token

    def offline(request, url): raise exceptions.TransportError("offline")
    monkeypatch.setattr(id_token, "_fetch_certs", offline)
    assert verify(app, firebase()).status_code == 503
    monkeypatch.setattr(Config, "FIREBASE_PROJECT_ID", "")
    assert verify(app, firebase()).status_code == 503


def test_reinstall_is_the_same_person(app, admin, share, firebase, monkeypatch):
    client = app.test_client()
    birth = {"name": "Asha", "date_of_birth": "1995-05-10"}
    new = {**DEVICE, "X-Device-Id": "c" * 32}
    typed = {**DEVICE, "X-Device-Id": "d" * 32}
    monkeypatch.setattr(Config, "FIREBASE_PROJECT_ID", "")
    share(headers=typed)  # someone else typed this number
    monkeypatch.setattr(Config, "FIREBASE_PROJECT_ID", "astro-test")
    client.post("/api/v1/usage/event", json={"section": "Tarot", "profile": birth}, headers=DEVICE)
    client.post("/api/v1/usage/feedback", json={"message": "Nice app"}, headers=DEVICE)
    verify(app, firebase())
    admin.post("/api/v1/admin/users/2/whatsapp", json={"message": "Hello"})
    client.post("/api/v1/usage/event", json={"section": "Horoscope"}, headers=new)
    assert len(admin.get("/api/v1/admin/users").json) == 3
    assert verify(app, firebase(), new).status_code == 200
    users = {u["id"]: u for u in admin.get("/api/v1/admin/users").json}
    assert set(users) == {1, 2} and users[1]["phone"] is None
    assert users[2]["name"] == "Asha" and users[2]["phone_verified"]
    assert {s["section"] for s in admin.get("/api/v1/admin/users/2").json["sections"]} == {"Tarot", "Feedback", "Horoscope"}
    assert len(admin.get("/api/v1/admin/users/2/whatsapp").json) == 1
    client.post("/api/v1/usage/event", json={"section": "Numerology"}, headers=new)
    assert len(admin.get("/api/v1/admin/users").json) == 2
    assert verify(app, firebase(), new).status_code == 200  # again on the same install
