"""User-scoped saved profile CRUD helpers."""

import uuid
from typing import Any

from supabase import Client

from modules.database import SupabaseOperationError, require_success


def ensure_user_profile(
    client: Client,
    user_id: str,
    *,
    full_name: str = "",
    email: str = "",
) -> dict[str, Any]:
    """Load or race-safely create the account profile with id equal to auth.uid()."""
    response = require_success(
        "load account profile",
        lambda: client.table("profiles")
        .select("*")
        .eq("id", user_id)
        .eq("user_id", user_id)
        .maybe_single()
        .execute(),
    )
    if response.data:
        return _normalize_profile(response.data)

    response = require_success(
        "load existing user profile",
        lambda: client.table("profiles")
        .select("*")
        .eq("user_id", user_id)
        .limit(1)
        .execute(),
    )
    existing_profiles = response.data or []
    if existing_profiles:
        return _normalize_profile(existing_profiles[0])

    seed = {
        "id": user_id,
        "user_id": user_id,
        "full_name": full_name.strip()[:120],
        "email": email.strip().lower()[:320],
        "profile_data": _empty_profile_data(),
    }
    require_success(
        "create account profile",
        lambda: client.table("profiles")
        .upsert(seed, on_conflict="id", ignore_duplicates=True)
        .execute(),
    )
    response = require_success(
        "load account profile",
        lambda: client.table("profiles")
        .select("*")
        .eq("id", user_id)
        .eq("user_id", user_id)
        .single()
        .execute(),
    )
    if not response.data:
        raise SupabaseOperationError("Supabase did not return the account profile.")
    return _normalize_profile(response.data)


def _empty_profile_data() -> dict[str, Any]:
    return {
        "phone": "",
        "location": "",
        "linkedin": "",
        "github": "",
        "portfolio": "",
        "professional_summary": "",
        "career_objective": "",
        "target_role": "",
        "programming_languages": [],
        "frameworks": [],
        "databases": [],
        "tools": [],
        "soft_skills": [],
        "education": [],
        "experiences": [],
        "projects": [],
        "certifications": [],
    }


def _normalize_profile(profile: dict[str, Any]) -> dict[str, Any]:
    result = dict(profile)
    profile_data = profile.get("profile_data")
    if isinstance(profile_data, dict):
        result.update(profile_data)
    return result


def list_profiles(client: Client, user_id: str) -> list[dict[str, Any]]:
    response = require_success(
        "load profiles",
        lambda: client.table("profiles")
        .select("*")
        .eq("user_id", user_id)
        .order("updated_at", desc=True)
        .execute(),
    )
    return [_normalize_profile(profile) for profile in response.data or []]


def get_profile(client: Client, user_id: str, profile_id: str) -> dict[str, Any] | None:
    response = require_success(
        "load profile",
        lambda: client.table("profiles")
        .select("*")
        .eq("id", profile_id)
        .eq("user_id", user_id)
        .maybe_single()
        .execute(),
    )
    profile = response.data
    if not profile:
        return None
    return _normalize_profile(profile)


def save_profile(
    client: Client,
    user_id: str,
    profile: dict[str, Any],
) -> str:
    """Save profile fields under the authenticated owner, retaining JSON profile data."""
    profile_id = profile.get("id") or str(uuid.uuid4())
    profile_data = _empty_profile_data()
    profile_data.update(
        {
            key: value
            for key, value in profile.items()
            if key in profile_data and key not in {"full_name", "email"}
        }
    )
    payload = {
        "id": profile_id,
        "user_id": user_id,
        "full_name": str(profile.get("full_name", "")).strip()[:120],
        "email": str(profile.get("email", "")).strip().lower()[:320],
        "profile_data": profile_data,
    }
    response = require_success(
        "save profile",
        lambda: client.table("profiles")
        .upsert(payload, on_conflict="id")
        .execute(),
    )
    if response.data:
        result = response.data[0] if isinstance(response.data, list) else response.data
        profile_id = result.get("id", profile_id)
    if not isinstance(profile_id, str) or not profile_id:
        raise SupabaseOperationError(
            "Supabase did not confirm the profile save. Apply the database schema and retry."
        )
    return profile_id


def delete_profile(client: Client, user_id: str, profile_id: str) -> None:
    require_success(
        "delete profile",
        lambda: client.table("profiles")
        .delete()
        .eq("id", profile_id)
        .eq("user_id", user_id)
        .execute(),
    )


def profile_to_resume(profile: dict[str, Any]) -> dict[str, Any]:
    """Normalize database records to the existing AI/export profile contract."""
    result = {
        key: value
        for key, value in profile.items()
        if key not in {"id", "user_id", "created_at", "updated_at", "profile_data"}
    }
    for field in ("education", "experiences", "projects", "certifications"):
        result[field] = [
            {key: value for key, value in record.items() if key not in {"id", "user_id", "profile_id", "created_at"}}
            for record in profile.get(field, [])
        ]
    return result
