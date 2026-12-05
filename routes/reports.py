"""
routes/reports.py
Endpoints for validated JSON/PDF report downloads and consent-gated history CRUD.
"""

from flask import Blueprint, Response, current_app, jsonify, request
from pydantic import ValidationError

from models.database import DatabaseUnavailableError
from services.report_generator import (
    generate_pdf_bytes,
    generate_validated_json_bytes,
    validate_report_payload,
)

reports_bp = Blueprint("reports_bp", __name__, url_prefix="/api")


# ---------------------------------------------------------------------------
# Report Export Endpoints (JSON & PDF)
# ---------------------------------------------------------------------------

@reports_bp.route("/reports/export/json", methods=["POST"])
def export_json_post():
    """Validate and return a downloadable JSON report from request payload."""
    payload = request.get_json(silent=True) or {}
    report_dict = payload.get("report")
    if not isinstance(report_dict, dict):
        return jsonify({"error": "Missing or invalid 'report' object."}), 400

    try:
        json_bytes = generate_validated_json_bytes(report_dict)
    except ValidationError as exc:
        return jsonify({"error": "Report failed schema validation.", "details": exc.errors()}), 400

    report_id = report_dict.get("report_metadata", {}).get("report_id", "report")
    return Response(
        json_bytes,
        mimetype="application/json",
        headers={"Content-Disposition": f'attachment; filename="careerlens_{report_id}.json"'},
    )


@reports_bp.route("/reports/export/pdf", methods=["POST"])
def export_pdf_post():
    """Validate and generate a downloadable ReportLab PDF report."""
    payload = request.get_json(silent=True) or {}
    report_dict = payload.get("report")
    if not isinstance(report_dict, dict):
        return jsonify({"error": "Missing or invalid 'report' object."}), 400

    try:
        pdf_bytes = generate_pdf_bytes(report_dict)
    except ValidationError as exc:
        return jsonify({"error": "Report failed schema validation.", "details": exc.errors()}), 400

    report_id = report_dict.get("report_metadata", {}).get("report_id", "report")
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="careerlens_{report_id}.pdf"'},
    )


@reports_bp.route("/reports/<report_id>/json", methods=["GET"])
def download_saved_json(report_id: str):
    """Download validated JSON for a saved analysis in MongoDB."""
    db_manager = current_app.extensions["db_manager"]
    try:
        doc = db_manager.get_analysis(report_id)
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503

    if not doc or "report_data" not in doc:
        return jsonify({"error": "Saved report not found."}), 404

    json_bytes = generate_validated_json_bytes(doc["report_data"])
    return Response(
        json_bytes,
        mimetype="application/json",
        headers={"Content-Disposition": f'attachment; filename="careerlens_{report_id}.json"'},
    )


@reports_bp.route("/reports/<report_id>/pdf", methods=["GET"])
def download_saved_pdf(report_id: str):
    """Download formatted PDF for a saved analysis in MongoDB."""
    db_manager = current_app.extensions["db_manager"]
    try:
        doc = db_manager.get_analysis(report_id)
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503

    if not doc or "report_data" not in doc:
        return jsonify({"error": "Saved report not found."}), 404

    pdf_bytes = generate_pdf_bytes(doc["report_data"])
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="careerlens_{report_id}.pdf"'},
    )


# ---------------------------------------------------------------------------
# Analysis History CRUD (Consent-Gated)
# ---------------------------------------------------------------------------

@reports_bp.route("/history/save", methods=["POST"])
def save_history():
    """Persist a validated analysis report to MongoDB only after explicit consent."""
    payload = request.get_json(silent=True) or {}
    consent_given = bool(payload.get("consent_given", False))
    user_id = (payload.get("user_id") or "").strip() or "anonymous"
    report_dict = payload.get("report")

    if not consent_given:
        return jsonify({"error": "Explicit user consent is required to save analysis history."}), 400
    if not isinstance(report_dict, dict):
        return jsonify({"error": "Missing or invalid 'report' object."}), 400

    try:
        validated = validate_report_payload(report_dict)
    except ValidationError as exc:
        return jsonify({"error": "Report failed validation.", "details": exc.errors()}), 400

    db_manager = current_app.extensions["db_manager"]
    try:
        saved = db_manager.save_analysis(
            report_data=validated.model_dump(),
            user_id=user_id,
            consent_given=True,
        )
        return jsonify({"status": "saved", "report_id": saved["report_id"]})
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503


@reports_bp.route("/history", methods=["GET"])
def list_history():
    """List saved analyses, optionally filtered by user_id query param."""
    user_id = request.args.get("user_id")
    db_manager = current_app.extensions["db_manager"]
    try:
        items = db_manager.list_analyses(user_id=user_id)
        return jsonify({"items": items})
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503


@reports_bp.route("/history/<report_id>", methods=["GET"])
def get_history_item(report_id: str):
    """Retrieve a full saved analysis report by report_id."""
    db_manager = current_app.extensions["db_manager"]
    try:
        doc = db_manager.get_analysis(report_id)
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503

    if not doc:
        return jsonify({"error": "Saved analysis not found."}), 404
    return jsonify(doc)


@reports_bp.route("/history/<report_id>", methods=["DELETE"])
def delete_history_item(report_id: str):
    """Delete a saved analysis report and its associated roadmap progress."""
    db_manager = current_app.extensions["db_manager"]
    try:
        deleted = db_manager.delete_analysis(report_id)
    except DatabaseUnavailableError as exc:
        return jsonify({"error": str(exc)}), 503

    if not deleted:
        return jsonify({"error": "Saved analysis not found."}), 404
    return jsonify({"status": "deleted", "report_id": report_id})
