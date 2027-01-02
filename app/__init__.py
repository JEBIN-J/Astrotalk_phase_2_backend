"""Flask Application Factory."""
import time
from datetime import timedelta
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_swagger_ui import get_swaggerui_blueprint
from app.core.config import config
from app.admin_site import admin_site_bp
from app.api.v1.auth import auth_bp
from app.api.v1.horoscope import horoscope_bp
from app.api.v1.places import places_bp
from app.api.v1.ai_astro import ai_astro_bp
from app.api.v1.reports import reports_bp
from app.api.v1.admin import REMEMBER_SECONDS, admin_bp
from app.api.v1.usage import astrologers_bp, usage_bp
from app.services import astrologer_service, usage_service, whatsapp_service
# from app.api.v1.ai_vision import ai_vision_bp
from app.api.v1.content import content_bp
from app.api.v1.prashna import prashna_bp
from app.api.v1.tarot import tarot_bp
from app.api.v1.varshaphal import varshaphal_bp

def create_app(config_class=config) -> Flask:
    """Create and configure the Flask Application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # App usage tracking, and a private per-install key for admin sessions
    usage_service.init_db()
    astrologer_service.init_db()
    whatsapp_service.init_db()
    app.secret_key = usage_service.session_key()
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=timedelta(seconds=REMEMBER_SECONDS))

    # Enable CORS for Flutter mobile, web and desktop clients
    CORS(app, resources={r"/*": {"origins": "*"}}, supports_credentials=True)

    # Request timer middleware
    @app.before_request
    def start_timer():
        request.start_time = time.time()

    @app.after_request
    def add_process_time(response):
        if hasattr(request, "start_time"):
            duration = time.time() - request.start_time
            response.headers["X-Process-Time"] = f"{duration:.4f}s"
        return usage_service.track_request(request, response)

    # Global Error Handlers
    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Resource not found", "status": 404}), 404

    @app.errorhandler(500)
    def internal_error(e):
        return jsonify({"error": "Internal server error", "status": 500}), 500

    # API info and Health Check
    @app.route("/api/v1", methods=["GET"])
    def api_info():
        return jsonify({
            "app": config.APP_NAME,
            "version": config.APP_VERSION,
            "status": "online",
            "framework": "Flask 3.x",
            "api_v1_prefix": "/api/v1"
        }), 200

    @app.route("/health", methods=["GET"])
    def health():
        return jsonify({
            "status": "healthy",
            "timestamp": time.time(),
            "version": config.APP_VERSION
        }), 200

    # Admin panel website
    app.register_blueprint(admin_site_bp)

    # Register Blueprints
    app.register_blueprint(auth_bp, url_prefix='/api/v1/auth')
    app.register_blueprint(horoscope_bp, url_prefix='/api/v1/horoscope')
    app.register_blueprint(places_bp, url_prefix='/api/v1/places')
    app.register_blueprint(ai_astro_bp, url_prefix='/api/v1/ai-astro')
    app.register_blueprint(reports_bp, url_prefix='/api/v1/reports')
    app.register_blueprint(admin_bp, url_prefix='/api/v1/admin')
    app.register_blueprint(usage_bp, url_prefix='/api/v1/usage')
    app.register_blueprint(astrologers_bp, url_prefix='/api/v1/astrologers')
    # app.register_blueprint(ai_vision_bp, url_prefix='/api/v1/ai-vision')
    app.register_blueprint(content_bp, url_prefix='/api/v1/content')
    app.register_blueprint(tarot_bp, url_prefix='/api/v1/tarot')
    app.register_blueprint(prashna_bp, url_prefix='/api/v1/prashna')
    app.register_blueprint(varshaphal_bp, url_prefix='/api/v1/varshaphal')

    from app.api.v1.horary import horary_bp
    app.register_blueprint(horary_bp, url_prefix='/api/v1/horary')
    from app.api.v1.numerology import numerology_bp
    app.register_blueprint(numerology_bp, url_prefix='/api/v1/numerology')
    from app.api.v1.angel_numbers import angel_numbers_bp
    app.register_blueprint(angel_numbers_bp, url_prefix='/api/v1/numerology/angel-numbers')
    from app.api.v1.match_making import match_making_bp
    app.register_blueprint(match_making_bp, url_prefix='/api/v1/horoscope/match-making')
    app.register_blueprint(match_making_bp, url_prefix='/api/v1/match-making', name='match_making_direct')

    # Swagger UI Setup
    SWAGGER_URL = '/apidocs'
    API_URL = '/static/swagger.yaml'
    swaggerui_blueprint = get_swaggerui_blueprint(
        SWAGGER_URL,
        API_URL,
        config={
            'app_name': "AstroTalk API Documentation",
            'syntaxHighlight': False
        }
    )
    app.register_blueprint(swaggerui_blueprint, url_prefix=SWAGGER_URL)

    return app
