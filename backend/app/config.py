# app/config.py
#
# Loads environment variables from backend/.env

import os
import secrets as _secrets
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

# CORS Config (never allow wildcard '*' with credentials)
CORS_ALLOWED_ORIGINS: list[str] = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    ).split(",")
    if origin.strip() and origin.strip() != "*"
]

# JWT Config
_ALLOWED_JWT_ALGORITHMS = {"HS256", "HS384", "HS512"}
_raw_jwt_secret = os.getenv("JWT_SECRET_KEY", "").strip()
if not _raw_jwt_secret or _raw_jwt_secret.startswith("CHANGE_ME") or len(_raw_jwt_secret) < 32:
    JWT_SECRET_KEY: str = _secrets.token_hex(32)
    warnings.warn(
        "JWT_SECRET_KEY is missing, placeholder, or shorter than 32 chars — using an ephemeral key for this process. "
        "Set a strong random JWT_SECRET_KEY in backend/.env.",
        stacklevel=1,
    )
else:
    JWT_SECRET_KEY = _raw_jwt_secret

_raw_alg = os.getenv("JWT_ALGORITHM", "HS256").strip().upper()
if _raw_alg not in _ALLOWED_JWT_ALGORITHMS:
    warnings.warn(f"Unsupported JWT_ALGORITHM '{_raw_alg}'; falling back to HS256.", stacklevel=1)
    JWT_ALGORITHM: str = "HS256"
else:
    JWT_ALGORITHM = _raw_alg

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

_raw_otp_salt = os.getenv("OTP_HASH_SALT", "").strip()
if not _raw_otp_salt or _raw_otp_salt.startswith("CHANGE_ME"):
    OTP_HASH_SALT: str = "yojsetu_otp_salt_dev" if OTP_DEV_MODE else _secrets.token_hex(16)
    if not OTP_DEV_MODE:
        warnings.warn(
            "OTP_HASH_SALT is missing or placeholder while OTP_DEV_MODE=false; using an ephemeral salt.",
            stacklevel=1,
        )
else:
    OTP_HASH_SALT = _raw_otp_salt

# SMS Config
SMS_PROVIDER: str = os.getenv("SMS_PROVIDER", "development").strip().lower()
SMS_API_KEY: str = os.getenv("SMS_API_KEY", "")
SMS_SENDER_ID: str = os.getenv("SMS_SENDER_ID", "")

# Scheme & AI Config
SCHEME_PROVIDER: str = os.getenv("SCHEME_PROVIDER", "mock").strip().lower()
MYSCHEME_API_BASE_URL: str = os.getenv("MYSCHEME_API_BASE_URL", "https://api.myscheme.gov.in").strip().rstrip("/")
MYSCHEME_API_KEY: str = os.getenv("MYSCHEME_API_KEY", "").strip()
MYSCHEME_SYNC_ENABLED: bool = os.getenv("MYSCHEME_SYNC_ENABLED", "false").lower() in ("true", "1", "yes")
MYSCHEME_SYNC_INTERVAL_HOURS: int = int(os.getenv("MYSCHEME_SYNC_INTERVAL_HOURS", "24"))
DOCUMENT_PROVIDER: str = os.getenv("DOCUMENT_PROVIDER", "mock").strip().lower()
SUBMISSION_PROVIDER: str = os.getenv("SUBMISSION_PROVIDER", "mock").strip().lower()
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
