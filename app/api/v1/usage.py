"""What the mobile app's home screen needs: section tracking, feedback and the astrologer list."""
from flask import Blueprint, current_app, jsonify, request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from app.core.config import config
from app.services import astrologer_service, firebase_service, usage_service, whatsapp_service

usage_bp = Blueprint("usage", __name__)
astrologers_bp = Blueprint("astrologers", __name__)
LOGIN_SECONDS = 30 * 24 * 3600


@usage_bp.route("/event", methods=["POST"])
def section_opened():
    data = request.get_json(silent=True) or {}
    section = data.get("section")
    if section not in usage_service.SCREENS:
        return jsonify({"detail": "Unknown section"}), 400
    if not usage_service.record(request.headers, "open", section, "Opened", profile=data.get("profile")):
        return jsonify({"detail": "X-Device-Id header is required"}), 400
    return "", 204


@usage_bp.route("/feedback", methods=["POST"])
def send_feedback():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message") or "").strip()
    if not 3 <= len(message) <= 1000:
        return jsonify({"detail": "Write between 3 and 1000 characters"}), 400
    try:
        saved = usage_service.add_feedback(request.headers, message)
    except ValueError as e:
        return jsonify({"detail": str(e)}), 400
    if not saved:
        return jsonify({"detail": "You have sent a lot of feedback today. Please try again tomorrow"}), 429
    return jsonify({"status": "success"}), 201


@usage_bp.route("/whatsapp", methods=["PUT", "DELETE"])
def whatsapp_number():
    """The app user's own number. Saving it needs their agreement; deleting it stops all messages.

    With Firebase set up the number comes from `id_token`, which proves it. Without it, `phone` is taken as typed."""
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    if request.method == "PUT" and data.get("agreed") is not True:
        return jsonify({"detail": "Agree to get WhatsApp messages first"}), 400
    verified = request.method == "PUT" and bool(config.FIREBASE_PROJECT_ID or data.get("id_token"))
    try:
        if request.method == "DELETE":
            phone = None
        elif verified:
            phone = firebase_service.verified_phone(data.get("id_token"))
        else:
            phone = whatsapp_service.clean_phone(data.get("phone"))
        whatsapp_service.save_phone(request.headers, phone, verified)
    except ValueError as e:
        return jsonify({"detail": str(e)}), 400
    except firebase_service.Unavailable as e:
        return jsonify({"detail": str(e)}), 503
    return jsonify({"phone": phone, "verified": verified})


@astrologers_bp.route("", methods=["GET"])
def list_astrologers():
    return jsonify(astrologer_service.for_app())


# ---------------------------------------------------------------- astrologer app login

def _logins():
    return URLSafeTimedSerializer(current_app.secret_key, salt="astrologer-login")


def current_astrologer():
    """The astrologer whose login token came with this request, or None."""
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    try:
        astrologer_id, stamp = _logins().loads(token, max_age=LOGIN_SECONDS)
    except BadSignature:
        return None
    return astrologer_service.by_login(astrologer_id, stamp)


@astrologers_bp.route("/login", methods=["POST"])
def astrologer_login():
    """Only astrologers added in the admin panel, with the email and password set there."""
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    found = astrologer_service.log_in(data.get("email"), data.get("password"))
    if not found:
        return jsonify({"detail": "Wrong email or password"}), 401
    astrologer, stamp = found
    if not astrologer["active"]:
        return jsonify({"detail": "Your account is not active. Please contact the admin"}), 403
    return jsonify({"access_token": _logins().dumps([astrologer["id"], stamp]), "astrologer": astrologer})


@astrologers_bp.route("/me", methods=["GET"])
def astrologer_profile():
    astrologer = current_astrologer()
    return jsonify(astrologer) if astrologer else (jsonify({"detail": "Please log in again"}), 401)


@astrologers_bp.route("/contacts", methods=["GET"])
def astrologer_contacts():
    """App users who agreed to WhatsApp messages."""
    if not current_astrologer():
        return jsonify({"detail": "Please log in again"}), 401
    return jsonify({"automatic": whatsapp_service.automatic(), "contacts": whatsapp_service.contacts()})


@astrologers_bp.route("/contacts/<int:user_id>/whatsapp", methods=["POST"])
def astrologer_whatsapp(user_id):
    astrologer = current_astrologer()
    if not astrologer:
        return jsonify({"detail": "Please log in again"}), 401
    return send_whatsapp(user_id, astrologer["name"], astrologer["id"])


def send_whatsapp(user_id, sender, astrologer_id=None):
    """Shared by the astrologer app and the admin panel."""
    data = request.get_json(silent=True)
    message = data.get("message") if isinstance(data, dict) else None
    try:
        result = whatsapp_service.send(user_id, message, sender, astrologer_id)
    except ValueError as e:
        return jsonify({"detail": str(e)}), 400
    except whatsapp_service.NotSent as e:
        return jsonify({"detail": str(e)}), 502
    return jsonify(result) if result else (jsonify({"detail": "This person has turned off WhatsApp messages"}), 404)
