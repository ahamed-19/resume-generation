"""Supabase configuration and user-scoped client creation."""

import logging
import os
from typing import Any
from urllib.parse import urlparse

import streamlit as st
from dotenv import load_dotenv
from streamlit.errors import StreamlitSecretNotFoundError
from supabase import Client, create_client


logger = logging.getLogger(__name__)


class SupabaseConfigurationError(RuntimeError):
    """Raised when Supabase configuration or a database operation is unavailable."""


class SupabaseOperationError(RuntimeError):
    """Raised when a Supabase operation fails without exposing provider payloads."""


def _log_provider_failure(operation: str, exc: Exception) -> None:
    """Log provider status metadata without credentials or submitted user data."""
    code = getattr(exc, "code", None)
    status = getattr(exc, "status", None) or getattr(exc, "status_code", None)
    logger.error(
        "Supabase request failed operation=%s error_type=%s provider_code=%s http_status=%s",
        operation,
        type(exc).__name__,
        str(code)[:80] if code else "unavailable",
        str(status)[:20] if status else "unavailable",
    )


def setting(name: str, default: str = "") -> str:
    """Read a Streamlit secret first, then the local process environment."""
    load_dotenv()
    try:
        value = st.secrets.get(name)
    except StreamlitSecretNotFoundError:
        value = None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return os.getenv(name, default).strip()


def create_supabase_client() -> Client:
    """Create a fresh public-key client; never share auth state between users."""
    project_url = setting("SUPABASE_URL")
    public_key = setting("SUPABASE_PUBLISHABLE_KEY") or setting("SUPABASE_ANON_KEY")
    if not project_url or not public_key:
        raise SupabaseConfigurationError(
            "Supabase is not configured. Set SUPABASE_URL and either "
            "SUPABASE_PUBLISHABLE_KEY or SUPABASE_ANON_KEY "
            "in your local .env file or Streamlit Community Cloud secrets."
        )
    parsed = urlparse(project_url)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        raise SupabaseConfigurationError("SUPABASE_URL must be a valid HTTP(S) URL.")
    try:
        return create_client(project_url, public_key)
    except Exception as exc:
        _log_provider_failure("initialize_client", exc)
        raise SupabaseConfigurationError(
            "Could not initialize Supabase. Check the project URL and public key."
        ) from exc


def authenticated_client(session: dict[str, Any]) -> tuple[Client, dict[str, Any]]:
    """Restore one user's auth session on a new, non-shared SDK client."""
    access_token = session.get("access_token")
    refresh_token = session.get("refresh_token")
    if not access_token or not refresh_token:
        raise SupabaseConfigurationError("Your session expired. Please sign in again.")
    client = create_supabase_client()
    try:
        response = client.auth.set_session(access_token, refresh_token)
        auth_session = getattr(response, "session", None)
        user_response = client.auth.get_user()
        user = getattr(user_response, "user", None)
        if not user or not getattr(user, "id", None):
            raise ValueError("No authenticated user was returned.")
        if not getattr(user, "email_confirmed_at", None):
            raise SupabaseOperationError(
                "Your email is not verified. Verify it before accessing AI Resume Studio."
            )
    except SupabaseOperationError:
        raise
    except Exception as exc:
        _log_provider_failure("restore_session", exc)
        raise SupabaseOperationError(
            "Your session could not be restored. Please sign in again."
        ) from exc
    if auth_session:
        session = serialize_session(auth_session, user)
    else:
        session = {
            **session,
            "user_id": str(user.id),
            "profile_id": str(user.id),
            "email": user.email or "",
        }
    return client, session


def serialize_session(auth_session: Any, user: Any = None) -> dict[str, Any]:
    """Keep only the short-lived tokens and identity needed to restore a session."""
    user = user or getattr(auth_session, "user", None)
    if not auth_session or not user:
        raise SupabaseOperationError("Supabase did not return an authenticated session.")
    user_metadata = getattr(user, "user_metadata", None) or {}
    user_id = str(user.id)
    return {
        "access_token": auth_session.access_token,
        "refresh_token": auth_session.refresh_token,
        "expires_at": getattr(auth_session, "expires_at", None),
        "user_id": user_id,
        "profile_id": user_id,
        "email": getattr(user, "email", "") or "",
        "full_name": str(user_metadata.get("full_name", ""))[:120],
    }


def require_success(operation: str, callback: Any) -> Any:
    """Run an SDK operation and surface a safe, action-specific error."""
    try:
        return callback()
    except SupabaseOperationError:
        raise
    except Exception as exc:
        _log_provider_failure(operation, exc)
        raise SupabaseOperationError(
            f"Could not {operation}. Check your connection and Supabase setup, then retry."
        ) from exc
