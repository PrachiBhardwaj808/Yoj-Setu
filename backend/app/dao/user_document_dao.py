# app/dao/user_document_dao.py
#
# Raw SQL operations for user_documents table (PostgreSQL / Supabase).
# Stores document metadata, file paths, and verification status without storing binary blobs.
# Enforces multi-user isolation by user_id on every operation.

import json
import uuid
from typing import Optional, List, Dict, Any
from app.db import get_connection


def _format_doc_row(row: Optional[dict]) -> Optional[dict]:
    if not row:
        return None
    res = dict(row)
    raw_meta = res.get("metadata")
    if raw_meta and isinstance(raw_meta, str):
        try:
            res["metadata"] = json.loads(raw_meta)
        except Exception:
            pass
    return res


def get_documents_by_user_id(
    user_id: int,
    verification_status: Optional[str] = None,
) -> List[dict]:
    """Retrieves all documents owned by user_id with optional status filtering."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        conditions = ["user_id = %s"]
        params: list[Any] = [user_id]
        if verification_status and verification_status.lower() != "all":
            conditions.append("verification_status = %s")
            params.append(verification_status)

        sql = f"""
            SELECT * FROM user_documents
            WHERE {' AND '.join(conditions)}
            ORDER BY created_at DESC, id DESC
        """
        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()
        return [_format_doc_row(r) for r in rows]


def get_documents_summary(user_id: int) -> Dict[str, int]:
    """Returns SQL aggregate counts of user document readiness statuses."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT
                COUNT(*) AS total,
                COUNT(*) FILTER (WHERE LOWER(verification_status) IN ('yes', 'verified', 'available')) AS ready,
                COUNT(*) FILTER (WHERE LOWER(verification_status) IN ('in progress', 'pending', 'not sure')) AS in_progress,
                COUNT(*) FILTER (WHERE LOWER(verification_status) IN ('no', 'missing')) AS missing
            FROM user_documents
            WHERE user_id = %s
            """,
            (user_id,),
        )
        row = cursor.fetchone() or {"total": 0, "ready": 0, "in_progress": 0, "missing": 0}
        return {k: int(v) for k, v in row.items()}


def get_document_by_id(document_id: str, user_id: int) -> Optional[dict]:
    """Retrieves single document metadata, strictly scoped to user_id."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT * FROM user_documents
            WHERE (document_id = %s OR CAST(id AS TEXT) = %s) AND user_id = %s
            LIMIT 1
        """
        cursor.execute(sql, (document_id, document_id, user_id))
        row = cursor.fetchone()
        return _format_doc_row(row)


def upsert_document_metadata(
    user_id: int,
    document_type: str,
    document_name: str,
    file_path: Optional[str] = None,
    file_size: Optional[int] = None,
    mime_type: Optional[str] = None,
    verification_status: str = "pending",
    metadata: Optional[Dict[str, Any]] = None,
    document_id: Optional[str] = None,
) -> dict:
    """Atomically inserts or updates document metadata for user_id."""
    if not document_id:
        document_id = f"DOC-{uuid.uuid4().hex[:10].upper()}"

    meta_json = json.dumps(metadata) if metadata else None

    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = """
            INSERT INTO user_documents (
                document_id, user_id, document_type, document_name,
                file_path, file_size, mime_type, verification_status, metadata
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            ON CONFLICT (user_id, document_type) DO UPDATE SET
                document_name = EXCLUDED.document_name,
                file_path = COALESCE(EXCLUDED.file_path, user_documents.file_path),
                file_size = COALESCE(EXCLUDED.file_size, user_documents.file_size),
                mime_type = COALESCE(EXCLUDED.mime_type, user_documents.mime_type),
                verification_status = EXCLUDED.verification_status,
                metadata = COALESCE(EXCLUDED.metadata, user_documents.metadata)
            RETURNING *
        """
        cursor.execute(
            sql,
            (
                document_id,
                user_id,
                document_type,
                document_name,
                file_path,
                file_size,
                mime_type,
                verification_status,
                meta_json,
            ),
        )
        row = cursor.fetchone()
        conn.commit()
        return _format_doc_row(row)


def update_document_status(
    document_id: str,
    user_id: int,
    verification_status: str,
) -> Optional[dict]:
    """Updates verification status of a document owned by user_id."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = """
            UPDATE user_documents
            SET verification_status = %s
            WHERE (document_id = %s OR CAST(id AS TEXT) = %s) AND user_id = %s
            RETURNING *
        """
        cursor.execute(sql, (verification_status, document_id, document_id, user_id))
        row = cursor.fetchone()
        conn.commit()
        return _format_doc_row(row)


def delete_document(document_id: str, user_id: int) -> bool:
    """Deletes a document owned by user_id."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = """
            DELETE FROM user_documents
            WHERE (document_id = %s OR CAST(id AS TEXT) = %s) AND user_id = %s
        """
        cursor.execute(sql, (document_id, document_id, user_id))
        conn.commit()
        return cursor.rowcount > 0
