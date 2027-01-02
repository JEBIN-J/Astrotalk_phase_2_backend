import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Flask Application Configuration."""
    APP_NAME: str = os.getenv("APP_NAME", "AstroTalk Vedic & AI Kundli API")
    APP_VERSION: str = os.getenv("APP_VERSION", "1.0.0")
    ENV: str = os.getenv("ENV", "development")
    DEBUG: bool = os.getenv("DEBUG", "True").lower() in ("true", "1", "t")
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", 5000))
    SECRET_KEY: str = os.getenv("SECRET_KEY", "astrotalk_super_secret_jwt_key_phase2_2026")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 60 * 24 * 7))  # 7 days
    CORS_ORIGINS: list = ["*"]
    API_V1_STR: str = "/api/v1"
    # Admin panel login. Set ADMIN_PASSWORD in .env before anyone else can reach the server.
    ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "admin123")
    # App usage and user details. Personal data: keep it out of git.
    USAGE_DB_PATH: str = os.getenv("USAGE_DB_PATH", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "private", "usage.db"))
    # WhatsApp Business (Meta Cloud API). Without these, sending opens WhatsApp on the sender's device.
    WHATSAPP_TOKEN: str = os.getenv("WHATSAPP_TOKEN", "")
    WHATSAPP_PHONE_ID: str = os.getenv("WHATSAPP_PHONE_ID", "")
    WHATSAPP_TEMPLATE: str = os.getenv("WHATSAPP_TEMPLATE", "")
    WHATSAPP_LANGUAGE: str = os.getenv("WHATSAPP_LANGUAGE", "en")
    WHATSAPP_API_VERSION: str = os.getenv("WHATSAPP_API_VERSION", "v24.0")
    # Phone number codes (Firebase). When set, the app must prove each number with a code.
    FIREBASE_PROJECT_ID: str = os.getenv("FIREBASE_PROJECT_ID", "")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")


config = Config()
settings = config
