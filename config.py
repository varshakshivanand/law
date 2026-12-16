"""
AEGIS LAW - Configuration File
Central configuration settings for application, paths, auth, and AI.
"""

import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

# Base Paths
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Directories
DATA_DIR = BASE_DIR / "data"
LEGAL_DOCS_DIR = DATA_DIR / "legal_documents"
CHROMA_DB_DIR = DATA_DIR / "chroma_db"
UPLOADS_DIR = DATA_DIR / "uploads"
DATABASE_PATH = DATA_DIR / "aegis_law.db"
JWT_SECRET_FILE = DATA_DIR / ".jwt_secret"
FRONTEND_DIR = BASE_DIR / "frontend"

for directory in [DATA_DIR, LEGAL_DOCS_DIR, CHROMA_DB_DIR, UPLOADS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# Application Settings
APP_NAME = "AEGIS LAW"
APP_TAGLINE = "AI-Powered Legal Information & Assistance System"
APP_VERSION = "2.4.0"
DEBUG = os.getenv("DEBUG", "False").lower() == "true"
PORT = int(os.getenv("PORT", "8000"))
HOST = os.getenv("HOST", "127.0.0.1")

# CORS & Upload Security Limits
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000").split(",")
    if origin.strip()
]
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))  # 10 MB
MAX_AUDIO_UPLOAD_BYTES = int(os.getenv("MAX_AUDIO_UPLOAD_BYTES", str(15 * 1024 * 1024)))  # 15 MB
WHISPER_MODEL_ID = os.getenv("WHISPER_MODEL_ID", "openai/whisper-tiny")

# Authentication & Security
_INSECURE_PLACEHOLDER_KEYS = {
    "",
    "aegis-law-super-secure-production-secret-key-2026",
    "change-me",
}

def _load_or_generate_secret_key() -> str:
    env_key = os.getenv("SECRET_KEY", "").strip()
    if env_key and env_key not in _INSECURE_PLACEHOLDER_KEYS:
        return env_key
    if JWT_SECRET_FILE.exists():
        stored = JWT_SECRET_FILE.read_text(encoding="utf-8").strip()
        if len(stored) >= 32:
            return stored
    generated = secrets.token_hex(32)
    JWT_SECRET_FILE.write_text(generated, encoding="utf-8")
    return generated

SECRET_KEY = _load_or_generate_secret_key()
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))  # 24 hours

# AI & RAG Settings
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
CHROMA_COLLECTION_NAME = "aegis_legal_knowledge_base"
RAG_TOP_K = 4
MAX_CHUNK_SIZE = 600
CHUNK_OVERLAP = 120

# Supported Languages
SUPPORTED_LANGUAGES = {
    "en": {"code": "en", "name": "English", "locale": "en-IN", "label": "English"},
    "hi": {"code": "hi", "name": "Hindi", "locale": "hi-IN", "label": "हिंदी"},
    "kn": {"code": "kn", "name": "Kannada", "locale": "kn-IN", "label": "ಕನ್ನಡ"},
}
DEFAULT_LANGUAGE = "en"

# Mandatory Legal Disclaimer
LEGAL_DISCLAIMER = (
    "AEGIS LAW provides preliminary legal information and awareness for educational purposes. "
    "It does not provide professional legal advice and is not a substitute for a qualified lawyer. "
    "Always verify legal information using official sources before making legal decisions."
)

