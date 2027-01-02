"""Admin panel website: one real page per section."""
from flask import Blueprint, redirect, render_template

from app.api.v1.admin import signed_in
from app.services import astrologer_service, whatsapp_service

admin_site_bp = Blueprint("admin_site", __name__)

# (id, title, subtitle, icon) in sidebar order. Each id has a template in templates/admin/.
PAGES = [
    {"id": page_id, "title": title, "subtitle": subtitle, "icon": icon,
     "url": "/" if page_id == "dashboard" else f"/{page_id}"}
    for page_id, title, subtitle, icon in [
        ("dashboard", "Dashboard", "Overview of your astrology platform", "home"),
        ("users", "Users", "Everyone who has used the mobile app", "users"),
        ("astrologers", "Astrologers", "Add and manage your astrologers", "star"),
        ("whatsapp", "WhatsApp", "Send WhatsApp messages to app users", "chat"),
        ("analytics", "User Analytics", "What people do in the mobile app", "grow"),
        ("kundli-reports", "Kundli Reports", "Charts made in the app, and your own", "kundli"),
        ("ai-calls", "AI Calls", "Usage and consultations", "call"),
        ("revenue", "Revenue", "Income and subscriptions", "bars"),
        ("notifications", "Notifications", "Alerts and messages to users", "bell"),
        ("settings", "Settings", "Server and account", "gear"),
    ]
]


@admin_site_bp.route("/login", methods=["GET"])
def login():
    return redirect("/") if signed_in() else render_template("admin/login.html")


def _show(template, page, **values):
    if not signed_in():
        return redirect("/login")
    return render_template(f"admin/{template}.html", page=page, pages=PAGES, **values)


def _page_view(page):
    if page["id"] == "whatsapp":
        return lambda: _show("whatsapp", page, automatic=whatsapp_service.automatic())
    values = {"specialties": astrologer_service.SPECIALTIES, "languages": astrologer_service.LANGUAGES} if page["id"] == "astrologers" else {}
    return lambda: _show(page["id"], page, **values)


for _page in PAGES:
    admin_site_bp.add_url_rule(_page["url"], endpoint=_page["id"], view_func=_page_view(_page), methods=["GET"])


@admin_site_bp.route("/users/<int:user_id>", methods=["GET"])
def user_page(user_id):
    page = next(p for p in PAGES if p["id"] == "users")
    return _show("user", {**page, "subtitle": "Everything this person did in the app"}, user_id=user_id)


@admin_site_bp.after_request
def no_store(response):
    # The Back button must not show pages after logging out.
    response.headers["Cache-Control"] = "no-store"
    return response
