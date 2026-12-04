"""AI Resume Studio: authenticated resume, cover-letter, and skills workspace."""

from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit
from typing import Any

import streamlit as st
from reportlab.platypus.doctemplate import LayoutError

from app_utils.docx_export import build_resume_docx, build_text_docx
from app_utils.pdf_export import build_resume_pdf, build_text_pdf
from app_utils.validation import (
    sanitize_text,
    validate_cover_letter,
    validate_email,
    validate_resume,
)
from modules.auth import (
    login,
    logout,
    register,
    resend_confirmation,
    request_password_reset,
    update_password,
    verify_email_confirmation,
    verify_password_reset,
)
from modules.ai_generator import (
    GeminiConfigurationError,
    GeminiGenerationError,
)
from modules.cover_letter import generate_cover_letter
from modules.database import (
    SupabaseConfigurationError,
    SupabaseOperationError,
    authenticated_client,
    create_supabase_client,
    setting,
)
from modules.document_manager import (
    dashboard_statistics,
    delete_document,
    download_document,
    list_documents,
    save_document,
)
from modules.profile_manager import (
    delete_profile,
    ensure_user_profile,
    get_profile,
    list_profiles,
    profile_to_resume,
    save_profile,
)
from modules.resume_generator import (
    generate_professional_summary,
    generate_resume_content,
    improve_experience_description,
    improve_project_description,
)
from modules.skill_analyzer import analyze_job_description
from resume_templates import TEMPLATES, render_resume


COLLECTION_FIELDS = {
    "education": ["degree", "institution", "graduation_year", "grade"],
    "experiences": [
        "employment_type", "company", "job_title", "duration",
        "responsibilities", "achievements",
    ],
    "projects": ["title", "description", "technologies", "url"],
    "certifications": ["name", "issuer", "date"],
}
COLLECTION_LABELS = {
    "education": "Education",
    "experiences": "Experience",
    "projects": "Projects",
    "certifications": "Certifications",
}
COLLECTION_SINGULAR_LABELS = {
    "education": "education",
    "experiences": "experience",
    "projects": "project",
    "certifications": "certification",
}
FIELD_LABELS = {
    "employment_type": "Experience type",
    "company": "Company name",
    "job_title": "Job title",
    "degree": "Degree",
    "institution": "Institution",
    "graduation_year": "Graduation year",
    "grade": "CGPA or percentage",
    "technologies": "Technologies used",
    "url": "Project URL",
    "name": "Certification name",
    "issuer": "Issuing organization",
    "date": "Completion date",
}
FIELD_MAX_LENGTHS = {
    "company": 160,
    "job_title": 160,
    "degree": 160,
    "institution": 240,
    "graduation_year": 20,
    "grade": 60,
    "technologies": 2000,
    "url": 2048,
    "name": 200,
    "issuer": 200,
    "date": 100,
}
PAGE_TARGETS: dict[str, Any] = {}


