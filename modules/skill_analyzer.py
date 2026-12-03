"""Job-description analysis with explicit separation of actual and suggested skills."""

from typing import Any

from modules.ai_generator import GeminiGenerationError, generate_json
from modules.prompt_builder import build_job_analysis_prompt


def _string_list(result: dict[str, Any], key: str) -> list[str]:
    values = result.get(key, [])
    if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
        raise GeminiGenerationError(f"Gemini returned an invalid {key} list.")
    return list(dict.fromkeys(value.strip() for value in values if value.strip()))


def analyze_job_description(
    job_description: str,
    user_skills: list[str],
    user_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = generate_json(
        build_job_analysis_prompt(job_description, user_skills, user_context)
    )
    expected_lists = (
        "required_skills",
        "transferable_skills",
        "recommended_skills",
        "project_ideas",
        "skill_matches",
    )
    if any(key not in result for key in expected_lists) or "analysis" not in result:
        raise GeminiGenerationError("Gemini omitted required job-analysis fields.")
    required = _string_list(result, "required_skills")
    transferable = _string_list(result, "transferable_skills")
    recommended = _string_list(result, "recommended_skills")
    project_ideas = _string_list(result, "project_ideas")
    actual_skills = {skill.casefold() for skill in user_skills if skill.strip()}
    recommended = [
        skill for skill in recommended if skill.casefold() not in actual_skills
    ]
    raw_matches = result.get("skill_matches", [])
    if not isinstance(raw_matches, list):
        raise GeminiGenerationError("Gemini returned an invalid skill_matches list.")
    required_lookup = {skill.casefold(): skill for skill in required}
    user_lookup = {skill.casefold(): skill for skill in user_skills if skill.strip()}
    matches: list[dict[str, str]] = []
    matched_requirements: set[str] = set()
    for candidate in raw_matches:
        if not isinstance(candidate, dict):
            raise GeminiGenerationError("Gemini returned an invalid skill match.")
        requirement = candidate.get("required_skill")
        user_skill = candidate.get("user_skill")
        if not isinstance(requirement, str) or not isinstance(user_skill, str):
            raise GeminiGenerationError("Gemini returned an invalid skill match.")
        canonical_requirement = required_lookup.get(requirement.casefold())
        canonical_user_skill = user_lookup.get(user_skill.casefold())
        if canonical_requirement and canonical_user_skill:
            if canonical_requirement.casefold() not in matched_requirements:
                matches.append({
                    "required_skill": canonical_requirement,
                    "user_skill": canonical_user_skill,
                })
                matched_requirements.add(canonical_requirement.casefold())
    matching = [match["required_skill"] for match in matches]
    missing = [
        skill for skill in required if skill.casefold() not in matched_requirements
    ]
    score = round(100 * len(matching) / len(required)) if required else None
    analysis = result.get("analysis", "")
    if not isinstance(analysis, str):
        raise GeminiGenerationError("Gemini returned an invalid analysis.")

    return {
        "required_skills": required,
        "matching_skills": matching,
        "skill_matches": matches,
        "missing_skills": missing,
        "transferable_skills": transferable,
        "recommended_skills": recommended,
        "project_ideas": project_ideas,
        "analysis": analysis.strip(),
        "compatibility_score": score,
        "score_note": (
            "This is an estimate based on listed skill matches, not a guaranteed ATS "
            "score or hiring outcome."
        ),
    }
