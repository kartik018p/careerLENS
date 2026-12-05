"""
services/job_analyzer.py
Maintains predefined target job roles and interprets role requirements
into structured JobRequirements using Gemini structured outputs.
"""

from typing import Dict, List

from models.schemas import JobRequirements
from prompts.job_analysis_prompt import (
    JOB_ANALYSIS_SYSTEM_PROMPT,
    build_job_analysis_user_prompt,
)
from services.gemini_service import GeminiService
from services.resume_parser import sanitize_untrusted_text
from services.skill_extractor import normalize_skill_name

PREDEFINED_ROLES: List[Dict[str, str]] = [
    {
        "title": "Python Developer",
        "summary": "Core Python engineering, OOP, APIs, testing, SQL/NoSQL databases, and Git.",
    },
    {
        "title": "Backend Developer",
        "summary": "Server-side APIs, relational/NoSQL databases, caching, authentication, and deployment.",
    },
    {
        "title": "Full Stack Developer",
        "summary": "Frontend UI (HTML/CSS/JS), backend REST APIs, database modeling, and version control.",
    },
    {
        "title": "Data Analyst",
        "summary": "SQL querying, Python/Pandas analysis, statistics, data cleaning, and visualization.",
    },
    {
        "title": "Data Scientist",
        "summary": "Statistical modeling, Python/Scikit-learn, feature engineering, SQL, and experimentation.",
    },
    {
        "title": "Machine Learning Engineer",
        "summary": "ML model training & evaluation, PyTorch/Scikit-learn, data pipelines, APIs, and Docker.",
    },
    {
        "title": "Software Engineer",
        "summary": "Data structures & algorithms, OOP, system design fundamentals, testing, and Git.",
    },
    {
        "title": "DevOps Engineer",
        "summary": "Linux, Docker, Kubernetes, CI/CD pipelines, cloud infrastructure, and scripting.",
    },
    {
        "title": "Cloud Engineer",
        "summary": "AWS/GCP/Azure services, networking, IaC (Terraform), containers, and security.",
    },
    {
        "title": "Database Developer",
        "summary": "SQL, schema design, indexing & query optimization, PostgreSQL/MySQL, and NoSQL.",
    },
]

PREDEFINED_ROLE_MAP = {item["title"].lower(): item for item in PREDEFINED_ROLES}


def get_predefined_roles() -> List[Dict[str, str]]:
    """Return list of supported predefined roles for the UI."""
    return list(PREDEFINED_ROLES)


def _dedupe_normalized(items: List[str], context_text: str = "") -> List[str]:
    seen = set()
    result = []
    for raw in items:
        norm = normalize_skill_name(raw, context_text=context_text)
        if norm and norm.lower() not in seen:
            seen.add(norm.lower())
            result.append(norm)
    return result


def analyze_job_requirements(
    gemini_service: GeminiService,
    target_role: str,
    job_description: str = "",
    max_jd_chars: int = 20000,
) -> JobRequirements:
    """Interpret a predefined or custom job role + optional JD into structured requirements."""
    clean_role = sanitize_untrusted_text(target_role, max_chars=120)
    clean_jd = sanitize_untrusted_text(job_description, max_chars=max_jd_chars)

    baseline = PREDEFINED_ROLE_MAP.get(clean_role.lower(), {}).get("summary", "")
    user_prompt = build_job_analysis_user_prompt(
        target_role=clean_role,
        job_description=clean_jd,
        role_baseline_hint=baseline,
    )

    requirements = gemini_service.parse_structured(
        system_prompt=JOB_ANALYSIS_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=JobRequirements,
        temperature=0.1,
    )

    context_blob = f"{clean_role} {clean_jd}"
    requirements.job_role = clean_role
    requirements.mandatory_skills = _dedupe_normalized(requirements.mandatory_skills, context_blob)
    requirements.preferred_skills = _dedupe_normalized(requirements.preferred_skills, context_blob)
    requirements.soft_skills = _dedupe_normalized(requirements.soft_skills, context_blob)

    # Ensure no skill appears in both mandatory and preferred simultaneously
    mandatory_lower = {s.lower() for s in requirements.mandatory_skills}
    requirements.preferred_skills = [
        s for s in requirements.preferred_skills if s.lower() not in mandatory_lower
    ]

    return requirements
