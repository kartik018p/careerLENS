"""
routes/auth.py
User consent management and privacy deletion endpoints.
"""

from flask import Blueprint, current_app, jsonify, request
from pydantic import ValidationError

from models.database import DatabaseUnavailableError
from models.schemas import ConsentRequest

auth_bp = Blueprint("auth_bp", __name__, url_prefix="/api/auth")


@auth_bp.route("/consent", methods=["POST"])
def update_consent():
    """Create or update a user's consent preference in MongoDB."""
    payload = request.get_json(silent=True) or {}
    try:
        data = ConsentRequest(**payload)
    except ValidationError as exc:
        return jsonify({"error": "Invalid consent request payload.", "details": exc.errors()}), 400

    db_manager = current_app.extensions["db_manager"]
    try:
        user_doc = db_manager.upsert_user(
            user_id=data.user_id,
            name=data.name,
            email=data.email,
            consent_given=data.consent_given,
        )
        return jsonify({"status": "updated", "user": user_doc})
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503


@auth_bp.route("/user/<user_id>", methods=["GET"])
def get_user_profile(user_id: str):
    """Fetch stored user profile and consent status."""
    db_manager = current_app.extensions["db_manager"]
    try:
        user_doc = db_manager.get_user(user_id)
        if not user_doc:
            return jsonify({"user": None}), 200
        return jsonify({"user": user_doc})
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503


@auth_bp.route("/user/<user_id>", methods=["DELETE"])
def delete_user_data(user_id: str):
    """Permanently delete a user's profile, saved analyses, and roadmap progress."""
    db_manager = current_app.extensions["db_manager"]
    try:
        summary = db_manager.delete_user_and_data(user_id)
        return jsonify({"status": "deleted", "summary": summary})
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503
