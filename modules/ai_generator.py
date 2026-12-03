"""Gemini API client and strict structured-response parsing."""

import json
import os
import re
from typing import Any

import httpx
import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from streamlit.errors import StreamlitSecretNotFoundError


class GeminiConfigurationError(RuntimeError):
    """Raised when Gemini cannot be configured."""


class GeminiGenerationError(RuntimeError):
    """Raised when Gemini fails or returns invalid structured content."""


def _streamlit_secret(name: str) -> str:
    """Return a configured Streamlit secret, or an empty string when secrets are absent."""
    try:
        value = st.secrets.get(name)
    except StreamlitSecretNotFoundError:
        return ""
    return value.strip() if isinstance(value, str) else ""


def _configuration() -> tuple[str, str, dict[str, bool]]:
    load_dotenv()
    secret_api_key = _streamlit_secret("GEMINI_API_KEY")
    environment_api_key = os.getenv("GEMINI_API_KEY", "").strip()
    api_key = secret_api_key or environment_api_key
    model = (
        _streamlit_secret("GEMINI_MODEL")
        or os.getenv("GEMINI_MODEL", "")
        or "gemini-2.5-flash"
    ).strip()
    status = {
        "streamlit_secret_exists": bool(secret_api_key),
        "environment_variable_exists": bool(environment_api_key),
        "resolved_api_key_available": bool(api_key),
    }
    return api_key, model, status


def get_configuration_status() -> dict[str, bool]:
    """Return safe key-availability flags without exposing configuration values."""
    _, _, status = _configuration()
    return status


def _client() -> tuple[genai.Client, str]:
    api_key, model, _ = _configuration()
    if not api_key:
        raise GeminiConfigurationError(
            "Gemini is not configured. Set GEMINI_API_KEY in your local .env file or "
            "environment, or add it to Streamlit Community Cloud secrets."
        )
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
