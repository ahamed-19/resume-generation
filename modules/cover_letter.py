"""Cover letter generation service."""

from modules.ai_generator import GeminiGenerationError, generate_json
from modules.prompt_builder import build_cover_letter_prompt


def generate_cover_letter(details: dict[str, object]) -> str:
    result = generate_json(build_cover_letter_prompt(details))
    if "cover_letter" not in result:
        raise GeminiGenerationError("Gemini omitted the cover letter.")
    letter = result.get("cover_letter")
    if not isinstance(letter, str) or not letter.strip():
        raise GeminiGenerationError("Gemini returned an empty or invalid cover letter.")
    return letter.strip()
