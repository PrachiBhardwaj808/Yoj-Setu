# app/routers/assistant.py
#
# Production API Router for AI Scheme Sathi Assistant.
# Supports persistent multi-turn conversations (PostgreSQL), follow-up contextualization,
# LlamaIndex RAG retrieval, and grounded Google Gemini responses.

import logging
import time
from collections import defaultdict, deque
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.dao import chat_dao, citizen_profile_dao
from app.services import ai_service, auth_service, rag_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["Assistant"])
_optional_bearer = HTTPBearer(auto_error=False)
_rate_buckets: Dict[str, deque] = defaultdict(deque)
RATE_LIMIT_PER_MINUTE = 30


def _enforce_rate_limit(key: str) -> None:
    now = time.monotonic()
    bucket = _rate_buckets[key]
    while bucket and (now - bucket[0]) > 60.0:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT_PER_MINUTE:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many assistant requests. Please wait a moment before trying again.",
        )
    bucket.append(now)


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, description="Citizen inquiry message")
    language: Optional[str] = Field("en", description="Preferred response language")
    conversation_id: Optional[str] = Field(None, description="Existing persistent conversation ID")
    persist: Optional[bool] = Field(True, description="Persist messages for authenticated users")
    history: Optional[List[Dict[str, Any]]] = Field(None, description="Optional recent conversation turns")
    user_profile: Optional[Dict[str, Any]] = Field(None, description="Optional user demographic profile")


def _resolve_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials],
) -> Optional[Dict[str, Any]]:
    if not credentials or not credentials.credentials:
        return None
    try:
        payload = auth_service.decode_token(credentials.credentials)
        user_id_raw = payload.get("sub")
        if not user_id_raw:
            return None
        return {"id": int(user_id_raw)}
    except Exception:
        return None


@router.post("/chat")
def assistant_chat(
    req: ChatMessageRequest,
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
):
    """
    Conversational AI Assistant Endpoint.
    Retrieves relevant scheme records via LlamaIndex + pgvector, contextualizes follow-up
    questions, and generates grounded answers using Google Gemini (or deterministic fallback).
    """
    msg = req.message.strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Inquiry message cannot be empty.")

    auth_user = _resolve_optional_user(credentials)
    user_id = auth_user["id"] if auth_user else None
    client_host = request.client.host if request.client else "unknown"
    _enforce_rate_limit(f"user:{user_id}" if user_id is not None else f"ip:{client_host}")

    effective_profile = req.user_profile
    if effective_profile is None and user_id is not None:
        try:
            effective_profile = citizen_profile_dao.get_profile_by_user_id(user_id)
        except Exception:
            effective_profile = None

    active_conv_id = req.conversation_id
    history = list(req.history or [])

    if user_id is not None and req.persist:
        try:
            if active_conv_id:
                conv = chat_dao.get_conversation(active_conv_id, user_id)
                if not conv:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Conversation not found or unauthorized access.",
                    )
                if not history:
                    db_msgs = chat_dao.get_messages(active_conv_id, user_id, limit=12)
                    history = [{"role": m["role"], "text": m["content"]} for m in db_msgs]
            else:
                conv = chat_dao.create_conversation(
                    user_id=user_id,
                    title=msg[:60],
                    language=req.language or "en",
                )
                active_conv_id = conv["conversation_id"]
        except HTTPException:
            raise
        except Exception as exc:
            logger.debug("Chat persistence unavailable (%s); continuing statelessly.", exc)
            active_conv_id = None

    result = ai_service.generate_assistant_reply(
        message=msg,
        language=req.language or "en",
        history=history,
        user_profile=effective_profile,
    )

    if user_id is not None and req.persist and active_conv_id:
        try:
            chat_dao.add_message(active_conv_id, "user", msg)
            chat_dao.add_message(
                active_conv_id,
                "assistant",
                result["reply"],
                sources=result.get("matched_schemes") or [],
            )
        except Exception as exc:
            logger.debug("Could not persist chat messages (%s).", exc)

    result["conversation_id"] = active_conv_id
    return result


@router.get("/conversations")
def list_conversations(current_user: dict = Depends(auth_service.get_current_user)):
    """Lists all persistent conversations owned by the authenticated user."""
    return chat_dao.list_conversations(current_user["id"])


@router.get("/conversations/{conversation_id}")
def get_conversation_detail(
    conversation_id: str,
    current_user: dict = Depends(auth_service.get_current_user),
):
    """Returns conversation metadata and ordered messages, strictly scoped to the owner."""
    conv = chat_dao.get_conversation(conversation_id, current_user["id"])
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or unauthorized access.",
        )
    messages = chat_dao.get_messages(conversation_id, current_user["id"])
    return {**conv, "messages": messages}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    current_user: dict = Depends(auth_service.get_current_user),
):
    """Deletes a conversation owned by the authenticated user."""
    deleted = chat_dao.delete_conversation(conversation_id, current_user["id"])
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or unauthorized access.",
        )
    return {"message": "Conversation deleted successfully."}


@router.post("/sync-embeddings")
def sync_scheme_embeddings(admin_user: dict = Depends(auth_service.require_admin)):
    """
    Synchronizes active scheme embeddings in Supabase pgvector via LlamaIndex.
    Requires administrator privileges.
    """
    try:
        stats = rag_service.sync_scheme_embeddings()
        return {"status": "success", "stats": stats}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Embedding sync failed: {exc}")
