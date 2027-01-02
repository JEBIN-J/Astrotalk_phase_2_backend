"""Records which mobile app sections are used, and by whom, for the admin panel.

Kept in its own SQLite file (not dataset.db, which is committed to git) because
it holds personal details such as names and birth data.
"""
import json
import logging
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta

from app.core.config import config

log = logging.getLogger(__name__)

# API path (after /api/v1/) -> (section, feature). Section names match the app's home screen.
# Lookups the app makes by itself (places, ayanamsa values, catalogues...) are left out on purpose.
FEATURES = {
    "horoscope/kundli": ("Horoscope", "Kundli"),
    "horoscope/dasha": ("Horoscope", "Dasha"),
    "horoscope/planets": ("Horoscope", "Planets"),
    "horoscope/divisional": ("Horoscope", "Divisional charts"),
    "horoscope/ashtakvarga": ("Horoscope", "Ashtakvarga"),
    "horoscope/upagrahas": ("Horoscope", "Upagrahas"),
    "horoscope/arudhas": ("Horoscope", "Arudhas"),
    "horoscope/kota-chakra": ("Horoscope", "Kota Chakra"),
    "reports/kundli-pdf": ("Horoscope", "Kundli PDF"),
    "horoscope/kp": ("KP System", "KP chart"),
    "horoscope/lal-kitab": ("Lal Kitab", "Lal Kitab chart"),
    "horoscope/bnn": ("BNN Nadi", "BNN chart"),
    "horoscope/jaimini": ("Jaimini", "Jaimini chart"),
    "horoscope/daily": ("Daily Horoscope", "Daily reading"),
    "varshaphal/calculate": ("Varshaphal", "Annual chart"),
    "prashna/chart": ("Prashna", "Prashna chart"),
    "horary/chart": ("Horary", "Horary chart"),
    "ai-astro/chat": ("Chat Bot", "AI question"),
    "numerology/profile": ("Numerology", "Profile"),
    "numerology/life-path": ("Numerology", "Life path"),
    "numerology/birth-day": ("Numerology", "Birth day"),
    "numerology/personal-year": ("Numerology", "Personal year"),
    "numerology/personality-soul": ("Numerology", "Personality and soul"),
    "numerology/name-analysis": ("Numerology", "Name analysis"),
    "numerology/missing-numbers": ("Numerology", "Missing numbers"),
    "numerology/remedies": ("Numerology", "Remedies"),
    "numerology/phone-analysis": ("Numerology", "Mobile number"),
    "numerology/crystal-match": ("Numerology", "Crystal match"),
    "numerology/child-analysis": ("Numerology", "Child numerology"),
    "numerology/child-name-comparison": ("Numerology", "Child name comparison"),
    "numerology/advanced-compatibility": ("Numerology", "Compatibility"),
    "numerology/chart-workspace": ("Numerology", "Chart workspace"),
    "numerology/astrologer-workspace": ("Numerology", "Astrologer workspace"),
    "numerology/angel-numbers/lookup": ("Numerology", "Angel number"),
    "numerology/angel-numbers/personal-number": ("Numerology", "Personal angel number"),
    "tarot/daily": ("Tarot", "Daily card"),
    "tarot/single": ("Tarot", "Single card"),
    "tarot/three-card": ("Tarot", "Three cards"),
    "tarot/celtic-cross": ("Tarot", "Celtic cross"),
    "tarot/yes-no": ("Tarot", "Yes or no"),
    "tarot/love": ("Tarot", "Love"),
    "tarot/career": ("Tarot", "Career"),
    "tarot/year-ahead": ("Tarot", "Year ahead"),
    "tarot/astro": ("Tarot", "Astro tarot"),
    "tarot/astrological-spread": ("Tarot", "Astrological spread"),
}
for _prefix in ("horoscope/match-making", "match-making"):
    for _tail in ("", "/", "/calculate", "/ashta-koota", "/porutham", "/dosha-analysis"):
        FEATURES[_prefix + _tail] = ("Match Making", "Match")
    FEATURES[_prefix + "/save-report"] = ("Match Making", "Saved report")

