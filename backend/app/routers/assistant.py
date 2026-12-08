# app/routers/assistant.py
#
# Production API Router for AI Scheme Sathi Assistant.
# Keeps LLM/AI credentials secure on the backend and delegates generation to ai_service.

from typing import Optional, Dict, Any, List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import ai_service

router = APIRouter(prefix="/assistant", tags=["Assistant"])


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, description="Citizen inquiry message")
    language: Optional[str] = Field("en", description="Preferred response language")
    history: Optional[List[Dict[str, Any]]] = Field(None, description="Optional recent conversation turns")
    user_profile: Optional[Dict[str, Any]] = Field(None, description="Optional user demographic profile")


@router.post("/chat")
def assistant_chat(req: ChatMessageRequest):
    """
    Conversational AI Assistant Endpoint.
    Uses the configured AI provider (Google Gemini or mock fallback) exclusively on the backend.
    """
    msg = req.message.strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Inquiry message cannot be empty.")

    return ai_service.generate_assistant_reply(
        message=msg,
        language=req.language or "en",
        history=req.history,
        user_profile=req.user_profile,
    )
