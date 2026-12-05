"""
models/schemas.py
Strict Pydantic v2 schemas for:
1. API request validation
2. Gemini structured output validation
3. Final CareerLens JSON report validation (Section 5 contract)
"""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# 1. Resume Extraction Schemas
# ---------------------------------------------------------------------------

class EducationItem(BaseModel):
    degree: str = Field(default="", description="Degree or qualification name")
    institution: str = Field(default="", description="University or school name")
    year: str = Field(default="", description="Graduation year or date range")
    details: str = Field(default="", description="Relevant coursework or honors if present")


class ExperienceItem(BaseModel):
    title: str = Field(default="", description="Role or job title")
    organization: str = Field(default="", description="Company or organization")
    duration: str = Field(default="", description="Start and end dates if stated")
    highlights: List[str] = Field(default_factory=list, description="Key responsibilities and outcomes")


class ProjectItem(BaseModel):
    name: str = Field(default="", description="Project title")
    technologies: List[str] = Field(default_factory=list, description="Technologies explicitly used")
    description: str = Field(default="", description="Concise factual summary from resume")


class ResumeProfile(BaseModel):
    """Structured factual extraction of a candidate's resume without fabrication."""

    name: Optional[str] = Field(default=None, description="Candidate name only if explicitly present")
    education: List[EducationItem] = Field(default_factory=list)
    experience: List[ExperienceItem] = Field(default_factory=list)
    internships: List[ExperienceItem] = Field(default_factory=list)
    projects: List[ProjectItem] = Field(default_factory=list)
    technical_skills: List[str] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    achievements: List[str] = Field(default_factory=list)
    tools_and_technologies: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 2. Job Requirements Schemas
# ---------------------------------------------------------------------------

class JobRequirements(BaseModel):
    """Structured breakdown of mandatory, preferred, and soft requirements."""

    job_role: str = Field(..., min_length=2, max_length=120)
    mandatory_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    programming_languages: List[str] = Field(default_factory=list)
    frameworks_and_libraries: List[str] = Field(default_factory=list)
    database_technologies: List[str] = Field(default_factory=list)
    cloud_platforms: List[str] = Field(default_factory=list)
    development_tools: List[str] = Field(default_factory=list)
    soft_skills: List[str] = Field(default_factory=list)
    experience_requirements: List[str] = Field(default_factory=list)
    educational_qualifications: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 3. Skill Comparison & Scoring Schemas
# ---------------------------------------------------------------------------

RequirementPriority = Literal["Mandatory", "Preferred", "Soft Skill"]
MatchStatus = Literal["Matched", "Partial", "Missing"]
ConfidenceLevel = Literal["High", "Medium", "Low"]


class SkillAssessment(BaseModel):
    """Detailed evaluation of a single job requirement against the resume."""

    skill_name: str = Field(..., min_length=1)
    category: str = Field(default="Technical", description="Skill category e.g. Programming Language, Framework, Database, Cloud, Dev Tools, Soft Skill")
    requirement_priority: RequirementPriority
    match_status: MatchStatus
    resume_evidence: str = Field(
        default="Not demonstrated in the submitted resume.",
        description="Direct factual evidence from the resume or explicit gap statement",
    )
    explanation: str = Field(..., min_length=5)
    confidence_level: ConfidenceLevel = "Medium"


class ExperienceAlignmentLLM(BaseModel):
    """LLM assessment of how well candidate experience & projects align with role level."""

    experience_score_ratio: float = Field(
        ..., ge=0.0, le=1.0,
        description="0.0 (no relevant experience/projects) to 1.0 (strong alignment with target role)",
    )
    rationale: str = Field(..., min_length=5)


class LLMSkillEvaluationResponse(BaseModel):
    """Validated structured response returned by Gemini for skill comparison."""

    assessments: List[SkillAssessment] = Field(default_factory=list)
    experience_alignment: ExperienceAlignmentLLM
    recommendations: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)


