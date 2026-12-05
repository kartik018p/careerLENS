"""
app.py
Flask application factory and entry point for CareerLens.
"""

from collections import defaultdict, deque
import logging
import time
from typing import Any, Optional

from flask import Flask, jsonify, render_template, request
from flask_cors import CORS
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from models.database import DatabaseManager
from routes.analysis import analysis_bp
from routes.auth import auth_bp
from routes.reports import reports_bp
from routes.resume import resume_bp
from routes.roadmap import roadmap_bp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def create_app(
    config_class: Any = Config,
    db_manager: Optional[DatabaseManager] = None,
    gemini_service: Any = None,
) -> Flask:
    """Create and configure the CareerLens Flask application."""
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)

    # Trust reverse-proxy headers (Render, Railway, Nginx) for client IP & HTTPS
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    if app.config.get("FLASK_ENV") == "production" and not app.config.get("TESTING"):
        if app.config.get("SECRET_KEY") == "dev-careerlens-change-in-production":
            logger.warning("SECRET_KEY is using the default fallback. Set a strong SECRET_KEY in production.")
        if not app.config.get("GEMINI_API_KEY"):
            logger.warning("GEMINI_API_KEY is not set. AI analysis requests will return HTTP 503.")

    # Ensure instance directory exists
    Config.INSTANCE_DIR.mkdir(parents=True, exist_ok=True)

    # Configure CORS for API routes
    CORS(app, resources={r"/api/*": {"origins": app.config.get("CORS_ORIGINS", "*")}})

    # Initialize Database Manager (supports dependency injection for tests)
    if db_manager is None:
        db_manager = DatabaseManager(
            mongo_uri=app.config["MONGO_URI"],
            db_name=app.config["MONGO_DB_NAME"],
            timeout_ms=app.config.get("MONGO_TIMEOUT_MS", 3000),
        )
    app.extensions["db_manager"] = db_manager
    app.extensions["gemini_service"] = gemini_service

    # In-memory sliding-window rate limiter for API endpoints
    rate_buckets = defaultdict(deque)

    @app.before_request
    def apply_rate_limit():
        if not app.config.get("RATELIMIT_ENABLED", True):
            return None
        if not request.path.startswith("/api/"):
            return None
        if request.path == "/api/health":
            return None

        client_ip = request.remote_addr or "unknown"
        now = time.monotonic()
        window = app.config.get("RATELIMIT_WINDOW_SECONDS", 60)
        max_req = app.config.get("RATELIMIT_MAX_REQUESTS", 30)

        bucket = rate_buckets[client_ip]
        while bucket and now - bucket[0] > window:
            bucket.popleft()

        if len(bucket) >= max_req:
            return jsonify({"error": "Rate limit exceeded. Please wait a moment and try again."}), 429
        bucket.append(now)
        return None

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # Register API blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(resume_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(roadmap_bp)
    app.register_blueprint(reports_bp)

    # Register page routes
    @app.route("/")
    def index_page():
        return render_template("index.html")

    @app.route("/upload")
    def upload_page():
        return render_template("upload.html")

    @app.route("/analysis")
    def analysis_page():
        return render_template("analysis.html")

    @app.route("/dashboard")
    def dashboard_page():
        return render_template("dashboard.html")

    @app.route("/history")
    def history_page():
        return render_template("history.html")

    # Health check endpoint
    @app.route("/api/health", methods=["GET"])
    def health_check():
        db_ok = db_manager.is_connected()
        raw_key = (app.config.get("GEMINI_API_KEY") or "").strip()
        gemini_ok = bool(raw_key and raw_key != "your-gemini-api-key-here")
        return jsonify(
            {
                "status": "ok",
                "database_connected": db_ok,
                "gemini_configured": gemini_ok,
                "gemini_model": app.config.get("GEMINI_MODEL"),
            }
        )

    # Error handlers returning structured JSON for API routes
    @app.errorhandler(RequestEntityTooLarge)
    def handle_file_too_large(_err):
        max_mb = app.config.get("MAX_UPLOAD_MB", 5)
        return jsonify({"error": f"Uploaded file exceeds the {max_mb} MB limit."}), 413

    @app.errorhandler(404)
    def handle_not_found(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "API endpoint not found."}), 404
        return render_template("index.html"), 404

    @app.errorhandler(500)
    def handle_internal_error(err):
        logger.exception("Unhandled server error: %s", err)
        if request.path.startswith("/api/"):
            return jsonify({"error": "An unexpected internal server error occurred."}), 500
        return "Internal Server Error", 500

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(
        host="127.0.0.1",
        port=application.config.get("PORT", 5000),
        debug=application.config.get("DEBUG", False),
    )
