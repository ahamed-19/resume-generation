# Supabase setup

## 1. Create a Supabase project and configure credentials

In the Supabase project dashboard, copy the project URL and the anon/publishable key. Do not use a `service_role` or secret key in this application.

For local development, create `.env` from `.env.example` only if `.env` does not already exist. Add:

```dotenv
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your_supabase_anon_key_here
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

The application loads Streamlit secrets first and then environment variables. `python-dotenv` loads the local `.env`; `.env` is ignored by Git. Never paste actual credentials into source code, issues, or logs.

For Streamlit Community Cloud, add the same values to **Manage app → Settings → Secrets** using TOML syntax:

```toml
SUPABASE_URL = "https://your-project.supabase.co"
SUPABASE_ANON_KEY = "your_supabase_anon_key_here"
GEMINI_API_KEY = "your_gemini_api_key_here"
GEMINI_MODEL = "gemini-2.5-flash"
```

## 2. Align the application tables and private storage bucket

Open the Supabase **SQL Editor**, paste the complete contents of [`../supabase/schema.sql`](../supabase/schema.sql), and run it as the project administrator. The script creates:

- `profiles`
- `resumes`
- `cover_letters`

Existing tables and rows are retained. The migration adds the columns used by the app, creates owner-only RLS policies and authenticated-role grants, and configures the private `resume-documents` bucket. Profile rows use `id = user_id = auth.uid()` for the default account profile. Profile details (including education, experience, skills, projects, and certifications) are stored in the `profile_data` JSONB column. Resume and cover-letter rows contain private Storage metadata.

The app counts each table with the authenticated user's UUID filter and exact-count queries; an empty table produces zero. Recent documents are read from `resumes` and `cover_letters`. The script is designed to be repeatable and non-destructive; review it and back up the project before applying schema changes. If a prior version created a `documents` table, its rows remain untouched and are not included in the new dashboard until manually migrated.

After running the SQL, inspect **Table Editor → profiles/resumes/cover_letters → Policies**. Confirm RLS is enabled and each table has an authenticated owner policy. Existing broad policies are additionally constrained by the script's restrictive owner policies. Do not disable RLS.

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

- Profiles are upserted by the authenticated UUID, so first login creates at most one default account profile; subsequent login loads that row. Additional resume profiles continue to use separate profile IDs under the same `user_id`.
- Profile sections are persisted in the profile's `profile_data` JSONB field.
- Deleting a profile removes only that profile row; its data is stored in that row. Saved document metadata remains.
- Each PDF/DOCX file is separately stored in the private bucket. Dashboard generation totals group files with the same `generation_id`; saved-document totals count individual files.
- The app checks `user_id` in its database queries in addition to relying on RLS. Do not disable RLS or replace the public anon key with a service-role key.
- Configure backups, email deliverability, password policies, and production monitoring in Supabase according to the deployment's requirements.
- Automated tests use mocked responses. Verify registration, confirmation, password reset, storage, and RLS isolation in a non-production Supabase project using two test accounts before launch.
