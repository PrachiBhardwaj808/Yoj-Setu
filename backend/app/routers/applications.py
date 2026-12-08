# app/routers/applications.py
#
# Production API Router for Scheme Application Tracking (PostgreSQL / Supabase).
# Scoped strictly to the authenticated user for data isolation.

import logging
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from app.services import auth_service
from app.dao import application_dao

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/applications", tags=["Applications"])

VALID_STATUSES = {
    "planning",
    "interested",
    "checking_eligibility",
    "preparing_documents",
    "ready_to_apply",
    "applied_by_user",
    "completed",
}


class CreateApplicationRequest(BaseModel):
    external_scheme_id: str
    status: Optional[str] = "planning"
    metadata: Optional[Dict[str, Any]] = None
    scheme_id: Optional[int] = None


class UpdateApplicationStatusRequest(BaseModel):
    status: str
    applied_date: Optional[str] = None


@router.get("", response_model=List[Dict[str, Any]])
def list_my_applications(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by tracking status"),
    search: Optional[str] = Query(None, description="Search by scheme name or external ID"),
    limit: Optional[int] = Query(None, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(auth_service.get_current_user),
):
    """Lists scheme applications for the authenticated user."""
    try:
        return application_dao.get_applications_by_user_id(
            current_user["id"],
            status_filter=status_filter,
            search=search,
            limit=limit,
            offset=offset,
        )
    except Exception:
        logger.exception("Failed to load applications for user_id=%s", current_user.get("id"))
        raise HTTPException(status_code=500, detail="Failed to load applications.")


@router.get("/summary")
def get_my_application_summary(current_user: dict = Depends(auth_service.get_current_user)):
    """Returns SQL aggregate counts for the authenticated user's tracked applications."""
    try:
        return application_dao.get_application_summary(current_user["id"])
    except Exception:
        logger.exception("Failed to compute application summary for user_id=%s", current_user.get("id"))
        raise HTTPException(status_code=500, detail="Failed to compute application summary.")


@router.post("", status_code=status.HTTP_201_CREATED)
def create_application(
    req: CreateApplicationRequest,
    current_user: dict = Depends(auth_service.get_current_user),
):
    """Tracks a new scheme application for the authenticated citizen."""
    target_status = req.status or "planning"
    if target_status not in VALID_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported status '{target_status}'. Allowed: {sorted(VALID_STATUSES)}",
        )
    if not req.external_scheme_id or not req.external_scheme_id.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="external_scheme_id is required.")
    try:
        return application_dao.create_application(
            user_id=current_user["id"],
            external_scheme_id=req.external_scheme_id.strip(),
            status=target_status,
            metadata=req.metadata,
            scheme_id=req.scheme_id,
        )
    except Exception:
        logger.exception("Failed to create application for user_id=%s", current_user.get("id"))
        raise HTTPException(status_code=500, detail="Failed to create application.")


@router.get("/{application_id}")
def get_application(
    application_id: str,
    current_user: dict = Depends(auth_service.get_current_user),
):
    """Retrieves a single application, ensuring multi-user isolation."""
    app = application_dao.get_application_by_id(application_id, current_user["id"])
    if not app:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found or unauthorized access.",
        )
    return app


@router.put("/{application_id}")
@router.patch("/{application_id}")
def update_application(
    application_id: str,
    req: UpdateApplicationStatusRequest,
    current_user: dict = Depends(auth_service.get_current_user),
):
    """Updates status or details of a tracked application owned by the user."""
    if req.status not in VALID_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported status '{req.status}'. Allowed: {sorted(VALID_STATUSES)}",
        )
    updated = application_dao.update_application_status(
        application_id=application_id,
        user_id=current_user["id"],
        status=req.status,
        applied_date=req.applied_date,
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found or unauthorized access.",
        )
    return updated


@router.delete("/{application_id}")
def delete_application(
    application_id: str,
    current_user: dict = Depends(auth_service.get_current_user),
):
    """Deletes an application owned by the user."""
    success = application_dao.delete_application(application_id, current_user["id"])
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found or unauthorized access.",
        )
    return {"message": "Application deleted successfully"}
