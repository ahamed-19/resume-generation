
import os
import streamlit as st
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

def get_supabase_client():
    url = st.secrets.get("SUPABASE_URL") or os.getenv("SUPABASE_URL")
    key = st.secrets.get("SUPABASE_KEY") or os.getenv("SUPABASE_KEY")

    if not url or not key:
        raise RuntimeError("Supabase configuration is missing.")

    return create_client(url, key)