# The app's home screen calls this once each time it opens.
APP_OPEN_PATH = "horoscope/user-daily-insight"
# Home screen items the app may report as opened.
SCREENS = {section for section, _ in FEATURES.values()} | {
    "Muhurat", "AI Calling", "Face Reading", "Palm Reading", "Daily Quotes", "Notifications", "Subscribe"}

# Request fields worth showing to the admin. Anything else is not stored.
DETAIL_FIELDS = (
    "name", "date_of_birth", "dob", "time_of_birth", "place_of_birth", "place", "latitude", "longitude",
    "timezone", "ayanamsa", "custom_ayanamsa", "bhava_system", "days_in_year", "gender", "question", "category", "target_year", "horary_number", "sequence",
    "birth_name", "current_name", "child_name", "parent_name", "name_a", "name_b", "dob_a", "dob_b",
    "person_a_name", "person_b_name", "person_a_dob", "person_b_dob", "relationship_type", "sign")

CHART_TYPES = [("Vedic Kundli", "feature='Kundli'"), ("KP Kundli", "section='KP System'"),
               ("Lal Kitab", "section='Lal Kitab'"), ("Numerology", "section='Numerology'")]
GROUPS = {"chart": "kind='use' AND (" + " OR ".join(c for _, c in CHART_TYPES) + ")",
          "ai": "kind='use' AND section='Chat Bot'"}
OLD_APP = "older-app-version"
REPEAT_SECONDS = 60
FEEDBACK_PER_DAY = 10


@contextmanager
def _db():
    os.makedirs(os.path.dirname(config.USAGE_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(config.USAGE_DB_PATH, timeout=3)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db():
    with _db() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS app_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT UNIQUE NOT NULL,
                platform TEXT,
                profile TEXT NOT NULL DEFAULT '{}',
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS usage_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES app_users(id),
                kind TEXT NOT NULL,          -- app_open, open (a section) or use (a calculation)
                section TEXT NOT NULL,
                feature TEXT NOT NULL,
                ok INTEGER NOT NULL DEFAULT 1,
                details TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL     -- UTC
            );
            CREATE INDEX IF NOT EXISTS idx_events_user ON usage_events(user_id, id);
            CREATE INDEX IF NOT EXISTS idx_events_time ON usage_events(created_at);
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES app_users(id),
                message TEXT NOT NULL,
                created_at TEXT NOT NULL     -- UTC
            );
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)


def session_key():
    """Random key for signing admin sessions, created once per installation."""
    with _db() as db:
        db.execute("INSERT OR IGNORE INTO settings VALUES ('session_key', ?)", (secrets.token_hex(32),))
        return db.execute("SELECT value FROM settings WHERE key='session_key'").fetchone()[0]


# ---------------------------------------------------------------- recording

def _utc(delta=timedelta()):
    return (datetime.utcnow() - delta).strftime("%Y-%m-%d %H:%M:%S")


def _device(headers):
    device = headers.get("X-Device-Id", "")
    if re.fullmatch(r"[A-Za-z0-9-]{16,64}", device):
        return device
    # Installs from before tracking existed can't be told apart, so they share one entry.
    return OLD_APP if headers.get("User-Agent", "").startswith("Dart/") else None


def _clean(data):
    """Keep only known, short fields from a request."""
    out = {}
    if not isinstance(data, dict):
        return out
    for key in DETAIL_FIELDS:
        value = data.get(key)
        if isinstance(value, (str, int, float)) and not isinstance(value, bool) and value != "":
            out[key] = value[:300] if isinstance(value, str) else value
    for key in ("boy", "girl", "birth_details"):
        if isinstance(data.get(key), dict):
            nested = _clean(data[key])
            if nested:
                out[key] = nested
    phone = str(data.get("phone_number") or data.get("mobile_number") or "")
    if phone:
        out["phone"] = "ending " + phone[-4:]
    return out


