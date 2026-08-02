from __future__ import annotations
import os
from pathlib import Path
from dotenv import load_dotenv
from datetime import timedelta

# ─────────────────────────────
# ENVIRONMENT SETUP
# ─────────────────────────────

# Locate the Backend folder (parent of /app).
APP_DIR = Path(__file__).resolve().parent
BASE_DIR = APP_DIR.parent
ENV_PATH = BASE_DIR / ".env"

# Local development may use Backend/.env. Cloud values should be configured
# in the service environment and take precedence over this file.
load_dotenv(ENV_PATH)

# ─────────────────────────────
# CORE SETTINGS
# ─────────────────────────────

# Put mutable data outside the source tree. Set DATA_DIR to the path of the
# persistent Chabokan disk (for example /data) before collecting participants.
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).expanduser()
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{DATA_DIR / 'app.db'}",
)

STATIC_DIR = APP_DIR / "static"
REMINDERS_DIR = Path(
    os.getenv("REMINDERS_DIR", str(DATA_DIR / "reminders"))
).expanduser()
REMINDERS_DIR.mkdir(parents=True, exist_ok=True)

FLUTTER_WEB_DIR = Path(
    os.getenv("FLUTTER_WEB_DIR", str(BASE_DIR / "web"))
).expanduser()

# ─────────────────────────────
# LLM PROVIDER + MODELS
# ─────────────────────────────
# Every model the app uses is named HERE and nowhere else, so switching
# provider or model is a .env change rather than a hunt through the code.
# (A missed model name fails silently into a fallback — the chatbot serves
# canned questions, images never generate — so keep this the single source.)

# AVALAI_API_KEY takes precedence (AvalAI's own docs use that name); falls
# back to OPENAI_API_KEY so nothing breaks when calling OpenAI directly.
OPENAI_API_KEY = os.getenv("AVALAI_API_KEY") or os.getenv("OPENAI_API_KEY")

# Set OPENAI_BASE_URL to use an OpenAI-COMPATIBLE gateway instead of OpenAI
# directly — for AvalAI (access from Iran) that is:
#     OPENAI_BASE_URL=https://api.avalai.ir/v1
# Leave unset for stock OpenAI.
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.avalai.ir/v1")

# Guided EFT chatbot — ~12 calls per participant, the bulk of token spend.
CHAT_MODEL = os.getenv("CHAT_MODEL", "gpt-5-mini")

# Writes the image prompts + Persian cues from the confirmed episode.
PROMPT_MODEL = os.getenv("PROMPT_MODEL", "gpt-5-mini")

# Generates the reminder images themselves.
IMAGE_MODEL = os.getenv("IMAGE_MODEL", "gpt-image-2")


def openai_client():
    """The app's single OpenAI-client factory: applies OPENAI_BASE_URL so
    every call site reaches the same provider. Returns None when no key is
    configured (callers fall back to non-LLM behaviour)."""
    if not OPENAI_API_KEY:
        return None
    try:
        from openai import OpenAI
    except Exception:
        return None
    try:
        return OpenAI(
            api_key=OPENAI_API_KEY,
            base_url=OPENAI_BASE_URL,
            timeout=180,
            max_retries=0,
        )
    except Exception:
        return None


# JWT / Auth settings
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
SECRET_KEY = os.getenv("SECRET_KEY", "development-only-change-me")
if ENVIRONMENT == "production" and SECRET_KEY == "development-only-change-me":
    raise RuntimeError("SECRET_KEY must be configured in production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

# Expiry (in minutes)

ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 120))
ACCESS_TOKEN_EXPIRE_DELTA = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

# ─────────────────────────────
# OTHER OPTIONAL SETTINGS
# ─────────────────────────────

APP_NAME = os.getenv("APP_NAME", "moirai Research Backend")
DEBUG_MODE = os.getenv("DEBUG_MODE", "False").lower() == "true"

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://localhost:5000,http://localhost:8000",
    ).split(",")
    if origin.strip()
]

# ─────────────────────────────
# RESEARCH CONDITIONS
# ─────────────────────────────
# Fraction of triggers assigned the NEUTRAL condition (0.0 = everything
# personalized). Change here (or via env) when the neutral arm is added.
NEUTRAL_RATIO = float(os.getenv("NEUTRAL_RATIO", "0.0"))

# Key required by GET /api/research/export (change before deployment!)
ADMIN_EXPORT_KEY = os.getenv("ADMIN_EXPORT_KEY", "development-export-key")
if ENVIRONMENT == "production" and ADMIN_EXPORT_KEY == "development-export-key":
    raise RuntimeError("ADMIN_EXPORT_KEY must be configured in production")
