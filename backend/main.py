# main.py — FastAPI application entry point (PostgreSQL / Supabase)

from contextlib import asynccontextmanager
from fastapi import FastAPI, APIRouter
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ALLOWED_ORIGINS
from app.db import init_db_engine, close_pool
from app.migrations import run_migrations
from app.routers import ping, auth, schemes, profile, applications, documents, assistant


def init_database():
    """Runs PostgreSQL schema migrations and seeds initial scheme data if empty."""
    run_migrations()
    try:
        from app.services.scheme_ingestion_service import seed_schemes_if_empty
        seed_schemes_if_empty()
    except Exception as seed_err:
        print(f"[startup] [WARN] Scheme seeding deferred: {seed_err}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db_engine()
        init_database()
        print("[startup] [OK] Supabase PostgreSQL pool and migrations initialized.")
    except Exception as e:
        print(f"[startup] [WARN] Database startup initialization incomplete: {e}")
    yield
    try:
        close_pool()
    except Exception:
        pass


app = FastAPI(
    title="Yojsetu API",
    description="AI-powered Government Scheme Discovery & Eligibility Platform backed by Supabase PostgreSQL",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── STANDARDIZED API ROUTES (/api/*) ─────────────────────────────────────────
api_router = APIRouter(prefix="/api")
api_router.include_router(ping.router)
api_router.include_router(auth.router)
api_router.include_router(schemes.router)
api_router.include_router(profile.router)
api_router.include_router(applications.router)
api_router.include_router(documents.router)
api_router.include_router(assistant.router)
app.include_router(api_router)

# ─── COMPATIBILITY ROOT ROUTES (unprefixed) ───────────────────────────────────
app.include_router(ping.router)
app.include_router(auth.router)
app.include_router(schemes.router)
app.include_router(profile.router)
app.include_router(applications.router)
app.include_router(documents.router)
app.include_router(assistant.router)
