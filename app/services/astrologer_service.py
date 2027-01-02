"""Astrologers added from the admin panel. Stored next to the usage data, outside git."""
import hashlib
import json
import re
import sqlite3

from app.core.security import get_password_hash, verify_password
from app.services.usage_service import _db, _utc

SPECIALTIES = ["Vedic Astrology", "KP System", "Numerology", "Tarot", "Palmistry", "Vastu", "Prashna",
               "Match Making", "Lal Kitab", "Nadi", "Jaimini", "Muhurat"]
LANGUAGES = ["English", "Hindi", "Tamil", "Malayalam", "Telugu", "Kannada", "Bengali", "Marathi", "Gujarati", "Punjabi"]
MAX_PHOTO = 300_000
# Checked when nobody has the email, so a wrong email takes as long to refuse as a wrong password.
_NO_ONE = get_password_hash("nobody")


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
                created_at TEXT NOT NULL,       -- UTC
                password_hash TEXT NOT NULL DEFAULT ''  -- empty: can't log in to the astrologer app
            )""")
        # Databases made before astrologers could log in.
        if "password_hash" not in [c["name"] for c in db.execute("PRAGMA table_info(astrologers)")]:
            db.execute("ALTER TABLE astrologers ADD COLUMN password_hash TEXT NOT NULL DEFAULT ''")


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


def _password(data):
    """The new password's hash, or None when the admin left it blank."""
    password = data.get("password") or ""
    if not password:
        return None
    # bcrypt only reads the first 72 bytes.
    if not isinstance(password, str) or len(password) < 8 or len(password.encode()) > 72:
        raise ValueError("The password must be 8 to 72 characters")
    return get_password_hash(password)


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


def _record(row):
    """A row as the admin panel sees it. The password hash never leaves this file."""
    record = {**dict(row), "specialties": json.loads(row["specialties"]), "languages": json.loads(row["languages"]),
              "active": bool(row["active"])}
    record["can_login"] = bool(record.pop("password_hash"))
    return record


def everyone():
    with _db() as db:
        return [_record(r) for r in db.execute("SELECT * FROM astrologers ORDER BY id DESC").fetchall()]


def for_app():
    """Active astrologers for the mobile app. Contact details stay private."""
    shown = ("id", "name", "specialties", "languages", "experience", "price", "about", "photo")
    return [{key: a[key] for key in shown} for a in everyone() if a["active"]]


def save(data, astrologer_id=None):
    """Add an astrologer, or replace one's details. Returns the id, or None if it doesn't exist."""
    values = _clean(data)
    password_hash = _password(data)
    if astrologer_id is None and not password_hash:
        raise ValueError("Enter a password")
    if password_hash:
        values["password_hash"] = password_hash
    try:
        with _db() as db:
            old = db.execute("SELECT password_hash FROM astrologers WHERE id=?", (astrologer_id,)).fetchone()
            # The email is the login name, so anyone who can log in needs their own.
            if password_hash or (old and old["password_hash"]):
                if not values["email"]:
                    raise ValueError("Enter the email")
                if db.execute("SELECT 1 FROM astrologers WHERE email=? COLLATE NOCASE AND id IS NOT ?",
                              (values["email"], astrologer_id)).fetchone():
                    raise ValueError("Another astrologer already has this email")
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


# ---------------------------------------------------------------- astrologer app login

def log_in(email, password):
    """(astrologer, stamp) for the right email and password, otherwise None."""
    with _db() as db:
        row = db.execute("SELECT * FROM astrologers WHERE email=? COLLATE NOCASE AND password_hash<>''",
                         (str(email or "").strip(),)).fetchone()
    if not verify_password(str(password or ""), row["password_hash"] if row else _NO_ONE) or not row:
        return None
    return _record(row), _stamp(row)


def by_login(astrologer_id, stamp):
    """The active astrologer a login belongs to, or None once they are hidden, deleted or have a new password."""
    with _db() as db:
        row = db.execute("SELECT * FROM astrologers WHERE id=? AND active=1", (astrologer_id,)).fetchone()
    return _record(row) if row and row["password_hash"] and _stamp(row) == stamp else None


def _stamp(row):
    """Changes with the password, which ends earlier logins."""
    return hashlib.sha256(row["password_hash"].encode()).hexdigest()[:16]