def record(headers, kind, section, feature, details=None, ok=True, profile=None):
    device = _device(headers)
    if not device:
        return False
    now = _utc()
    platform = re.sub(r"[^A-Za-z]", "", headers.get("X-App-Platform", ""))[:20] or None
    # "User" is the app's placeholder until someone enters their details.
    profile = _clean(profile)
    if profile.get("name", "User").strip().lower() == "user" or device == OLD_APP:
        profile = {}
    details = json.dumps(details or {}, ensure_ascii=False)
    with _db() as db:
        # Update first: an upsert would use up a new id on every request.
        seen = db.execute("UPDATE app_users SET last_seen=?, platform=COALESCE(?, platform) WHERE device_id=?",
                          (now, platform, device)).rowcount
        if not seen:
            db.execute("""INSERT INTO app_users (device_id, platform, first_seen, last_seen) VALUES (?,?,?,?)
                          ON CONFLICT(device_id) DO NOTHING""", (device, platform, now, now))
        user_id = db.execute("SELECT id FROM app_users WHERE device_id=?", (device,)).fetchone()[0]
        if profile:
            db.execute("UPDATE app_users SET profile=? WHERE id=?", (json.dumps(profile, ensure_ascii=False), user_id))
        # Screens often reload the same thing; count that once.
        repeat = db.execute("""SELECT 1 FROM usage_events WHERE user_id=? AND kind=? AND section=? AND feature=?
                               AND ok=? AND details=? AND created_at>=? LIMIT 1""",
                            (user_id, kind, section, feature, int(ok), details,
                             _utc(timedelta(seconds=REPEAT_SECONDS)))).fetchone()
        if not repeat:
            db.execute("""INSERT INTO usage_events (user_id, kind, section, feature, ok, details, created_at)
                          VALUES (?,?,?,?,?,?,?)""", (user_id, kind, section, feature, int(ok), details, now))
    return True


def add_feedback(headers, message):
    """Save a message from the app. Returns False if this person already sent many today."""
    device = _device(headers)
    if not device:
        raise ValueError("X-Device-Id header is required")
    record(headers, "use", "Feedback", "Sent feedback")
    with _db() as db:
        user_id = db.execute("SELECT id FROM app_users WHERE device_id=?", (device,)).fetchone()[0]
        today = db.execute("SELECT COUNT(*) FROM feedback WHERE user_id=? AND created_at>=?",
                           (user_id, _utc(timedelta(days=1)))).fetchone()[0]
        if today >= FEEDBACK_PER_DAY:
            return False
        db.execute("INSERT INTO feedback (user_id, message, created_at) VALUES (?,?,?)", (user_id, message, _utc()))
    return True


def feedback():
    """Latest messages from the app, newest first."""
    with _db() as db:
        rows = db.execute("""SELECT f.id, f.user_id, f.message, f.created_at, u.profile, u.device_id
                             FROM feedback f JOIN app_users u ON u.id=f.user_id ORDER BY f.id DESC LIMIT 200""").fetchall()
    return [{"id": r["id"], "user_id": r["user_id"], "user": _name(json.loads(r["profile"]), r["user_id"], r["device_id"]),
             "message": r["message"], "at": _iso(r["created_at"])} for r in rows]


def track_request(request, response):
    """Flask after_request hook. Must never break the user's request."""
    try:
        path = request.path.removeprefix("/api/v1/")
        if request.method in ("GET", "POST") and (path in FEATURES or path == APP_OPEN_PATH):
            data = request.get_json(silent=True) if request.method == "POST" else request.args.to_dict()
            if path == APP_OPEN_PATH:
                record(request.headers, "app_open", "App", "Opened the app", profile=data)
            else:
                record(request.headers, "use", *FEATURES[path], details=_clean(data), ok=response.status_code < 400)
    except Exception:
        log.exception("Could not record app usage")
    return response


# ---------------------------------------------------------------- reporting

def _name(profile, user_id, device):
    return "Older app version" if device == OLD_APP else profile.get("name") or f"Guest {user_id}"


