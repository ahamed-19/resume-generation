"""Input validation and text cleanup helpers."""

import re
from typing import Any
from urllib.parse import urlparse


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_URL_FIELDS = ("linkedin", "github", "portfolio")
_URL_LABELS = {"linkedin": "LinkedIn", "github": "GitHub", "portfolio": "Portfolio"}


def sanitize_text(value: Any, max_length: int = 20_000) -> str:
    """Return bounded plain text with unsafe control characters removed."""
    if value is None:
        return ""
    cleaned = _CONTROL_RE.sub("", str(value)).strip()
    return cleaned[:max_length]


def validate_email(email: str) -> bool:
    return bool(_EMAIL_RE.fullmatch(sanitize_text(email, 320)))


def validate_url(value: str) -> bool:
    value = sanitize_text(value, 2048)
    if not value:
        return True
    try:
        parsed = urlparse(value)
        return (
            parsed.scheme in {"http", "https"}
            and bool(parsed.netloc)
            and "." in parsed.netloc
            and not any(character.isspace() for character in value)
        )
    except ValueError:
        return False


def validate_resume(profile: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not sanitize_text(profile.get("full_name")):
        errors.append("Full name is required.")
    email = sanitize_text(profile.get("email"))
    if not email:
        errors.append("Email address is required.")
    elif not validate_email(email):
        errors.append("Enter a valid email address.")

    for field in _URL_FIELDS:
        value = sanitize_text(profile.get(field))
        if value and not validate_url(value):
            errors.append(f"Enter a valid http(s) URL for {_URL_LABELS[field]}.")

    if len(str(profile.get("professional_summary") or "")) > 5000:
        errors.append("Professional summary must be 5,000 characters or fewer.")
    for collection in ("education", "experiences", "projects", "certifications"):
        records = profile.get(collection, [])
        if not isinstance(records, list):
            errors.append(f"{collection.title()} must be a list of records.")
            continue
        if len(records) > 50:
            errors.append(f"At most 50 {collection} records are allowed.")
    return errors


def validate_cover_letter(details: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not sanitize_text(details.get("applicant_name")):
        errors.append("Applicant name is required.")
    if not validate_email(sanitize_text(details.get("email"))):
        errors.append("Enter a valid applicant email address.")
    if not sanitize_text(details.get("company_name")):
        errors.append("Company name is required.")
    if not sanitize_text(details.get("job_position")):
        errors.append("Job position is required.")
    return errors
