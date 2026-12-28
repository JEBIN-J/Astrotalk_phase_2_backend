"""What the mobile app's home screen needs: section tracking, feedback and the astrologer list."""
from flask import Blueprint, jsonify, request
from app.services import astrologer_service, usage_service

usage_bp = Blueprint("usage", __name__)
astrologers_bp = Blueprint("astrologers", __name__)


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


@astrologers_bp.route("", methods=["GET"])
def list_astrologers():
    return jsonify(astrologer_service.for_app())
