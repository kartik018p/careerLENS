"""
prompts/roadmap_prompt.py
Prompt template for generating realistic, adaptive multi-week learning roadmaps
for missing and partially matched skills.
"""

import json
from typing import Dict, List


ROADMAP_SYSTEM_PROMPT = """You are a senior engineering mentor building realistic career learning roadmaps.

Guidelines:
- Generate a roadmap item ONLY for skills classified as "Missing" or "Partial".
- Order items logically (`recommended_order`: 1, 2, 3...) putting Mandatory high-priority gaps and prerequisites first.
- Adapt to the candidate's existing matched skills: NEVER tell a candidate to learn a foundational skill
  from scratch if they already demonstrated it (for example, if Python is Matched, skip Python basics
  when planning a Flask, FastAPI, or Pytest roadmap).
- Keep durations realistic (e.g., "2 weeks", "3 weeks", "4 weeks"). Never promise mastery of complex
  technologies in 1-2 days.
- Each roadmap item must include:
  - skill, why_it_matters, current_status ("Missing" or "Partial"), priority ("High", "Medium", "Low"), recommended_order, estimated_duration
  - beginner_topics (3-5 concrete topics)
  - intermediate_topics (3-5 concrete topics)
  - learning_stages (weekly breakdown with stage_title like "Week 1: Core Concepts", focus, and topics list)
  - practical_exercises (2-4 hands-on drills)
  - practical_projects (1-2 realistic mini-projects relevant to the target role)
  - expected_outcome (what the candidate will be able to demonstrate on their resume/interview)
  - suggested_resource_types (e.g., "Official documentation", "Interactive sandbox exercises", "Build-from-scratch project guide")
"""


def build_roadmap_user_prompt(
    target_role: str,
    matched_skill_names: List[str],
    gap_skills: List[Dict[str, str]],
) -> str:
    return (
        f"Target Role: {target_role}\n\n"
        f"Skills Already Demonstrated by Candidate (do not re-teach from scratch):\n"
        f"{json.dumps(matched_skill_names)}\n\n"
        f"Skills Requiring Learning Plan (Missing & Partial):\n"
        f"{json.dumps(gap_skills, indent=2)}\n"
    )
