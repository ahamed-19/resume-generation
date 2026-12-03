# Installation guide

## Requirements

- Python 3.12
- Streamlit 1.68 or later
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

For local development, edit `.env` and set `GEMINI_API_KEY` to your own key. Do not commit `.env`. For Streamlit Community Cloud, add `GEMINI_API_KEY` under the deployed app's **Settings → Secrets**. Optionally set `GEMINI_MODEL` in the environment or secrets; it defaults to `gemini-2.5-flash`.

Run the app:

```powershell
python -m streamlit run app.py
```

Run tests:

```powershell
python -m unittest discover -s tests -v
```

Without a key, profile editing and document export remain available; AI actions display a configuration message instead of returning pretend content.
