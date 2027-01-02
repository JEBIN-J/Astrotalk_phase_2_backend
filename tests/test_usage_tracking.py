"""App usage tracking and admin access control."""
import pytest

from app import create_app
from app.core.config import Config
from app.services import usage_service

PHONE = {"X-Device-Id": "a" * 32, "X-App-Platform": "android"}
BIRTH = {"name": "Asha", "date_of_birth": "1995-05-10", "time_of_birth": "10:30:00",
         "place_of_birth": "Chennai, India", "latitude": 13.08, "longitude": 80.27, "timezone": 5.5}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "USAGE_DB_PATH", str(tmp_path / "usage.db"))
    monkeypatch.setattr(Config, "ADMIN_PASSWORD", "s3cret")
    monkeypatch.setattr(Config, "FIREBASE_PROJECT_ID", "")  # not the real one from .env
    return create_app()


@pytest.fixture
def phone(app):
    return app.test_client()


@pytest.fixture
def admin(app):
    client = app.test_client()
    assert client.post("/api/v1/admin/login", json={"username": "admin", "password": "s3cret"}).status_code == 200
    return client


def test_admin_data_needs_login(app):
    client = app.test_client()
    for path in ("stats", "users", "users/1", "analytics", "activity"):
        assert client.get(f"/api/v1/admin/{path}").status_code == 401
    assert client.post("/api/v1/admin/notifications/send", json={"title": "a", "message": "b"}).status_code == 401
    assert client.post("/api/v1/admin/login", json={"username": "admin", "password": "admin123"}).status_code == 401
    forged = {"Authorization": "Bearer forged"}
    assert client.get("/api/v1/admin/stats", headers=forged).status_code == 401
    assert client.get("/users").headers["Location"] == "/login"


def test_bearer_token_and_logout(app, admin):
    token = app.test_client().post("/api/v1/admin/login", json={"username": "admin", "password": "s3cret"}).json["access_token"]
    assert app.test_client().get("/api/v1/admin/stats", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    admin.post("/api/v1/admin/logout")
    assert admin.get("/api/v1/admin/stats").status_code == 401


def test_usage_reaches_admin(phone, admin):
    assert phone.post("/api/v1/horoscope/user-daily-insight", json=BIRTH, headers=PHONE).status_code == 200
    assert phone.post("/api/v1/usage/event", json={"section": "Horoscope", "profile": BIRTH}, headers=PHONE).status_code == 204
    for _ in range(3):  # reloads of the same chart count once
        assert phone.post("/api/v1/horoscope/kundli", json=BIRTH, headers=PHONE).status_code == 200
    phone.post("/api/v1/ai-astro/chat", json={"question": "Career?", "password": "hidden"}, headers=PHONE)

    user, = admin.get("/api/v1/admin/users").json
    assert (user["name"], user["platform"], user["uses"], user["top_section"], user["active"]) == ("Asha", "android", 2, "Horoscope", True)
    stats = admin.get("/api/v1/admin/stats").json
    assert (stats["total_users"], stats["daily_active_users"], stats["kundli_generated"], stats["ai_calls_made"]) == (1, 1, 1, 1)
    detail = admin.get(f"/api/v1/admin/users/{user['id']}").json
    assert detail["app_opens"] == 1 and {"section": "Horoscope", "users": 1, "opens": 1, "uses": 1} in detail["sections"]
    events = admin.get("/api/v1/admin/activity").json["events"]
    assert [e["feature"] for e in events] == ["AI question", "Kundli", "Opened", "Opened the app"]
    assert events[0]["details"] == {"question": "Career?"} and events[1]["details"]["place_of_birth"] == "Chennai, India"
    analytics = admin.get("/api/v1/admin/analytics?days=7").json
    assert analytics["users"] == 1 and len(analytics["daily"]) == 7 and analytics["daily"][-1]["users"] == 1
    page = admin.get("/api/v1/admin/activity?limit=1").json
    assert page["more"] and admin.get(f"/api/v1/admin/activity?limit=1&before={page['events'][0]['id']}").json["events"][0]["feature"] == "Kundli"
    assert len(admin.get("/api/v1/admin/activity?group=chart").json["events"]) == 1


def test_who_is_counted(phone, admin):
    phone.get("/api/v1/horoscope/daily?sign=Aries")                                             # a browser, not the app
    assert admin.get("/api/v1/admin/users").json == []
    phone.get("/api/v1/horoscope/daily?sign=Aries", headers={"User-Agent": "Dart/3.9 (dart:io)"})
    phone.post("/api/v1/horoscope/user-daily-insight", json={**BIRTH, "name": "User"}, headers=PHONE)
    assert {u["name"] for u in admin.get("/api/v1/admin/users").json} == {"Older app version", "Guest 2"}
    assert phone.post("/api/v1/usage/event", json={"section": "Nope"}, headers=PHONE).status_code == 400
    assert phone.post("/api/v1/usage/event", json={"section": "Tarot"}).status_code == 400


def test_phone_numbers_are_masked():
    assert usage_service._clean({"phone_number": "9876543210"}) == {"phone": "ending 3210"}


def test_tracking_failure_never_breaks_the_app(phone, monkeypatch):
    monkeypatch.setattr(usage_service, "record", lambda *a, **k: 1 / 0)
    assert phone.post("/api/v1/horoscope/kundli", json=BIRTH, headers=PHONE).status_code == 200


def test_tracked_paths_exist(app):
    rules = {r.rule for r in app.url_map.iter_rules()}
    assert [p for p in usage_service.FEATURES if f"/api/v1/{p}" not in rules] == []


@pytest.mark.parametrize("remember, days", [(False, 0.5), (True, 30)])
def test_remember_me(app, monkeypatch, remember, days):
    import time
    client, now = app.test_client(), time.time()
    r = client.post("/api/v1/admin/login", json={"username": "admin", "password": "s3cret", "remember": remember})
    assert ("Expires=" in r.headers["Set-Cookie"]) == remember
    assert client.get("/").status_code == 200
    monkeypatch.setattr("app.api.v1.admin.time.time", lambda: now + days * 86400 + 5)
    assert client.get("/api/v1/admin/stats").status_code == 401
    assert client.get("/").headers["Location"] == "/login"
