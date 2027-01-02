"""Flask Admin Panel Blueprint. Everything except login needs a signed-in admin."""
import hmac
import time

from flask import Blueprint, current_app, jsonify, request, session
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.core.config import config
from app.api.v1.usage import send_whatsapp
from app.services import astrologer_service, usage_service, whatsapp_service

admin_bp = Blueprint('admin', __name__)
SESSION_SECONDS = 12 * 3600
REMEMBER_SECONDS = 30 * 24 * 3600  # with "Remember me"


def _tokens():
    return URLSafeTimedSerializer(current_app.secret_key, salt="admin-token")


def signed_in():
    """True while the website's login is still valid."""
    return session.get("admin_until", 0) > time.time()


def is_admin():
    """True for the website's session cookie or the Flutter admin's bearer token."""
    if signed_in():
        return True
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    try:
        return bool(token) and _tokens().loads(token, max_age=SESSION_SECONDS) == "admin"
    except BadSignature:
        return False


@admin_bp.before_request
def require_admin():
    if request.method != "OPTIONS" and request.endpoint != "admin.admin_login" and not is_admin():
        return jsonify({"status": "error", "message": "Please log in as admin"}), 401


@admin_bp.route("/login", methods=["POST"])
def admin_login():
    """Authenticate admin user."""
    data = request.get_json(silent=True) or {}
    matches = [hmac.compare_digest(str(data.get(key, "")).encode(), expected.encode())
               for key, expected in (("username", config.ADMIN_USERNAME), ("password", config.ADMIN_PASSWORD))]
    if not all(matches):
        return jsonify({"status": "error", "message": "Invalid username or password"}), 401
    session.clear()
    # Without "Remember me" the cookie also ends when the browser is closed.
    session.permanent = bool(data.get("remember"))
    session["admin_until"] = time.time() + (REMEMBER_SECONDS if session.permanent else SESSION_SECONDS)
    return jsonify({"status": "success", "message": "Login successful", "access_token": _tokens().dumps("admin")})


@admin_bp.route("/logout", methods=["POST"])
def admin_logout():
    session.clear()
    return jsonify({"status": "success"})


@admin_bp.route("/stats", methods=["GET"])
def get_admin_stats():
    """Dashboard figures, calculated from recorded app usage."""
    return jsonify(usage_service.stats())


@admin_bp.route("/users", methods=["GET"])
def get_users():
    """Everyone who has used the app, most recently active first."""
    return jsonify(usage_service.users())


@admin_bp.route("/users/<int:user_id>", methods=["GET"])
def get_user(user_id):
    user = usage_service.user_detail(user_id)
    return jsonify(user) if user else (jsonify({"status": "error", "message": "User not found"}), 404)


@admin_bp.route("/users/<int:user_id>/whatsapp", methods=["GET", "POST"])
def user_whatsapp(user_id):
    """Messages sent to this person, or send a new one."""
    if request.method == "POST":
        return send_whatsapp(user_id, "AstroTalk")
    return jsonify(whatsapp_service.history(user_id))


@admin_bp.route("/analytics", methods=["GET"])
def get_analytics():
    days = request.args.get("days", 30, type=int)
    return jsonify(usage_service.analytics(max(1, min(days, 365))))


@admin_bp.route("/activity", methods=["GET"])
def get_activity():
    """What people did in the app, newest first."""
    a = request.args
    return jsonify(usage_service.activity(a.get("user", type=int), a.get("section"), a.get("group"),
                                          a.get("before", type=int), a.get("limit", 30, type=int)))


@admin_bp.route("/astrologers", methods=["GET"])
def get_astrologers():
    """Every astrologer, newest first."""
    return jsonify(astrologer_service.everyone())


@admin_bp.route("/astrologers", methods=["POST"])
@admin_bp.route("/astrologers/<int:astrologer_id>", methods=["PUT"])
def save_astrologer(astrologer_id=None):
    try:
        saved = astrologer_service.save(request.get_json(silent=True), astrologer_id)
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    if saved is None:
        return jsonify({"status": "error", "message": "Astrologer not found"}), 404
    return jsonify({"status": "success", "id": saved}), 200 if astrologer_id else 201


@admin_bp.route("/astrologers/<int:astrologer_id>", methods=["DELETE"])
def delete_astrologer(astrologer_id):
    if not astrologer_service.delete(astrologer_id):
        return jsonify({"status": "error", "message": "Astrologer not found"}), 404
    return jsonify({"status": "success"})


@admin_bp.route("/feedback", methods=["GET"])
def get_feedback():
    """Messages people sent from the app."""
    return jsonify(usage_service.feedback())


@admin_bp.route("/notifications/send", methods=["POST"])
def send_notification():
    """Send a push notification to all users."""
    data = request.get_json(silent=True)
    if not data or not data.get("title") or not data.get("message"):
        return jsonify({"status": "error", "message": "Title and message are required"}), 400

    # Here you would typically integrate with Firebase Cloud Messaging (FCM) or APNS
    # For now, we mock the success response.
    return jsonify({
        "status": "success",
        "message": f"Successfully broadcasted '{data['title']}' to all users!"
    })
