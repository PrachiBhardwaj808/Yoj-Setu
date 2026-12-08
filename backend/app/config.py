# app/config.py
#
# Loads environment variables from backend/.env

import os
import warnings
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, ".env"))

# PostgreSQL / Supabase Connection Config
# Required: PostgreSQL connection URI via DATABASE_URL
DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
DB_POOL_MIN_SIZE: int = int(os.getenv("DB_POOL_MIN_SIZE", "1"))
DB_POOL_MAX_SIZE: int = int(os.getenv("DB_POOL_MAX_SIZE", "10"))
DB_CONNECT_TIMEOUT: int = int(os.getenv("DB_CONNECT_TIMEOUT", "10"))
DB_SSL_MODE: str = os.getenv("DB_SSL_MODE", "require").strip()

# CORS Config
CORS_ALLOWED_ORIGINS: list[str] = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    ).split(",")
    if origin.strip()
]

# JWT Config
JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "").strip()
if not JWT_SECRET_KEY:
    import secrets as _secrets
    JWT_SECRET_KEY = _secrets.token_hex(32)
    warnings.warn(
        "JWT_SECRET_KEY is not set in backend/.env — using an ephemeral key for this process. "
        "Set JWT_SECRET_KEY in backend/.env to keep sessions valid across restarts.",
        stacklevel=1,
    )
JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# OTP Config
# NOTE: OTP_DEMO_MODE=true is strictly for development/demo use (issues fixed demo OTP 123456
# without calling external SMS/email providers). Set OTP_DEMO_MODE=false in production.
OTP_DEMO_MODE: bool = os.getenv("OTP_DEMO_MODE", "true").lower() in ("true", "1", "yes")
OTP_DEMO_CODE: str = os.getenv("OTP_DEMO_CODE", "123456").strip() or "123456"
OTP_DEV_MODE: bool = os.getenv("OTP_DEV_MODE", "true").lower() in ("true", "1", "yes")
OTP_EXPIRY_SECONDS: int = int(os.getenv("OTP_EXPIRY_SECONDS", "300"))
OTP_RESEND_COOLDOWN_SECONDS: int = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60"))
OTP_MAX_ATTEMPTS: int = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))
OTP_HASH_SALT: str = os.getenv("OTP_HASH_SALT", "yojsetu_otp_salt_dev")

# SMS Config
SMS_PROVIDER: str = os.getenv("SMS_PROVIDER", "development")
SMS_API_KEY: str = os.getenv("SMS_API_KEY", "")
SMS_SENDER_ID: str = os.getenv("SMS_SENDER_ID", "")

# Scheme & AI Config
SCHEME_PROVIDER: str = os.getenv("SCHEME_PROVIDER", "mock").strip().lower()
MYSCHEME_API_BASE_URL: str = os.getenv("MYSCHEME_API_BASE_URL", "https://api.myscheme.gov.in").strip().rstrip("/")
MYSCHEME_API_KEY: str = os.getenv("MYSCHEME_API_KEY", "").strip()
MYSCHEME_SYNC_ENABLED: bool = os.getenv("MYSCHEME_SYNC_ENABLED", "false").lower() in ("true", "1", "yes")
MYSCHEME_SYNC_INTERVAL_HOURS: int = int(os.getenv("MYSCHEME_SYNC_INTERVAL_HOURS", "24"))
DOCUMENT_PROVIDER: str = os.getenv("DOCUMENT_PROVIDER", "mock")
SUBMISSION_PROVIDER: str = os.getenv("SUBMISSION_PROVIDER", "mock")
AI_PROVIDER: str = os.getenv("AI_PROVIDER", "mock").strip().lower()
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"

# LlamaIndex RAG & Embedding Config
EMBEDDING_PROVIDER: str = os.getenv("EMBEDDING_PROVIDER", "huggingface").strip().lower()
EMBEDDING_MODEL: str = os.getenv(
    "EMBEDDING_MODEL",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
).strip()
EMBEDDING_DIM: int = int(os.getenv("EMBEDDING_DIM", "384"))
RAG_TOP_K: int = int(os.getenv("RAG_TOP_K", "4"))
RAG_SCORE_THRESHOLD: float = float(os.getenv("RAG_SCORE_THRESHOLD", "0.25"))