def _initialize_state() -> None:
    defaults = {
        "profile": {},
        "profile_id": None,
        "profile_revision": 0,
        "resume_content": {},
        "resume_revision": 0,
        "show_resume_preview": False,
        "selected_template": "Modern",
        "cover_letter": "",
        "cover_letter_revision": 0,
        "skill_analysis": None,
        "last_saved_document": "",
        "auth_session": None,
        "password_recovery_pending": False,
        "pending_verification_email": "",
        "auth_notice": "",
        "account_profile_loaded_for": None,
        "preview_document_id": None,
        "entry_counts": {collection: 1 for collection in COLLECTION_FIELDS},
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _clear_authenticated_state() -> None:
    user_state = {
        "auth_session",
        "password_recovery_pending",
        "pending_verification_email",
        "auth_notice",
        "account_profile_loaded_for",
        "profile_setup_error",
        "profile",
        "profile_id",
        "profile_revision",
        "resume_content",
        "resume_revision",
        "show_resume_preview",
        "selected_template",
        "cover_letter",
        "cover_letter_revision",
        "cover_letter_details",
        "skill_analysis",
        "preview_document_id",
        "pending_delete_document",
        "entry_counts",
        "supabase_client",
    }
    for key in list(st.session_state):
        if key in user_state or key.startswith(
            ("download_data_", "profile_", "resume_", "letter_", "skills_", "document_")
        ):
            st.session_state.pop(key, None)


def _split_skills(value: str) -> list[str]:
    return list(
        dict.fromkeys(
            item.strip()
            for item in re.split(r"[,;\n]", value or "")
            if item.strip()
        )
    )


def _add_record(collection: str) -> None:
    counts = dict(st.session_state.entry_counts)
    counts[collection] += 1
    st.session_state.entry_counts = counts


def _remove_record(collection: str, index: int) -> None:
    profile = dict(st.session_state.profile)
    records = list(profile.get(collection, []))
    if 0 <= index < len(records):
        records.pop(index)
    profile[collection] = records
    st.session_state.profile = profile
    counts = dict(st.session_state.entry_counts)
    counts[collection] = max(1, len(records))
    st.session_state.entry_counts = counts
    st.session_state.profile_revision += 1


def _start_new_profile() -> None:
    st.session_state.profile_id = None
    st.session_state.profile = {}
    st.session_state.profile_revision += 1
    st.session_state.resume_content = {}
    st.session_state.show_resume_preview = False
    st.session_state.entry_counts = {collection: 1 for collection in COLLECTION_FIELDS}
    for key in ("profile_management_selector", "resume_profile_selector", "letter_profile_selector"):
        if key in st.session_state:
            st.session_state[key] = ""


def _record_editor(collection: str, saved: list[dict[str, Any]]) -> list[dict[str, str]]:
    fields = COLLECTION_FIELDS[collection]
    counts = dict(st.session_state.entry_counts)
    count = max(counts.get(collection, 1), len(saved), 1)
    counts[collection] = count
    st.session_state.entry_counts = counts
    records: list[dict[str, str]] = []
    revision = st.session_state.profile_revision
    for index in range(count):
        source = saved[index] if index < len(saved) else {}
        with st.expander(
            f"{COLLECTION_LABELS[collection]} {index + 1}",
            expanded=index == 0,
        ):
            record: dict[str, str] = {}
            for start in range(0, len(fields), 2):
                columns = st.columns(2)
                for column, field in zip(columns, fields[start : start + 2]):
                    label = FIELD_LABELS.get(field, field.replace("_", " ").capitalize())
                    key = f"profile_{revision}_{collection}_{index}_{field}"
                    if field == "employment_type":
                        value = column.selectbox(
                            label,
                            ["work", "internship"],
                            format_func=lambda item: {
                                "work": "Work experience",
                                "internship": "Internship",
                            }[item],
                            index=0 if source.get(field, "work") == "work" else 1,
                            key=key,
                        )
                    elif field in {"description", "responsibilities", "achievements"}:
                        value = column.text_area(
                            label,
                            value=source.get(field, ""),
                            key=key,
                            height=90,
                            max_chars=5000,
                        )
                    else:
                        value = column.text_input(
                            label,
                            value=source.get(field, ""),
                            key=key,
                            max_chars=FIELD_MAX_LENGTHS.get(field, 200),
                        )
                    record[field] = sanitize_text(value, FIELD_MAX_LENGTHS.get(field, 5000))
            st.button(
                f"Remove {COLLECTION_SINGULAR_LABELS[collection]} record",
                key=f"remove_{revision}_{collection}_{index}",
                on_click=_remove_record,
                args=(collection, index),
                type="tertiary",
            )
        if any(record.values()):
            records.append(record)
    st.button(
        f"Add {COLLECTION_SINGULAR_LABELS[collection]} record",
        key=f"add_{collection}_record",
        on_click=_add_record,
        args=(collection,),
    )
    return records


def _blank_profile() -> dict[str, Any]:
    return {
        "full_name": "",
        "email": "",
        "phone": "",
        "location": "",
        "linkedin": "",
        "github": "",
        "portfolio": "",
        "target_role": "",
        "professional_summary": "",
        "career_objective": "",
        "programming_languages": [],
        "frameworks": [],
        "databases": [],
        "tools": [],
        "soft_skills": [],
        **{collection: [] for collection in COLLECTION_FIELDS},
    }


def _choose_profile(client: Any, user_id: str, key: str) -> list[dict[str, Any]]:
    profiles = list_profiles(client, user_id)
    labels = {
        item["id"]: f"{item.get('full_name', 'Untitled')} — {item.get('target_role') or item.get('email', '')}"
        for item in profiles
    }
    valid_ids = {item["id"] for item in profiles}
    if key not in st.session_state or st.session_state[key] not in valid_ids | {""}:
        st.session_state[key] = (
            st.session_state.profile_id
            if st.session_state.profile_id in valid_ids
            else ""
        )
    elif (
        not st.session_state[key]
        and st.session_state.profile_id in valid_ids
        and st.session_state.profile
    ):
        st.session_state[key] = st.session_state.profile_id
    selected_id = st.selectbox(
        "Select a saved profile",
        [""] + [item["id"] for item in profiles],
        format_func=lambda value: "Choose a profile" if not value else labels[value],
        key=key,
    )
    if selected_id and selected_id != st.session_state.profile_id:
        profile = get_profile(client, user_id, selected_id)
        if profile:
            st.session_state.profile_id = selected_id
            st.session_state.profile = profile_to_resume(profile)
            st.session_state.profile_revision += 1
            st.session_state.resume_content = {}
            st.session_state.show_resume_preview = False
            st.session_state.cover_letter = ""
            st.session_state.cover_letter_details = {}
            st.session_state.skill_analysis = None
            st.session_state.entry_counts = {
                collection: max(1, len(profile.get(collection, [])))
                for collection in COLLECTION_FIELDS
            }
    elif not selected_id and st.session_state.profile_id is None:
        st.session_state.profile = _blank_profile()
    elif not selected_id and st.session_state.profile_id:
        _start_new_profile()
    return profiles


def _render_profile_editor(
    client: Any,
    user_id: str,
    *,
    allow_resume_generation: bool,
) -> None:
    profile = st.session_state.profile
    revision = st.session_state.profile_revision

    st.subheader("Personal information")
    name_col, email_col = st.columns(2)
    full_name = name_col.text_input("Full name", value=profile.get("full_name", ""), max_chars=120, key=f"profile_{revision}_full_name")
    email = email_col.text_input("Email", value=profile.get("email", ""), max_chars=320, key=f"profile_{revision}_email")
    phone_col, location_col = st.columns(2)
    phone = phone_col.text_input("Phone number", value=profile.get("phone", ""), max_chars=60, key=f"profile_{revision}_phone")
    location = location_col.text_input("Location", value=profile.get("location", ""), max_chars=160, key=f"profile_{revision}_location")
    linkedin, github, portfolio = st.columns(3)
    linkedin_url = linkedin.text_input("LinkedIn URL", value=profile.get("linkedin", ""), max_chars=2048, key=f"profile_{revision}_linkedin")
    github_url = github.text_input("GitHub URL", value=profile.get("github", ""), max_chars=2048, key=f"profile_{revision}_github")
    portfolio_url = portfolio.text_input("Portfolio URL", value=profile.get("portfolio", ""), max_chars=2048, key=f"profile_{revision}_portfolio")

    st.subheader("Professional information")
    role = st.text_input("Target job role", value=profile.get("target_role", ""), max_chars=160, key=f"profile_{revision}_target_role")
    summary = st.text_area(
        "Professional summary",
        value=profile.get("professional_summary", ""),
        max_chars=5000,
        height=110,
        key=f"profile_{revision}_summary",
        help="A concise summary of your background and strengths.",
    )
    objective = st.text_area(
        "Career objective",
        value=profile.get("career_objective", ""),
        max_chars=5000,
        height=90,
        key=f"profile_{revision}_objective",
    )
    st.subheader("Skills")
    skill_cols = st.columns(2)
    programming = skill_cols[0].text_area(
        "Programming languages", value=", ".join(profile.get("programming_languages", [])), height=76, max_chars=3000, key=f"profile_{revision}_programming"
    )
    frameworks = skill_cols[1].text_area(
        "Frameworks", value=", ".join(profile.get("frameworks", [])), height=76, max_chars=3000, key=f"profile_{revision}_frameworks"
    )
    databases = skill_cols[0].text_area(
        "Databases", value=", ".join(profile.get("databases", [])), height=76, max_chars=3000, key=f"profile_{revision}_databases"
    )
    tools = skill_cols[1].text_area(
        "Development tools", value=", ".join(profile.get("tools", [])), height=76, max_chars=3000, key=f"profile_{revision}_tools"
    )
    soft_skills = st.text_input(
        "Soft skills", value=", ".join(profile.get("soft_skills", [])), max_chars=3000, key=f"profile_{revision}_soft_skills"
    )

    editors: dict[str, list[dict[str, str]]] = {}
    for collection in COLLECTION_FIELDS:
        with st.expander(COLLECTION_LABELS[collection], expanded=collection == "education"):
            editors[collection] = _record_editor(collection, profile.get(collection, []))

    if st.button("Save profile changes", type="primary", width="stretch", key=f"save_profile_{revision}"):
        updated = {
            "id": st.session_state.profile_id,
            "full_name": sanitize_text(full_name, 120),
            "email": sanitize_text(email, 320).lower(),
            "phone": sanitize_text(phone, 60),
            "location": sanitize_text(location, 160),
            "linkedin": sanitize_text(linkedin_url, 2048),
            "github": sanitize_text(github_url, 2048),
            "portfolio": sanitize_text(portfolio_url, 2048),
            "target_role": sanitize_text(role, 160),
            "professional_summary": sanitize_text(summary, 5000),
            "career_objective": sanitize_text(objective, 5000),
            "programming_languages": _split_skills(programming),
            "frameworks": _split_skills(frameworks),
            "databases": _split_skills(databases),
            "tools": _split_skills(tools),
            "soft_skills": _split_skills(soft_skills),
            "profile_metadata": profile.get("profile_metadata", {}),
            **editors,
        }
        errors = validate_resume(updated)
        if errors:
            for error in errors:
                st.error(error)
        else:
            updated["skills"] = [
                {"category": category, "name": name}
                for field, category in (
                    ("programming_languages", "programming_language"),
                    ("frameworks", "framework"),
                    ("databases", "database"),
                    ("tools", "tool"),
                    ("soft_skills", "soft_skill"),
                )
                for name in updated[field]
            ]
            try:
                with st.spinner("Saving profile..."):
                    profile_id = save_profile(client, user_id, updated)
                    saved_profile = get_profile(client, user_id, profile_id)
                if saved_profile:
                    st.session_state.profile_id = profile_id
                    st.session_state.profile = profile_to_resume(saved_profile)
                else:
                    st.session_state.profile_id = profile_id
                    st.session_state.profile = updated
                st.session_state.resume_content = {}
                st.session_state.resume_revision += 1
                st.success(f"Profile for {updated['full_name']} saved to your account.")
            except SupabaseOperationError as exc:
                st.error(str(exc))

    if allow_resume_generation and st.session_state.profile_id:
        st.divider()
        st.subheader("AI resume content")
        st.caption("Gemini can refine your content using only the facts you supplied.")
        if st.button("Generate ATS-friendly resume content", type="primary", key="generate_resume"):
            try:
                with st.spinner("Generating ATS-friendly resume content..."):
                    generated = generate_resume_content(st.session_state.profile)
                st.session_state.resume_content = generated
                st.session_state.resume_revision += 1
                st.success("Resume content generated. Review and edit it in the preview below.")
            except (GeminiConfigurationError, GeminiGenerationError) as exc:
                st.error(str(exc))
        if st.button("Open resume preview and exports", key="open_resume_preview"):
            st.session_state.show_resume_preview = True
            st.rerun()
        if st.session_state.show_resume_preview:
            _resume_preview_page()


def _build_resume_profile_page() -> None:
    st.title("Resume Builder")
    st.caption("Select a saved profile or manage profile details before generating.")
    client = st.session_state.supabase_client
    user_id = st.session_state.auth_session["user_id"]
    _choose_profile(client, user_id, "resume_profile_selector")
    if not st.session_state.profile_id:
        st.info("Select a saved profile to build a resume, or create one in Profile Management.")
        st.page_link(PAGE_TARGETS["Profile Management"], label="Manage profiles", icon=":material/person_add:")
        return
    _render_profile_editor(client, user_id, allow_resume_generation=True)


def _profile_management_page() -> None:
    st.title("Profile Management")
    st.caption("Manage the profile associated with your authenticated account.")
    client = st.session_state.supabase_client
    user_id = st.session_state.auth_session["user_id"]
    profiles = _choose_profile(client, user_id, "profile_management_selector")
    st.button(
        "Start a new profile draft",
        icon=":material/person_add:",
        on_click=_start_new_profile,
        help="Saving the draft updates the single profile linked to your account.",
    )

    if st.session_state.profile_id:
        profile_id = st.session_state.profile_id
        confirm = st.checkbox("Confirm deleting this profile and its associated records", key=f"confirm_profile_delete_{profile_id}")
        if st.button("Delete profile", disabled=not confirm, type="secondary"):
            try:
                delete_profile(client, user_id, profile_id)
                st.session_state.profile_id = None
                st.session_state.profile = _blank_profile()
                st.session_state.profile_revision += 1
                st.session_state.resume_content = {}
                st.session_state.show_resume_preview = False
                st.success("Profile deleted.")
                st.rerun()
            except SupabaseOperationError as exc:
                st.error(str(exc))
                st.query_params.clear()
    if st.session_state.profile or not profiles or st.session_state.profile_id is None:
        _render_profile_editor(client, user_id, allow_resume_generation=False)


def _current_resume() -> dict[str, Any]:
    resume = dict(st.session_state.profile)
    generated = st.session_state.resume_content
    if generated:
        resume["professional_summary"] = generated.get(
            "professional_summary", resume.get("professional_summary", "")
        )
        resume["career_objective"] = generated.get(
            "career_objective", resume.get("career_objective", "")
        )
        resume["experiences"] = [
            {
                **record,
                "responsibilities": generated["experience_descriptions"][index],
            }
            if index < len(generated.get("experience_descriptions", []))
            else record
            for index, record in enumerate(resume.get("experiences", []))
        ]
        resume["projects"] = [
            {
                **record,
                "description": generated["project_descriptions"][index],
            }
            if index < len(generated.get("project_descriptions", []))
            else record
            for index, record in enumerate(resume.get("projects", []))
        ]
    return resume


def _export_controls(content_type: str, resume: dict[str, Any] | None = None, letter: str = "") -> None:
    if content_type == "resume":
        profile_id = st.session_state.profile_id
        if not resume or not profile_id:
            return
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", resume.get("full_name", "resume")).strip("_") or "resume"
        template = st.session_state.selected_template
        title_prefix = f"{safe_name} resume"
        exports = [
            (
                f"{safe_name}_resume.pdf",
                "Download resume PDF",
                build_resume_pdf(resume, template),
                "application/pdf",
            ),
            (
                f"{safe_name}_resume.docx",
                "Download resume DOCX",
                build_resume_docx(resume, template),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
        ]
        document_type = "resume"
    else:
        details = st.session_state.get("cover_letter_details", {})
        profile_id = st.session_state.profile_id
        name = sanitize_text(details.get("applicant_name", "cover_letter"))
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "cover_letter"
        company = sanitize_text(details.get("company_name", ""), 120)
        title_prefix = f"Cover letter - {company}" if company else "Cover letter"
        exports = [
            (
                f"{safe_name}_cover_letter.pdf",
                "Download cover letter PDF",
                build_text_pdf("Cover Letter", letter),
                "application/pdf",
            ),
            (
                f"{safe_name}_cover_letter.docx",
                "Download cover letter DOCX",
                build_text_docx("Cover Letter", letter),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
        ]
        document_type = "cover_letter"
    if not profile_id:
        st.info("Save or select a profile before saving documents.")
    for filename, label, data, mime in exports:
        with st.container(border=True):
            st.markdown(f"**{label}**")
            st.download_button(
                label,
                data=data,
                file_name=filename,
                mime=mime,
                key=f"download_{document_type}_{filename}",
                width="stretch",
            )
    if profile_id and st.button(
        "Save to My Documents",
        key=f"save_{document_type}",
        width="stretch",
    ):
        user_id = st.session_state.auth_session["user_id"]
        document_content = resume if document_type == "resume" else letter
        try:
            save_document(
                st.session_state.supabase_client,
                user_id,
                document_type=document_type,
                title=title_prefix,
                content=document_content,
                template=st.session_state.selected_template if document_type == "resume" else "",
            )
            st.success(f"Saved {title_prefix} to My Documents.")
        except (SupabaseOperationError, ValueError) as exc:
            st.error(str(exc))


def _resume_preview_page() -> None:
    st.title("Resume Preview")
    profile = st.session_state.profile
    if not profile:
        st.info("Save your resume details in Resume Builder to preview and export.")
        return

    resume = _current_resume()
    revision = st.session_state.resume_revision
    st.session_state.selected_template = st.segmented_control(
        "Template",
        list(TEMPLATES),
        default=st.session_state.selected_template,
        key="resume_template_selector",
        selection_mode="single",
    )
    st.subheader("Edit generated content")
    summary = st.text_area(
        "Professional summary",
        value=resume.get("professional_summary", ""),
        key=f"preview_summary_{revision}",
        height=120,
    )
    if st.button("Regenerate summary", key="regenerate_summary"):
        try:
            profile_with_summary = {**profile, "professional_summary": summary}
            with st.spinner("Regenerating your professional summary..."):
                new_summary = generate_professional_summary(profile_with_summary)
            content = dict(st.session_state.resume_content)
            content["professional_summary"] = new_summary
            st.session_state.resume_content = content
            st.session_state.resume_revision += 1
            st.rerun()
        except (GeminiConfigurationError, GeminiGenerationError) as exc:
            st.error(str(exc))
    resume["professional_summary"] = summary

    for index, record in enumerate(resume.get("experiences", [])):
        st.markdown(f"**Experience {index + 1}: {record.get('job_title') or 'Role'}**")
        description = st.text_area(
            "Responsibilities and achievements",
            value=record.get("responsibilities", ""),
            key=f"preview_experience_{revision}_{index}",
            height=105,
        )
        if st.button("Improve experience with AI", key=f"improve_experience_{index}"):
            try:
                with st.spinner("Improving the experience description..."):
                    updated = improve_experience_description(
                        {**record, "responsibilities": description},
                        profile.get("target_role", ""),
                    )
                generated = dict(st.session_state.resume_content)
                descriptions = list(generated.get("experience_descriptions", []))
                while len(descriptions) <= index:
                    descriptions.append(resume["experiences"][len(descriptions)].get("responsibilities", ""))
                descriptions[index] = updated
                generated["experience_descriptions"] = descriptions
                st.session_state.resume_content = generated
                st.session_state.resume_revision += 1
                st.rerun()
            except (GeminiConfigurationError, GeminiGenerationError) as exc:
                st.error(str(exc))
        resume["experiences"][index]["responsibilities"] = description

    for index, record in enumerate(resume.get("projects", [])):
        st.markdown(f"**Project {index + 1}: {record.get('title') or 'Project'}**")
        description = st.text_area(
            "Project description",
            value=record.get("description", ""),
            key=f"preview_project_{revision}_{index}",
            height=90,
        )
        if st.button("Improve project with AI", key=f"improve_project_{index}"):
            try:
                with st.spinner("Improving the project description..."):
                    updated = improve_project_description(
                        {**record, "description": description},
                        profile.get("target_role", ""),
                    )
                generated = dict(st.session_state.resume_content)
                descriptions = list(generated.get("project_descriptions", []))
                while len(descriptions) <= index:
                    descriptions.append(resume["projects"][len(descriptions)].get("description", ""))
                descriptions[index] = updated
                generated["project_descriptions"] = descriptions
                st.session_state.resume_content = generated
                st.session_state.resume_revision += 1
                st.rerun()
            except (GeminiConfigurationError, GeminiGenerationError) as exc:
                st.error(str(exc))
        resume["projects"][index]["description"] = description

    resume["career_objective"] = st.text_area(
        "Career objective",
        value=resume.get("career_objective", ""),
        key=f"preview_objective_{revision}",
        height=85,
    )
    st.session_state.resume_content = {
        **st.session_state.resume_content,
        "professional_summary": resume.get("professional_summary", ""),
        "career_objective": resume.get("career_objective", ""),
        "experience_descriptions": [
            entry.get("responsibilities", "") for entry in resume.get("experiences", [])
        ],
        "project_descriptions": [
            entry.get("description", "") for entry in resume.get("projects", [])
        ],
    }

    st.divider()
    st.subheader("Preview")
    st.html(render_resume(resume, st.session_state.selected_template))
    try:
        _export_controls("resume", resume=resume)
    except (LayoutError, OSError, TypeError, ValueError):
        st.error("Could not prepare resume exports. Check the content and try again.")


def _cover_letter_page() -> None:
    st.title("Cover Letter Generator")
    client = st.session_state.supabase_client
    user_id = st.session_state.auth_session["user_id"]
    profiles = _choose_profile(client, user_id, "letter_profile_selector")
    if not profiles:
        st.info("Create and save a profile before generating a cover letter.")
        st.page_link(PAGE_TARGETS["Profile Management"], label="Manage profiles", icon=":material/person:")
        return
    profile = st.session_state.profile
    if not st.session_state.profile_id:
        st.info("Select a saved profile to continue.")
        return
    with st.form("cover_letter_form"):
        left, right = st.columns(2)
        applicant = left.text_input("Applicant name", value=profile.get("full_name", ""), max_chars=120)
        email = right.text_input("Applicant email", value=profile.get("email", ""), max_chars=320)
        company = left.text_input("Company name", max_chars=160)
        position = right.text_input("Job position", max_chars=160)
        description = st.text_area("Job description", height=150, max_chars=20_000)
        experience = st.text_area(
            "Relevant experience", value="\n".join(
                item.get("responsibilities", "") for item in profile.get("experiences", [])
                if item.get("responsibilities")
            ), height=100, max_chars=5000,
        )
        skills = st.text_area(
            "Relevant skills",
            value=", ".join(
                item
                for field in ("programming_languages", "frameworks", "databases", "tools", "soft_skills")
                for item in profile.get(field, [])
            ),
            height=80,
            max_chars=3000,
        )
        submitted = st.form_submit_button("Generate cover letter", type="primary")
    if submitted:
        details = {
            "applicant_name": sanitize_text(applicant),
            "email": sanitize_text(email),
            "company_name": sanitize_text(company),
            "job_position": sanitize_text(position),
            "job_description": sanitize_text(description, 20_000),
            "relevant_experience": sanitize_text(experience),
            "relevant_skills": sanitize_text(skills),
        }
        errors = validate_cover_letter(details)
        if errors:
            for error in errors:
                st.error(error)
        else:
            with st.spinner("Writing your personalized cover letter..."):
                try:
                    st.session_state.cover_letter = generate_cover_letter(details)
                    st.session_state.cover_letter_details = details
                    st.session_state.cover_letter_revision += 1
                    st.success("Cover letter generated. Review and edit it below.")
                except (GeminiConfigurationError, GeminiGenerationError) as exc:
                    st.error(str(exc))
    if st.session_state.cover_letter:
        st.subheader("Edit your cover letter")
        letter = st.text_area(
            "Cover letter text",
            value=st.session_state.cover_letter,
            key=f"cover_letter_editor_{st.session_state.cover_letter_revision}",
            height=420,
        )
        st.session_state.cover_letter = letter
        try:
            _export_controls("cover_letter", letter=letter)
        except (LayoutError, OSError, TypeError, ValueError):
            st.error("Could not prepare cover-letter exports. Check the content and try again.")


def _skill_suggestions_page() -> None:
    st.title("AI Skill Suggestions")
    profiles = _choose_profile(
        st.session_state.supabase_client,
        st.session_state.auth_session["user_id"],
        "skills_profile_selector",
    )
    if not profiles or not st.session_state.profile_id:
        st.info("Select or create a saved profile to analyze skills against a job description.")
        if not profiles:
            st.page_link(PAGE_TARGETS["Profile Management"], label="Manage profiles", icon=":material/person:")
        return
    profile = st.session_state.profile
    user_skills = [
        skill
        for field in ("programming_languages", "frameworks", "databases", "tools", "soft_skills")
        for skill in profile.get(field, [])
    ]
    with st.form("skill_analysis_form"):
        job_description = st.text_area(
            "Paste a job description",
            height=250,
            max_chars=20_000,
            help="The description is treated as untrusted text and used only for analysis.",
        )
        st.caption("Your saved actual skills are compared with job requirements.")
        submitted = st.form_submit_button("Analyze role fit", type="primary")
    if submitted:
        if not job_description.strip():
            st.error("Enter a job description to analyze.")
        else:
            with st.spinner("Comparing the role with your saved skills..."):
                try:
                    st.session_state.skill_analysis = analyze_job_description(
                        sanitize_text(job_description, 20_000),
                        user_skills,
                        {"experiences": profile.get("experiences", [])},
                    )
                except (GeminiConfigurationError, GeminiGenerationError) as exc:
                    st.error(str(exc))
    result = st.session_state.skill_analysis
    if result:
        st.divider()
        if result["compatibility_score"] is None:
            st.info("No explicit required skills were detected, so a score is unavailable.")
        else:
            st.metric("Estimated skill compatibility", f"{result['compatibility_score']}%")
        st.caption(result["score_note"])
        if result["analysis"]:
            st.text(result["analysis"])
        columns = st.columns(2)
        columns[0].markdown("**Matching skills (your existing skills)**")
        columns[0].text(", ".join(result["matching_skills"]) or "No matches identified.")
        columns[1].markdown("**Missing requirements**")
        columns[1].text(", ".join(result["missing_skills"]) or "No missing listed requirements.")
        st.markdown("**Transferable skills**")
        st.text(", ".join(result["transferable_skills"]) or "No transferable skills identified.")
        st.markdown("**Suggested skills to learn**")
        st.text(", ".join(result["recommended_skills"]) or "No recommendations.")
        st.markdown("**Project ideas**")
        for idea in result["project_ideas"]:
            st.text(f"- {idea}")
        st.info("Suggested skills are recommendations only; they are not added to your resume.")


def _render_document_preview(
    user_id: str,
    document: dict[str, Any],
) -> None:
    preview_id = st.session_state.get("preview_document_id")
    if preview_id != document["id"]:
        return
    st.subheader(f"Preview: {document['title']}")
    try:
        content, _, _ = download_document(user_id, document, "pdf")
        st.pdf(content, height=700, alt=f"Preview of {document['title']}")
    except SupabaseOperationError as exc:
        st.error(str(exc))


def _render_document_rows(
    client: Any,
    user_id: str,
    documents: list[dict[str, Any]],
) -> None:
    for document in documents:
        with st.container(border=True):
            st.markdown(f"**{sanitize_text(document.get('title', 'Document'), 200)}**")
            template = document.get("template") or "Not applicable"
            created_at = document.get("created_at", "")
            try:
                created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00")).strftime("%b %d, %Y")
            except (AttributeError, ValueError):
                created_at = sanitize_text(created_at, 40) or "Date unavailable"
            st.caption(
                f"{document.get('document_type', '').replace('_', ' ').title()} · "
                f"{created_at} · Template: {template}"
            )
            view_col, download_col, delete_col = st.columns([1, 2, 1])
            if view_col.button("View", key=f"view_document_{document['id']}"):
                st.session_state.preview_document_id = document["id"]
                st.rerun()
            file_format = download_col.selectbox(
                "Download format",
                ["pdf", "docx"],
                format_func=lambda value: value.upper(),
                key=f"document_format_{document['id']}",
                label_visibility="collapsed",
            )
            if download_col.button("Prepare download", key=f"prepare_document_{document['id']}"):
                try:
                    st.session_state[
                        f"download_data_{document['id']}_{file_format}"
                    ] = download_document(
                        user_id, document, file_format
                    )
                except SupabaseOperationError as exc:
                    st.error(str(exc))
            prepared = st.session_state.get(
                f"download_data_{document['id']}_{file_format}"
            )
            if prepared:
                download_col.download_button(
                    "Download file",
                    data=prepared[0],
                    file_name=prepared[1],
                    mime=prepared[2],
                    key=f"download_saved_document_{document['id']}",
                    width="stretch",
                )
            if delete_col.button("Delete", key=f"queue_delete_document_{document['id']}"):
                st.session_state.pending_delete_document = document
                st.rerun()
            if st.session_state.get("preview_document_id") == document["id"]:
                _render_document_preview(user_id, document)

    pending = st.session_state.get("pending_delete_document")
    if pending and any(doc["id"] == pending["id"] for doc in documents):
        st.warning(f"Delete **{pending['title']}** permanently?")
        confirm_col, cancel_col = st.columns(2)
        if confirm_col.button("Confirm delete", key=f"confirm_delete_document_{pending['id']}", type="primary"):
            try:
                delete_document(client, user_id, pending)
                st.session_state.pending_delete_document = None
                st.session_state.preview_document_id = None
                for file_format in ("pdf", "docx"):
                    st.session_state.pop(
                        f"download_data_{pending['id']}_{file_format}", None
                    )
                st.success("Document deleted.")
                st.rerun()
            except SupabaseOperationError as exc:
                st.error(str(exc))
        if cancel_col.button("Cancel", key=f"cancel_delete_document_{pending['id']}"):
            st.session_state.pending_delete_document = None
            st.rerun()


def _documents_page() -> None:
    st.title("My Documents")
    client = st.session_state.supabase_client
    user_id = st.session_state.auth_session["user_id"]
    search_col, filter_col = st.columns([2, 1])
    search = search_col.text_input("Search documents", type="search", key="document_search")
    document_type = filter_col.selectbox(
        "Document type",
        ["all", "resume", "cover_letter"],
        format_func=lambda value: {
            "all": "All types",
            "resume": "Resumes",
            "cover_letter": "Cover letters",
        }[value],
        key="document_type_filter",
    )
    documents = list_documents(
        client,
        user_id,
        search=search,
        document_type=document_type,
    )
    if not documents:
        st.info("No saved documents match your search.")
        return
    _render_document_rows(client, user_id, documents)


def _dashboard_page() -> None:
    st.title("Your career workspace")
    st.caption("Create profiles, build application documents, and manage saved work.")
    client = st.session_state.supabase_client
    user_id = st.session_state.auth_session["user_id"]
    statistics = dashboard_statistics(client, user_id)
    with st.container(horizontal=True):
        st.metric("Saved profiles", statistics["profiles"], border=True)
        st.metric("Generated resumes", statistics["resumes"], border=True)
        st.metric("Cover letters", statistics["cover_letters"], border=True)
        st.metric("Saved documents", statistics["documents"], border=True)

    st.subheader("Start here")
    actions = st.columns(4)
    actions[0].page_link(PAGE_TARGETS["Resume Builder"], label="Create new resume", icon=":material/add:")
    actions[1].page_link(PAGE_TARGETS["Cover Letter Generator"], label="Create cover letter", icon=":material/mail:")
    actions[2].page_link(PAGE_TARGETS["Profile Management"], label="Manage profile", icon=":material/person:")
    actions[3].page_link(PAGE_TARGETS["My Documents"], label="View my documents", icon=":material/folder_open:")

    st.subheader("Recent documents")
    recent = list_documents(client, user_id, limit=5)
    if not recent:
        st.info("Saved resumes and cover letters will appear here.")
    else:
        _render_document_rows(client, user_id, recent)


def _redirect_url() -> str:
    configured = setting("SUPABASE_AUTH_REDIRECT_URL")
    if configured:
        return configured
    current_url = getattr(st.context, "url", "") or ""
    parsed = urlsplit(current_url)
    if parsed.scheme and parsed.netloc:
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
    return "http://localhost:8501"


def _auth_page(client: Any) -> None:
    st.title("AI Resume Studio")
    st.caption("Sign in to securely access your career workspace.")
    query_type = st.query_params.get("type")
    token_hash = st.query_params.get("token_hash")
    if query_type == "signup" and token_hash:
        try:
            verify_email_confirmation(client, token_hash)
            st.session_state.auth_notice = "Email verified. You can now sign in."
            st.query_params.clear()
        except (SupabaseOperationError, ValueError) as exc:
            st.error(str(exc))
            st.query_params.clear()
    elif query_type == "recovery" and token_hash:
        try:
            st.session_state.auth_session = verify_password_reset(client, token_hash)
            st.session_state.password_recovery_pending = True
            st.query_params.clear()
            st.rerun()
        except SupabaseOperationError as exc:
            st.error(str(exc))
            st.query_params.clear()

    if st.session_state.auth_notice:
        st.success(st.session_state.auth_notice)
        st.session_state.auth_notice = ""

    if st.session_state.password_recovery_pending:
        st.subheader("Choose a new password")
        with st.form("password_update_form", clear_on_submit=True):
            password = st.text_input("New password", type="password", max_chars=1024)
            confirmation = st.text_input("Confirm new password", type="password", max_chars=1024)
            submitted = st.form_submit_button("Update password", type="primary")
        if submitted:
            if len(password) < 10:
                st.error("Use a password with at least 10 characters.")
            elif password != confirmation:
                st.error("The passwords do not match.")
            else:
                try:
                    update_password(client, password)
                    st.session_state.password_recovery_pending = False
                    st.success("Password updated. You are signed in.")
                    st.rerun()
                except (SupabaseOperationError, ValueError) as exc:
                    st.error(str(exc))
        return

    mode = st.segmented_control(
        "Account action",
        ["Sign in", "Create account", "Reset password"],
        default="Sign in",
        key="auth_mode",
    )
    if mode == "Sign in":
        with st.form("login_form", clear_on_submit=True):
            email = st.text_input("Email address", max_chars=320, key="login_email")
            password = st.text_input("Password", type="password", max_chars=1024)
            submitted = st.form_submit_button("Sign in", type="primary")
        if submitted:
            try:
                st.session_state.auth_session = login(client, email, password)
                st.session_state.pending_verification_email = ""
                st.rerun()
            except (SupabaseOperationError, ValueError) as exc:
                st.error(str(exc))
                if "verify your email" in str(exc).lower():
                    st.session_state.pending_verification_email = email.strip().lower()
    elif mode == "Create account":
        with st.form("register_form", clear_on_submit=True):
            full_name = st.text_input(
                "Full name",
                key="registration_full_name",
                placeholder="Enter your full name",
                max_chars=120,
            )
            email = st.text_input("Email address", max_chars=320, key="registration_email")
            password = st.text_input("Password", type="password", max_chars=1024)
            confirmation = st.text_input("Confirm password", type="password", max_chars=1024)
            submitted = st.form_submit_button("Create account", type="primary")
        if submitted:
            if password != confirmation:
                st.error("The passwords do not match.")
            else:
                try:
                    register(client, full_name, email, password, _redirect_url())
                    st.session_state.pending_verification_email = email.strip().lower()
                    st.success(
                        "Account created. Check your inbox and verify your email before signing in."
                    )
                except (SupabaseOperationError, ValueError) as exc:
                    st.error(str(exc))
                    if "account was created" in str(exc).lower():
                        st.session_state.pending_verification_email = email.strip().lower()
    else:
        with st.form("password_reset_form"):
            email = st.text_input("Account email address", max_chars=320)
            submitted = st.form_submit_button("Send password reset link", type="primary")
        if submitted:
            try:
                request_password_reset(client, email, _redirect_url())
                st.success("If the account exists, a password reset email has been sent.")
            except (SupabaseOperationError, ValueError) as exc:
                st.error(str(exc))

    st.divider()
    st.subheader("Email verification")
    st.caption(
        "A verified email is required to open the dashboard. Resend the confirmation "
        "message if it has expired or did not arrive."
    )
    with st.form("resend_confirmation_form"):
        resend_email = st.text_input(
            "Email for confirmation",
            value=st.session_state.pending_verification_email,
            max_chars=320,
            key="resend_confirmation_email",
        )
        resend_submitted = st.form_submit_button("Resend confirmation email")
    if resend_submitted:
        try:
            resend_confirmation(client, resend_email, _redirect_url())
            st.success(
                "If this address has an unverified account, a confirmation email has been sent."
            )
        except (SupabaseOperationError, ValueError) as exc:
            st.error(str(exc))


def _public_page() -> None:
    configuration_error = st.session_state.get("supabase_configuration_error")
    if configuration_error:
        st.title("AI Resume Studio")
        st.error(configuration_error)
        st.info("Profile management and saved documents require Supabase configuration.")
        return
    client = st.session_state.get("supabase_client")
    if client is None:
        st.title("AI Resume Studio")
        st.error("Supabase is not available. Refresh the app and try again.")
        return
    _auth_page(client)


def _profile_setup_error_page() -> None:
    st.title("Profile setup")
    st.error(st.session_state.get("profile_setup_error", "Your profile could not be loaded."))
    if st.button("Retry profile setup", type="primary"):
        st.session_state.account_profile_loaded_for = None
        st.session_state.profile_setup_error = ""
        st.rerun()
    if st.button("Log out", icon=":material/logout:"):
        client = st.session_state.get("supabase_client")
        if client:
            try:
                logout(client)
            except SupabaseOperationError as exc:
                st.error(str(exc))
        _clear_authenticated_state()
        st.rerun()


def _run_public_navigation() -> None:
    PAGE_TARGETS.clear()
    navigation = st.navigation(
        [
            st.Page(
                _public_page,
                title="Sign in",
                icon=":material/login:",
                url_path="login",
                default=True,
            )
        ],
        position="sidebar",
    )
    navigation.run()


def main() -> None:
    st.set_page_config(
        page_title="AI Resume Studio",
        page_icon="✦",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _initialize_state()
    try:
        client = create_supabase_client()
    except SupabaseConfigurationError as exc:
        st.session_state.supabase_configuration_error = str(exc)
        _run_public_navigation()
        return
    st.session_state.supabase_configuration_error = ""
    st.session_state.supabase_client = client

    if st.session_state.auth_session:
        try:
            client, refreshed_session = authenticated_client(st.session_state.auth_session)
            st.session_state.auth_session = refreshed_session
            st.session_state.supabase_client = client
        except (SupabaseOperationError, SupabaseConfigurationError) as exc:
            previous_email = st.session_state.auth_session.get("email", "")
            _clear_authenticated_state()
            st.session_state.supabase_client = client
            if "not verified" in str(exc).lower():
                st.session_state.pending_verification_email = previous_email
            st.warning(str(exc))
            _run_public_navigation()
            return
    if not st.session_state.auth_session or st.session_state.password_recovery_pending:
        _run_public_navigation()
        return

    user_id = st.session_state.auth_session["user_id"]
    if st.session_state.get("account_profile_loaded_for") != user_id:
        try:
            account_profile = ensure_user_profile(
                client,
                st.session_state.auth_session.get("profile_id", user_id),
                full_name=st.session_state.auth_session.get("full_name", ""),
                email=st.session_state.auth_session.get("email", ""),
            )
        except SupabaseOperationError as exc:
            st.session_state.profile_setup_error = str(exc)
            PAGE_TARGETS.clear()
            navigation = st.navigation(
                [
                    st.Page(
                        _profile_setup_error_page,
                        title="Profile setup",
                        icon=":material/person:",
                        url_path="profile_setup",
                        default=True,
                    )
                ],
                position="sidebar",
            )
            navigation.run()
            return
        st.session_state.profile_setup_error = ""
        st.session_state.profile = profile_to_resume(account_profile)
        st.session_state.profile_id = account_profile["id"]
        st.session_state.profile_revision += 1
        st.session_state.entry_counts = {
            collection: max(1, len(account_profile.get(collection, [])))
            for collection in COLLECTION_FIELDS
        }
        st.session_state.account_profile_loaded_for = user_id

    with st.sidebar:
        st.markdown(":material/auto_awesome:")
        st.markdown("## AI Resume Studio")
        st.caption("Your career, clearly presented.")
        st.divider()
        st.caption(f"Signed in as {sanitize_text(st.session_state.auth_session.get('email'), 320)}")
        if st.button("Log out", icon=":material/logout:", width="stretch"):
            try:
                logout(client)
            except SupabaseOperationError as exc:
                st.error(str(exc))
            _clear_authenticated_state()
            st.rerun()

    page_specs = {
        "Dashboard": st.Page(
            _dashboard_page,
            title="Dashboard",
            icon=":material/dashboard:",
            help="View saved-profile and document totals, recent work, and shortcuts to your main workflows.",
            default=True,
        ),
        "Resume Builder": st.Page(
            _build_resume_profile_page,
            title="Resume Builder",
            icon=":material/description:",
            help="Select a saved profile, edit its details, generate grounded resume content, and export it.",
        ),
        "Profile Management": st.Page(
            _profile_management_page,
            title="Profile Management",
            icon=":material/person:",
            help="Create, edit, select, and delete saved profiles and their education, experience, skills, projects, and certifications.",
        ),
        "Cover Letter Generator": st.Page(
            _cover_letter_page,
            title="Cover letter generator",
            icon=":material/mail:",
            help="Choose a saved profile, generate a personalized cover letter, edit it, and save or download it.",
        ),
        "AI Skill Suggestions": st.Page(
            _skill_suggestions_page,
            title="AI skill suggestions",
            icon=":material/auto_awesome:",
            help="Compare a selected profile's actual skills with a job description and review separate recommendations.",
        ),
        "My Documents": st.Page(
            _documents_page,
            title="My documents",
            icon=":material/folder_open:",
            help="Search, filter, preview, download, and delete your saved resume and cover-letter files.",
        ),
    }
    PAGE_TARGETS.clear()
    PAGE_TARGETS.update(page_specs)
    navigation = st.navigation(list(page_specs.values()), position="sidebar")
    try:
        navigation.run()
    except SupabaseOperationError as exc:
        st.error(str(exc))


main()
