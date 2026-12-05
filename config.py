"""
config.py
Centralized configuration for CareerLens loaded from environment variables.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file if present in project root
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(value: str, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class Config:
    """Base application configuration."""

    BASE_DIR = BASE_DIR
    INSTANCE_DIR = BASE_DIR / "instance"

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-careerlens-change-in-production")
    FLASK_ENV = os.getenv("FLASK_ENV", "production")
    DEBUG = _as_bool(os.getenv("FLASK_DEBUG"), default=False)
    PORT = _as_int(os.getenv("PORT"), 5000)

    # CORS origins (comma-separated)
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://127.0.0.1:5000,http://localhost:5000"
        ).split(",")
        if origin.strip()
    ]

    # Google Gemini configuration (never hardcoded inside AI service calls)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen").strip() or "gemini-4-hydrogen"
    GEMINI_TIMEOUT_SECONDS = _as_int(os.getenv("GEMINI_TIMEOUT_SECONDS"), 45)
    GEMINI_MAX_RETRIES = _as_int(os.getenv("GEMINI_MAX_RETRIES"), 2)

    # MongoDB configuration (supports local MongoDB and MongoDB Atlas URIs)
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017").strip()
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "careerlens").strip() or "careerlens"
    MONGO_TIMEOUT_MS = _as_int(os.getenv("MONGO_TIMEOUT_MS"), 3000)

    # Upload and input size safeguards
    MAX_UPLOAD_MB = _as_int(os.getenv("MAX_UPLOAD_MB"), 5)
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    ALLOWED_EXTENSIONS = {"pdf", "docx"}
    MAX_RESUME_CHARS = _as_int(os.getenv("MAX_RESUME_CHARS"), 40000)
    MAX_JD_CHARS = _as_int(os.getenv("MAX_JD_CHARS"), 20000)

    # Lightweight sliding-window API rate limiting
    RATELIMIT_ENABLED = _as_bool(os.getenv("RATELIMIT_ENABLED"), default=True)
    RATELIMIT_MAX_REQUESTS = _as_int(os.getenv("RATELIMIT_MAX_REQUESTS"), 30)
    RATELIMIT_WINDOW_SECONDS = _as_int(os.getenv("RATELIMIT_WINDOW_SECONDS"), 60)

    # Testing flag
    TESTING = False


class TestConfig(Config):
    """Configuration overrides for automated pytest runs."""

    TESTING = True
    DEBUG = False
    RATELIMIT_ENABLED = False
    GEMINI_API_KEY = "test-gemini-key"
    MONGO_DB_NAME = "careerlens_test"
