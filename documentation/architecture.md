# Application workflow and architecture

## Workflow

1. The user registers with a full name, email, and password through Supabase Auth. Supabase sends a signup confirmation link. The app verifies the returned token hash, then requires a separate email/password login and checks the user's `email_confirmed_at` before allowing access.
2. The user can resend signup confirmation from the login screen. Duplicate accounts, invalid credentials, unverified email, and expired sessions receive safe, actionable messages.
3. The app keeps short-lived access/refresh tokens in Streamlit session state, restores them on reruns, and validates the current Supabase user. Every protected page is registered only after verified authentication succeeds.
4. On the first verified session for a user, `modules/profile_manager.py` looks up the row whose `id` and `user_id` equal the Auth UUID. If absent, it inserts that row with conflict-ignore semantics; repeat logins load the existing profile. Additional profiles remain separately owned by the same UUID.
5. Profile sections (education, experience, projects, skills, certifications) are saved together in the profile's `profile_data` JSONB column. Profile records are selected/upserted by their IDs and authenticated owner.
6. Resume Builder and Cover Letter Generator load only profiles belonging to the authenticated user. Form validation and text sanitization run before persistence or AI calls.
7. Gemini receives only the data needed for an explicitly requested generation action. Prompt templates frame all user/job text as untrusted and require grounded responses. Generated content remains editable.
8. Resume Preview renders one of the three templates. PDF and DOCX files are generated in memory; the user may download them directly or save them to the private Supabase Storage bucket.
9. Saved resume and cover-letter files have metadata in `resumes` and `cover_letters`. Dashboard counts use exact row counts filtered by the signed-in UUID, and empty tables return zero.
10. My Documents combines both metadata tables for search, type filtering, preview, download, and deletion. Logging out clears user data and cached document bytes from session state.

## Components

- `app.py`: navigation, auth gate, UI forms, profile state, previews, and user feedback.
- `modules/auth.py`: registration, sign-in, password reset, recovery verification, password update, and sign-out calls.
- `modules/database.py`: secrets/environment configuration, per-session Supabase clients, token restoration, and safe provider errors.
- `modules/profile_manager.py`: owner-scoped profile initialization/upsert, JSONB profile persistence, and conversion to the existing resume data contract.
- `modules/document_manager.py`: user-filtered `resumes`/`cover_letters` metadata, private Storage operations, and database-derived dashboard counts.
- `modules/ai_generator.py`: Gemini client configuration, timeout, JSON response parsing, and user-safe API errors.
- `modules/prompt_builder.py`: reusable instructions and JSON-serialized untrusted input.
- `modules/resume_generator.py`, `cover_letter.py`, `skill_analyzer.py`: feature-level services and output checks.
- `resume_templates/`: shared escaped HTML preview renderer plus Modern, Professional, and Minimalist style definitions.
- `app_utils/validation.py`: input constraints and plain-text cleanup.
- `app_utils/pdf_export.py`, `docx_export.py`: in-memory PDF and Word output.
- `supabase/schema.sql`: additive PostgreSQL table alignment, grants, owner-only RLS policies, and private Storage bucket policies.

## Security boundaries

- The application uses only `SUPABASE_ANON_KEY` (or its publishable-key equivalent), never a service-role key. Authenticated calls carry the signed-in user's JWT.
- Signup stores the full name as Supabase Auth user metadata; passwords are submitted only to Supabase Auth and are never kept in application state after the request.
- Email confirmation must be enabled in the Supabase project. Both login and session restoration require an `email_confirmed_at` timestamp. No OTP/MFA sign-in is implemented; signup confirmation and password-reset links are email-link recovery flows.
- Every user-owned table has RLS enabled, and application queries also filter by `user_id`. Child records use a composite foreign key to prevent attaching another user's profile.
- Each Streamlit session gets a new Supabase client to avoid sharing SDK auth state between users. Auth tokens and document bytes remain in that session and are cleared on logout.
- Documents are stored under `<user_id>/<document_id>/<file_name>` in a private bucket. Storage policies restrict access to the matching user folder.
- Passwords are submitted only to Supabase Auth; the application does not store them. Provider errors are replaced with safe messages rather than logging user input or secrets.
- Gemini keys are loaded from `.env`/environment or Streamlit secrets, never rendered or logged. User text and AI output are not executed.

## Operational limits

Live persistence, email confirmation, password recovery, and cross-user isolation need a configured Supabase project and separate user accounts. Offline tests mock SDK responses and validate the application-side ownership filters; they do not prove the deployed project's configuration.
