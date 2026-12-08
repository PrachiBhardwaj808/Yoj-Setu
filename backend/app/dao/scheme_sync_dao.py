# app/dao/scheme_sync_dao.py
#
# Raw SQL operations for `scheme_sync_logs` and embedding sync status reporting.

from typing import Any, Dict, List, Optional
from app.db import get_connection


def create_sync_log(provider: str, triggered_by: str = "manual") -> int:
    """Inserts a new synchronization log entry and returns its ID."""
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            INSERT INTO scheme_sync_logs (provider, status, triggered_by, started_at)
            VALUES (%s, 'running', %s, NOW())
            RETURNING id
            """,
            (provider, triggered_by),
        )
        row = cur.fetchone()
        conn.commit()
        return int(row["id"])


def complete_sync_log(
    log_id: int,
    status: str,
    inserted_count: int = 0,
    updated_count: int = 0,
    deactivated_count: int = 0,
    indexed_count: int = 0,
    error_message: Optional[str] = None,
) -> None:
    """Updates a synchronization log entry with final counts and status."""
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            UPDATE scheme_sync_logs
            SET status = %s,
                inserted_count = %s,
                updated_count = %s,
                deactivated_count = %s,
                indexed_count = %s,
                error_message = %s,
                completed_at = NOW()
            WHERE id = %s
            """,
            (
                status,
                inserted_count,
                updated_count,
                deactivated_count,
                indexed_count,
                error_message,
                log_id,
            ),
        )
        conn.commit()


def get_sync_status_summary(limit: int = 10) -> Dict[str, Any]:
    """Returns last successful sync, recent failures, recent runs, and embedding index counts."""
    with get_connection() as conn:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT * FROM scheme_sync_logs
            ORDER BY started_at DESC, id DESC
            LIMIT %s
            """,
            (int(limit),),
        )
        recent_runs = cur.fetchall()

        cur.execute(
            """
            SELECT * FROM scheme_sync_logs
            WHERE status = 'success'
            ORDER BY completed_at DESC, id DESC
            LIMIT 1
            """
        )
        last_success = cur.fetchone()

        cur.execute(
            """
            SELECT * FROM scheme_sync_logs
            WHERE status = 'failed'
            ORDER BY started_at DESC, id DESC
            LIMIT 5
            """
        )
        recent_failures = cur.fetchall()

        cur.execute("SELECT COUNT(*) AS total_schemes FROM schemes WHERE status = 'Active'")
        active_row = cur.fetchone() or {"total_schemes": 0}

        indexed_count = 0
        try:
            cur.execute("SELECT COUNT(*) AS indexed FROM scheme_embedding_sync WHERE status = 'Active'")
            idx_row = cur.fetchone() or {"indexed": 0}
            indexed_count = int(idx_row["indexed"])
        except Exception:
            indexed_count = 0

        return {
            "last_success": last_success,
            "recent_failures": recent_failures,
            "recent_runs": recent_runs,
            "active_schemes": int(active_row["total_schemes"]),
            "indexed_schemes": indexed_count,
        }
