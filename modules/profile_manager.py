"""RLS-protected profile CRUD helpers."""

from typing import Any

from supabase import Client

from modules.database import SupabaseOperationError, require_success


PROFILE_SKILL_FIELDS = {
    "programming_languages": "programming_language",
    "frameworks": "framework",
    "databases": "database",
    "tools": "tool",
    "soft_skills": "soft_skill",
}
PROFILE_TABLES = {
    "education": "education",
    "experiences": "experience",
    "projects": "projects",
    "certifications": "certifications",
}


def list_profiles(client: Client, user_id: str) -> list[dict[str, Any]]:
    response = require_success(
        "load profiles",
        lambda: client.table("profiles")
        .select("*")
        .eq("user_id", user_id)
        .order("updated_at", desc=True)
        .execute(),
    )
    return response.data or []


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
    for collection, table in PROFILE_TABLES.items():
        records = require_success(
            "load profile details",
            lambda table=table: client.table(table)
            .select("*")
            .eq("profile_id", profile_id)
            .eq("user_id", user_id)
            .order("created_at")
            .execute(),
        ).data or []
        profile[collection] = records
    skill_rows = require_success(
        "load profile skills",
        lambda: client.table("skills")
        .select("category,name")
        .eq("profile_id", profile_id)
        .eq("user_id", user_id)
        .order("created_at")
        .execute(),
    ).data or []
    for field in PROFILE_SKILL_FIELDS:
        profile[field] = []
    category_fields = {value: key for key, value in PROFILE_SKILL_FIELDS.items()}
    for skill in skill_rows:
        field = category_fields.get(skill.get("category"))
        if field:
            profile[field].append(skill["name"])
    return profile


def save_profile(
    client: Client,
    user_id: str,
    profile: dict[str, Any],
) -> str:
    """Atomically save a profile bundle through the RLS-enforced database RPC."""
    payload = {key: value for key, value in profile.items() if not key.startswith("_")}
    payload.pop("user_id", None)
    response = require_success(
        "save profile",
        lambda: client.rpc("save_profile_bundle", {"p_profile": payload}).execute(),
    )
    profile_id = response.data
    if isinstance(profile_id, list) and profile_id:
        profile_id = profile_id[0]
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
        if key not in {"id", "user_id", "created_at", "updated_at"}
    }
    for field in PROFILE_TABLES:
        result[field] = [
            {key: value for key, value in record.items() if key not in {"id", "user_id", "profile_id", "created_at"}}
            for record in profile.get(field, [])
        ]
    return result
