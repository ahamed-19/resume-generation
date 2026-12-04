# Installation guide

## Requirements

- Python 3.12
- Streamlit 1.68 or later
- A Supabase project URL and anon/publishable key for authentication and persistence
- A Google Gemini API key for AI features

## Windows PowerShell

From the project directory, create or activate a virtual environment outside Git's tracked source:

```powershell
if (-not (Test-Path .venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env } else { Write-Host ".env already exists; leaving it unchanged." }
```

For local development, set `SUPABASE_URL`, either `SUPABASE_PUBLISHABLE_KEY` or `SUPABASE_ANON_KEY`, and `GEMINI_API_KEY` in `.env`. Never use the Supabase service-role key. Do not commit `.env`. For Streamlit Community Cloud, add these values under the deployed app's **Settings → Secrets**; the same secrets/configuration may contain `GEMINI_MODEL`, which defaults to `gemini-2.5-flash`.

Apply [`../supabase/schema.sql`](../supabase/schema.sql) in the Supabase SQL Editor and complete the Auth redirect and email-template setup in [the Supabase setup guide](supabase_setup.md) before signing in.

Run the app:

```powershell
python -m streamlit run app.py
```

Run tests:

```powershell
python -m unittest discover -s tests -v
```

Without a Gemini key, AI actions display a configuration message instead of returning pretend content. Supabase must be configured for authentication, profile persistence, and saved documents.