class CategoryScoreDetail(BaseModel):
    """Transparent per-category calculation details shown to the user."""

    category_name: str
    base_weight_pct: float
    normalized_weight_pct: float
    total_items: int
    matched_items: int
    partial_items: int
    missing_items: int
    category_attainment_pct: float
    weighted_contribution: float


class ScoreBreakdown(BaseModel):
    """Full transparent explanation of how the Python scoring engine computed the score."""

    formula_summary: str
    categories: List[CategoryScoreDetail] = Field(default_factory=list)
    total_score: float


class OverallAnalysis(BaseModel):
    alignment_score: float = Field(..., ge=0.0, le=100.0)
    matched_count: int = Field(..., ge=0)
    partial_count: int = Field(..., ge=0)
    missing_count: int = Field(..., ge=0)
    score_breakdown: ScoreBreakdown
    score_disclaimer: str
    summary: str


class SkillAnalysisGroup(BaseModel):
    matched_skills: List[SkillAssessment] = Field(default_factory=list)
    partially_matched_skills: List[SkillAssessment] = Field(default_factory=list)
    missing_skills: List[SkillAssessment] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 4. Learning Roadmap Schemas
# ---------------------------------------------------------------------------

class LearningStage(BaseModel):
    stage_title: str = Field(..., description="e.g., Week 1: Foundations")
    focus: str = Field(default="", description="Core goal of this stage")
    topics: List[str] = Field(default_factory=list)


class LearningRoadmapItem(BaseModel):
    skill: str
    why_it_matters: str
    current_status: Literal["Missing", "Partial"]
    priority: Literal["High", "Medium", "Low"]
    recommended_order: int = Field(..., ge=1)
    estimated_duration: str
    beginner_topics: List[str] = Field(default_factory=list)
    intermediate_topics: List[str] = Field(default_factory=list)
    learning_stages: List[LearningStage] = Field(default_factory=list)
    practical_exercises: List[str] = Field(default_factory=list)
    practical_projects: List[str] = Field(default_factory=list)
    expected_outcome: str
    suggested_resource_types: List[str] = Field(default_factory=list)


class LLMRoadmapResponse(BaseModel):
    """Structured roadmap response from Gemini."""

    roadmap_items: List[LearningRoadmapItem] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 5. Final Report Schema (Section 5 Contract)
# ---------------------------------------------------------------------------

class ReportMetadata(BaseModel):
    report_id: str
    generated_at: str
    target_role: str


class CareerLensReport(BaseModel):
    """Top-level validated report structure for UI, MongoDB, JSON, and PDF export."""

    report_metadata: ReportMetadata
    resume_profile: ResumeProfile
    job_requirements: JobRequirements
    overall_analysis: OverallAnalysis
    skill_analysis: SkillAnalysisGroup
    learning_roadmap: List[LearningRoadmapItem] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 6. API Input Validation Schemas
# ---------------------------------------------------------------------------

class RunAnalysisRequest(BaseModel):
    resume_text: str = Field(..., min_length=50, max_length=40000)
    target_role: str = Field(..., min_length=2, max_length=120)
    role_mode: Literal["predefined", "custom"] = "predefined"
    job_description: str = Field(default="", max_length=20000)
    user_id: Optional[str] = Field(default=None, max_length=80)
    user_name: Optional[str] = Field(default=None, max_length=100)
    consent_to_save: bool = False

    @field_validator("target_role", "resume_text", "job_description")
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip()


class ProgressUpdateRequest(BaseModel):
    user_id: Optional[str] = Field(default="anonymous", max_length=80)
    topic_key: str = Field(..., min_length=2, max_length=200)
    completed: bool


class ConsentRequest(BaseModel):
    user_id: str = Field(..., min_length=3, max_length=80)
    name: Optional[str] = Field(default=None, max_length=100)
    email: Optional[str] = Field(default=None, max_length=160)
    consent_given: bool
