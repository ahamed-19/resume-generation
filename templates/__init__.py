"""Resume preview templates."""

from templates.minimalist import STYLE as MINIMALIST_STYLE
from templates.modern import STYLE as MODERN_STYLE
from templates.professional import STYLE as PROFESSIONAL_STYLE
from templates.common import render_resume_html

TEMPLATES = {
    "Modern": MODERN_STYLE,
    "Professional": PROFESSIONAL_STYLE,
    "Minimalist": MINIMALIST_STYLE,
}


def render_resume(resume: dict, template_name: str = "Modern") -> str:
    """Render a resume preview using the selected visual theme."""
    return render_resume_html(resume, TEMPLATES.get(template_name, MODERN_STYLE))
