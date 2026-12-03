"""AI Resume Studio: a session-based resume, cover letter, and skills workspace."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import streamlit as st
from reportlab.platypus.doctemplate import LayoutError

from modules.ai_generator import (
    GeminiConfigurationError,
    GeminiGenerationError,
    get_configuration_status,
)
from modules.cover_letter import generate_cover_letter
from modules.resume_generator import (
    generate_professional_summary,
    generate_resume_content,
    improve_experience_description,
    improve_project_description,
)
from modules.skill_analyzer import analyze_job_description
from templates import TEMPLATES, render_resume
from app_utils.docx_export import build_resume_docx, build_text_docx
from app_utils.pdf_export import build_resume_pdf, build_text_pdf
from app_utils.validation import (
    sanitize_text,
    validate_cover_letter,
    validate_resume,
)


COLLECTION_FIELDS = {
    "education": ["degree", "institution", "graduation_year", "grade"],
    "experiences": ["company", "job_title", "duration", "responsibilities", "achievements"],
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


def _initialize_state() -> None:
    defaults = {
        "profile": {},
        "resume_content": {},
        "resume_revision": 0,
        "show_resume_preview": False,
        "selected_template": "Modern",
        "cover_letter": "",
        "cover_letter_revision": 0,
        "skill_analysis": None,
        "documents": [],
        "last_saved_document": "",
        "entry_counts": {collection: 1 for collection in COLLECTION_FIELDS},
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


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


def _record_editor(collection: str, saved: list[dict[str, Any]]) -> list[dict[str, str]]:
    fields = COLLECTION_FIELDS[collection]
    counts = dict(st.session_state.entry_counts)
    count = max(counts.get(collection, 1), len(saved), 1)
    counts[collection] = count
    st.session_state.entry_counts = counts
    records: list[dict[str, str]] = []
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
                    key = f"profile_{collection}_{index}_{field}"
                    if field in {"description", "responsibilities", "achievements"}:
                        value = column.text_area(
                            label,
                            value=source.get(field, ""),
                            key=key,
                            height=90,
                        )
                    else:
                        value = column.text_input(
                            label,
                            value=source.get(field, ""),
                            key=key,
                        )
                    record[field] = sanitize_text(value)
        if any(record.values()):
            records.append(record)
    st.button(
        f"Add {COLLECTION_SINGULAR_LABELS[collection]} record",
        key=f"add_{collection}_record",
        on_click=_add_record,
        args=(collection,),
    )
    return records


def _build_resume_profile_page() -> None:
    st.title("Resume Builder")
    st.caption("Add your real details first. Your information stays in this app session.")
    profile = st.session_state.profile

    st.subheader("Personal information")
    name_col, email_col = st.columns(2)
    full_name = name_col.text_input("Full name", value=profile.get("full_name", ""), max_chars=120, key="profile_full_name")
    email = email_col.text_input("Email", value=profile.get("email", ""), max_chars=320, key="profile_email")
    phone_col, location_col = st.columns(2)
    phone = phone_col.text_input("Phone number", value=profile.get("phone", ""), max_chars=60, key="profile_phone")
    location = location_col.text_input("Location", value=profile.get("location", ""), max_chars=160, key="profile_location")
    linkedin, github, portfolio = st.columns(3)
    linkedin_url = linkedin.text_input("LinkedIn URL", value=profile.get("linkedin", ""), max_chars=2048, key="profile_linkedin")
    github_url = github.text_input("GitHub URL", value=profile.get("github", ""), max_chars=2048, key="profile_github")
    portfolio_url = portfolio.text_input("Portfolio URL", value=profile.get("portfolio", ""), max_chars=2048, key="profile_portfolio")

    st.subheader("Professional information")
    role = st.text_input("Target job role", value=profile.get("target_role", ""), max_chars=160, key="profile_target_role")
    summary = st.text_area(
        "Professional summary",
        value=profile.get("professional_summary", ""),
        max_chars=5000,
        height=110,
        key="profile_summary",
        help="A concise summary of your background and strengths.",
    )
    objective = st.text_area(
        "Career objective",
        value=profile.get("career_objective", ""),
        max_chars=5000,
        height=90,
        key="profile_objective",
    )
    st.subheader("Skills")
    skill_cols = st.columns(2)
    programming = skill_cols[0].text_area(
        "Programming languages", value=", ".join(profile.get("programming_languages", [])), height=76, key="profile_programming"
    )
    frameworks = skill_cols[1].text_area(
        "Frameworks", value=", ".join(profile.get("frameworks", [])), height=76, key="profile_frameworks"
    )
    databases = skill_cols[0].text_area(
        "Databases", value=", ".join(profile.get("databases", [])), height=76, key="profile_databases"
    )
    tools = skill_cols[1].text_area(
        "Development tools", value=", ".join(profile.get("tools", [])), height=76, key="profile_tools"
    )
    soft_skills = st.text_input(
        "Soft skills", value=", ".join(profile.get("soft_skills", [])), key="profile_soft_skills"
    )

    editors = {}
    for collection in COLLECTION_FIELDS:
        with st.expander(COLLECTION_LABELS[collection], expanded=collection == "education"):
            editors[collection] = _record_editor(collection, profile.get(collection, []))

    submitted = st.button("Save resume details", type="primary", width="stretch", key="save_profile")
    if submitted:
        updated = {
            "full_name": sanitize_text(full_name),
            "email": sanitize_text(email),
            "phone": sanitize_text(phone),
            "location": sanitize_text(location),
            "linkedin": sanitize_text(linkedin_url),
            "github": sanitize_text(github_url),
            "portfolio": sanitize_text(portfolio_url),
            "target_role": sanitize_text(role),
            "professional_summary": sanitize_text(summary),
            "career_objective": sanitize_text(objective),
            "programming_languages": _split_skills(programming),
            "frameworks": _split_skills(frameworks),
            "databases": _split_skills(databases),
            "tools": _split_skills(tools),
            "soft_skills": _split_skills(soft_skills),
        }
        updated.update(editors)
        errors = validate_resume(updated)
        if errors:
            for error in errors:
                st.error(error)
        else:
            st.session_state.profile = updated
            counts = dict(st.session_state.entry_counts)
            for collection, records in updated.items():
                if collection in COLLECTION_FIELDS:
                    counts[collection] = max(counts.get(collection, 1), len(records), 1)
            st.session_state.entry_counts = counts
            st.session_state.resume_content = {}
            st.session_state.resume_revision += 1
            st.success("Resume details saved.")

    if st.session_state.profile:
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


def _save_document(name: str, label: str, data: bytes, mime: str) -> None:
    documents = st.session_state.documents
    if not any(item["name"] == name for item in documents):
        documents.append(
            {
                "name": name,
                "label": label,
                "data": data,
                "mime": mime,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
        )
    st.session_state.last_saved_document = name


def _export_controls(content_type: str, resume: dict[str, Any] | None = None, letter: str = "") -> None:
    if content_type == "resume":
        if not resume:
            return
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", resume.get("full_name", "resume")).strip("_") or "resume"
        template = st.session_state.selected_template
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
    else:
        name = sanitize_text(st.session_state.get("cover_letter_details", {}).get("applicant_name", "cover_letter"))
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "cover_letter"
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
    columns = st.columns(2)
    for index, (filename, label, data, mime) in enumerate(exports):
        columns[index].download_button(
            label,
            data=data,
            file_name=filename,
            mime=mime,
            key=f"download_{filename}",
            on_click=_save_document,
            args=(filename, label, data, mime),
            width="stretch",
        )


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
    profile = st.session_state.profile
    with st.form("cover_letter_form"):
        left, right = st.columns(2)
        applicant = left.text_input("Applicant name", value=profile.get("full_name", ""))
        email = right.text_input("Applicant email", value=profile.get("email", ""))
        company = left.text_input("Company name")
        position = right.text_input("Job position")
        description = st.text_area("Job description", height=150, max_chars=20_000)
        experience = st.text_area(
            "Relevant experience", value="\n".join(
                item.get("responsibilities", "") for item in profile.get("experiences", [])
                if item.get("responsibilities")
            ), height=100,
        )
        skills = st.text_area(
            "Relevant skills",
            value=", ".join(
                item
                for field in ("programming_languages", "frameworks", "databases", "tools", "soft_skills")
                for item in profile.get(field, [])
            ),
            height=80,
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


def _documents_page() -> None:
    st.title("My Documents")
    documents = st.session_state.documents
    st.caption("Generated files are kept in this session only and are not uploaded or persisted.")
    if not documents:
        st.info("Your prepared downloads will appear here after you download a document.")
        return
    for document in reversed(documents):
        with st.container(border=True):
            title_col, date_col, download_col = st.columns([3, 2, 2])
            title_col.markdown(f"**{document['name']}**")
            date_col.caption(f"Prepared {document['created_at']}")
            download_col.download_button(
                "Download again",
                data=document["data"],
                file_name=document["name"],
                mime=document["mime"],
                key=f"document_{document['name']}",
                width="stretch",
            )


def _dashboard_page() -> None:
    st.title("Your career workspace")
    st.text(
        f"Welcome{', ' + sanitize_text(st.session_state.profile.get('full_name')) if st.session_state.profile.get('full_name') else ''}. "
        "Build a polished, truthful application package for your next opportunity."
    )
    profile = st.session_state.profile
    docs = st.session_state.documents
    col1, col2, col3 = st.columns(3)
    col1.metric("Profile", "Ready" if profile else "Not started")
    col2.metric("Resume sections", sum(bool(profile.get(field)) for field in (
        "professional_summary", "education", "experiences", "projects", "certifications"
    )) if profile else 0)
    col3.metric("Prepared documents", len(docs))
    st.subheader("Start here")
    actions = st.columns(3)
    actions[0].markdown("**01 · Build your profile**  \nAdd education, experience, projects, and skills.")
    actions[1].markdown("**02 · Refine with AI**  \nGenerate grounded resume and cover-letter content.")
    actions[2].markdown("**03 · Review & export**  \nChoose a template, edit, and download PDF or Word.")
    configuration_status = get_configuration_status()
    if not configuration_status["resolved_api_key_available"]:
        st.info(
            "Gemini features need GEMINI_API_KEY in your local .env file or Streamlit "
            "Community Cloud secrets. Profile editing and document export remain available without one."
        )
    with st.expander("Temporary Gemini configuration diagnostic"):
        st.write(
            "Streamlit secret exists:",
            configuration_status["streamlit_secret_exists"],
        )
        st.write(
            "Environment variable exists:",
            configuration_status["environment_variable_exists"],
        )
        st.write(
            "Resolved API key available:",
            configuration_status["resolved_api_key_available"],
        )


def main() -> None:
    st.set_page_config(
        page_title="AI Resume Studio",
        page_icon="✦",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _initialize_state()
    with st.sidebar:
        st.markdown(":material/auto_awesome:")
        st.markdown("## AI Resume Studio")
        st.caption("Your career, clearly presented.")
        st.divider()
        st.caption("AI generation uses Gemini. Your data remains in session memory.")
        if st.session_state.last_saved_document:
            st.success(f"Saved {st.session_state.last_saved_document}")
            st.session_state.last_saved_document = ""

    navigation = st.navigation(
        [
            st.Page(
                _dashboard_page,
                title="Dashboard",
                icon=":material/dashboard:",
                default=True,
            ),
            st.Page(
                _build_resume_profile_page,
                title="Resume Builder",
                icon=":material/description:",
            ),
            st.Page(
                _cover_letter_page,
                title="Cover letter generator",
                icon=":material/mail:",
            ),
            st.Page(
                _skill_suggestions_page,
                title="AI skill suggestions",
                icon=":material/auto_awesome:",
            ),
            st.Page(
                _documents_page,
                title="My documents",
                icon=":material/folder_open:",
            ),
        ],
        position="sidebar",
    )
    navigation.run()


if __name__ == "__main__":
    main()
