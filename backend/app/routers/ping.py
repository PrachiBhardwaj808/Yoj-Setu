# app/routers/ping.py
#
# Health-check router for Yojsetu (service and PostgreSQL connectivity).
# Mounted under /api and root in main.py -> exposes /api/ping, /ping, /api/health/db, /health/db.

from fastapi import APIRouter, HTTPException, status
from app.db import ping_db, get_active_engine

router = APIRouter(tags=["Health"])


@router.get("/ping")
def ping():
    """
    Health-check endpoint.
    Returns plain string 'pong' indicating backend service operational health.
    """
    return "pong"


@router.get("/health/db")
def health_db():
    """Verifies live connectivity to Supabase PostgreSQL."""
    try:
        ok = ping_db()
        return {
            "status": "healthy" if ok else "unhealthy",
            "engine": get_active_engine(),
        }
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"PostgreSQL health check failed: {exc}",
        )
