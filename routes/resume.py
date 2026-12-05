"""
routes/resume.py
API endpoints for resume upload, validation, and in-memory PDF/DOCX extraction.
"""

from flask import Blueprint, current_app, jsonify, request
from werkzeug.utils import secure_filename

from services.resume_parser import (
    ResumeValidationError,
    ScannedPDFError,
    parse_resume_bytes,
)
from services.skill_extractor import extract_rule_based_skills

resume_bp = Blueprint("resume_bp", __name__, url_prefix="/api/resume")


@resume_bp.route("/upload", methods=["POST"])
def upload_resume():
    """Validate and extract text from an uploaded PDF or DOCX resume."""
    if "file" not in request.files:
        return jsonify({"error": "No file part provided. Please select a PDF or DOCX resume."}), 400

    uploaded_file = request.files["file"]
    raw_filename = uploaded_file.filename or ""
    safe_name = secure_filename(raw_filename) or raw_filename

    if not safe_name:
        return jsonify({"error": "No file selected. Please choose a PDF or DOCX file."}), 400

    file_bytes = uploaded_file.read()
    max_bytes = current_app.config.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024)
    max_chars = current_app.config.get("MAX_RESUME_CHARS", 40000)

    try:
        parsed = parse_resume_bytes(
            file_bytes=file_bytes,
            filename=safe_name,
            max_upload_bytes=max_bytes,
            max_resume_chars=max_chars,
        )
    except ScannedPDFError as exc:
        return (
            jsonify(
                {
                    "error": str(exc),
                    "error_code": "SCANNED_PDF_UNSUPPORTED",
                }
            ),
            422,
        )
    except ResumeValidationError as exc:
        return jsonify({"error": str(exc), "error_code": "INVALID_RESUME"}), 400

    detected_skills = extract_rule_based_skills(parsed.extracted_text)

    return jsonify(
        {
            "filename": parsed.filename,
            "file_type": parsed.file_type,
            "page_count": parsed.page_count,
            "character_count": parsed.character_count,
            "word_count": parsed.word_count,
            "extracted_text": parsed.extracted_text,
            "detected_skills_preview": [item["skill_name"] for item in detected_skills],
        }
    )
