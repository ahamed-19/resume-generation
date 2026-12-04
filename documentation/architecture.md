# Application workflow and architecture

## Workflow

1. The user registers with a full name, email, and password through Supabase Auth. Supabase sends a signup confirmation link. The app verifies the returned token hash, then requires a separate email/password login and checks the user's `email_confirmed_at` before allowing access.
2. The user can resend signup confirmation from the login screen. Duplicate accounts, invalid credentials, unverified email, and expired sessions receive safe, actionable messages.
3. The app keeps short-lived access/refresh tokens in Streamlit session state, restores them on reruns, and validates the current Supabase user. Every protected page is registered only after verified authentication succeeds.
4. On the first verified session, `modules/profile_manager.py` looks up the profile whose `id` equals the Auth UUID. If absent, it inserts that row with conflict-ignore semantics; subsequent sessions load the same account profile.
5. The existing `education`, `skills`, `experience`, and `projects` JSONB columns retain their structured values. `headline`, `full_name`, and `phone` use their existing columns. The reviewed additive migration introduces `profile_metadata` JSONB for the other fields collected by the profile editor.
6. Resume Builder and Cover Letter Generator load only profiles belonging to the authenticated user. Form validation and text sanitization run before persistence or AI calls.
7. Gemini receives only the data needed for an explicitly requested generation action. Prompt templates frame all user/job text as untrusted and require grounded responses. Generated content remains editable.
8. Resume Preview renders one of the three templates. PDF and DOCX files are generated in memory; the user may download them directly.
9. Saving a resume stores its structured JSON in `resumes.content` and its theme in `resumes.template`. Saving a cover letter stores its text in `cover_letters.content`. No binary files or storage metadata are persisted.
10. Dashboard counts use exact row counts filtered by the Auth UUID (`profiles.id` for profiles and `user_id` for documents). My Documents combines the two document tables and regenerates PDF/DOCX exports from saved content for preview and download.

## Components

- `app.py`: navigation, auth gate, UI forms, profile state, previews, and user feedback.
- `modules/auth.py`: registration, sign-in, password reset, recovery verification, password update, and sign-out calls.
- `modules/database.py`: secrets/environment configuration, per-session Supabase clients, token restoration, and safe provider errors.
- `modules/profile_manager.py`: Auth-UUID-keyed profile initialization/upsert, schema-to-resume normalization, and profile metadata persistence.
- `modules/document_manager.py`: schema-matched `resumes`/`cover_letters` CRUD, in-memory exports, and database-derived dashboard counts.
- `modules/ai_generator.py`: Gemini client configuration, timeout, JSON response parsing, and user-safe API errors.
- `modules/prompt_builder.py`: reusable instructions and JSON-serialized untrusted input.
- `modules/resume_generator.py`, `cover_letter.py`, `skill_analyzer.py`: feature-level services and output checks.
- `resume_templates/`: shared escaped HTML preview renderer plus Modern, Professional, and Minimalist style definitions.
- `app_utils/validation.py`: input constraints and plain-text cleanup.
- `app_utils/pdf_export.py`, `docx_export.py`: in-memory PDF and Word output.
- `supabase/schema.sql`: review-only additive profile metadata/index setup, grants, and owner-only RLS policies. It is not run by the application.

## Security boundaries

- The application uses `SUPABASE_PUBLISHABLE_KEY` or the legacy `SUPABASE_ANON_KEY`, never a service-role key. Authenticated calls carry the signed-in user's JWT.
- Signup stores the full name as Supabase Auth user metadata; passwords are submitted only to Supabase Auth and are never kept in application state after the request.
- Email confirmation must be enabled in the Supabase project. Both login and session restoration require an `email_confirmed_at` timestamp. No OTP/MFA sign-in is implemented; signup confirmation and password-reset links are email-link recovery flows.
- RLS protects profiles with `profiles.id = auth.uid()` and documents with `user_id = auth.uid()`. Application queries repeat the same owner filters.
- Each Streamlit session gets a new Supabase client to avoid sharing SDK auth state between users. Auth tokens and generated downloads remain in that session and are cleared on logout.
- Resume and cover-letter content remains in the existing tables; exported files are built in memory and are not uploaded to Storage.
- Passwords are submitted only to Supabase Auth; the application does not store them. Provider errors are replaced with safe messages rather than logging user input or secrets.
- Gemini keys are loaded from `.env`/environment or Streamlit secrets, never rendered or logged. User text and AI output are not executed.

## Operational limits

Live persistence, email confirmation, password recovery, and cross-user isolation need a configured Supabase project and separate user accounts. Offline tests mock SDK responses and validate the application-side ownership filters; they do not prove the deployed project's configuration.
