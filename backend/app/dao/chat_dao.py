# app/dao/chat_dao.py
#
# Raw SQL operations for persistent, user-scoped chatbot conversations and messages.

import json
import uuid
from typing import Any, Dict, List, Optional

from app.db import get_connection


def create_conversation(
    user_id: int,
    title: str = "New Conversation",
    language: str = "en",
    conversation_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Creates a new persistent conversation owned by `user_id`."""
    conv_id = conversation_id or f"CONV-{uuid.uuid4().hex[:12].upper()}"
    clean_title = (title or "New Conversation").strip()[:255] or "New Conversation"
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            INSERT INTO chat_conversations (conversation_id, user_id, title, language)
            VALUES (%s, %s, %s, %s)
            RETURNING id, conversation_id, user_id, title, language, created_at, updated_at
            """,
            (conv_id, user_id, clean_title, language or "en"),
        )
        row = cur.fetchone()
        conn.commit()
        return dict(row)


def list_conversations(user_id: int, limit: int = 30) -> List[Dict[str, Any]]:
    """Lists all conversations owned by `user_id`, most recently updated first."""
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT c.id, c.conversation_id, c.user_id, c.title, c.language, c.created_at, c.updated_at,
                   COUNT(m.id) AS message_count
            FROM chat_conversations c
            LEFT JOIN chat_messages m ON m.conversation_id = c.conversation_id
            WHERE c.user_id = %s
            GROUP BY c.id, c.conversation_id, c.user_id, c.title, c.language, c.created_at, c.updated_at
            ORDER BY c.updated_at DESC, c.id DESC
            LIMIT %s
            """,
            (user_id, int(limit)),
        )
        return [dict(r) for r in cur.fetchall()]


def get_conversation(conversation_id: str, user_id: int) -> Optional[Dict[str, Any]]:
    """Fetches a single conversation strictly scoped to `user_id`."""
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT id, conversation_id, user_id, title, language, created_at, updated_at
            FROM chat_conversations
            WHERE conversation_id = %s AND user_id = %s
            LIMIT 1
            """,
            (conversation_id, user_id),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def delete_conversation(conversation_id: str, user_id: int) -> bool:
    """Deletes a conversation strictly owned by `user_id` (messages cascade)."""
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "DELETE FROM chat_conversations WHERE conversation_id = %s AND user_id = %s",
            (conversation_id, user_id),
        )
        conn.commit()
        return cur.rowcount > 0


def add_message(
    conversation_id: str,
    role: str,
    content: str,
    sources: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Appends a message to `chat_messages` and bumps `chat_conversations.updated_at`."""
    sources_json = json.dumps(sources) if sources is not None else None
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            INSERT INTO chat_messages (conversation_id, role, content, sources)
            VALUES (%s, %s, %s, %s::jsonb)
            RETURNING id, conversation_id, role, content, sources, created_at
            """,
            (conversation_id, role, content, sources_json),
        )
        msg_row = cur.fetchone()
        cur.execute(
            "UPDATE chat_conversations SET updated_at = NOW() WHERE conversation_id = %s",
            (conversation_id,),
        )
        conn.commit()
        return dict(msg_row)


def get_messages(conversation_id: str, user_id: int, limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieves ordered messages for a conversation verified to belong to `user_id`."""
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT m.id, m.conversation_id, m.role, m.content, m.sources, m.created_at
            FROM chat_messages m
            INNER JOIN chat_conversations c ON c.conversation_id = m.conversation_id
            WHERE m.conversation_id = %s AND c.user_id = %s
            ORDER BY m.created_at ASC, m.id ASC
            LIMIT %s
            """,
            (conversation_id, user_id, int(limit)),
        )
        return [dict(r) for r in cur.fetchall()]
