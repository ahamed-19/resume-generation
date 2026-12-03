"""Supabase Authentication helpers; passwords are sent only to Supabase Auth."""

from typing import Any
from urllib.parse import urlsplit

from supabase import Client

from modules.database import (
    SupabaseOperationError,
    _log_provider_failure,
    require_success,
    serialize_session,
)
from app_utils.validation import sanitize_text, validate_email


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


def _auth_operation(operation: str, callback: Any) -> Any:
    try:
        return callback()
    except Exception as exc:
        _log_provider_failure(operation, exc)
        message = str(exc).lower()
        if any(
            value in message
            for value in ("already registered", "user already exists", "email_exists")
        ):
            raise SupabaseOperationError(
                "An account with this email already exists. Sign in or reset its password."
            ) from exc
        if any(
            value in message
            for value in (
                "email not confirmed",
                "email_not_confirmed",
                "user is not confirmed",
            )
        ):
            raise SupabaseOperationError(
                "Please verify your email before signing in. Resend the confirmation email below if needed."
            ) from exc
        if any(
            value in message
            for value in ("invalid login credentials", "invalid_credentials")
        ):
            raise SupabaseOperationError("The email or password is incorrect.") from exc
        raise SupabaseOperationError(
            f"Could not {operation}. Check your details and try again."
        ) from exc


def _email_is_verified(user: Any) -> bool:
    return bool(getattr(user, "email_confirmed_at", None))


def register(
    client: Client,
    full_name: str,
    email: str,
    password: str,
    redirect_url: str,
) -> None:
    full_name = sanitize_text(full_name, 120)
    if not full_name or len(full_name) > 120:
        raise ValueError("Enter your full name (up to 120 characters).")
    email = _validated_email(email)
    if not 10 <= len(password) <= 1024:
        raise ValueError("Use a password between 10 and 1,024 characters.")
    parsed_redirect = urlsplit(redirect_url)
    if not (
        parsed_redirect.scheme == "https" and parsed_redirect.netloc
        or parsed_redirect.scheme == "http"
        and parsed_redirect.hostname in {"localhost", "127.0.0.1"}
    ):
        raise ValueError("Email confirmation redirect URL is not configured.")
    response = _auth_operation(
        "create your account",
        lambda: client.auth.sign_up(
            {
                "email": email,
                "password": password,
                "options": {
                    "data": {"full_name": full_name},
                    "email_redirect_to": redirect_url,
                },
            }
        ),
    )
    user = getattr(response, "user", None)
    if getattr(response, "session", None) or _email_is_verified(user):
        raise SupabaseOperationError(
            "The account was created, but email confirmation is disabled in Supabase. "
            "Enable email confirmations before allowing sign-in."
        )


def resend_confirmation(client: Client, email: str, redirect_url: str) -> None:
    email = _validated_email(email)
    parsed_redirect = urlsplit(redirect_url)
    if not (
        parsed_redirect.scheme == "https" and parsed_redirect.netloc
        or parsed_redirect.scheme == "http"
        and parsed_redirect.hostname in {"localhost", "127.0.0.1"}
    ):
        raise ValueError("Email confirmation redirect URL is not configured.")
    _auth_operation(
        "resend the confirmation email",
        lambda: client.auth.resend(
            {
                "type": "signup",
                "email": email,
                "options": {"email_redirect_to": redirect_url},
            }
        ),
    )


def verify_email_confirmation(client: Client, token_hash: str) -> None:
    if not token_hash or len(token_hash) > 2048:
        raise ValueError("The email confirmation link is invalid or expired.")
    response = _auth_operation(
        "verify your email confirmation link",
        lambda: client.auth.verify_otp(
            {"token_hash": token_hash, "type": "signup"}
        ),
    )
    if not getattr(response, "user", None) or not _email_is_verified(response.user):
        raise SupabaseOperationError(
            "Email confirmation could not be verified. Request a new confirmation email."
        )


def login(client: Client, email: str, password: str) -> dict[str, Any]:
    email = _validated_email(email)
    if not password or len(password) > 1024:
        raise ValueError("Enter a valid password.")
    response = _auth_operation(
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
    if not _email_is_verified(getattr(response, "user", None)):
        raise SupabaseOperationError(
            "Please verify your email before signing in. Resend the confirmation email below if needed."
        )
    session["profile_id"] = session["user_id"]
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
    _auth_operation(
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
