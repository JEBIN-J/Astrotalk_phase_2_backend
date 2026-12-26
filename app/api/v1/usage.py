"""Lets the mobile app report which section was opened."""
from flask import Blueprint, jsonify, request
from app.services import usage_service

usage_bp = Blueprint("usage", __name__)


@usage_bp.route("/event", methods=["POST"])
def section_opened():
    data = request.get_json(silent=True) or {}
    section = data.get("section")
    if section not in usage_service.SCREENS:
        return jsonify({"detail": "Unknown section"}), 400
    if not usage_service.record(request.headers, "open", section, "Opened", profile=data.get("profile")):
        return jsonify({"detail": "X-Device-Id header is required"}), 400
    return "", 204
