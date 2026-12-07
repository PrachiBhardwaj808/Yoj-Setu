# app/dao/application_dao.py
#
# Raw SQL operations for applications table (PostgreSQL / Supabase).
# Supports multi-user isolation by enforcing user_id on every operation.

import json
import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from app.db import get_connection


def _format_app_row(row: Optional[dict]) -> Optional[dict]:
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


def get_applications_by_user_id(
    user_id: int,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
    limit: Optional[int] = None,
    offset: int = 0,
) -> List[dict]:
    """Retrieves scheme applications owned by the authenticated user with optional filtering and pagination."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        conditions = ["a.user_id = %s"]
        params: list[Any] = [user_id]

        if status_filter and status_filter.lower() != "all":
            conditions.append("a.status = %s")
            params.append(status_filter)

        if search and search.strip():
            like_pattern = f"%{search.strip()}%"
            conditions.append("(COALESCE(s.name, '') ILIKE %s OR a.external_scheme_id ILIKE %s)")
            params.extend([like_pattern, like_pattern])

        where_clause = " WHERE " + " AND ".join(conditions)
        sql = f"""
            SELECT a.*, s.name AS scheme_name, s.category, s.benefits, s.application_url
            FROM applications a
            LEFT JOIN schemes s ON a.scheme_id = s.id OR a.external_scheme_id = s.external_scheme_id
            {where_clause}
            ORDER BY a.created_at DESC, a.id DESC
        """
        if limit is not None and limit > 0:
            sql += " LIMIT %s OFFSET %s"
            params.extend([int(limit), max(0, int(offset))])

        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()
        return [_format_app_row(r) for r in rows]


def get_application_summary(user_id: int) -> Dict[str, int]:
    """Returns SQL aggregate counts of tracked applications for a user."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT
                COUNT(*) AS total,
                COUNT(*) FILTER (WHERE status = 'planning') AS planning,
                COUNT(*) FILTER (WHERE status = 'applied_by_user') AS applied_by_user
            FROM applications
            WHERE user_id = %s
            """,
            (user_id,),
        )
        row = cursor.fetchone() or {"total": 0, "planning": 0, "applied_by_user": 0}
        return {
            "total": int(row["total"]),
            "planning": int(row["planning"]),
            "applied_by_user": int(row["applied_by_user"]),
        }


def get_application_by_id(application_id: str, user_id: int) -> Optional[dict]:
    """Retrieves single application by its public application_id or integer id, scoped strictly to user_id."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT a.*, s.name AS scheme_name, s.category, s.benefits, s.application_url
            FROM applications a
            LEFT JOIN schemes s ON a.scheme_id = s.id OR a.external_scheme_id = s.external_scheme_id
            WHERE (a.application_id = %s OR CAST(a.id AS TEXT) = %s) AND a.user_id = %s
            LIMIT 1
        """
        cursor.execute(sql, (application_id, application_id, user_id))
        row = cursor.fetchone()
        return _format_app_row(row)


def create_application(
    user_id: int,
    external_scheme_id: str,
    status: str = "planning",
    metadata: Optional[Dict[str, Any]] = None,
    scheme_id: Optional[int] = None,
    application_id: Optional[str] = None,
) -> dict:
    """Creates (or returns existing) tracked scheme application for a user atomically."""
    if not application_id:
        application_id = f"APP-{uuid.uuid4().hex[:10].upper()}"

    if scheme_id is None:
        from app.dao import scheme_dao

        sc = scheme_dao.get_scheme_by_external_id(external_scheme_id)
        if sc:
            scheme_id = sc["id"]

    meta_json = json.dumps(metadata) if metadata else None

    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = """
            INSERT INTO applications (application_id, user_id, scheme_id, external_scheme_id, status, metadata)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb)
            ON CONFLICT (user_id, external_scheme_id) DO UPDATE SET
                scheme_id = COALESCE(EXCLUDED.scheme_id, applications.scheme_id),
                metadata = COALESCE(EXCLUDED.metadata, applications.metadata)
            RETURNING application_id
        """
        cursor.execute(sql, (application_id, user_id, scheme_id, external_scheme_id, status, meta_json))
        returned = cursor.fetchone()
        conn.commit()
        return get_application_by_id(returned["application_id"], user_id)


def update_application_status(
    application_id: str,
    user_id: int,
    status: str,
    applied_date: Optional[str] = None,
) -> Optional[dict]:
    """Updates status of an application scoped strictly to user_id."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        if status == "applied_by_user" and not applied_date:
            applied_date = datetime.now(timezone.utc)

        sql = """
            UPDATE applications
            SET status = %s, applied_date = COALESCE(%s, applied_date)
            WHERE (application_id = %s OR CAST(id AS TEXT) = %s) AND user_id = %s
            RETURNING application_id
        """
        cursor.execute(sql, (status, applied_date, application_id, application_id, user_id))
        updated = cursor.fetchone()
        conn.commit()
        if not updated:
            return None
        return get_application_by_id(updated["application_id"], user_id)


def delete_application(application_id: str, user_id: int) -> bool:
    """Deletes an application belonging to user_id."""
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        sql = """
            DELETE FROM applications
            WHERE (application_id = %s OR CAST(id AS TEXT) = %s) AND user_id = %s
        """
        cursor.execute(sql, (application_id, application_id, user_id))
        conn.commit()
        return cursor.rowcount > 0
