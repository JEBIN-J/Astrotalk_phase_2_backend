"""Astrologers added from the admin panel. Stored next to the usage data, outside git."""
import json
import re
import sqlite3

from app.services.usage_service import _db, _utc

SPECIALTIES = ["Vedic Astrology", "KP System", "Numerology", "Tarot", "Palmistry", "Vastu", "Prashna",
               "Match Making", "Lal Kitab", "Nadi", "Jaimini", "Muhurat"]
LANGUAGES = ["English", "Hindi", "Tamil", "Malayalam", "Telugu", "Kannada", "Bengali", "Marathi", "Gujarati", "Punjabi"]
MAX_PHOTO = 300_000


def init_db():
    with _db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS astrologers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT UNIQUE NOT NULL,
                email TEXT NOT NULL DEFAULT '',
                specialties TEXT NOT NULL,      -- JSON list
                languages TEXT NOT NULL,        -- JSON list
                experience INTEGER NOT NULL,    -- years
                price INTEGER NOT NULL,         -- rupees per minute
                about TEXT NOT NULL DEFAULT '',
                photo TEXT NOT NULL DEFAULT '', -- data URL, shrunk by the browser
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL        -- UTC
            )""")


def _text(data, key, label, limit, required=False):
    value = str(data.get(key) or "").strip()
    if required and not value:
        raise ValueError(f"Enter the {label}")
    if len(value) > limit:
        raise ValueError(f"The {label} is too long (at most {limit} characters)")
    return value


def _whole(data, key, label, highest):
    value = str(data.get(key, "")).strip()
    if not re.fullmatch(r"[0-9]{1,9}", value) or int(value) > highest:
        raise ValueError(f"The {label} must be a whole number from 0 to {highest}")
    return int(value)


def _choices(data, key, label, allowed):
    chosen = data.get(key)
    if not isinstance(chosen, list) or not chosen:
        raise ValueError(f"Choose at least one {label}")
    if any(c not in allowed for c in chosen):
        raise ValueError(f"Unknown {label}")
    return json.dumps([a for a in allowed if a in chosen])


def _clean(data):
    """Checked column values. Raises ValueError with a message for the admin."""
    if not isinstance(data, dict):
        raise ValueError("Astrologer details are missing")
    phone = re.sub(r"[\s().-]", "", _text(data, "phone", "phone number", 30, required=True))
    if not re.fullmatch(r"\+?[0-9]{7,15}", phone):
        raise ValueError("Enter a valid phone number")
    email = _text(data, "email", "email", 120)
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address")
    photo = str(data.get("photo") or "")
    if photo and (len(photo) > MAX_PHOTO or not re.fullmatch(r"data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/]+=*", photo)):
        raise ValueError("That photo can't be used. Choose a different image")
    return {
        "name": _text(data, "name", "name", 80, required=True), "phone": phone, "email": email,
        "specialties": _choices(data, "specialties", "skill", SPECIALTIES),
        "languages": _choices(data, "languages", "language", LANGUAGES),
        "experience": _whole(data, "experience", "experience", 80),
        "price": _whole(data, "price", "price", 100_000),
        "about": _text(data, "about", "description", 1000), "photo": photo,
        "active": int(data.get("active", True) is True),
    }


def everyone():
    with _db() as db:
        rows = db.execute("SELECT * FROM astrologers ORDER BY id DESC").fetchall()
    return [{**dict(r), "specialties": json.loads(r["specialties"]), "languages": json.loads(r["languages"]),
             "active": bool(r["active"])} for r in rows]


def for_app():
    """Active astrologers for the mobile app. Contact details stay private."""
    shown = ("id", "name", "specialties", "languages", "experience", "price", "about", "photo")
    return [{key: a[key] for key in shown} for a in everyone() if a["active"]]


def save(data, astrologer_id=None):
    """Add an astrologer, or replace one's details. Returns the id, or None if it doesn't exist."""
    values = _clean(data)
    try:
        with _db() as db:
            if astrologer_id is None:
                values["created_at"] = _utc()
                return db.execute(f"INSERT INTO astrologers ({','.join(values)}) VALUES ({','.join('?' * len(values))})",
                                  [*values.values()]).lastrowid
            changed = db.execute(f"UPDATE astrologers SET {','.join(k + '=?' for k in values)} WHERE id=?",
                                 [*values.values(), astrologer_id]).rowcount
            return astrologer_id if changed else None
    except sqlite3.IntegrityError:
        raise ValueError("Another astrologer already has this phone number") from None


def delete(astrologer_id):
    with _db() as db:
        return db.execute("DELETE FROM astrologers WHERE id=?", (astrologer_id,)).rowcount > 0
