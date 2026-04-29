"""
Configuration module for the AI Blog Generator + QC Engine.
Loads environment variables and defines default settings.
Supports both .env (local) and st.secrets (Streamlit Cloud).
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Explicitly load .env from the project root (same dir as config.py)
_env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=_env_path, override=True)

# ── Gemini Configuration ─────────────────────────────────────────────
# Works with both .env (local) and Streamlit Cloud secrets (injected as env vars)
def _get_secret(key: str, default: str = "") -> str:
    """Read from env vars. On Streamlit Cloud, also check secrets.toml."""
    val = os.getenv(key, "")
    if val:
        return val
    # Try reading Streamlit secrets.toml if it exists
    try:
        import toml
        secrets_path = Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"
        if secrets_path.exists():
            data = toml.load(secrets_path)
            if key in data:
                return str(data[key])
    except Exception:
        pass
    return default

GEMINI_API_KEY = _get_secret("GEMINI_API_KEY", "")
GEMINI_MODEL = _get_secret("GEMINI_MODEL", "gemini-3.1-pro-preview")

# ── Generation Defaults ──────────────────────────────────────────────
DEFAULT_QUALITY_THRESHOLD = 9
MAX_ITERATIONS = 5
DEFAULT_MAX_IMAGES = 3
DEFAULT_NUM_SECTIONS = 5
DEFAULT_TONE = "professional"

# ── Blog Structure Defaults ──────────────────────────────────────────
DEFAULT_STRUCTURE = {
    "include_title": True,
    "include_subtitle": True,
    "include_tldr": True,
    "include_introduction": True,
    "include_anecdote": True,
    "include_visualization": True,
    "include_faq": True,
    "include_conclusion": True,
    "include_meta_description": True,
    "num_sections": DEFAULT_NUM_SECTIONS,
    "max_images": DEFAULT_MAX_IMAGES,
    "sections_base_instruction": "Write detailed, actionable sections with examples and insights.",
}

# ── QC Defaults ───────────────────────────────────────────────────────
DEFAULT_QC_WEIGHTS = {
    "seo": 1.0,
    "aeo": 1.0,
    "geo": 1.0,
    "aio": 1.0,
}

# ── Storage ───────────────────────────────────────────────────────────
STORAGE_DIR = os.path.join(os.path.dirname(__file__), "storage")
HISTORY_FILE = os.path.join(STORAGE_DIR, "history.json")
PROMPTS_FILE = os.path.join(STORAGE_DIR, "prompts.json")

# Ensure storage directory exists
os.makedirs(STORAGE_DIR, exist_ok=True)
