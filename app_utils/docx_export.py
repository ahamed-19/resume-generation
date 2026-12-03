"""Word document export helpers."""

from io import BytesIO
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

from resume_templates import TEMPLATES
from app_utils.validation import sanitize_text


def _add_heading(document: Document, title: str, accent: str) -> None:
    heading = document.add_heading(sanitize_text(title), level=2)
    for run in heading.runs:
        run.font.color.rgb = RGBColor.from_string(accent.lstrip("#"))


def _add_text(document: Document, value: Any) -> None:
    text = sanitize_text(value)
    if text:
        paragraph = document.add_paragraph(text)
        paragraph.paragraph_format.space_after = Pt(5)


def build_resume_docx(resume: dict[str, Any], template_name: str = "Modern") -> bytes:
    theme = TEMPLATES.get(template_name, TEMPLATES["Modern"])
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    normal = document.styles["Normal"]
    normal.font.name = theme["font"]
    normal.font.size = Pt(10)

    title = document.add_heading(sanitize_text(resume.get("full_name") or "Your Name"), level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in title.runs:
        run.font.color.rgb = RGBColor.from_string(theme["accent"].lstrip("#"))
    contact = " | ".join(
        sanitize_text(resume.get(field))
        for field in ("email", "phone", "location", "linkedin", "github", "portfolio")
        if sanitize_text(resume.get(field))
    )
    if contact:
        paragraph = document.add_paragraph(contact)
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    for heading, key in [
        ("Professional Summary", "professional_summary"),
        ("Career Objective", "career_objective"),
    ]:
        if sanitize_text(resume.get(key)):
            _add_heading(document, heading, theme["accent"])
            _add_text(document, resume[key])

    for heading, key, fields in [
        ("Experience", "experiences", ("job_title", "company", "duration", "responsibilities", "achievements")),
        ("Projects", "projects", ("title", "description", "technologies", "url")),
        ("Education", "education", ("degree", "institution", "graduation_year", "grade")),
        ("Certifications", "certifications", ("name", "issuer", "date")),
    ]:
        records = resume.get(key, [])
        entries = []
        if isinstance(records, list):
            for record in records:
                if isinstance(record, dict):
                    entries.append([
                        sanitize_text(record.get(field)) for field in fields
                        if sanitize_text(record.get(field))
                    ])
        entries = [entry for entry in entries if entry]
        if entries:
            _add_heading(document, heading, theme["accent"])
            for entry in entries:
                for value in entry:
                    _add_text(document, value)

    skill_groups = [
        (label, resume.get(key, []))
        for key, label in [
            ("programming_languages", "Programming languages"),
            ("frameworks", "Frameworks"), ("databases", "Databases"),
            ("tools", "Development tools"), ("soft_skills", "Soft skills"),
        ]
        if resume.get(key)
    ]
    if skill_groups:
        _add_heading(document, "Technical Skills", theme["accent"])
        for label, values in skill_groups:
            _add_text(document, f"{label}: {', '.join(sanitize_text(v) for v in values)}")
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def build_text_docx(title: str, content: str) -> bytes:
    document = Document()
    document.add_heading(sanitize_text(title), level=0)
    for paragraph in sanitize_text(content, 50_000).split("\n\n"):
        if paragraph.strip():
            document.add_paragraph(paragraph.strip())
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
