# app/routers/ping.py
#
# Health-check router for Yojsetu (service and PostgreSQL connectivity).
# Mounted under /api and root in main.py -> exposes /api/ping, /ping, /api/health/db, /health/db.

import logging
from fastapi import APIRouter, HTTPException, status
from app.db import ping_db, get_active_engine

logger = logging.getLogger(__name__)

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
    except Exception:
        logger.exception("PostgreSQL health check failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connectivity check failed.",
        )
