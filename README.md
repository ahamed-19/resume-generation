# AI Resume Studio

AI Resume Studio is a Python 3.12 and Streamlit application for creating editable, ATS-aware resumes and personalized cover letters with Google Gemini. Applicants can analyze a job description against their actual skills, preview three resume styles, and download documents as PDF or Word.

## Problem statement

Creating targeted, consistent application materials is time-consuming. This project provides a single profile workflow and grounded AI assistance while keeping the applicant responsible for reviewing every generated statement.

## Objectives

- Generate professional resume and cover-letter wording from user-supplied facts.
- Improve readability and relevance without fabricating credentials or achievements.
- Compare job requirements to actual skills while clearly separating recommendations.
- Provide editable previews and usable PDF/DOCX exports.
- Demonstrate a modular and testable Generative AI project suitable for an internship review.

## Features

- Supabase Auth with registration, sign-in, password reset, and session restoration.
- Persistent, user-owned profiles and records; PostgreSQL row-level security isolates each account.
- Dashboard statistics and recent documents loaded from Supabase.
- Resume Builder for personal and professional details, skills, and repeatable education, experience, project, and certification records.
- Gemini generation for resume content, summaries, project and experience descriptions, and cover letters.
- Job-description skill extraction, user-skill matches, gaps, transferable skills, learning suggestions, and project ideas.
- Estimated compatibility percentage, explicitly not a guaranteed ATS score.
- Modern, Professional, and Minimalist resume previews.
- Editable previews and PDF/DOCX downloads for resumes and cover letters.
- Private Supabase Storage for saved documents, with searchable, filterable, downloadable, and deletable document records.

## Technology stack

Python 3.12, Streamlit, Supabase Python SDK (Auth, PostgreSQL, and Storage), official `google-genai` SDK, `python-dotenv`, `python-docx`, ReportLab, HTML/CSS, JSON, Git, and GitHub.

## Architecture

Streamlit handles navigation and short-lived session state. Supabase Auth supplies a user JWT; each signed-in session gets its own client initialized with the anon key and that user's tokens. `modules/profile_manager.py` keys the account profile by `profiles.id = auth.uid()`, while `modules/document_manager.py` stores resume JSON and cover-letter text in the existing tables and regenerates PDF/DOCX exports in memory. PostgreSQL RLS remains the authorization boundary. Gemini requests and JSON parsing remain isolated in `modules/ai_generator.py`. See [documentation/architecture.md](documentation/architecture.md) and [documentation/supabase_setup.md](documentation/supabase_setup.md).

## Installation

### Windows PowerShell

```powershell
if (-not (Test-Path .venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env } else { Write-Host ".env already exists; leaving it unchanged." }
```

If you already have a virtual environment, activate and keep using it rather than replacing it. The `.venv/`, `venv/`, `env/`, and `.env` paths are ignored by Git.

## Environment setup and Gemini API

For local development, set `GEMINI_API_KEY` in the untracked `.env` file or process environment. On Streamlit Community Cloud, add `GEMINI_API_KEY` to the app's **Settings → Secrets**. `GEMINI_MODEL` can be set in the same secrets or environment and defaults to `gemini-2.5-flash`. Never commit or share the API key.

```dotenv
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_PUBLISHABLE_KEY=your_supabase_publishable_key_here
```

Configure all four values locally in `.env`, or in Streamlit Community Cloud **Settings → Secrets**. `SUPABASE_PUBLISHABLE_KEY` and the legacy `SUPABASE_ANON_KEY` are supported; use a public key only, never a service-role key. Review and manually apply `supabase/schema.sql` if its additive changes are needed. Follow [the Supabase setup guide](documentation/supabase_setup.md) for Auth email and password-reset configuration.

Without Gemini configuration, AI actions show a clear message and do not substitute mock output. Without Supabase configuration, the app shows a configuration error because authentication, persistence, and documents require the database.

## Run the application

```powershell
python -m streamlit run app.py
```

## Project structure

```text
AI-Resume-Generator/
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── .streamlit/
│   └── config.toml
├── modules/
│   ├── __init__.py
│   ├── auth.py
│   ├── ai_generator.py
│   ├── database.py
│   ├── document_manager.py
│   ├── profile_manager.py
│   ├── prompt_builder.py
│   ├── resume_generator.py
│   ├── cover_letter.py
│   └── skill_analyzer.py
├── resume_templates/
│   ├── __init__.py
│   ├── common.py
│   ├── modern.py
│   ├── professional.py
│   └── minimalist.py
├── app_utils/
│   ├── __init__.py
│   ├── validation.py
│   ├── pdf_export.py
│   └── docx_export.py
├── assets/
│   └── style.css
├── tests/
│   ├── __init__.py
│   ├── test_supabase_services.py
│   ├── test_ai_services.py
│   ├── test_validation.py
│   ├── test_prompts.py
│   └── test_documents.py
├── supabase/
│   └── schema.sql
└── documentation/
    ├── project_overview.md
    ├── architecture.md
    ├── module_description.md
    ├── prompts.md
    ├── installation_guide.md
    └── supabase_setup.md
```

## Usage

1. Register with your full name, email, and password. Verify the confirmation link sent by Supabase, then sign in; unverified sessions cannot open the dashboard. The login page includes a resend-confirmation option.
2. In **Profile Management**, create one or more profiles, then add education, work experience or internships, projects, skills, and certifications. Save each profile to Supabase.
3. In **Resume Builder**, select a saved profile, generate resume content if desired, review and edit it, choose a template, and download or save PDF/DOCX versions.
4. In **Cover Letter Generator**, choose a profile, provide company and role details, generate and edit the letter, then download or save it.
5. In **AI Skill Suggestions**, choose a profile and analyze a job description. Matches and recommendations are separate; suggestions are never added to actual skills.
6. Use **My Documents** to search, filter, preview, download, or delete saved files. Dashboard totals reflect saved profiles, unique resume/cover-letter generations, and saved file records.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The test suite covers validation, prompt data framing, Gemini response parsing and missing-key behavior, skill matching, preview escaping, PDF/DOCX export, Supabase configuration precedence, user-scoped data operations, document grouping, and auth session handling. Live Supabase and Gemini requests require project credentials and network access; they are not called by offline unit tests.

## Limitations

- Authentication, profiles, and saved documents depend on the configured Supabase project and its policies. This repository cannot verify live persistence or cross-account isolation without project credentials and separate test accounts.
- Gemini availability, quota, latency, and generated quality depend on Google's service and the configured model.
- Always verify AI-generated text. No generated content should be treated as proof of a qualification.
- The skill compatibility indicator is a transparent estimate from detected requirement matches, not a hiring guarantee or proprietary ATS score.
- PDF/DOCX layout is deliberately ATS-friendly and text-first rather than a pixel-identical reproduction of the HTML preview.

## Future enhancements

- Additional ATS-friendly layouts and accessibility review.
- More granular job-specific keyword comparison and manual skill-match correction.
- Rate limiting, additional ATS-friendly layouts, and operational monitoring.

## Documentation

- [Project overview](documentation/project_overview.md)
- [Architecture and workflow](documentation/architecture.md)
- [Module descriptions](documentation/module_description.md)
- [Prompts used by the app](documentation/prompts.md)
- [Installation guide](documentation/installation_guide.md)
- [Supabase setup and security](documentation/supabase_setup.md)