def _iso(utc_text):
    return utc_text.replace(" ", "T") + "Z" if utc_text else None


def _user(row):
    profile = json.loads(row["profile"])
    return {"id": row["id"], "name": _name(profile, row["id"], row["device_id"]), "profile": profile,
            "phone": row["phone"], "phone_verified": bool(row["phone_verified_at"]), "platform": row["platform"], "joined": _iso(row["first_seen"]), "last_active": _iso(row["last_seen"]),
            "active": row["last_seen"] >= _utc(timedelta(days=7))}


def users():
    with _db() as db:
        totals = {r["user_id"]: r["n"] for r in db.execute(
            "SELECT user_id, COUNT(*) n FROM usage_events WHERE kind='use' AND ok=1 GROUP BY user_id")}
        top = {}
        for r in db.execute("""SELECT user_id, section, COUNT(*) n FROM usage_events
                               WHERE kind!='app_open' AND ok=1 GROUP BY user_id, section ORDER BY n DESC"""):
            top.setdefault(r["user_id"], r["section"])
        return [{**_user(r), "uses": totals.get(r["id"], 0), "top_section": top.get(r["id"])}
                for r in db.execute("SELECT * FROM app_users ORDER BY last_seen DESC, id DESC")]


def _sections(db, where, args=()):
    return [dict(r) for r in db.execute(f"""
        SELECT section, COUNT(DISTINCT user_id) users, SUM(kind='open') opens, SUM(kind='use' AND ok=1) uses
        FROM usage_events WHERE kind!='app_open' AND {where} GROUP BY section
        ORDER BY uses + opens DESC, section""", args)]


def user_detail(user_id):
    with _db() as db:
        row = db.execute("SELECT * FROM app_users WHERE id=?", (user_id,)).fetchone()
        if not row:
            return None
        counts = db.execute("""SELECT COALESCE(SUM(kind='app_open'),0) app_opens,
            COALESCE(SUM(kind='use' AND ok=1),0) uses, COUNT(DISTINCT date(created_at,'localtime')) days
            FROM usage_events WHERE user_id=?""", (user_id,)).fetchone()
        return {**_user(row), **dict(counts), "sections": _sections(db, "user_id=?", (user_id,))}


def activity(user_id=None, section=None, group=None, before=None, limit=30):
    where, args = ["1=1"], []
    for clause, value in (("user_id=?", user_id), ("section=?", section), ("e.id<?", before)):
        if value:
            where.append(clause)
            args.append(value)
    if group in GROUPS:
        where.append(GROUPS[group])
    with _db() as db:
        rows = db.execute(f"""SELECT e.*, u.profile, u.device_id FROM usage_events e JOIN app_users u ON u.id=e.user_id
                              WHERE {' AND '.join(where)} ORDER BY e.id DESC LIMIT ?""",
                          (*args, max(1, min(limit, 100)) + 1)).fetchall()
    limit = max(1, min(limit, 100))
    return {"more": len(rows) > limit, "events": [
        {"id": r["id"], "user_id": r["user_id"], "user": _name(json.loads(r["profile"]), r["user_id"], r["device_id"]),
         "kind": r["kind"], "section": r["section"], "feature": r["feature"], "ok": bool(r["ok"]),
         "details": json.loads(r["details"]), "at": _iso(r["created_at"])} for r in rows[:limit]]}


