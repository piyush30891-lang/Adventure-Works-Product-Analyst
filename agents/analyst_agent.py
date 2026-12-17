import os
from openai import OpenAI

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").strip()
MODEL_NAME = os.getenv("LLM_MODEL", "openai/gpt-oss-20b").strip()

if not GROQ_API_KEY:
    try:
        import streamlit as st
        GROQ_API_KEY = str(st.secrets.get("GROQ_API_KEY", "")).strip()
        MODEL_NAME = str(st.secrets.get("LLM_MODEL", MODEL_NAME)).strip()
    except Exception:
        pass

if not GROQ_API_KEY:
    raise ValueError(
        "GROQ_API_KEY is missing. Add GROQ_API_KEY = \"gsk_...\" in Streamlit Cloud -> Settings -> Secrets and reboot the app."
    )

client = OpenAI(
    base_url=LLM_BASE_URL,
    api_key=GROQ_API_KEY,
    timeout=30.0,
)