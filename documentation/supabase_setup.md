# Supabase setup

## 1. Create a Supabase project and configure credentials

In the Supabase project dashboard, copy the project URL and the anon/publishable key. Do not use a `service_role` or secret key in this application.

For local development, create `.env` from `.env.example` only if `.env` does not already exist. Add:

```dotenv
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_PUBLISHABLE_KEY=your_supabase_publishable_key_here
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

The application loads Streamlit secrets first and then environment variables. It accepts `SUPABASE_PUBLISHABLE_KEY` or the legacy `SUPABASE_ANON_KEY`. `python-dotenv` loads the local `.env`; `.env` is ignored by Git. Never paste actual credentials into source code, issues, or logs.

For Streamlit Community Cloud, add the same values to **Manage app → Settings → Secrets** using TOML syntax:

```toml
SUPABASE_URL = "https://your-project.supabase.co"
SUPABASE_PUBLISHABLE_KEY = "your_supabase_publishable_key_here"
GEMINI_API_KEY = "your_gemini_api_key_here"
GEMINI_MODEL = "gemini-2.5-flash"
```

## 2. Review the additive migration and owner policies

The app expects your existing tables and columns:

- `profiles`: `id`, `full_name`, `phone`, `headline`, `education`, `skills`, `experience`, `projects`, and `updated_at`.
- `resumes`: `id`, `user_id`, `title`, `content`, `template`, `created_at`, and `updated_at`.
- `cover_letters`: `id`, `user_id`, `title`, `content`, and `created_at`.

The checked-in [`../supabase/schema.sql`](../supabase/schema.sql) is an additive migration for review and manual application. It does not create, drop, or rewrite existing tables or records. It adds `profile_metadata JSONB` to preserve profile-editor values not represented by the existing profile columns, creates the profile uniqueness/document lookup indexes, and installs owner-only RLS policies and authenticated-role grants. **The application never executes SQL automatically.** Review the script and your current policies before running it in the Supabase SQL Editor.

Profiles use `profiles.id = auth.uid()` as the account key; there is one profile row per authenticated user. Existing `education`, `skills`, `experience`, and `projects` JSONB values keep their structure. The app stores resumes in `resumes.content` with the selected theme in `resumes.template`, and cover-letter text in `cover_letters.content`. PDF/DOCX exports are generated in memory from those values, so no `storage_path`, `file_name`, `mime_type`, or Storage bucket is needed.

After you choose to apply the SQL, inspect **Table Editor → profiles/resumes/cover_letters → Policies**. Confirm RLS is enabled and that profiles are restricted by `id = auth.uid()` while both document tables are restricted by `user_id = auth.uid()`. The migration's restrictive policies also constrain older permissive policies. Do not disable RLS.

## 3. Configure Supabase Auth

In **Authentication → Providers → Email**, enable **Confirm email**. This setting is required: the application refuses a session without `email_confirmed_at`, and it also refuses to proceed if Supabase returns an immediate registration session (which indicates confirmation is disabled).

Set the **Site URL** to the deployed Streamlit app and allowlist it under **Redirect URLs**. Also allow `http://localhost:8501` for local development. Registration and resend-confirmation requests pass the configured application URL as `email_redirect_to`.

In **Authentication → Email Templates → Confirm signup**, set the confirmation link to:

```text
{{ .SiteURL }}/?token_hash={{ .TokenHash }}&type=signup
```

The app verifies this token hash with Supabase Auth and then returns the user to the login form. A user must explicitly sign in after confirmation. The login path and restored sessions check `email_confirmed_at` and deny unverified accounts; the login screen always offers a confirmation-email resend action. No OTP or MFA login flow is used.

Password reset uses a token-hash link to return to the application. In **Authentication → Email Templates → Reset Password**, use a link of this form:

```text
https://YOUR-APP-URL/?token_hash={{ .TokenHash }}&type=recovery
```

Replace the URL with the deployed app URL and allowlist it. This avoids relying on URL fragments, which are not sent to Streamlit's server. The app verifies the token with Supabase Auth before showing the password update form.

## 4. Install and start the application

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The login screen requires valid Supabase settings. Gemini configuration is needed only for AI generation; its default model is `gemini-2.5-flash`.

## Data and access notes

- Profiles are upserted by the authenticated UUID in `profiles.id`; first login creates at most one account profile.
- Education, skills, experience, and projects remain in their existing JSONB columns. Other editor fields are stored in the additive `profile_metadata` JSONB column.
- Deleting a profile removes only that account's profile row; the next login can create it again. Saved resumes and cover letters are separate records.
- Saved resume JSON/template and cover-letter text are rendered to PDF/DOCX on demand. Dashboard counts and document queries use `user_id` for document rows and `id` for profile rows.
- The app enforces owner filters in its queries in addition to RLS. Do not disable RLS or replace the public anon key with a service-role key.
- Configure backups, email deliverability, password policies, and production monitoring in Supabase according to the deployment's requirements.
- Automated tests use mocked responses. Verify registration, confirmation, password reset, storage, and RLS isolation in a non-production Supabase project using two test accounts before launch.
