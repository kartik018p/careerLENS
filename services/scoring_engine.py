"""
services/scoring_engine.py
Deterministic Python scoring engine for CareerLens.
Computes transparent, reproducible resume-to-job alignment scores rather than
relying on arbitrary LLM-generated numbers.
"""

from typing import List

from models.schemas import (
    CategoryScoreDetail,
    OverallAnalysis,
    ScoreBreakdown,
    SkillAssessment,
)

BASE_WEIGHTS = {
    "mandatory": 60.0,
    "preferred": 20.0,
    "experience": 10.0,
    "soft": 10.0,
}

PARTIAL_CREDIT = 0.5

SCORE_DISCLAIMER = (
    "This is an estimated resume-to-job alignment score derived deterministically from "
    "demonstrated evidence in your resume. It is not an official ATS score or a prediction of hiring probability."
)


def _compute_bucket_attainment(assessments: List[SkillAssessment]) -> tuple[float, int, int, int]:
    """Return (attainment_ratio_0_to_1, matched_count, partial_count, missing_count)."""
    if not assessments:
        return 0.0, 0, 0, 0

    matched = sum(1 for a in assessments if a.match_status == "Matched")
    partial = sum(1 for a in assessments if a.match_status == "Partial")
    missing = sum(1 for a in assessments if a.match_status == "Missing")
    earned = matched * 1.0 + partial * PARTIAL_CREDIT
    ratio = earned / len(assessments)
    return ratio, matched, partial, missing