def analytics(days):
    """Usage over the last `days` local calendar days, today included."""
    today = datetime.now().date()
    dates = [(today - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
    since = "date(created_at,'localtime')>=?"
    with _db() as db:
        daily = {r["day"]: r["n"] for r in db.execute(f"""SELECT date(created_at,'localtime') day,
            COUNT(DISTINCT user_id) n FROM usage_events WHERE {since} GROUP BY day""", (dates[0],))}
        total = db.execute(f"""SELECT COUNT(DISTINCT user_id) users, COALESCE(SUM(kind='app_open'),0) app_opens,
            COALESCE(SUM(kind='use' AND ok=1),0) uses, COALESCE(SUM(ok=0),0) failed
            FROM usage_events WHERE {since}""", (dates[0],)).fetchone()
        features = [dict(r) for r in db.execute(f"""SELECT section, feature, COUNT(*) uses,
            COUNT(DISTINCT user_id) users FROM usage_events WHERE kind='use' AND ok=1 AND {since}
            GROUP BY section, feature ORDER BY uses DESC, feature LIMIT 10""", (dates[0],))]
        new = db.execute("SELECT COUNT(*) FROM app_users WHERE date(first_seen,'localtime')>=?", (dates[0],)).fetchone()[0]
        return {"days": days, **dict(total), "new_users": new, "sections": _sections(db, since, (dates[0],)),
                "features": features, "daily": [{"date": d, "users": daily.get(d, 0)} for d in dates]}


def _change(now, before):
    return round((now - before) / before * 100, 1) if before else None


def stats():
    now = datetime.now()
    today, week = now.date().isoformat(), (now.date() - timedelta(days=6)).isoformat()
    month = now.strftime("%Y-%m")
    with _db() as db:
        one = lambda sql, *a: db.execute(sql, a).fetchone()[0]
        total = one("SELECT COUNT(*) FROM app_users")
        old_total = one("SELECT COUNT(*) FROM app_users WHERE strftime('%Y-%m',first_seen,'localtime')<?", month)
        active = lambda day: one("""SELECT COUNT(DISTINCT user_id) FROM usage_events
                                    WHERE date(created_at,'localtime')>=?""", day)
        uses = lambda where, *a: one(f"SELECT COUNT(*) FROM usage_events WHERE kind='use' AND ok=1 AND ({where})", *a)
        earlier = " AND strftime('%Y-%m',created_at,'localtime')<?"
        distribution = [{"type": t, "count": uses(c)} for t, c in CHART_TYPES]
        charts, ai = sum(d["count"] for d in distribution), uses("section='Chat Bot'")
        old_charts = uses("(" + " OR ".join(c for _, c in CHART_TYPES) + ")" + earlier, month)

        old_ai = uses("section='Chat Bot'" + earlier, month)

        growth, y, m = [], now.year, now.month
        for _ in range(6):
            label = datetime(y, m, 1)
            growth.insert(0, {"month": label.strftime("%b"), "users": one(
                "SELECT COUNT(*) FROM app_users WHERE strftime('%Y-%m',first_seen,'localtime')<=?", label.strftime("%Y-%m"))})
            y, m = (y - 1, 12) if m == 1 else (y, m - 1)

        new_week = one("SELECT COUNT(*) FROM app_users WHERE date(first_seen,'localtime')>=?", week)
        uses_today = uses("date(created_at,'localtime')=?", today)
        failed = one("SELECT COUNT(*) FROM usage_events WHERE ok=0 AND date(created_at,'localtime')=?", today)
        top = _sections(db, "date(created_at,'localtime')>=?", (week,))
        active_today, active_week = active(today), active(week)

    plural = lambda n, word: f"{n:,} {word}{'' if n == 1 else 's'}"
    alerts = [{"title": t, "detail": d} for show, t, d in [
        (failed, plural(failed, "failed request") + " today", "A section returned an error to someone using the app."),
        (new_week, plural(new_week, "new user"), "First opened the app in the last 7 days."),
        (uses_today, plural(uses_today, "calculation") + " today", "Charts, readings and AI answers."),
        (top, f"{top[0]['section'] if top else ''} is the most used section", "In the last 7 days."),
    ] if show]
    return {"total_users": total, "daily_active_users": active_today, "weekly_active_users": active_week,
            "recent_signups": new_week, "ai_calls_made": ai, "kundli_generated": charts,
            # The app has no payments or subscriptions yet.
            "total_revenue": None, "active_subscribers": None,
            "change_vs_last_month": {"total_users": _change(total, old_total),
                                     "ai_calls_made": _change(ai, old_ai),
                                     "kundli_generated": _change(charts, old_charts)},
            "user_growth": growth, "kundli_distribution": distribution, "alerts": alerts}
