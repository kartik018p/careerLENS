"""
services/report_generator.py
Generates Pydantic-validated JSON and formatted ReportLab PDF reports
from CareerLensReport data.
"""

import io
import json
from typing import Any, Dict
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from models.schemas import CareerLensReport


def validate_report_payload(report_data: Dict[str, Any]) -> CareerLensReport:
    """Validate report dictionary against CareerLensReport schema before export."""
    return CareerLensReport.model_validate(report_data)


def generate_validated_json_bytes(report_data: Dict[str, Any]) -> bytes:
    """Return UTF-8 pretty-printed JSON bytes after strict Pydantic validation."""
    validated = validate_report_payload(report_data)
    serialized = json.dumps(validated.model_dump(), indent=2, ensure_ascii=False)
    return serialized.encode("utf-8")


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    """Safely escape text before rendering into a ReportLab Paragraph."""
    return Paragraph(escape(str(text or "")), style)


def generate_pdf_bytes(report_data: Dict[str, Any]) -> bytes:
    """Generate a structured, readable PDF analysis report using ReportLab."""
    report = validate_report_payload(report_data)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=f"CareerLens Report - {report.report_metadata.target_role}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CareerLensTitle",
        parent=styles["Heading1"],
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "CareerLensH2",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=14,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "CareerLensBody",
        parent=styles["BodyText"],
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#334155"),
        spaceAfter=6,
    )
    cell_style = ParagraphStyle(
        "CareerLensCell",
        parent=styles["BodyText"],
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor("#1E293B"),
    )
    muted_style = ParagraphStyle(
        "CareerLensMuted",
        parent=styles["BodyText"],
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#64748B"),
        spaceAfter=8,
    )

    story = []

    # Header
    story.append(_p("CareerLens — Resume Alignment & Skill Gap Report", title_style))
    meta = report.report_metadata
    candidate_line = (
        f"Candidate: {report.resume_profile.name} | " if report.resume_profile.name else ""
    )
    story.append(
        _p(
            f"{candidate_line}Target Role: {meta.target_role} | Report ID: {meta.report_id} | Generated: {meta.generated_at}",
            muted_style,
        )
    )

    # Overall Summary
    overall = report.overall_analysis
    story.append(_p("1. Overall Alignment Summary", h2_style))
    story.append(
        _p(
            f"<b>Estimated Alignment Score:</b> {overall.alignment_score}% "
            f"(Matched: {overall.matched_count}, Partial: {overall.partial_count}, Missing: {overall.missing_count})",
            body_style,
        )
    )
    story.append(_p(overall.summary, body_style))
    story.append(_p(f"<i>Note: {overall.score_disclaimer}</i>", muted_style))

    # Score Breakdown Table
    story.append(_p("2. Transparent Score Calculation", h2_style))
    score_rows = [["Component", "Normalized Weight", "M / P / X", "Attainment", "Points"]]
    for cat in overall.score_breakdown.categories:
        score_rows.append(
            [
                _p(cat.category_name, cell_style),
                _p(f"{cat.normalized_weight_pct}%", cell_style),
                _p(f"{cat.matched_items} / {cat.partial_items} / {cat.missing_items}", cell_style),
                _p(f"{cat.category_attainment_pct}%", cell_style),
                _p(f"{cat.weighted_contribution}", cell_style),
            ]
        )
    score_table = Table(score_rows, colWidths=[2.3 * inch, 1.2 * inch, 1.0 * inch, 0.9 * inch, 0.9 * inch])
    score_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(score_table)
    story.append(Spacer(1, 8))

    # Skill Analysis Table
    story.append(_p("3. Skill-by-Skill Evaluation", h2_style))
    all_skills = (
        report.skill_analysis.matched_skills
        + report.skill_analysis.partially_matched_skills
        + report.skill_analysis.missing_skills
    )
    skill_rows = [["Skill", "Priority", "Status", "Resume Evidence", "Explanation"]]
    for item in all_skills:
        skill_rows.append(
            [
                _p(f"<b>{escape(item.skill_name)}</b><br/>{escape(item.category)}", cell_style),
                _p(item.requirement_priority, cell_style),
                _p(item.match_status, cell_style),
                _p(item.resume_evidence, cell_style),
                _p(item.explanation, cell_style),
            ]
        )

    skill_table = Table(
        skill_rows,
        colWidths=[1.35 * inch, 0.85 * inch, 0.75 * inch, 1.9 * inch, 2.35 * inch],
        repeatRows=1,
    )
    skill_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(skill_table)
    story.append(Spacer(1, 10))

    # Personalized Learning Roadmap
    story.append(_p("4. Personalized Learning Roadmap", h2_style))
    if not report.learning_roadmap:
        story.append(_p("No skill gap roadmap items required.", body_style))
    else:
        for item in report.learning_roadmap:
            story.append(
                _p(
                    f"<b>{item.recommended_order}. {escape(item.skill)}</b> "
                    f"({escape(item.current_status)} · {escape(item.priority)} Priority · {escape(item.estimated_duration)})",
                    body_style,
                )
            )
            story.append(_p(f"Why it matters: {escape(item.why_it_matters)}", cell_style))
            for stage in item.learning_stages:
                topics_joined = "; ".join(stage.topics)
                story.append(
                    _p(
                        f"&nbsp;&nbsp;• <b>{escape(stage.stage_title)}:</b> {escape(topics_joined)}",
                        cell_style,
                    )
                )
            if item.practical_projects:
                story.append(
                    _p(
                        f"&nbsp;&nbsp;• <b>Mini-Project:</b> {escape('; '.join(item.practical_projects))}",
                        cell_style,
                    )
                )
            story.append(_p(f"&nbsp;&nbsp;• <b>Expected Outcome:</b> {escape(item.expected_outcome)}", cell_style))
            story.append(Spacer(1, 5))

    # Recommendations & Limitations
    if report.recommendations:
        story.append(_p("5. Actionable Recommendations", h2_style))
        for rec in report.recommendations:
            story.append(_p(f"• {escape(rec)}", body_style))

    if report.limitations:
        story.append(_p("6. Analysis Limitations", h2_style))
        for lim in report.limitations:
            story.append(_p(f"• {escape(lim)}", muted_style))

    doc.build(story)
    return buffer.getvalue()
