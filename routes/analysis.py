"""
routes/analysis.py
Orchestrates the end-to-end resume intelligence pipeline:
1. Validate input & retrieve predefined roles
2. Extract ResumeProfile (Gemini structured output)
3. Interpret JobRequirements (Gemini structured output)
4. Compare skills (Rule-based + Gemini semantic matching)
5. Calculate transparent alignment score (Deterministic Python engine)
6. Generate adaptive LearningRoadmap (Gemini structured output)
7. Validate complete CareerLensReport via Pydantic
8. Persist to MongoDB only if user consented
"""

from datetime import datetime, timezone
import logging
import uuid

from flask import Blueprint, current_app, jsonify, request
from pydantic import ValidationError

from models.database import DatabaseUnavailableError
from models.schemas import (
    CareerLensReport,
    ReportMetadata,
    RunAnalysisRequest,
)
from services.job_analyzer import analyze_job_requirements, get_predefined_roles
from services.gemini_service import (
    GeminiConfigurationError,
    GeminiService,
    GeminiServiceError,
)
from services.roadmap_generator import generate_learning_roadmap
from services.scoring_engine import calculate_alignment_score
from services.skill_matcher import compare_resume_to_job, extract_resume_profile

logger = logging.getLogger(__name__)

analysis_bp = Blueprint("analysis_bp", __name__, url_prefix="/api")


def _get_gemini_service() -> GeminiService:
    """Return injected GeminiService (for tests) or build one from current app config."""
    injected = current_app.extensions.get("gemini_service")
    if injected is not None:
        return injected
    return GeminiService(
        api_key=current_app.config.get("GEMINI_API_KEY", ""),
        model=current_app.config.get("GEMINI_MODEL", "gemini-4-hydrogen"),
        timeout_seconds=current_app.config.get("GEMINI_TIMEOUT_SECONDS", 45),
        max_retries=current_app.config.get("GEMINI_MAX_RETRIES", 2),
    )


@analysis_bp.route("/roles", methods=["GET"])
def list_roles():
    """Return the 10 supported predefined target job roles."""
    return jsonify({"roles": get_predefined_roles()})


@analysis_bp.route("/analysis/run", methods=["POST"])
def run_analysis():
    """Execute the complete CareerLens AI + deterministic scoring pipeline."""
    payload = request.get_json(silent=True) or {}
    try:
        req = RunAnalysisRequest(**payload)
    except ValidationError as exc:
        return jsonify({"error": "Invalid analysis request.", "details": exc.errors()}), 400

    if req.role_mode == "custom" and len(req.job_description) < 30:
        return (
            jsonify(
                {
                    "error": "Please paste a complete job description (at least 30 characters) when using Custom Job Description mode."
                }
            ),
            400,
        )

    gemini_service = _get_gemini_service()
    max_resume_chars = current_app.config.get("MAX_RESUME_CHARS", 40000)
    max_jd_chars = current_app.config.get("MAX_JD_CHARS", 20000)

    try:
        # Step 1: Structured resume extraction
        resume_profile = extract_resume_profile(
            gemini_service=gemini_service,
            resume_text=req.resume_text,
            max_chars=max_resume_chars,
        )

        # Step 2: Job requirement interpretation
        job_requirements = analyze_job_requirements(
            gemini_service=gemini_service,
            target_role=req.target_role,
            job_description=req.job_description,
            max_jd_chars=max_jd_chars,
        )

        # Step 3 & 4: Hybrid skill extraction & evidence classification
        assessments, skill_group, llm_eval = compare_resume_to_job(
            gemini_service=gemini_service,
            resume_text=req.resume_text,
            resume_profile=resume_profile,
            job_requirements=job_requirements,
            max_chars=max_resume_chars,
        )

        # Step 5: Deterministic Python scoring
        overall_analysis = calculate_alignment_score(
            assessments=assessments,
            experience_score_ratio=llm_eval.experience_alignment.experience_score_ratio,
            target_role=job_requirements.job_role,
            experience_rationale=llm_eval.experience_alignment.rationale,
        )

        # Step 6: Adaptive multi-week learning roadmap
        learning_roadmap = generate_learning_roadmap(
            gemini_service=gemini_service,
            target_role=job_requirements.job_role,
            skill_analysis=skill_group,
        )

        # Step 7: Build & validate final CareerLensReport contract
        report_id = f"rep_{uuid.uuid4().hex[:12]}"
        report = CareerLensReport(
            report_metadata=ReportMetadata(
                report_id=report_id,
                generated_at=datetime.now(timezone.utc).isoformat(),
                target_role=job_requirements.job_role,
            ),
            resume_profile=resume_profile,
            job_requirements=job_requirements,
            overall_analysis=overall_analysis,
            skill_analysis=skill_group,
            learning_roadmap=learning_roadmap,
            recommendations=llm_eval.recommendations,
            limitations=llm_eval.limitations,
        )
        validated_dict = report.model_dump()

    except GeminiConfigurationError as exc:
        return jsonify({"error": str(exc), "error_code": "GEMINI_NOT_CONFIGURED"}), 503
    except GeminiServiceError as exc:
        return jsonify({"error": str(exc), "error_code": "GEMINI_FAILURE"}), 502
    except ValidationError as exc:
        logger.error("Final report Pydantic validation failed: %s", exc)
        return jsonify({"error": "Failed to assemble a valid analysis report."}), 500

    # Step 8: Consent-gated persistence to MongoDB
    saved_to_db = False
    persistence_note = "Not saved to database (user consent not selected)."
    if req.consent_to_save:
        db_manager = current_app.extensions["db_manager"]
        user_id = req.user_id or "anonymous"
        try:
            if req.user_name:
                db_manager.upsert_user(user_id=user_id, name=req.user_name, consent_given=True)
            db_manager.save_analysis(
                report_data=validated_dict,
                user_id=user_id,
                consent_given=True,
            )
            saved_to_db = True
            persistence_note = "Saved to MongoDB history."
        except DatabaseUnavailableError as exc:
            persistence_note = f"Analysis completed, but history could not be saved: {exc}"

    return jsonify(
        {
            "report": validated_dict,
            "saved_to_db": saved_to_db,
            "persistence_note": persistence_note,
        }
    )
