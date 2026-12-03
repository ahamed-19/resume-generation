"""Accessible PDF document export with wrapped paragraphs and page flow."""

from io import BytesIO
from xml.sax.saxutils import escape
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
)

from resume_templates import TEMPLATES
from app_utils.validation import sanitize_text


def _paragraph(value: Any, style: ParagraphStyle) -> Paragraph:
    text = escape(sanitize_text(value)).replace("\n", "<br/>")
    return Paragraph(text, style)


def build_resume_pdf(resume: dict[str, Any], template_name: str = "Modern") -> bytes:
    theme = TEMPLATES.get(template_name, TEMPLATES["Modern"])
    accent = colors.HexColor(theme["accent"])
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=letter, rightMargin=0.7 * inch, leftMargin=0.7 * inch,
        topMargin=0.62 * inch, bottomMargin=0.62 * inch, title="Resume",
        author=sanitize_text(resume.get("full_name", "")),
    )
    base = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "ResumeName", parent=base["Title"], fontName="Helvetica-Bold",
        fontSize=22, leading=27, textColor=accent, alignment=TA_CENTER, spaceAfter=5,
    )
    contact_style = ParagraphStyle(
        "ResumeContact", parent=base["Normal"], fontSize=9, leading=12,
        alignment=TA_CENTER, textColor=colors.HexColor("#475467"), spaceAfter=3,
    )
    heading_style = ParagraphStyle(
        "ResumeHeading", parent=base["Heading2"], fontSize=11, leading=14,
        textColor=accent, spaceBefore=13, spaceAfter=5, keepWithNext=True,
    )
    body_style = ParagraphStyle(
        "ResumeBody", parent=base["BodyText"], fontSize=9.5, leading=13,
        spaceAfter=4, wordWrap="CJK",
    )
    story = [_paragraph(resume.get("full_name") or "Your Name", name_style)]
    contact = " | ".join(
        sanitize_text(resume.get(field))
        for field in ("email", "phone", "location")
        if sanitize_text(resume.get(field))
    )
    if contact:
        story.append(_paragraph(contact, contact_style))
    urls = " | ".join(
        sanitize_text(resume.get(field))
        for field in ("linkedin", "github", "portfolio")
        if sanitize_text(resume.get(field))
    )
    if urls:
        story.append(_paragraph(urls, contact_style))
    sections = [
        ("Professional Summary", resume.get("professional_summary")),
        ("Career Objective", resume.get("career_objective")),
    ]
    for title, value in sections:
        if sanitize_text(value):
            story.extend([_paragraph(title, heading_style), _paragraph(value, body_style)])

    for title, key, fields in [
        ("Experience", "experiences", ("job_title", "company", "duration", "responsibilities", "achievements")),
        ("Projects", "projects", ("title", "description", "technologies", "url")),
        ("Education", "education", ("degree", "institution", "graduation_year", "grade")),
        ("Certifications", "certifications", ("name", "issuer", "date")),
    ]:
        records = resume.get(key, [])
        entries = []
        if isinstance(records, list):
            for record in records:
                if not isinstance(record, dict):
                    continue
                lines = [record.get(field) for field in fields if sanitize_text(record.get(field))]
                if lines:
                    entries.append(KeepTogether([_paragraph(value, body_style) for value in lines]))
        if entries:
            story.append(_paragraph(title, heading_style))
            story.extend(entries)

    skills = [
        f"{label}: {', '.join(str(item) for item in resume.get(key, []) if str(item).strip())}"
        for key, label in [
            ("programming_languages", "Languages"), ("frameworks", "Frameworks"),
            ("databases", "Databases"), ("tools", "Tools"), ("soft_skills", "Soft skills"),
        ]
        if resume.get(key)
    ]
    if skills:
        story.extend([_paragraph("Technical Skills", heading_style)])
        story.extend(_paragraph(skill, body_style) for skill in skills)
    document.build(story)
    return buffer.getvalue()


def build_text_pdf(title: str, content: str) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=letter, rightMargin=0.85 * inch, leftMargin=0.85 * inch,
        topMargin=0.8 * inch, bottomMargin=0.8 * inch, title=sanitize_text(title),
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "LetterTitle", parent=styles["Title"], textColor=colors.HexColor("#173b56"),
        fontSize=18, leading=22, spaceAfter=18,
    )
    body_style = ParagraphStyle(
        "LetterBody", parent=styles["BodyText"], fontSize=10.5, leading=16, spaceAfter=10,
    )
    paragraphs = [
        _paragraph(part, body_style)
        for part in sanitize_text(content, 50_000).split("\n\n")
        if part.strip()
    ]
    document.build([_paragraph(title, title_style), *paragraphs])
    return buffer.getvalue()
