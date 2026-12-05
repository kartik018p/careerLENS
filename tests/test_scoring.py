"""Unit tests for the deterministic Python scoring engine."""

from models.schemas import SkillAssessment
from services.scoring_engine import calculate_alignment_score


def _make_skill(name: str, priority: str, status: str) -> SkillAssessment:
    return SkillAssessment(
        skill_name=name,
        category="Technical",
        requirement_priority=priority,
        match_status=status,
        resume_evidence="Sample evidence" if status != "Missing" else "Not demonstrated in the submitted resume.",
        explanation="Evaluated requirement status.",
        confidence_level="High",
    )


def test_full_alignment_score_is_100():
    assessments = [
        _make_skill("Python", "Mandatory", "Matched"),
        _make_skill("Flask", "Mandatory", "Matched"),
        _make_skill("Docker", "Preferred", "Matched"),
        _make_skill("Communication", "Soft Skill", "Matched"),
    ]
    result = calculate_alignment_score(
        assessments=assessments,
        experience_score_ratio=1.0,
        target_role="Backend Developer",
    )
    assert result.alignment_score == 100.0
    assert result.matched_count == 4
    assert result.partial_count == 0
    assert result.missing_count == 0


def test_partial_credit_and_exact_weighting():
    # Mandatory (60%): 1 Matched + 1 Partial => (1 + 0.5)/2 = 0.75 * 60 = 45.0
    # Preferred (20%): 1 Missing => 0.0 * 20 = 0.0
    # Experience (10%): 0.5 => 5.0
    # Soft (10%): 1 Matched => 10.0
    # Total = 60.0
    assessments = [
        _make_skill("Python", "Mandatory", "Matched"),
        _make_skill("SQL", "Mandatory", "Partial"),
        _make_skill("AWS", "Preferred", "Missing"),
        _make_skill("Teamwork", "Soft Skill", "Matched"),
    ]
    result = calculate_alignment_score(
        assessments=assessments,
        experience_score_ratio=0.5,
        target_role="Python Developer",
    )
    assert result.alignment_score == 60.0
    assert result.matched_count == 2
    assert result.partial_count == 1
    assert result.missing_count == 1
    assert "not an official ATS score" in result.score_disclaimer


def test_weight_normalization_when_preferred_skills_absent():
    # Active buckets: Mandatory (60), Experience (10), Soft (10) => total 80
    # Normalized weights: Mandatory=75%, Experience=12.5%, Soft=12.5%
    assessments = [
        _make_skill("Python", "Mandatory", "Matched"),
        _make_skill("Communication", "Soft Skill", "Matched"),
    ]
    result = calculate_alignment_score(
        assessments=assessments,
        experience_score_ratio=1.0,
        target_role="Python Developer",
    )
    assert result.alignment_score == 100.0
    weights = [c.normalized_weight_pct for c in result.score_breakdown.categories]
    assert sum(weights) == 100.0
