"""User-scoped profile persistence for the existing Supabase profile schema."""

from datetime import datetime, timezone
from typing import Any

from supabase import Client

from modules.database import SupabaseOperationError, require_success


PROFILE_METADATA_FIELDS = (
    "email",
    "location",
    "linkedin",
    "github",
    "portfolio",
    "target_role",
    "professional_summary",
    "career_objective",
    "programming_languages",
    "frameworks",
    "databases",
    "tools",
    "soft_skills",
    "certifications",
)
SKILL_CATEGORIES = {
    "programming_language": "programming_languages",
    "framework": "frameworks",
    "database": "databases",
    "tool": "tools",
    "soft_skill": "soft_skills",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _first_row(response: Any) -> dict[str, Any] | None:
    """Return one row from SDK responses, including an empty/None result."""
    data = getattr(response, "data", None)
    if isinstance(data, dict):
        return data
    if isinstance(data, list):
        return data[0] if data else None
    return None


def ensure_user_profile(
    client: Client,
    user_id: str,
    *,
    full_name: str = "",
    email: str = "",
) -> dict[str, Any]:
    """Load or create the single profile whose primary key is the Auth UUID."""
    response = require_success(
        "load account profile",
        lambda: client.table("profiles")
        .select("*")
        .eq("id", user_id)
        .limit(1)
        .execute(),
    )
    existing = _first_row(response)
    if existing:
        return _normalize_profile(existing)

    seed = {
        "id": user_id,
        "full_name": full_name.strip()[:120],
        "phone": "",
        "headline": "",
        "education": [],
        "skills": [],
        "experience": [],
        "projects": [],
        "profile_metadata": {"email": email.strip().lower()[:320]},
        "updated_at": _now_iso(),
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
        .limit(1)
        .execute(),
    )
    saved_profile = _first_row(response)
    if not saved_profile:
        raise SupabaseOperationError("Supabase did not return the account profile.")
    return _normalize_profile(saved_profile)


def _normalize_profile(profile: dict[str, Any]) -> dict[str, Any]:
    result = dict(profile)
    metadata = profile.get("profile_metadata")
    if isinstance(metadata, dict):
        result.update(
            {key: value for key, value in metadata.items() if key in PROFILE_METADATA_FIELDS}
        )
    result["profile_metadata"] = (
        {key: value for key, value in metadata.items() if key in PROFILE_METADATA_FIELDS}
        if isinstance(metadata, dict)
        else {}
    )
    result["experiences"] = profile.get("experience") or profile.get("experiences") or []
    result["education"] = profile.get("education") or []
    result["projects"] = profile.get("projects") or []
    result["skills"] = profile.get("skills") or []
    result["target_role"] = result.get("target_role") or profile.get("headline", "")

    for category_field in SKILL_CATEGORIES.values():
        result.setdefault(category_field, [])
    for skill in result["skills"]:
        if not isinstance(skill, dict):
            continue
        category = SKILL_CATEGORIES.get(str(skill.get("category", "")))
        name = skill.get("name")
        if category and isinstance(name, str) and name not in result[category]:
            result[category].append(name)
    result.setdefault("certifications", [])
    return result


def list_profiles(client: Client, user_id: str) -> list[dict[str, Any]]:
    response = require_success(
        "load account profile",
        lambda: client.table("profiles")
        .select("*")
        .eq("id", user_id)
        .limit(1)
        .execute(),
    )
    profile = _first_row(response)
    return [_normalize_profile(profile)] if profile else []


def get_profile(client: Client, user_id: str, profile_id: str) -> dict[str, Any] | None:
    if profile_id != user_id:
        return None
    response = require_success(
        "load profile",
        lambda: client.table("profiles")
        .select("*")
        .eq("id", user_id)
        .limit(1)
        .execute(),
    )
    profile = _first_row(response)
    return _normalize_profile(profile) if profile else None


def _skills_from_categories(profile: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"category": category, "name": name}
        for field, category in (
            ("programming_languages", "programming_language"),
            ("frameworks", "framework"),
            ("databases", "database"),
            ("tools", "tool"),
            ("soft_skills", "soft_skill"),
        )
        for name in profile.get(field, [])
        if isinstance(name, str) and name.strip()
    ]


def save_profile(
    client: Client,
    user_id: str,
    profile: dict[str, Any],
) -> str:
    """Upsert supported profile columns by Auth UUID and preserve extra fields in JSONB."""
    existing_metadata = profile.get("profile_metadata")
    metadata = (
        {
            key: value
            for key, value in existing_metadata.items()
            if isinstance(key, str)
        }
        if isinstance(existing_metadata, dict)
        else {}
    )
    metadata.update({
        key: profile[key]
        for key in PROFILE_METADATA_FIELDS
        if key in profile
    })
    skills = profile.get("skills")
    if not isinstance(skills, list):
        skills = _skills_from_categories(profile)
    payload = {
        "id": user_id,
        "full_name": str(profile.get("full_name", "")).strip()[:120],
        "phone": str(profile.get("phone", "")).strip()[:60],
        "headline": str(
            profile.get("headline") or profile.get("target_role") or ""
        ).strip()[:500],
        "education": profile.get("education") or [],
        "skills": skills,
        "experience": profile.get("experiences") or profile.get("experience") or [],
        "projects": profile.get("projects") or [],
        "profile_metadata": metadata,
        "updated_at": _now_iso(),
    }
    require_success(
        "save profile",
        lambda: client.table("profiles")
        .upsert(payload, on_conflict="id")
        .execute(),
    )
    saved_response = require_success(
        "verify saved profile name",
        lambda: client.table("profiles")
        .select("id,full_name")
        .eq("id", user_id)
        .limit(1)
        .execute(),
    )
    saved_profile = _first_row(saved_response)
    if not saved_profile or saved_profile.get("full_name") != payload["full_name"]:
        raise SupabaseOperationError(
            "Supabase did not save the profile name. Check that the profile RLS policy "
            "allows updates where profiles.id matches the authenticated user UUID."
        )
    return user_id


def delete_profile(client: Client, user_id: str, profile_id: str) -> None:
    if profile_id != user_id:
        raise SupabaseOperationError("The requested profile is not available.")
    require_success(
        "delete profile",
        lambda: client.table("profiles").delete().eq("id", user_id).execute(),
    )


def profile_to_resume(profile: dict[str, Any]) -> dict[str, Any]:
    """Normalize the stored profile row for resume generation without DB metadata."""
    profile = _normalize_profile(profile)
    result = {
        key: value
        for key, value in profile.items()
        if key not in {
            "id",
            "user_id",
            "created_at",
            "updated_at",
            "profile_metadata",
            "experience",
        }
    }
    result["experiences"] = [
        {
            key: value
            for key, value in record.items()
            if key not in {"id", "user_id", "profile_id", "created_at"}
        }
        for record in profile.get("experiences", profile.get("experience", []))
        if isinstance(record, dict)
    ]
    return result
