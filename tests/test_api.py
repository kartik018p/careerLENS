"""End-to-end API and Flask integration tests for CareerLens."""

import io
import json
import mongomock
import pymupdf

from app import create_app
from config import TestConfig
from models.database import DatabaseManager, DatabaseUnavailableError
from models.schemas import (
    ExperienceAlignmentLLM,
    JobRequirements,
    LLMRoadmapResponse,
    LLMSkillEvaluationResponse,
    LearningRoadmapItem,
    LearningStage,
    ResumeProfile,
    SkillAssessment,
)
from services.gemini_service import GeminiConfigurationError, GeminiServiceError


class FakeGeminiService:
    """Mock GeminiService returning valid Pydantic-typed responses for each pipeline stage."""

    def __init__(self, fail_with=None):
        self.fail_with = fail_with

    def parse_structured(self, system_prompt, user_prompt, response_model, temperature=0.1):
        if self.fail_with is not None:
            raise self.fail_with

        if response_model is ResumeProfile:
            return ResumeProfile(
                name="Priya Nair",
                technical_skills=["Python", "Flask", "SQL"],
                projects=[],
            )
        if response_model is JobRequirements:
            role_line = "Backend Developer"
            for line in user_prompt.splitlines():
                if line.startswith("Target Job Role:"):
                    role_line = line.split(":", 1)[1].strip()
                    break
            return JobRequirements(
                job_role=role_line,
                mandatory_skills=["Python", "Flask"],
                preferred_skills=["Docker"],
                soft_skills=["Communication"],
                programming_languages=["Python"],
                frameworks_and_libraries=["Flask"],
                cloud_platforms=["Docker"],
            )
        if response_model is LLMSkillEvaluationResponse:
            return LLMSkillEvaluationResponse(
                assessments=[
                    SkillAssessment(
                        skill_name="Python",
                        category="Programming Language",
                        requirement_priority="Mandatory",
                        match_status="Matched",
                        resume_evidence="Built APIs with Python and Flask.",
                        explanation="Demonstrated in backend development.",
                        confidence_level="High",
                    ),
                    SkillAssessment(
                        skill_name="Flask",
                        category="Framework / Library",
                        requirement_priority="Mandatory",
                        match_status="Matched",
                        resume_evidence="Built REST endpoints using Flask.",
                        explanation="Direct framework evidence.",
                        confidence_level="High",
                    ),
                    SkillAssessment(
                        skill_name="Docker",
                        category="Cloud / DevOps",
                        requirement_priority="Preferred",
                        match_status="Missing",
                        resume_evidence="Not demonstrated in the submitted resume.",
                        explanation="Containerization is not shown in the submitted document.",
                        confidence_level="High",
                    ),
                    SkillAssessment(
                        skill_name="Communication",
                        category="Soft Skill",
                        requirement_priority="Soft Skill",
                        match_status="Partial",
                        resume_evidence="Mentioned team project without documentation details.",
                        explanation="Implicit collaboration shown, limited explicit evidence.",
                        confidence_level="Medium",
                    ),
                ],
                experience_alignment=ExperienceAlignmentLLM(
                    experience_score_ratio=0.6,
                    rationale="Solid student project experience.",
                ),
                recommendations=["Containerize your Flask app with Docker."],
                limitations=["Resume does not include deployment metrics."],
            )
        if response_model is LLMRoadmapResponse:
            return LLMRoadmapResponse(
                roadmap_items=[
                    LearningRoadmapItem(
                        skill="Docker",
                        why_it_matters="Standardizes deployment of Flask microservices.",
                        current_status="Missing",
                        priority="Medium",
                        recommended_order=1,
                        estimated_duration="3 weeks",
                        beginner_topics=["Containers vs VMs", "Images and CLI"],
                        intermediate_topics=["Multi-stage Dockerfiles", "Docker Compose"],
                        learning_stages=[
                            LearningStage(
                                stage_title="Week 1: Container Basics",
                                focus="Run and inspect containers",
                                topics=["Install Docker", "Run official Python image"],
                            )
                        ],
                        practical_exercises=["Write a Dockerfile for a Flask API"],
                        practical_projects=["Containerize Flask + MongoDB app with Compose"],
                        expected_outcome="Deploy reproducible multi-container services.",
                        suggested_resource_types=["Official Docker docs", "Hands-on project"],
                    )
                ]
            )
        raise AssertionError(f"Unexpected response_model: {response_model}")


def _build_app(gemini_service=None, db_manager=None):
    if db_manager is None:
        db_manager = DatabaseManager(
            mongo_uri="mongodb://localhost:27017",
            db_name="careerlens_test",
            client=mongomock.MongoClient(),
        )
    return create_app(TestConfig, db_manager=db_manager, gemini_service=gemini_service)


def _sample_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "Priya Nair\nSkills: Python, Flask, SQL\nProjects: Built REST API backend with Flask.",
    )
    raw = doc.tobytes()
    doc.close()
    return raw


def test_pages_and_roles_endpoint():
    app = _build_app(gemini_service=FakeGeminiService())
    client = app.test_client()

    for path in ["/", "/upload", "/analysis", "/dashboard", "/history"]:
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "SAMEORIGIN"

    roles_res = client.get("/api/roles")
    assert roles_res.status_code == 200
    roles = roles_res.get_json()["roles"]
    assert len(roles) == 10
    assert any(r["title"] == "Python Developer" for r in roles)


