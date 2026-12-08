# main.py — FastAPI application entry point (PostgreSQL / Supabase)

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, APIRouter
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ALLOWED_ORIGINS, MYSCHEME_SYNC_ENABLED, MYSCHEME_SYNC_INTERVAL_HOURS
from app.db import init_db_engine, close_pool
from app.migrations import run_migrations
from app.routers import ping, auth, schemes, profile, applications, documents, assistant

logger = logging.getLogger(__name__)


def init_database():
    """Runs PostgreSQL schema migrations and seeds initial scheme data if empty."""
    run_migrations()
    try:
        from app.services.scheme_ingestion_service import seed_schemes_if_empty
        seed_schemes_if_empty()
    except Exception as seed_err:
        print(f"[startup] [WARN] Scheme seeding deferred: {seed_err}")


async def _scheduled_scheme_sync_loop():
    """Background 24-hour scheme synchronization loop (enabled via MYSCHEME_SYNC_ENABLED=true)."""
    interval_seconds = max(3600, int(MYSCHEME_SYNC_INTERVAL_HOURS) * 3600)
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            from app.services.scheme_ingestion_service import sync_schemes

            result = await asyncio.to_thread(sync_schemes, "scheduler_24h", True)
            logger.info("[scheduler] 24h scheme sync completed: %s", result)
        except Exception as exc:
            logger.error("[scheduler] 24h scheme sync failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    sync_task = None
    try:
        init_db_engine()
        if os.getenv("AUTO_RUN_MIGRATIONS", "false").lower() in ("true", "1", "yes"):
            init_database()
        else:
            print("[startup] [OK] Supabase PostgreSQL pool initialized (run `python migrate.py` for pending migrations).")
        if MYSCHEME_SYNC_ENABLED:
            sync_task = asyncio.create_task(_scheduled_scheme_sync_loop())
            print(f"[startup] [OK] Scheduled scheme sync active (every {MYSCHEME_SYNC_INTERVAL_HOURS}h).")
    except Exception as e:
        print(f"[startup] [WARN] Database startup initialization incomplete: {e}")
    yield
    if sync_task is not None:
        sync_task.cancel()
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
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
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
