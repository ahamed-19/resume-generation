"""Gemini API client and strict structured-response parsing."""

import json
import os
import re
from typing import Any

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types


class GeminiConfigurationError(RuntimeError):
    """Raised when Gemini cannot be configured."""


class GeminiGenerationError(RuntimeError):
    """Raised when Gemini fails or returns invalid structured content."""


def _client() -> tuple[genai.Client, str]:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise GeminiConfigurationError(
            "Gemini is not configured. Add GEMINI_API_KEY to your local .env file "
            "or environment, then restart the app."
        )
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    if not model:
        raise GeminiConfigurationError("GEMINI_MODEL cannot be empty.")
    try:
        return (
            genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=30_000),
            ),
            model,
        )
    except (TypeError, ValueError) as exc:
        raise GeminiConfigurationError(
            "Gemini could not be configured. Check the API key and network settings."
        ) from exc


def generate_json(prompt: str) -> dict[str, Any]:
    """Generate and parse one JSON object, reporting errors without leaking secrets."""
    client, model = _client()
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.3,
            ),
        )
    except (genai_errors.APIError, httpx.RequestError, TimeoutError, ConnectionError) as exc:
        raise GeminiGenerationError(
            "Gemini could not generate a response. Check your connection, API quota, "
            "and model configuration, then try again."
        ) from exc

    text = getattr(response, "text", None)
    if not isinstance(text, str) or not text.strip():
        raise GeminiGenerationError("Gemini returned an empty response.")

    cleaned = text.strip()
    cleaned = re.sub(r"\A```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```\Z", "", cleaned)
    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise GeminiGenerationError(
            "Gemini returned content that was not valid JSON. Please retry."
        ) from exc
    if not isinstance(result, dict):
        raise GeminiGenerationError("Gemini response must be a JSON object.")
    return result
