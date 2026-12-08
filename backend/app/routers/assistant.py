# app/routers/assistant.py
#
# Production API Router for AI Scheme Sathi Assistant.
# Keeps LLM/AI credentials secure on the backend and delegates RAG + generation to ai_service.

from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.dao import citizen_profile_dao
from app.services import ai_service, auth_service, rag_service

router = APIRouter(prefix="/assistant", tags=["Assistant"])
_optional_bearer = HTTPBearer(auto_error=False)


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, description="Citizen inquiry message")
    language: Optional[str] = Field("en", description="Preferred response language")
    history: Optional[List[Dict[str, Any]]] = Field(None, description="Optional recent conversation turns")
    user_profile: Optional[Dict[str, Any]] = Field(None, description="Optional user demographic profile")


def _resolve_optional_profile(
    req_profile: Optional[Dict[str, Any]],
    credentials: Optional[HTTPAuthorizationCredentials],
) -> Optional[Dict[str, Any]]:
    if req_profile:
        return req_profile
    if not credentials or not credentials.credentials:
        return None
    try:
        payload = auth_service.decode_token(credentials.credentials)
        user_id_raw = payload.get("sub")
        if not user_id_raw:
            return None
        return citizen_profile_dao.get_profile_by_user_id(int(user_id_raw))
    except Exception:
        return None


@router.post("/chat")
def assistant_chat(
    req: ChatMessageRequest,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
):
    """
    Conversational AI Assistant Endpoint.
    Retrieves relevant scheme records via LlamaIndex + pgvector and generates a grounded
    response using Google Gemini (or deterministic fallback when unconfigured).
    """
    msg = req.message.strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Inquiry message cannot be empty.")

    effective_profile = _resolve_optional_profile(req.user_profile, credentials)
    return ai_service.generate_assistant_reply(
        message=msg,
        language=req.language or "en",
        history=req.history,
        user_profile=effective_profile,
    )


@router.post("/sync-embeddings")
def sync_scheme_embeddings(current_user: dict = Depends(auth_service.get_current_user)):
    """
    Synchronizes active scheme embeddings in Supabase pgvector via LlamaIndex.
    Requires authentication.
    """
    try:
        stats = rag_service.sync_scheme_embeddings()
        return {"status": "success", "stats": stats}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Embedding sync failed: {exc}")
