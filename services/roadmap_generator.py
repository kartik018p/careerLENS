"""
services/roadmap_generator.py
Generates adaptive, realistic multi-week learning roadmaps for Missing
and Partially Matched skills while avoiding re-teaching already demonstrated skills.
"""

from typing import List

from models.schemas import (
    LLMRoadmapResponse,
    LearningRoadmapItem,
    SkillAnalysisGroup,
)
from prompts.roadmap_prompt import (
    ROADMAP_SYSTEM_PROMPT,
    build_roadmap_user_prompt,
)
from services.gemini_service import GeminiService


def generate_learning_roadmap(
    gemini_service: GeminiService,
    target_role: str,
    skill_analysis: SkillAnalysisGroup,
) -> List[LearningRoadmapItem]:
    """Build an ordered, realistic learning plan for Missing and Partial skills."""
    gap_skills = []
    for item in skill_analysis.missing_skills:
        gap_skills.append(
            {
                "skill": item.skill_name,
                "current_status": "Missing",
                "requirement_priority": item.requirement_priority,
                "category": item.category,
                "gap_context": item.explanation,
            }
        )
    for item in skill_analysis.partially_matched_skills:
        gap_skills.append(
            {
                "skill": item.skill_name,
                "current_status": "Partial",
                "requirement_priority": item.requirement_priority,
                "category": item.category,
                "gap_context": item.explanation,
            }
        )

    if not gap_skills:
        return []

    matched_names = [s.skill_name for s in skill_analysis.matched_skills]
    user_prompt = build_roadmap_user_prompt(
        target_role=target_role,
        matched_skill_names=matched_names,
        gap_skills=gap_skills,
    )

    response = gemini_service.parse_structured(
        system_prompt=ROADMAP_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=LLMRoadmapResponse,
        temperature=0.2,
    )

    items = sorted(response.roadmap_items, key=lambda x: x.recommended_order)
    # Normalize order indices sequentially starting from 1
    for idx, item in enumerate(items, start=1):
        item.recommended_order = idx
    return items
