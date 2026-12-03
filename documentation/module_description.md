# Module description

| Module | Responsibility |
|---|---|
| `app.py` | Auth gate, navigation, profile and document workflows, validation feedback, previews, AI actions, and downloads. |
| `modules/auth.py` | Supabase Auth registration with full-name metadata, signup confirmation/resend, verified-email sign-in, sign-out, and password reset/update helpers. |
| `modules/database.py` | Supabase secret/environment resolution, Auth UUID/profile ID session mapping, user-scoped client restoration, and safe operation errors. |
| `modules/profile_manager.py` | RLS-scoped `profiles.id` account profile initialization/upsert, schema-compatible JSONB persistence, and resume-data normalization. |
| `modules/document_manager.py` | User-filtered `resumes`/`cover_letters` content CRUD, in-memory PDF/DOCX rendering, and dashboard statistics. |
| `modules/ai_generator.py` | Loads local `.env` values and Streamlit secrets, resolves `GEMINI_API_KEY` and optional `GEMINI_MODEL`, sets a request timeout, calls the official `google-genai` SDK, and parses JSON. |
| `modules/prompt_builder.py` | Creates reusable, grounded instructions for resume, summary, project, experience, cover-letter, and job-skill requests. User values are JSON encoded and labeled untrusted. |
| `modules/resume_generator.py` | Generates full resume copy or improves individual sections, then validates output types and entry counts. |
| `modules/cover_letter.py` | Requests and validates a non-empty structured cover-letter response. |
| `modules/skill_analyzer.py` | Validates required skills and model-proposed mappings to actual user skills, calculates the estimate, and separates suggestions. |
| `resume_templates/common.py` | Escapes content and renders the shared HTML resume preview. |
| `resume_templates/modern.py` | Blue-accented Modern template definition. |
| `resume_templates/professional.py` | Navy-accented Professional template definition. |
| `resume_templates/minimalist.py` | Neutral Minimalist template definition. |
| `app_utils/validation.py` | Text cleanup, email/URL validation, and required form checks. |
| `app_utils/pdf_export.py` | ReportLab resume and letter PDFs with wrapped paragraphs and flowing pages. |
| `app_utils/docx_export.py` | Formatted in-memory Word document generation. |
| `assets/style.css` | Responsive visual refinement without a separate frontend stack. |
| `.streamlit/config.toml` | Light professional color palette and Streamlit-native typography, spacing, and borders. |
| `supabase/schema.sql` | Review-only additive profile metadata/index setup, table grants, and owner-only RLS policies. |
| `tests/` | Unit tests for validation, prompt safety framing, Supabase service behavior, preview escaping, and document exports. |