def test_wsgi_entrypoint_loads():
    import wsgi
    assert wsgi.app is not None


def test_resume_upload_endpoint_validation_and_success():
    app = _build_app(gemini_service=FakeGeminiService())
    client = app.test_client()

    # Valid PDF upload
    res = client.post(
        "/api/resume/upload",
        data={"file": (io.BytesIO(_sample_pdf_bytes()), "priya.pdf")},
        content_type="multipart/form-data",
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["filename"] == "priya.pdf"
    assert "Python" in body["detected_skills_preview"]

    # Unsupported extension
    bad = client.post(
        "/api/resume/upload",
        data={"file": (io.BytesIO(b"hello" * 20), "resume.txt")},
        content_type="multipart/form-data",
    )
    assert bad.status_code == 400


def test_full_analysis_reports_progress_and_history_crud():
    app = _build_app(gemini_service=FakeGeminiService())
    client = app.test_client()

    # 1. Run analysis WITHOUT consent -> should NOT save to MongoDB
    no_consent = client.post(
        "/api/analysis/run",
        json={
            "resume_text": "Priya Nair built REST API backends using Python, Flask, and SQL.",
            "target_role": "Backend Developer",
            "role_mode": "predefined",
            "user_id": "usr_test1",
            "consent_to_save": False,
        },
    )
    assert no_consent.status_code == 200
    assert no_consent.get_json()["saved_to_db"] is False
    assert client.get("/api/history?user_id=usr_test1").get_json()["items"] == []

    # 2. Run analysis WITH consent -> saves to MongoDB
    with_consent = client.post(
        "/api/analysis/run",
        json={
            "resume_text": "Priya Nair built REST API backends using Python, Flask, and SQL.",
            "target_role": "Backend Developer",
            "role_mode": "predefined",
            "user_id": "usr_test1",
            "user_name": "Priya Nair",
            "consent_to_save": True,
        },
    )
    assert with_consent.status_code == 200
    payload = with_consent.get_json()
    assert payload["saved_to_db"] is True
    report = payload["report"]
    report_id = report["report_metadata"]["report_id"]
    assert report["overall_analysis"]["alignment_score"] == 71.0

    # 3. Export validated JSON and PDF
    json_res = client.get(f"/api/reports/{report_id}/json")
    assert json_res.status_code == 200
    parsed_json = json.loads(json_res.data.decode("utf-8"))
    assert parsed_json["report_metadata"]["report_id"] == report_id

    pdf_res = client.get(f"/api/reports/{report_id}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.data.startswith(b"%PDF")

    # 4. Update & read roadmap progress
    prog_post = client.post(
        f"/api/roadmap/{report_id}/progress",
        json={"user_id": "usr_test1", "topic_key": "Docker::stage_0::topic_0", "completed": True},
    )
    assert prog_post.status_code == 200
    assert prog_post.get_json()["completed_topics"]["Docker::stage_0::topic_0"] is True

    # 5. Delete saved analysis and verify removal
    del_res = client.delete(f"/api/history/{report_id}")
    assert del_res.status_code == 200
    assert client.get(f"/api/history/{report_id}").status_code == 404

    # 6. Delete user and associated data
    user_del = client.delete("/api/auth/user/usr_test1")
    assert user_del.status_code == 200
    assert user_del.get_json()["summary"]["users_deleted"] == 1


def test_missing_api_key_and_malformed_ai_error_handling():
    app_no_key = _build_app(
        gemini_service=FakeGeminiService(fail_with=GeminiConfigurationError("Missing key"))
    )
    res_503 = app_no_key.test_client().post(
        "/api/analysis/run",
        json={
            "resume_text": "Experienced Python developer with Flask, SQL, and REST APIs.",
            "target_role": "Python Developer",
        },
    )
    assert res_503.status_code == 503
    assert res_503.get_json()["error_code"] == "GEMINI_NOT_CONFIGURED"

    app_bad_ai = _build_app(
        gemini_service=FakeGeminiService(fail_with=GeminiServiceError("Malformed AI JSON"))
    )
    res_502 = app_bad_ai.test_client().post(
        "/api/analysis/run",
        json={
            "resume_text": "Experienced Python developer with Flask, SQL, and REST APIs.",
            "target_role": "Python Developer",
        },
    )
    assert res_502.status_code == 502
    assert res_502.get_json()["error_code"] == "GEMINI_FAILURE"


def test_database_unavailable_graceful_handling():
    class DownDatabaseManager(DatabaseManager):
        def is_connected(self):
            return False

        def _get_db(self):
            raise DatabaseUnavailableError("MongoDB offline for test")

    app = _build_app(
        gemini_service=FakeGeminiService(),
        db_manager=DownDatabaseManager("mongodb://invalid:27017", "test"),
    )
    client = app.test_client()

    # Health check still responds 200 with database_connected=False
    health = client.get("/api/health").get_json()
    assert health["database_connected"] is False

    # History endpoint returns clear 503 error
    assert client.get("/api/history").status_code == 503

    # Analysis still succeeds even if consent was checked while DB is offline
    res = client.post(
        "/api/analysis/run",
        json={
            "resume_text": "Experienced Python developer with Flask, SQL, and REST APIs.",
            "target_role": "Python Developer",
            "consent_to_save": True,
        },
    )
    assert res.status_code == 200
    assert res.get_json()["saved_to_db"] is False
    assert "could not be saved" in res.get_json()["persistence_note"]
