"""
services/skill_matcher.py
Extracts structured ResumeProfile and evaluates candidate evidence against
JobRequirements using hybrid rule-based normalization + Gemini semantic matching.
"""

from typing import Dict, List, Tuple

from models.schemas import (
    JobRequirements,
    LLMSkillEvaluationResponse,
    ResumeProfile,
    SkillAnalysisGroup,
    SkillAssessment,
)
from prompts.resume_analysis_prompt import (
    RESUME_EXTRACTION_SYSTEM_PROMPT,
    SKILL_COMPARISON_SYSTEM_PROMPT,
    build_resume_extraction_user_prompt,
    build_skill_comparison_user_prompt,
)
from services.gemini_service import GeminiService
from services.resume_parser import sanitize_untrusted_text
from services.skill_extractor import extract_rule_based_skills, normalize_skill_name


def extract_resume_profile(
    gemini_service: GeminiService,
    resume_text: str,
    max_chars: int = 40000,
) -> ResumeProfile:
    """Extract structured resume sections without fabricating missing info."""
    clean_text = sanitize_untrusted_text(resume_text, max_chars=max_chars)
    user_prompt = build_resume_extraction_user_prompt(clean_text)

    profile = gemini_service.parse_structured(
        system_prompt=RESUME_EXTRACTION_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=ResumeProfile,
        temperature=0.0,
    )
    return profile


def _infer_category(skill_name: str, job_reqs: JobRequirements, priority: str) -> str:
    if priority == "Soft Skill":
        return "Soft Skill"
    low = skill_name.lower()
    if low in {s.lower() for s in job_reqs.programming_languages}:
        return "Programming Language"
    if low in {s.lower() for s in job_reqs.frameworks_and_libraries}:
        return "Framework / Library"
    if low in {s.lower() for s in job_reqs.database_technologies}:
        return "Database"
    if low in {s.lower() for s in job_reqs.cloud_platforms}:
        return "Cloud / DevOps"
    if low in {s.lower() for s in job_reqs.development_tools}:
        return "Development Tool"
    return "Technical"


def compare_resume_to_job(
    gemini_service: GeminiService,
    resume_text: str,
    resume_profile: ResumeProfile,
    job_requirements: JobRequirements,
    max_chars: int = 40000,
) -> Tuple[List[SkillAssessment], SkillAnalysisGroup, LLMSkillEvaluationResponse]:
    """
    Combine rule-based normalized skill detections with Gemini semantic evaluation.
    Guarantees every requirement in job_requirements appears exactly once in assessments.
    """
    clean_text = sanitize_untrusted_text(resume_text, max_chars=max_chars)
    rule_based = extract_rule_based_skills(clean_text)
    rule_lookup: Dict[str, Dict[str, str]] = {
        item["skill_name"].lower(): item for item in rule_based
    }

    user_prompt = build_skill_comparison_user_prompt(
        target_role=job_requirements.job_role,
        resume_profile_dict=resume_profile.model_dump(),
        job_requirements_dict=job_requirements.model_dump(),
        rule_based_skills=rule_based,
        sanitized_resume_text=clean_text,
    )

    llm_eval = gemini_service.parse_structured(
        system_prompt=SKILL_COMPARISON_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=LLMSkillEvaluationResponse,
        temperature=0.1,
    )

    # Index LLM assessments by normalized skill name
    eval_by_skill: Dict[str, SkillAssessment] = {}
    for item in llm_eval.assessments:
        norm = normalize_skill_name(item.skill_name, context_text=clean_text) or item.skill_name
        item.skill_name = norm
        if item.match_status == "Missing" and not item.resume_evidence.strip():
            item.resume_evidence = "Not demonstrated in the submitted resume."
        eval_by_skill[norm.lower()] = item

    # Ensure complete, deduplicated coverage of all declared job requirements
    ordered_requirements: List[Tuple[str, str]] = []
    seen_req = set()
    for skill in job_requirements.mandatory_skills:
        if skill.lower() not in seen_req:
            seen_req.add(skill.lower())
            ordered_requirements.append((skill, "Mandatory"))
    for skill in job_requirements.preferred_skills:
        if skill.lower() not in seen_req:
            seen_req.add(skill.lower())
            ordered_requirements.append((skill, "Preferred"))
    for skill in job_requirements.soft_skills:
        if skill.lower() not in seen_req:
            seen_req.add(skill.lower())
            ordered_requirements.append((skill, "Soft Skill"))

    final_assessments: List[SkillAssessment] = []
    for req_name, priority in ordered_requirements:
        key = req_name.lower()
        if key in eval_by_skill:
            assessment = eval_by_skill[key]
            assessment.requirement_priority = priority  # Keep priority aligned with JobRequirements
            if not assessment.category or assessment.category == "Technical":
                assessment.category = _infer_category(req_name, job_requirements, priority)
            final_assessments.append(assessment)
        else:
            # Defensive fallback if the LLM skipped a requirement
            rb_hit = rule_lookup.get(key)
            if rb_hit:
                final_assessments.append(
                    SkillAssessment(
                        skill_name=req_name,
                        category=rb_hit["category"],
                        requirement_priority=priority,
                        match_status="Partial",
                        resume_evidence=f"Detected term '{rb_hit['matched_alias']}' in context: {rb_hit['context_snippet']}",
                        explanation="Term was detected via rule-based extraction, though project depth should be verified.",
                        confidence_level="Medium",
                    )
                )
            else:
                final_assessments.append(
                    SkillAssessment(
                        skill_name=req_name,
                        category=_infer_category(req_name, job_requirements, priority),
                        requirement_priority=priority,
                        match_status="Missing",
                        resume_evidence="Not demonstrated in the submitted resume.",
                        explanation="This requirement was not demonstrated in the submitted resume.",
                        confidence_level="High",
                    )
                )

    # Group assessments cleanly
    matched = [a for a in final_assessments if a.match_status == "Matched"]
    partial = [a for a in final_assessments if a.match_status == "Partial"]
    missing = [a for a in final_assessments if a.match_status == "Missing"]

    skill_group = SkillAnalysisGroup(
        matched_skills=matched,
        partially_matched_skills=partial,
        missing_skills=missing,
    )
    return final_assessments, skill_group, llm_eval
