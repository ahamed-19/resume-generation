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

- Dashboard with profile and document status.
- Resume Builder for personal and professional details, skills, and repeatable education, experience, project, and certification records.
- Gemini generation for resume content, summaries, project and experience descriptions, and cover letters.
- Job-description skill extraction, user-skill matches, gaps, transferable skills, learning suggestions, and project ideas.
- Estimated compatibility percentage, explicitly not a guaranteed ATS score.
- Modern, Professional, and Minimalist resume previews.
- Editable content and in-memory PDF and DOCX downloads for resumes and cover letters.
- Session-only profile/document state; no database or automatic profile persistence.

## Technology stack

Python 3.12, Streamlit, official `google-genai` SDK, `python-dotenv`, `python-docx`, ReportLab, HTML/CSS, JSON, Git, and GitHub.

## Architecture

Streamlit handles navigation and session state. The UI calls feature services in `modules/`; prompts are maintained in `modules/prompt_builder.py`; Gemini requests and JSON parsing are isolated in `modules/ai_generator.py`. Templates render shared resume data, and `app_utils/` handles validation and document output. See [documentation/architecture.md](documentation/architecture.md) for the application workflow and trust boundaries.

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
```

Without a configured key, the app provides a clear message when an AI action is selected; profile entry and document export still work. It does not substitute mock output for Gemini.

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
│   ├── ai_generator.py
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
│   ├── test_ai_services.py
│   ├── test_validation.py
│   ├── test_prompts.py
│   └── test_documents.py
└── documentation/
    ├── project_overview.md
    ├── architecture.md
    ├── module_description.md
    ├── prompts.md
    └── installation_guide.md
```

## Usage

1. Open **Resume Builder**, complete required name and valid email fields, add any number of record rows, then save.
2. Optionally select **Generate ATS-friendly resume content**. AI content appears in **Resume Preview**, where each generated section can be reviewed and edited.
3. Choose a resume template and download the PDF or DOCX.
4. Fill the **Cover Letter Generator** form and review/edit the result before exporting.
5. Add a job description in **AI Skill Suggestions** to view skill matches, gaps, transferables, and recommendations. Suggested skills are never added to your resume.
6. Open **My Documents** to retrieve prepared files again during the current session.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The test suite covers validation, prompt data framing, Gemini response parsing and missing-key behavior, skill matching, preview escaping, and PDF/DOCX export. Live Gemini requests require a valid API key and network access; they are not called by offline unit tests.

## Limitations

- The application has no account system or persistent document storage; session data is discarded when the session ends.
- Gemini availability, quota, latency, and generated quality depend on Google's service and the configured model.
- Always verify AI-generated text. No generated content should be treated as proof of a qualification.
- The skill compatibility indicator is a transparent estimate from detected requirement matches, not a hiring guarantee or proprietary ATS score.
- PDF/DOCX layout is deliberately ATS-friendly and text-first rather than a pixel-identical reproduction of the HTML preview.

## Future enhancements

- Optional encrypted, user-controlled profile persistence.
- Additional ATS-friendly layouts and accessibility review.
- More granular job-specific keyword comparison and manual skill-match correction.
- Deployment configuration with authentication, rate limiting, and operational monitoring.

## Documentation

- [Project overview](documentation/project_overview.md)
- [Architecture and workflow](documentation/architecture.md)
- [Module descriptions](documentation/module_description.md)
- [Prompts used by the app](documentation/prompts.md)
- [Installation guide](documentation/installation_guide.md)
