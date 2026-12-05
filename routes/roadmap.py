"""
routes/roadmap.py
API endpoints for retrieving and updating interactive learning roadmap topic progress.
"""

from flask import Blueprint, current_app, jsonify, request
from pydantic import ValidationError

from models.database import DatabaseUnavailableError
from models.schemas import ProgressUpdateRequest

roadmap_bp = Blueprint("roadmap_bp", __name__, url_prefix="/api/roadmap")


@roadmap_bp.route("/<report_id>/progress", methods=["GET"])
def get_progress(report_id: str):
    """Fetch completed topic map for a saved analysis report."""
    db_manager = current_app.extensions["db_manager"]
    try:
        completed_topics = db_manager.get_learning_progress(report_id)
        return jsonify({"report_id": report_id, "completed_topics": completed_topics})
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503


@roadmap_bp.route("/<report_id>/progress", methods=["POST"])
def update_progress(report_id: str):
    """Toggle a roadmap topic's completed state in MongoDB."""
    payload = request.get_json(silent=True) or {}
    try:
        req = ProgressUpdateRequest(**payload)
    except ValidationError as exc:
        return jsonify({"error": "Invalid progress payload.", "details": exc.errors()}), 400

    db_manager = current_app.extensions["db_manager"]
    try:
        completed_topics = db_manager.update_learning_progress(
            report_id=report_id,
            user_id=req.user_id or "anonymous",
            topic_key=req.topic_key,
            completed=req.completed,
        )
        return jsonify({"report_id": report_id, "completed_topics": completed_topics})
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503