def calculate_alignment_score(
    assessments: List[SkillAssessment],
    experience_score_ratio: float,
    target_role: str,
    experience_rationale: str = "",
) -> OverallAnalysis:
    """
    Calculate weighted alignment score (0-100) and full transparent breakdown.

    Weights:
      - Mandatory technical skills: 60%
      - Preferred technical skills: 20%
      - Relevant experience & projects: 10%
      - Soft skills: 10%
    If any skill bucket has zero items, active weights are normalized to sum to 100%.
    """
    mandatory_items = [a for a in assessments if a.requirement_priority == "Mandatory"]
    preferred_items = [a for a in assessments if a.requirement_priority == "Preferred"]
    soft_items = [a for a in assessments if a.requirement_priority == "Soft Skill"]

    clamped_exp = max(0.0, min(1.0, float(experience_score_ratio)))

    # Determine active categories so missing buckets (e.g. no preferred skills) normalize cleanly
    active_weights = {}
    if mandatory_items:
        active_weights["mandatory"] = BASE_WEIGHTS["mandatory"]
    if preferred_items:
        active_weights["preferred"] = BASE_WEIGHTS["preferred"]
    active_weights["experience"] = BASE_WEIGHTS["experience"]
    if soft_items:
        active_weights["soft"] = BASE_WEIGHTS["soft"]

    total_active_weight = sum(active_weights.values()) or 1.0

    category_details: List[CategoryScoreDetail] = []
    total_score = 0.0

    # 1. Mandatory Technical Skills
    m_ratio, m_matched, m_partial, m_missing = _compute_bucket_attainment(mandatory_items)
    if "mandatory" in active_weights:
        norm_w = (active_weights["mandatory"] / total_active_weight) * 100.0
        contrib = m_ratio * norm_w
        total_score += contrib
        category_details.append(
            CategoryScoreDetail(
                category_name="Mandatory Technical Skills",
                base_weight_pct=BASE_WEIGHTS["mandatory"],
                normalized_weight_pct=round(norm_w, 2),
                total_items=len(mandatory_items),
                matched_items=m_matched,
                partial_items=m_partial,
                missing_items=m_missing,
                category_attainment_pct=round(m_ratio * 100.0, 1),
                weighted_contribution=round(contrib, 2),
            )
        )

    # 2. Preferred Technical Skills
    p_ratio, p_matched, p_partial, p_missing = _compute_bucket_attainment(preferred_items)
    if "preferred" in active_weights:
        norm_w = (active_weights["preferred"] / total_active_weight) * 100.0
        contrib = p_ratio * norm_w
        total_score += contrib
        category_details.append(
            CategoryScoreDetail(
                category_name="Preferred Technical Skills",
                base_weight_pct=BASE_WEIGHTS["preferred"],
                normalized_weight_pct=round(norm_w, 2),
                total_items=len(preferred_items),
                matched_items=p_matched,
                partial_items=p_partial,
                missing_items=p_missing,
                category_attainment_pct=round(p_ratio * 100.0, 1),
                weighted_contribution=round(contrib, 2),
            )
        )

    # 3. Relevant Experience & Projects
    exp_norm_w = (active_weights["experience"] / total_active_weight) * 100.0
    exp_contrib = clamped_exp * exp_norm_w
    total_score += exp_contrib
    category_details.append(
        CategoryScoreDetail(
            category_name="Relevant Experience & Projects",
            base_weight_pct=BASE_WEIGHTS["experience"],
            normalized_weight_pct=round(exp_norm_w, 2),
            total_items=1,
            matched_items=1 if clamped_exp >= 0.75 else 0,
            partial_items=1 if 0.25 <= clamped_exp < 0.75 else 0,
            missing_items=1 if clamped_exp < 0.25 else 0,
            category_attainment_pct=round(clamped_exp * 100.0, 1),
            weighted_contribution=round(exp_contrib, 2),
        )
    )

    # 4. Soft Skills
    s_ratio, s_matched, s_partial, s_missing = _compute_bucket_attainment(soft_items)
    if "soft" in active_weights:
        norm_w = (active_weights["soft"] / total_active_weight) * 100.0
        contrib = s_ratio * norm_w
        total_score += contrib
        category_details.append(
            CategoryScoreDetail(
                category_name="Soft Skills",
                base_weight_pct=BASE_WEIGHTS["soft"],
                normalized_weight_pct=round(norm_w, 2),
                total_items=len(soft_items),
                matched_items=s_matched,
                partial_items=s_partial,
                missing_items=s_missing,
                category_attainment_pct=round(s_ratio * 100.0, 1),
                weighted_contribution=round(contrib, 2),
            )
        )

    total_matched = m_matched + p_matched + s_matched
    total_partial = m_partial + p_partial + s_partial
    total_missing = m_missing + p_missing + s_missing
    rounded_score = round(min(100.0, max(0.0, total_score)), 1)

    formula_summary = (
        "Score = Sum(Category Attainment × Normalized Weight), where Matched = 1.0 credit, "
        "Partial = 0.5 credit, and Missing = 0.0 credit. Weights are normalized from "
        "60% Mandatory / 20% Preferred / 10% Experience & Projects / 10% Soft Skills."
    )

    breakdown = ScoreBreakdown(
        formula_summary=formula_summary,
        categories=category_details,
        total_score=rounded_score,
    )

    if rounded_score >= 75:
        band_note = "Strong alignment with core role expectations."
    elif rounded_score >= 50:
        band_note = "Moderate alignment with key foundational skills demonstrated alongside targeted gaps."
    else:
        band_note = "Early-stage alignment; focusing on the high-priority mandatory gaps below will raise readiness."

    summary_parts = [
        f"For {target_role}, your submitted resume achieved an estimated alignment score of {rounded_score}% "
        f"({total_matched} matched, {total_partial} partially matched, and {total_missing} missing requirements). "
        f"{band_note}"
    ]
    if experience_rationale:
        summary_parts.append(experience_rationale)

    return OverallAnalysis(
        alignment_score=rounded_score,
        matched_count=total_matched,
        partial_count=total_partial,
        missing_count=total_missing,
        score_breakdown=breakdown,
        score_disclaimer=SCORE_DISCLAIMER,
        summary=" ".join(summary_parts),
    )
