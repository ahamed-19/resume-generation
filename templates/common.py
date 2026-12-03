"""Shared, escaped HTML renderer for resume previews."""

from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def _value(value: Any) -> str:
    return escape(str(value or "")).replace("\n", "<br>")


def _safe_link(value: Any) -> str:
    text = str(value or "")
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    safe = escape(text, quote=True)
    return f'<a href="{safe}" rel="noreferrer">{escape(text)}</a>'


def _items(records: Any, fields: tuple[tuple[str, str], ...]) -> str:
    if not isinstance(records, list):
        return ""
    cards = []
    for record in records:
        if not isinstance(record, dict):
            continue
        details = [
            f"<div><strong>{escape(label)}:</strong> {_value(record.get(key, ''))}</div>"
            for key, label in fields
            if record.get(key)
        ]
        if details:
            cards.append(f"<article>{''.join(details)}</article>")
    return "".join(cards)


def render_resume_html(resume: dict[str, Any], style: dict[str, str]) -> str:
    name = _value(resume.get("full_name", "Your Name"))
    contact = " · ".join(
        escape(str(resume.get(field, "")))
        for field in ("email", "phone", "location")
        if resume.get(field)
    )
    links = " · ".join(
        link for field in ("linkedin", "github", "portfolio")
        if (link := _safe_link(resume.get(field)))
    )
    skills = [
        escape(str(skill))
        for key in ("programming_languages", "frameworks", "databases", "tools", "soft_skills")
        for skill in resume.get(key, [])
        if str(skill).strip()
    ]

    sections = [
        ("Professional Summary", _value(resume.get("professional_summary", ""))),
        ("Career Objective", _value(resume.get("career_objective", ""))),
        ("Experience", _items(resume.get("experiences"), (
            ("job_title", "Role"), ("company", "Company"), ("duration", "Duration"),
            ("responsibilities", "Responsibilities"), ("achievements", "Achievements"),
        ))),
        ("Projects", _items(resume.get("projects"), (
            ("title", "Project"), ("description", "Description"),
            ("technologies", "Technologies"), ("url", "Project URL"),
        ))),
        ("Education", _items(resume.get("education"), (
            ("degree", "Degree"), ("institution", "Institution"),
            ("graduation_year", "Graduation"), ("grade", "Grade"),
        ))),
        ("Technical Skills", f"<p>{' · '.join(skills)}</p>" if skills else ""),
        ("Certifications", _items(resume.get("certifications"), (
            ("name", "Certification"), ("issuer", "Issuer"), ("date", "Date"),
        ))),
    ]
    body = "".join(
        f"<section><h2>{escape(title)}</h2>{content}</section>"
        for title, content in sections
        if content
    )
    stylesheet = (
        Path(__file__).resolve().parents[1] / "assets" / "style.css"
    ).read_text(encoding="utf-8")
    accent = escape(style["accent"], quote=True)
    font = escape(style["font"], quote=True)
    return f"""<style>{stylesheet}</style>
<main class="resume-preview" style="--accent: {accent}; --resume-font: {font}">
<header><h1>{name}</h1><div class="contact">{contact}</div>
<div class="links">{links}</div></header>{body}</main>"""
