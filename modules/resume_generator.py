"""Resume content generation and safe normalization."""

from typing import Any

from modules.ai_generator import GeminiGenerationError, generate_json
from modules.prompt_builder import (
    build_experience_prompt,
    build_project_prompt,
    build_resume_prompt,
    build_summary_prompt,
)


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise GeminiGenerationError(f"Gemini returned an invalid {field} value.")
    return value.strip()


def generate_resume_content(profile: dict[str, Any]) -> dict[str, Any]:
    result = generate_json(build_resume_prompt(profile))
    required_keys = {
        "professional_summary",
        "career_objective",
        "experience_descriptions",
        "project_descriptions",
    }
    if not required_keys.issubset(result):
        raise GeminiGenerationError("Gemini omitted required resume fields.")
    experiences = profile.get("experiences", [])
    projects = profile.get("projects", [])
    experience_descriptions = result.get("experience_descriptions", [])
    project_descriptions = result.get("project_descriptions", [])
    if not isinstance(experience_descriptions, list) or len(experience_descriptions) != len(experiences):
        raise GeminiGenerationError("Gemini returned an unexpected experience count.")
    if not isinstance(project_descriptions, list) or len(project_descriptions) != len(projects):
        raise GeminiGenerationError("Gemini returned an unexpected project count.")
    return {
        "professional_summary": _text(
            result.get("professional_summary", ""), "professional summary"
        ),
        "career_objective": _text(result.get("career_objective", ""), "career objective"),
        "experience_descriptions": [
            _text(value, "experience description") for value in experience_descriptions
        ],
        "project_descriptions": [
            _text(value, "project description") for value in project_descriptions
        ],
    }


def generate_professional_summary(profile: dict[str, Any]) -> str:
    result = generate_json(build_summary_prompt(profile))
    if "professional_summary" not in result:
        raise GeminiGenerationError("Gemini omitted the professional summary.")
    return _text(result.get("professional_summary", ""), "professional summary")


def improve_project_description(project: dict[str, Any], target_role: str = "") -> str:
    result = generate_json(build_project_prompt(project, target_role))
    if "description" not in result:
        raise GeminiGenerationError("Gemini omitted the project description.")
    return _text(result.get("description", ""), "project description")


def improve_experience_description(experience: dict[str, Any], target_role: str = "") -> str:
    result = generate_json(build_experience_prompt(experience, target_role))
    if "description" not in result:
        raise GeminiGenerationError("Gemini omitted the experience description.")
    return _text(result.get("description", ""), "experience description")
