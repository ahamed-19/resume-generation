"""Supabase Authentication helpers; passwords are sent only to Supabase Auth."""

from typing import Any
from urllib.parse import urlsplit

from supabase import Client

from modules.database import SupabaseOperationError, require_success, serialize_session
from app_utils.validation import validate_email


def _validated_email(email: str) -> str:
    email = email.strip().lower()
    if len(email) > 320 or not validate_email(email):
        raise ValueError("Enter a valid email address.")
    return email


def _session_from_response(response: Any) -> dict[str, Any] | None:
    auth_session = getattr(response, "session", None)
    user = getattr(response, "user", None)
    if not auth_session or not user:
        return None
    return serialize_session(auth_session, user)


def register(client: Client, email: str, password: str) -> dict[str, Any] | None:
    email = _validated_email(email)
    if not 10 <= len(password) <= 1024:
        raise ValueError("Use a password between 10 and 1,024 characters.")
    response = require_success(
        "create your account",
        lambda: client.auth.sign_up({"email": email, "password": password}),
    )
    return _session_from_response(response)


def login(client: Client, email: str, password: str) -> dict[str, Any]:
    email = _validated_email(email)
    if not password or len(password) > 1024:
        raise ValueError("Enter a valid password.")
    response = require_success(
        "sign in",
        lambda: client.auth.sign_in_with_password(
            {"email": email, "password": password}
        ),
    )
    session = _session_from_response(response)
    if not session:
        raise SupabaseOperationError(
            "Sign-in did not return a session. Confirm your email and try again."
        )
    return session


def request_password_reset(client: Client, email: str, redirect_url: str) -> None:
    email = _validated_email(email)
    parsed_redirect = urlsplit(redirect_url)
    if not (
        parsed_redirect.scheme == "https" and parsed_redirect.netloc
        or parsed_redirect.scheme == "http"
        and parsed_redirect.hostname in {"localhost", "127.0.0.1"}
    ):
        raise ValueError("Password reset redirect URL is not configured.")
    require_success(
        "send a password reset email",
        lambda: client.auth.reset_password_for_email(
            email,
            {"redirect_to": redirect_url},
        ),
    )


def verify_password_reset(client: Client, token_hash: str) -> dict[str, Any]:
    response = require_success(
        "verify the password reset link",
        lambda: client.auth.verify_otp(
            {"token_hash": token_hash, "type": "recovery"}
        ),
    )
    session = _session_from_response(response)
    if not session:
        raise SupabaseOperationError(
            "The password reset link is invalid or expired. Request a new one."
        )
    return session


def update_password(client: Client, password: str) -> None:
    if not 10 <= len(password) <= 1024:
        raise ValueError("Use a password between 10 and 1,024 characters.")
    require_success(
        "update your password",
        lambda: client.auth.update_user({"password": password}),
    )


def logout(client: Client) -> None:
    require_success("sign out", client.auth.sign_out)
