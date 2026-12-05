"""Unit tests for rule-based normalization and hybrid skill matching."""

from models.schemas import (
    ExperienceAlignmentLLM,
    JobRequirements,
    LLMSkillEvaluationResponse,
    ResumeProfile,
    SkillAssessment,
)
from services.skill_extractor import extract_rule_based_skills, normalize_skill_name
from services.skill_matcher import compare_resume_to_job


class StubGeminiService:
    """Deterministic stub simulating Gemini responses without network calls."""

    def __init__(self, eval_response: LLMSkillEvaluationResponse):
        self.eval_response = eval_response

    def parse_structured(self, system_prompt, user_prompt, response_model, temperature=0.1):
        return self.eval_response


def test_alias_normalization_and_context_safety():
    assert normalize_skill_name("Postgres") == "PostgreSQL"
    assert normalize_skill_name("RESTful services") == "REST APIs"
    assert normalize_skill_name("OOP") == "Object-Oriented Programming"

    # Ambiguous "py" should NOT match Python without programming context
    non_tech = extract_rule_based_skills("Worked on PY financial audit reports for Q4.")
    assert all(s["skill_name"] != "Python" for s in non_tech)

    # With programming context, "py" DOES normalize to Python
    tech = extract_rule_based_skills("Built Flask backend APIs using Py and SQL scripts.")
    assert any(s["skill_name"] == "Python" for s in tech)


def test_hybrid_matcher_fills_omitted_requirements_and_varies_by_role():
    resume_text = (
        "Projects: Built an Inventory Tracker REST API using Python, Flask, and PostgreSQL. "
        "Implemented Object-Oriented Programming and unit tests with Pytest."
    )
    profile = ResumeProfile(
        technical_skills=["Python", "Flask", "PostgreSQL", "REST APIs", "Pytest"],
    )
    backend_reqs = JobRequirements(
        job_role="Backend Developer",
        mandatory_skills=["Python", "Flask", "PostgreSQL"],
        preferred_skills=["Docker"],
        soft_skills=["Communication"],
    )

    # Suppose the LLM omitted "PostgreSQL" and "Docker" from its list;
    # compare_resume_to_job must backfill PostgreSQL via rule-based detection and Docker as Missing.
    stub_eval = LLMSkillEvaluationResponse(
        assessments=[
            SkillAssessment(
                skill_name="Python",
                category="Programming Language",
                requirement_priority="Mandatory",
                match_status="Matched",
                resume_evidence="Built Inventory Tracker REST API using Python and Flask.",
                explanation="Demonstrated in backend project work.",
                confidence_level="High",
            ),
            SkillAssessment(
                skill_name="Flask",
                category="Framework / Library",
                requirement_priority="Mandatory",
                match_status="Matched",
                resume_evidence="Built Inventory Tracker REST API using Flask.",
                explanation="Applied directly in project.",
                confidence_level="High",
            ),
        ],
        experience_alignment=ExperienceAlignmentLLM(
            experience_score_ratio=0.7,
            rationale="Strong academic/personal backend project alignment.",
        ),
        recommendations=["Add Docker containerization to your Flask project."],
        limitations=["No production internship metrics listed."],
    )

    assessments, group, _ = compare_resume_to_job(
        gemini_service=StubGeminiService(stub_eval),
        resume_text=resume_text,
        resume_profile=profile,
        job_requirements=backend_reqs,
    )

    names = [a.skill_name for a in assessments]
    assert names == ["Python", "Flask", "PostgreSQL", "Docker", "Communication"]
    pg = next(a for a in assessments if a.skill_name == "PostgreSQL")
    assert pg.match_status == "Partial"  # Backfilled via rule-based detector
    docker = next(a for a in assessments if a.skill_name == "Docker")
    assert docker.match_status == "Missing"
    assert "Not demonstrated" in docker.resume_evidence
    assert len(group.matched_skills) == 2
    assert len(group.partially_matched_skills) == 1
    assert len(group.missing_skills) == 2
