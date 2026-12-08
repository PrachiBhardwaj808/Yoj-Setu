# app/routers/profile.py
#
# Production API Router for Citizen Profile management (PostgreSQL / Supabase).
# Enforces authenticated user scoping for multi-user isolation.

import logging
from fastapi import APIRouter, Depends, HTTPException
from typing import Dict, Any
from app.services import auth_service
from app.dao import citizen_profile_dao

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/profile", tags=["Citizen Profile"])


@router.get("")
@router.get("/me")
def get_my_profile(current_user: dict = Depends(auth_service.get_current_user)):
    """Fetches the citizen profile of the authenticated user without fabricating socioeconomic defaults."""
    try:
        user_id = current_user["id"]
        profile = citizen_profile_dao.get_profile_by_user_id(user_id)
        if not profile:
            return {
                "user_id": user_id,
                "full_name": current_user.get("full_name", ""),
                "phone": current_user.get("phone", ""),
                "email": current_user.get("email"),
                "state": "",
                "district": "",
                "annual_income": None,
                "annual_household_income": "",
                "occupation": "",
                "education": "",
                "social_category": "",
                "gender": "",
                "age": None,
                "date_of_birth": "",
                "rural_urban": "",
                "family_size": None,
                "children_count": None,
                "disability_status": "",
                "bpl_status": "",
                "minority_status": "",
            }
        return profile
    except Exception:
        logger.exception("Failed to load profile for user_id=%s", current_user.get("id"))
        raise HTTPException(status_code=500, detail="Failed to load profile.")


@router.put("")
@router.put("/me")
def update_my_profile(
    profile_data: Dict[str, Any],
    current_user: dict = Depends(auth_service.get_current_user),
):
    """
    Saves or updates the citizen profile in PostgreSQL.
    Ensures multi-user isolation by always using the authenticated user's ID.
    """
    if not isinstance(profile_data, dict):
        raise HTTPException(status_code=400, detail="Profile payload must be a JSON object.")
    try:
        user_id = current_user["id"]
        updated = citizen_profile_dao.upsert_profile(user_id, profile_data)
        return {"message": "Profile updated successfully", "profile": updated}
    except Exception:
        logger.exception("Failed to save profile for user_id=%s", current_user.get("id"))
        raise HTTPException(status_code=500, detail="Failed to save profile.")


@router.delete("")
@router.delete("/me")
def delete_my_profile(current_user: dict = Depends(auth_service.get_current_user)):
    """Deletes citizen profile for the current user."""
    try:
        user_id = current_user["id"]
        deleted = citizen_profile_dao.delete_profile(user_id)
        return {"message": "Profile deleted successfully", "deleted": deleted}
    except Exception:
        logger.exception("Failed to delete profile for user_id=%s", current_user.get("id"))
        raise HTTPException(status_code=500, detail="Failed to delete profile.")
