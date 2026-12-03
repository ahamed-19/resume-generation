# Application workflow and architecture

## Workflow

1. The user enters contact details, professional information, actual skills, and any number of education, experience, project, and certification records in **Resume Builder**.
2. The app validates required name/email fields and optional web URLs, normalizes plain text, and keeps the accepted profile in Streamlit session state.
3. Optional Gemini actions send only the relevant profile/job text to the separate AI service. Prompt templates explicitly mark user text as untrusted, require factual grounding, and request JSON.
4. The user reviews and edits generated summary, experience, and project copy in **Resume Preview**; selecting another template changes rendering only.
5. **Cover Letter Generator** validates applicant and role details before generating a personalized, editable letter.
6. **AI Skill Suggestions** compares requirements with the user's saved skills. Matched and missing requirements are kept apart from transferable and recommended skills. The percentage is calculated by the app and identified as an estimate.
7. PDF and DOCX exports are assembled in memory. Prepared downloads are held in session state for **My Documents** and are discarded when the session ends.

## Components

- `app.py`: navigation, UI forms, session state, error messages, preview, and downloads.
- `modules/ai_generator.py`: Gemini client configuration, timeout, JSON response parsing, and user-safe API errors.
- `modules/prompt_builder.py`: reusable instructions and JSON-serialized untrusted input.
- `modules/resume_generator.py`, `cover_letter.py`, `skill_analyzer.py`: feature-level services and output checks.
- `resume_templates/`: shared escaped HTML preview renderer plus Modern, Professional, and Minimalist style definitions.
- `app_utils/validation.py`: input constraints and plain-text cleanup.
- `app_utils/pdf_export.py`, `docx_export.py`: in-memory PDF and Word output.
- `assets/style.css`: scoped styling for the HTML resume preview.
- `.streamlit/config.toml`: Streamlit's native light theme and visual tokens.

## Privacy and trust boundaries

The app does not persist applicant data to a database. Gemini receives only content needed for the action the user invokes, through the configured Google API. Job descriptions, profile fields, and model-generated strings are treated as untrusted text; preview markup is escaped and generated documents contain text rather than executable content. API keys are loaded from the environment and never displayed.
