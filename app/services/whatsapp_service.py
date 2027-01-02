"""WhatsApp messages from the admin and astrologers to app users who agreed to get them.

With a WhatsApp Business account (WHATSAPP_* in .env) the server sends the message itself.
Without one, the sender gets a link that opens WhatsApp with the message ready to send.
"""
import logging
import re
from datetime import timedelta
from urllib.parse import quote

import requests

from app.core.config import config
from app.services.usage_service import OLD_APP, _db, _device, _iso, _name, _utc, json

log = logging.getLogger(__name__)
MAX_MESSAGE = 900  # Meta allows 1024 characters including the template's own words
PER_USER_PER_DAY = 10


class NotSent(Exception):
    """WhatsApp refused the message. The text is safe to show."""


def init_db():
    with _db() as db:
        have = [c["name"] for c in db.execute("PRAGMA table_info(app_users)")]
        for column in ("phone", "whatsapp_agreed_at", "phone_verified_at"):
            if column not in have:
                db.execute(f"ALTER TABLE app_users ADD COLUMN {column} TEXT")
        db.execute("""
            CREATE TABLE IF NOT EXISTS whatsapp_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES app_users(id),
                astrologer_id INTEGER,       -- empty: sent by the admin
                sender TEXT NOT NULL,
                message TEXT NOT NULL,
                status TEXT NOT NULL,        -- sent (WhatsApp accepted it), opened (link given) or failed
                created_at TEXT NOT NULL     -- UTC
            )""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_whatsapp_user ON whatsapp_messages(user_id, id)")


def automatic():
    return bool(config.WHATSAPP_TOKEN and config.WHATSAPP_PHONE_ID and config.WHATSAPP_TEMPLATE)


def clean_phone(text):
    """International form, like +919876543210. Ten-digit numbers are taken as Indian."""
    phone = re.sub(r"[\s().-]", "", str(text or ""))
    if re.fullmatch(r"0?[6-9][0-9]{9}", phone):
        phone = "+91" + phone[-10:]
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone) or (phone.startswith("+91") and not re.fullmatch(r"\+91[6-9][0-9]{9}", phone)):
        raise ValueError("Enter a valid mobile number. Start with + and the country code if it is not Indian")
    return phone


def save_phone(headers, phone, verified=False):
    """Save the number of the person using this install. None removes it and stops messages."""
    device = _device(headers)
    if not device or device == OLD_APP:
        raise ValueError("X-Device-Id header is required")
    now = _utc()
    with _db() as db:
        if phone:
            db.execute("""INSERT INTO app_users (device_id, first_seen, last_seen) VALUES (?,?,?)
                          ON CONFLICT(device_id) DO NOTHING""", (device, now, now))
        if verified:
            _claim(db, device, phone)
        db.execute("UPDATE app_users SET phone=?, whatsapp_agreed_at=?, phone_verified_at=? WHERE device_id=?",
                   (phone, now if phone else None, now if verified else None, device))


def _claim(db, device, phone):
    """A verified number belongs to one person: this one.

    If they verified it before on another install, both entries become one and keep the first id.
    Anyone who only typed the number loses it.
    """
    me = db.execute("SELECT * FROM app_users WHERE device_id=?", (device,)).fetchone()
    before = db.execute("SELECT * FROM app_users WHERE phone=? AND phone_verified_at IS NOT NULL AND id<>?",
                        (phone, me["id"])).fetchone()
    db.execute("UPDATE app_users SET phone=NULL, whatsapp_agreed_at=NULL WHERE phone=? AND phone_verified_at IS NULL AND id<>?",
               (phone, me["id"]))
    if not before:
        return
    keep, drop = sorted((me, before), key=lambda row: row["id"])
    for table in ("usage_events", "feedback", "whatsapp_messages"):
        db.execute(f"UPDATE {table} SET user_id=? WHERE user_id=?", (keep["id"], drop["id"]))
    db.execute("DELETE FROM app_users WHERE id=?", (drop["id"],))
    db.execute("UPDATE app_users SET device_id=?, platform=?, profile=?, first_seen=?, last_seen=? WHERE id=?",
               (device, me["platform"] or before["platform"], me["profile"] if me["profile"] != "{}" else before["profile"],
                min(me["first_seen"], before["first_seen"]), max(me["last_seen"], before["last_seen"]), keep["id"]))


def contacts():
    """People an astrologer can message. Only the end of each number is shown."""
    with _db() as db:
        rows = db.execute("""SELECT u.*, (SELECT MAX(created_at) FROM whatsapp_messages m
                                          WHERE m.user_id=u.id AND m.status<>'failed') last_message
                             FROM app_users u WHERE phone IS NOT NULL ORDER BY last_seen DESC, id DESC""").fetchall()
    return [{"id": r["id"], "name": _name(json.loads(r["profile"]), r["id"], r["device_id"]),
             "phone": "•••• " + r["phone"][-4:], "verified": bool(r["phone_verified_at"]), "last_active": _iso(r["last_seen"]),
             "last_message": _iso(r["last_message"])} for r in rows]


def history(user_id):
    with _db() as db:
        rows = db.execute("SELECT * FROM whatsapp_messages WHERE user_id=? ORDER BY id DESC LIMIT 50", (user_id,)).fetchall()
    return [{"sender": r["sender"], "message": r["message"], "status": r["status"], "at": _iso(r["created_at"])} for r in rows]


def send(user_id, message, sender, astrologer_id=None):
    """Send, or return a link to send by hand. None if the user can't be messaged."""
    message = str(message or "").strip()
    if not 2 <= len(message) <= MAX_MESSAGE:
        raise ValueError(f"Write between 2 and {MAX_MESSAGE} characters")
    with _db() as db:
        user = db.execute("SELECT * FROM app_users WHERE id=? AND phone IS NOT NULL", (user_id,)).fetchone()
        if not user:
            return None
        today = db.execute("SELECT COUNT(*) FROM whatsapp_messages WHERE user_id=? AND status<>'failed' AND created_at>=?",
                           (user_id, _utc(timedelta(days=1)))).fetchone()[0]
    if today >= PER_USER_PER_DAY:
        raise ValueError("This person already got a lot of messages today. Please try again tomorrow")
    digits, error, result = user["phone"].lstrip("+"), None, {}
    if automatic():
        try:
            _deliver(digits, json.loads(user["profile"]).get("name") or "there", sender, message)
            status = "sent"
        except NotSent as e:
            status, error = "failed", e
    else:
        status = "opened"
        result["url"] = f"https://wa.me/{digits}?text={quote(message, safe='')}"
    with _db() as db:
        db.execute("""INSERT INTO whatsapp_messages (user_id, astrologer_id, sender, message, status, created_at)
                      VALUES (?,?,?,?,?,?)""", (user_id, astrologer_id, sender, message, status, _utc()))
    if error:
        raise error
    return {"status": status, **result}


def _deliver(digits, name, sender, message):
    """Send the approved template. WhatsApp doesn't allow free text to people who haven't written first."""
    # Template values can't hold line breaks or long runs of spaces.
    values = [{"type": "text", "text": " ".join(str(v).split())} for v in (name, sender, message)]
    try:
        response = requests.post(
            f"https://graph.facebook.com/{config.WHATSAPP_API_VERSION}/{config.WHATSAPP_PHONE_ID}/messages",
            headers={"Authorization": f"Bearer {config.WHATSAPP_TOKEN}"}, timeout=15,
            json={"messaging_product": "whatsapp", "to": digits, "type": "template",
                  "template": {"name": config.WHATSAPP_TEMPLATE, "language": {"code": config.WHATSAPP_LANGUAGE},
                               "components": [{"type": "body", "parameters": values}]}})
    except requests.RequestException as e:
        log.warning("WhatsApp could not be reached: %s", type(e).__name__)
        raise NotSent("WhatsApp could not be reached. Please try again") from None
    if not response.ok:
        try:
            reason = response.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            reason = f"error {response.status_code}"
        log.warning("WhatsApp refused a message: %s", reason)
        raise NotSent(f"WhatsApp did not accept the message: {reason}")
