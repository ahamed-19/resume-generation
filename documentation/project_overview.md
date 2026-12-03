# Project overview

AI Resume Studio is a Streamlit career-document workspace for building an editable resume, tailoring a cover letter, reviewing job-description skill gaps, and exporting polished PDF and Word files.

## Problem statement

Job seekers often spend time rewriting the same experience for different roles and preparing documents in inconsistent formats. Resume keywords can also be difficult to compare with a job description. This app centralizes the source profile, helps improve its presentation with generative AI, and keeps recommendations visibly separate from verified user-provided facts.

## Objectives

- Provide a usable resume and cover-letter workflow rather than a static UI demo.
- Ground AI-generated text in information the applicant supplied.
- Persist user-owned profiles and generated documents in Supabase with PostgreSQL row-level security and private file storage.
- Give users editable previews and downloadable PDF/DOCX output.
- Keep the code modular and explainable for an internship project review.

## Limitations

Supabase configuration is required for account access, persistent profiles, and saved documents. Gemini features additionally need a working API key, network connectivity, quota, and an available model. Generated wording should always be reviewed. The skill compatibility percentage is a simple estimate based on listed skills, not an ATS result or hiring prediction. Production data backup and live RLS isolation must be configured and verified in the target Supabase project.
